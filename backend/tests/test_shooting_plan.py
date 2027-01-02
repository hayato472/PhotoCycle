from dataclasses import asdict
from datetime import timedelta, timezone
from unittest.mock import Mock

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from src.controller.shooting_controller import router, get_shooting_service
from test_routing_service import DESTINATION, NOW, ORIGIN, add_pair, env, search  # noqa: F401

URL = "/api/shooting/plan"


def payload(seconds=7200):
    return dict(origin=asdict(ORIGIN), departure_at_utc=NOW.isoformat(),
                shooting=dict(**asdict(DESTINATION), body="sun",
                              datetime_value=(NOW + timedelta(seconds=seconds)).astimezone(
                                  timezone(timedelta(hours=9))).isoformat()))


def row(point=DESTINATION, score=80):
    candidate = asdict(point)
    candidate["candidate_id"] = f"{point.latitude}:{point.longitude}"
    candidate["projected_east_m"] = point.longitude * 90000
    candidate["projected_north_m"] = point.latitude * 111000
    result = dict(candidate=candidate, distance_m=0, landmark=dict(landmark_id="test"))
    result["composition"] = dict(camera_grid_azimuth_deg=0, composition_type="test")
    result["score"] = dict(total_score=score)
    return result


def client(rows, routing=None):
    app = FastAPI()
    app.include_router(router)
    service = Mock()
    service.search.return_value = dict(results=rows, eligible_count=len(rows))
    app.dependency_overrides[get_shooting_service] = lambda: service
    app.state.routing_service = routing
    return TestClient(app)


@pytest.mark.parametrize("patch", [{"max_locations": 11}, {"setup_seconds": -1},
                                    {"departure_at_utc": "2026-01-01T12:00:00"}])
def test_invalid_inputs(patch):
    assert client([]).post(URL, json=payload() | patch).status_code == 422


def test_not_enough_setup_time():
    assert client([]).post(URL, json=payload(299)).status_code == 422


def test_no_matches_skip_road_loading():
    result = client([]).post(URL, json=payload()).json()
    assert result["results"] == [] and result["checked_locations"] == 0
    assert result["empty_reason"] == "no_candidates" and result["min_delay_seconds"] is None


def test_missing_routing():
    assert client([row()]).post(URL, json=payload()).status_code == 503


def test_deadline_and_reuse(env):
    add_pair(env[1])
    routing = env[-1]
    best = search(routing).best_route
    seconds = best.estimated_duration_seconds + 300
    spy = Mock(wraps=routing)
    http = client([row(), row(score=70), row(ORIGIN, 60)], spy)
    result = http.post(URL, json=payload(seconds) | {"max_locations": 1}).json()
    assert result["truncated"] and result["checked_locations"] == 1
    assert spy.search.call_count == 1
    first, second = result["results"]
    assert first["slack_seconds"] == 0
    assert result["empty_reason"] is None and result["min_delay_seconds"] is None
    assert first["route"]["mode"] == best.mode.value
    assert first["route"]["estimated_arrival_at_utc"] == result["arrival_deadline_utc"]
    assert second["shooting"]["score"]["total_score"] == 70
    late = http.post(URL, json=payload(seconds - 1) | {"max_locations": 1}).json()
    assert late["too_late"] == 1 and not late["results"]
    assert late["empty_reason"] == "too_late" and late["min_delay_seconds"] == 1


def test_no_route():
    routing = Mock()
    routing.search.return_value.best_route = None
    result = client([row()], routing).post(URL, json=payload()).json()
    assert result["no_route"] == 1 and result["too_late"] == 0
    assert result["empty_reason"] == "no_route" and result["min_delay_seconds"] is None


def test_static_segments_are_local_to_one_plan():
    from src.service.routing_service import RoutingService, reuse_plan_routes
    from src.algorithm.routing.routing_trees import current_tree, reuse_trees

    network = Mock()
    route = RoutingService._try_route
    with pytest.raises(RuntimeError), reuse_plan_routes():
        tree = current_tree.get()
        with reuse_trees():
            assert current_tree.get() is tree
            route(network, ORIGIN, DESTINATION)
        route(network, ORIGIN, DESTINATION)
        assert network.route.call_count == 1
        route(network, DESTINATION, ORIGIN)
        assert network.route.call_count == 2
        raise RuntimeError("abort")
    assert current_tree.get() is None
    with reuse_plan_routes():
        route(network, ORIGIN, DESTINATION)
    assert network.route.call_count == 3


def test_unavailable_segments_do_not_leak_between_plans():
    from src.algorithm.routing.road_network import RouteNotFoundError
    from src.service.routing_service import RoutingService, reuse_plan_routes

    network = Mock()
    network.route.side_effect = [RouteNotFoundError(), "available"]
    with reuse_plan_routes():
        for _ in range(2):
            assert RoutingService._try_route(network, ORIGIN, DESTINATION) is None
    with reuse_plan_routes():
        assert RoutingService._try_route(network, ORIGIN, DESTINATION) == "available"

def test_diversity_orders_bounded_route_checks():
    near = type(DESTINATION)(DESTINATION.latitude, DESTINATION.longitude + 0.00001)
    far = type(DESTINATION)(DESTINATION.latitude, DESTINATION.longitude + 0.01)
    routing = Mock()
    routing.search.return_value.best_route = None
    http = client([row(DESTINATION, 80), row(near, 79.9), row(far, 79)], routing)
    response = http.post(URL, json=payload() | {"max_locations": 2})
    assert response.status_code == 200
    result = response.json()
    assert result["checked_locations"] == 2 and result["truncated"]
    assert result["no_route"] == 2 and result["results"] == []
    destinations = [call.kwargs["destination"] for call in routing.search.call_args_list]
    assert destinations == [DESTINATION, far]


def test_plan_tree_capacity_lru_and_mode_isolation(monkeypatch):
    from src.algorithm.routing import routing_trees
    from src.service.routing_service import reuse_plan_routes

    walk, bike = Mock(), Mock()
    calls = Mock(side_effect=lambda *a, **kw: object())
    monkeypatch.setattr(routing_trees, "dijkstra", calls)
    with routing_trees.reuse_trees():
        assert routing_trees.current_tree.get().cache_info().maxsize == 8
    with reuse_plan_routes():
        tree = routing_trees.current_tree.get()
        assert tree.cache_info().maxsize == 32
        first = tree(walk, 0)
        for source in range(1, 32):
            tree(walk, source)
        assert tree(walk, 0) is first  # promote source 0, evict source 1 next
        assert tree(bike, 0) is not first
        assert tree(walk, 0) is first
        tree(walk, 1)
        assert calls.call_count == 34
        assert tree.cache_info().currsize == 32
    assert tree.cache_info().currsize == 0
    with reuse_plan_routes():
        assert routing_trees.current_tree.get()(walk, 0) is not first


def test_parallel_plans_have_independent_segments_and_trees():
    from concurrent.futures import ThreadPoolExecutor
    from threading import Barrier
    from src.algorithm.routing.routing_trees import current_tree
    from src.service.routing_service import _plan_routes, reuse_plan_routes

    barrier = Barrier(2)
    network = Mock()

    def run():
        with reuse_plan_routes():
            segment, tree = _plan_routes.get(), current_tree.get()
            barrier.wait(timeout=10)
            segment(network, ORIGIN, DESTINATION)
            segment(network, ORIGIN, DESTINATION)
            assert segment.cache_info().hits == 1
        assert _plan_routes.get() is current_tree.get() is None
        return segment, tree

    with ThreadPoolExecutor(max_workers=2) as pool:
        futures = [pool.submit(run) for _ in range(2)]
        a, b = (f.result() for f in futures)
    assert a[0] is not b[0] and a[1] is not b[1]
    assert network.route.call_count == 2


def test_reasons_use_only_returned_plans_and_preserve_order(env):
    add_pair(env[1])
    quality = row(score=80)
    quality["score"]["composition_score"] = .8
    quality["celestial_visibility"] = {"visible_fraction": .9, "sample_count": 100}
    other = row(score=79.9)
    other["composition"]["composition_type"] = "side"
    data = client([other, quality], env[-1]).post(URL, json=payload()).json()
    first, second = data["results"]
    assert first["shooting"] == quality and second["shooting"] == other
    reasons = {r["code"]: r for r in first["recommendation_reasons"]}
    assert set(reasons) == {"high_photo_score", "strong_composition",
                            "high_celestial_visibility", "ample_slack", "unique_composition"}
    assert reasons["high_photo_score"]["value"] == 80
    assert reasons["high_celestial_visibility"]["value"] == .9
    assert reasons["ample_slack"]["value"] == first["slack_seconds"]
    assert reasons["unique_composition"]["compared_count"] == 1
    assert {r["code"] for r in second["recommendation_reasons"]} == {
        "unique_composition", "ample_slack"}


def test_no_comparison_to_excluded_rows_or_single_result(env):
    add_pair(env[1])
    best = search(env[-1]).best_route
    req = payload(best.estimated_duration_seconds + 300) | {"max_locations": 1}
    result = client([row(score=79), row(ORIGIN, 60)], env[-1]).post(URL, json=req).json()
    assert result["truncated"] and len(result["results"]) == 1
    assert result["results"][0]["slack_seconds"] == 0
    assert result["results"][0]["recommendation_reasons"] == []


def test_mixed_exclusions_report_smallest_delay(env):
    add_pair(env[1])
    best = search(env[-1]).best_route
    seconds = best.estimated_duration_seconds + 300 - 3
    arrival = best.estimated_arrival_at_utc
    routing = Mock()
    routing.search.side_effect = [
        Mock(best_route=Mock(estimated_arrival_at_utc=arrival + timedelta(seconds=9))),
        Mock(best_route=None),
        Mock(best_route=best),
    ]
    rows = [row(), row(ORIGIN, 70), row(type(ORIGIN)(35.457, 139.637), 60)]
    result = client(rows, routing).post(URL, json=payload(seconds)).json()
    assert result["empty_reason"] == "mixed"
    assert result["min_delay_seconds"] == 3
    assert (result["too_late"], result["no_route"]) == (2, 1)
