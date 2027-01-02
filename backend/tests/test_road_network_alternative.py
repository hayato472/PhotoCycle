
"""Regression tests for alternative road-node routing."""

from concurrent.futures import ThreadPoolExecutor

import networkx as nx
import pytest

from src.algorithm.routing.road_network import (
    RoadNetwork,
    RouteNotFoundError,
    WALK_SPEED_MPS,
    BIKE_SPEED_MPS,
)
from src.model.routing import GeoPoint, TravelMode


BBOX = (139.61, 35.43, 139.66, 35.48)

A = GeoPoint(35.4500, 139.6300)
B = GeoPoint(35.4503, 139.6300)
C = GeoPoint(35.4500, 139.6330)
D = GeoPoint(35.4503, 139.6330)
E = GeoPoint(35.4506, 139.6300)


def make_graph():
    g = nx.MultiDiGraph(
        crs="EPSG:4326",
        simplified=False,
    )

    for node, point in enumerate((A, B, C, D, E)):
        g.add_node(
            node,
            x=point.longitude,
            y=point.latitude,
        )

    return g


def make_network(g, mode=TravelMode.BIKE, limit=100):
    return RoadNetwork(
        g,
        mode,
        coverage_bbox=BBOX,
        max_snap_distance_m=limit,
    )


# RT01
def test_alternative_origin():
    g = make_graph()
    g.add_edge(0, 0, length=1)
    g.add_edge(1, 2, length=300)

    result = make_network(g).route(A, C)

    assert result.snap_strategy == "alternative"
    assert result.network_path == (B, C)
    assert result.network_distance_m == 300
    assert 0 < result.origin_snap_distance_m <= 100
    assert result.destination_snap_distance_m == 0
    assert result.approximate
    assert not result.access_verified


# RT02
def test_alternative_destination():
    g = make_graph()
    g.add_edge(2, 2, length=1)
    g.add_edge(0, 3, length=300)

    result = make_network(g).route(A, C)

    assert result.snap_strategy == "alternative"
    assert result.network_path == (A, D)
    assert result.origin_snap_distance_m == 0
    assert 0 < result.destination_snap_distance_m <= 100


# RT03
def test_alternative_both_endpoints():
    g = make_graph()
    g.add_edge(0, 0, length=1)
    g.add_edge(2, 2, length=1)
    g.add_edge(1, 3, length=300)

    result = make_network(g).route(A, C)

    assert result.snap_strategy == "alternative"
    assert result.network_path == (B, D)
    assert result.origin_snap_distance_m > 0
    assert result.destination_snap_distance_m > 0

    expected = (
        300 / BIKE_SPEED_MPS
        + (
            result.origin_snap_distance_m
            + result.destination_snap_distance_m
        ) / WALK_SPEED_MPS
    )

    assert result.estimated_duration_seconds == pytest.approx(
        expected
    )


# RT04
def test_alternative_respects_direction():
    g = make_graph()
    g.add_edge(0, 0, length=1)
    g.add_edge(2, 2, length=1)
    g.add_edge(1, 3, length=300)

    network = make_network(g)

    assert network.route(A, C).snap_strategy == "alternative"

    with pytest.raises(RouteNotFoundError, match="connected"):
        network.route(C, A)


# RT05
@pytest.mark.parametrize(
    "mode",
    [TravelMode.WALK, TravelMode.BIKE],
)
def test_total_time_optimization(mode):
    g = make_graph()
    g.add_edge(0, 0, length=1)

    # B is nearer, but E has a shorter road route.
    g.add_edge(1, 2, length=500)
    g.add_edge(4, 2, length=300)

    result = make_network(g, mode).route(A, C)

    assert result.snap_strategy == "alternative"
    assert result.network_path == (E, C)
    assert result.network_distance_m == 300


# RT06
def test_alternative_respects_snap_limit():
    g = make_graph()
    g.add_edge(0, 0, length=1)
    g.add_edge(4, 2, length=300)

    # E is approximately 67 m away.
    network = make_network(g, limit=50)

    with pytest.raises(RouteNotFoundError, match="connected"):
        network.route(A, C)


# RT07
def test_nearest_route_remains_preferred():
    g = make_graph()
    g.add_edge(0, 2, length=600)
    g.add_edge(1, 2, length=300)

    result = make_network(g).route(A, C)

    assert result.snap_strategy == "nearest"
    assert result.network_path == (A, C)
    assert result.network_distance_m == 600


# RT08
def test_alternative_parallel_edges():
    g = make_graph()
    g.add_edge(0, 0, length=1)
    g.add_edge(1, 2, length=400)
    g.add_edge(1, 2, length=300)

    result = make_network(g).route(A, C)

    assert result.snap_strategy == "alternative"
    assert result.network_distance_m == 300


# RT09
@pytest.mark.parametrize(
    "mode,speed",
    [
        (TravelMode.WALK, WALK_SPEED_MPS),
        (TravelMode.BIKE, BIKE_SPEED_MPS),
    ],
)
def test_alternative_matches_exhaustive_search(mode, speed):
    g = make_graph()
    g.add_edge(0, 0, length=1)
    g.add_edge(2, 2, length=1)

    g.add_edge(1, 3, length=400)
    g.add_edge(4, 3, length=300)
    g.add_edge(1, 4, length=50)

    network = make_network(g, mode)

    origins = network._snap_candidates(A)
    destinations = network._snap_candidates(C)

    expected_costs = []

    for origin_node, origin_snap in origins:
        for target_node, target_snap in destinations:

            try:
                length = nx.shortest_path_length(
                    network._graph,
                    origin_node,
                    target_node,
                    weight="length",
                )
            except nx.NetworkXNoPath:
                continue

            cost = (
                length / speed
                + (origin_snap + target_snap)
                / WALK_SPEED_MPS
            )

            expected_costs.append(cost)

    assert expected_costs

    result = network.route(A, C)

    assert result.snap_strategy == "alternative"
    assert result.estimated_duration_seconds == pytest.approx(
        min(expected_costs)
    )


# RT10
def test_concurrent_alternative_routes():
    g = make_graph()
    g.add_edge(0, 0, length=1)
    g.add_edge(2, 2, length=1)
    g.add_edge(1, 3, length=300)

    network = make_network(g)

    with ThreadPoolExecutor(max_workers=8) as pool:
        results = list(
            pool.map(
                lambda _: network.route(A, C),
                range(40),
            )
        )

    assert results[0].snap_strategy == "alternative"
    assert all(result == results[0] for result in results)


@pytest.mark.parametrize("mode", list(TravelMode))
def test_zero_length_access_and_road_edges(mode):
    graph = make_graph()
    graph.add_edge(0, 1, length=0)
    graph.add_edge(1, 2, length=0)
    network = make_network(graph, mode)
    assert network._csr_route(((0, 0), (1, 5)), ((2, 0),)) == (
        0, [0, 1, 2], 0, 0
    )
    with pytest.raises(RouteNotFoundError):
        network._csr_route(((2, 0),), ((0, 0),))


def test_large_search_switches_to_csr(monkeypatch):
    from src.algorithm.routing import road_network

    graph = make_graph()
    graph.add_edge(0, 0, length=1)
    graph.add_edge(1, 2, length=300)
    network = make_network(graph)
    expected = network.route(A, C)
    monkeypatch.setattr(road_network, "LOCAL_SEARCH_LIMIT", 0)
    assert network.route(A, C) == expected


@pytest.mark.parametrize("limit", [0, 32, 64, 128, 256])
def test_csr_threshold_preserves_weighted_route(monkeypatch, limit):
    from src.algorithm.routing import road_network

    graph = make_graph()
    for node in range(5, 305):
        graph.add_node(node, x=B.longitude, y=B.latitude)
    chain = [1, *range(5, 305), 2]
    for u, v in zip(chain, chain[1:]):
        graph.add_edge(u, v, length=1)
    graph.add_edge(0, 1, length=200)
    network = make_network(graph, TravelMode.BIKE)
    monkeypatch.setattr(road_network, "LOCAL_SEARCH_LIMIT", limit)
    origins = ((0, 0.0), (1, 10.0))
    destinations = ((2, 0.0), (304, 5.0))
    assert network._alternative_route(origins, destinations) == (301, chain, 10.0, 0.0)
    with pytest.raises(RouteNotFoundError):
        network._alternative_route(((2, 0.0),), origins)


def test_scoped_tree_reuse_and_cleanup():
    from src.algorithm.routing.routing_trees import current_tree, reuse_trees

    graph = make_graph()
    graph.add_edge(0, 1, length=0)
    graph.add_edge(1, 2, length=20)
    graph.add_edge(0, 2, length=50)
    bike = make_network(graph)
    walk = make_network(graph, TravelMode.WALK)
    assert current_tree.get() is None
    with pytest.raises(nx.NetworkXNoPath), reuse_trees():
        tree = current_tree.get()
        assert bike._nearest_route(0, 1) == (0, [0, 1])
        assert bike._nearest_route(0, 2) == (20, [0, 1, 2])
        assert walk._nearest_route(0, 2) == (20, [0, 1, 2])
        assert tree.cache_info().hits == 1
        assert tree.cache_info().currsize == 2
        bike._nearest_route(2, 0)
    assert current_tree.get() is None
    assert tree.cache_info().currsize == 0


def test_parallel_tree_scopes_are_independent():
    from src.algorithm.routing.routing_trees import current_tree, reuse_trees

    graph = make_graph()
    graph.add_edge(0, 2, length=300)
    network = make_network(graph)
    expected = network.route(A, C)

    def search(_):
        with reuse_trees():
            assert network.route(A, C) == expected
            tree = current_tree.get()
            assert tree.cache_info().misses == 1
        assert current_tree.get() is None
        return tree

    with ThreadPoolExecutor(max_workers=4) as pool:
        assert len(set(pool.map(search, range(16)))) == 16


def test_weighted_tree_reuse_respects_connectors_targets_and_scope():
    from src.algorithm.routing.routing_trees import current_alternative_tree, reuse_trees
    from src.service.routing_service import reuse_plan_routes

    graph = make_graph()
    graph.add_edge(0, 2, length=10)
    graph.add_edge(1, 2, length=10)
    bike = make_network(graph, TravelMode.BIKE)
    walk = make_network(graph, TravelMode.WALK)
    origins = ((0, 0.0), (1, 10.0))
    end = ((2, 3.0),)
    with reuse_trees():
        assert current_alternative_tree.get() is None
    expected = bike._csr_route(origins, end)
    with pytest.raises(RouteNotFoundError), reuse_plan_routes():
        cache = current_alternative_tree.get()
        assert bike._csr_route(origins, end) == expected
        assert bike._csr_route(origins, ((1, 2.0),)) == (0, [1], 10, 2)
        assert cache.cache_info().hits == 1
        assert bike._csr_route(((0, 20.0), (1, 0.0)), end)[1] == [1, 2]
        assert bike._csr_route(tuple(reversed(origins)), end) == expected
        assert walk._csr_route(origins, end)[1] == [0, 2]
        assert cache.cache_info().misses == 4
        for offset in range(12):
            bike._csr_route(((0, float(offset)),), end)
        assert cache.cache_info().currsize == 10
        bike._csr_route(((2, 0),), ((0, 0),))
    assert current_alternative_tree.get() is None
    assert cache.cache_info().currsize == 0
