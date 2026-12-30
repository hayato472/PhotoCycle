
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
