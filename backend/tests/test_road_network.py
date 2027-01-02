from concurrent.futures import ThreadPoolExecutor
import math

import networkx as nx
import pytest

from src.algorithm.routing.road_network import (
    RoadNetwork, RouteNotFoundError, OutsideRoutingCoverageError,
    WALK_SPEED_MPS, BIKE_SPEED_MPS,
)
from src.model.routing import GeoPoint, TravelMode

BBOX = (139.61, 35.43, 139.66, 35.48)
A = GeoPoint(35.450, 139.630)
B = GeoPoint(35.450, 139.631)
C = GeoPoint(35.451, 139.631)
D = GeoPoint(35.455, 139.640)


def graph():
    g = nx.MultiDiGraph(crs="EPSG:4326", simplified=False)
    for i, p in enumerate((A, B, C, D)):
        g.add_node(i, x=p.longitude, y=p.latitude)
    g.add_edge(0, 1, length=100.0)
    g.add_edge(0, 1, length=150.0)
    g.add_edge(1, 2, length=120.0)
    g.add_edge(0, 2, length=300.0)
    g.add_edge(3, 3, length=5.0)
    return g


def engine(mode=TravelMode.WALK, g=None, **kwargs):
    return RoadNetwork(graph() if g is None else g, mode, coverage_bbox=BBOX, **kwargs)


@pytest.mark.parametrize("mode,speed", [(TravelMode.WALK, WALK_SPEED_MPS),
    (TravelMode.BIKE, BIKE_SPEED_MPS)])
def test_shortest_route_parallel_edges(mode, speed):
    result = engine(mode).route(A, C)
    assert result.network_path == (A, B, C)
    assert result.network_distance_m == 220
    assert result.estimated_distance_m == pytest.approx(220)
    assert result.estimated_duration_seconds == pytest.approx(220 / speed)
    assert result.approximate and not result.access_verified


def test_directed_route():
    with pytest.raises(RouteNotFoundError, match="connected"):
        engine(TravelMode.BIKE).route(C, A)


def test_disconnected_route():
    with pytest.raises(RouteNotFoundError, match="connected"):
        engine().route(A, D)


def test_same_node():
    result = engine().route(A, A)
    assert result.network_path == (A,)
    assert result.estimated_duration_seconds == 0


def test_unverified_connectors():
    origin = GeoPoint(35.4501, 139.630)
    result = engine(TravelMode.BIKE).route(origin, C)
    assert result.network_path[0] == A
    assert result.origin_snap_distance_m == pytest.approx(11.1, abs=0.2)
    assert result.estimated_duration_seconds == pytest.approx(
        220 / BIKE_SPEED_MPS + result.origin_snap_distance_m / WALK_SPEED_MPS)


def test_outside():
    with pytest.raises(OutsideRoutingCoverageError):
        engine().route(GeoPoint(35.50, 139.63), C)


def test_no_nearby_node():
    with pytest.raises(RouteNotFoundError, match="nearby"):
        engine(max_snap_distance_m=10).route(GeoPoint(35.452,139.635), C)


@pytest.mark.parametrize("length", [-1, math.inf, math.nan, True, "100", None])
def test_invalid_length(length):
    g = graph()
    g[0][1][0]["length"] = length
    with pytest.raises(ValueError, match="length"):
        engine(g=g)


@pytest.mark.parametrize("limit", [0, -1, 301, math.inf, math.nan, True])
def test_invalid_snap_limit(limit):
    with pytest.raises(ValueError, match="snap"):
        engine(max_snap_distance_m=limit)


@pytest.mark.parametrize("latitude,longitude", [(91, 0), (0, 181), (math.nan, 0), (True, 0)])
def test_invalid_point(latitude, longitude):
    with pytest.raises(ValueError):
        GeoPoint(latitude, longitude)


def test_reject_simplified():
    g = graph()
    g.graph["simplified"] = True
    with pytest.raises(ValueError, match="unsimplified"):
        engine(g=g)


def test_reject_projected():
    g = graph()
    g.graph["crs"] = "EPSG:6677"
    with pytest.raises(ValueError, match="unsimplified"):
        engine(g=g)


def test_original_graph_mutation_does_not_affect_route():
    g = graph()
    r = engine(g=g)
    g.remove_node(1)
    assert r.route(A, C).network_distance_m == 220


def test_concurrent_reads():
    r = engine()
    with ThreadPoolExecutor(max_workers=8) as pool:
        routes = list(pool.map(lambda _: r.route(A, C), range(40)))
    assert all(route == routes[0] for route in routes)


def test_records_preserve_parallel_zero_and_isolated_nodes():
    nodes = [(3, None, None), (2, 139.640, 35.45), (1, 139.63, 35.45)]
    edges = [(1, 2, 50.0), (1, 2, 0.0), (1, 2, 10.0)]
    graph = nx.MultiDiGraph(crs="EPSG:4326", simplified=False)
    for n, x, y in nodes:
        graph.add_node(n, x=x, y=y)
    for u, v, length in edges:
        graph.add_edge(u, v, length=length)
    expected = RoadNetwork(graph, TravelMode.WALK, coverage_bbox=BBOX)
    actual = RoadNetwork.from_records(nodes, edges, TravelMode.WALK, coverage_bbox=BBOX)
    assert actual.node_count == 2
    end = GeoPoint(35.45, 139.640)
    assert actual.route(A, end) == expected.route(A, end)
    assert actual.route(A, end).network_distance_m == 0
    with pytest.raises(RouteNotFoundError):
        actual.route(end, A)


@pytest.mark.parametrize("edges", [[], [(1, 3, 2)], [(1, 2, -1)], [(1, 2, float("nan"))]])
def test_records_reject_invalid_edges(edges):
    nodes = [(1, 139.63, 35.45), (2, 139.631, 35.45)]
    with pytest.raises(ValueError):
        RoadNetwork.from_records(nodes, edges, TravelMode.WALK, coverage_bbox=BBOX)
