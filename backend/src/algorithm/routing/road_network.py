"""Shortest-distance routing on unsimplified, directed OSM networks."""
import math
from numbers import Real

import networkx as nx
import numpy as np
from pyproj import CRS
from scipy.spatial import cKDTree

from src.algorithm.bikeshare.coordinates import (
    geographic_to_ecef, geographic_to_ecef_batch, geodesic_distances,
)
from src.model.routing import GeoPoint, RoadRoute, TravelMode

WALK_SPEED_MPS = 4.8 / 3.6
BIKE_SPEED_MPS = 15.0 / 3.6
MAX_SNAP_DISTANCE_M = 100.0


class RouteNotFoundError(RuntimeError):
    """Endpoints cannot be connected via the available road graph."""


class OutsideRoutingCoverageError(RouteNotFoundError):
    pass


class RoadNetwork:
    """Immutable directed graph and ECEF nearest-node index, one mode per graph.

    Nearest-node connectors are straight-line estimates, not traversable paths.
    The path contains only actual graph segments. No turn restrictions, signals,
    slope, congestion, weather or access to the snapped node are verified.
    """

    def __init__(self, graph: nx.MultiDiGraph, mode: TravelMode, *,
                 coverage_bbox: tuple[float, float, float, float],
                 max_snap_distance_m: float = MAX_SNAP_DISTANCE_M):
        self.mode = TravelMode(mode)
        if not isinstance(graph, nx.MultiDiGraph) or graph.number_of_edges() == 0:
            raise ValueError("Expected a nonempty directed multigraph")
        if (CRS.from_user_input(graph.graph.get("crs")) != CRS.from_epsg(4326)
                or graph.graph.get("simplified", False)):
            raise ValueError("Expected an unsimplified EPSG:4326 graph")
        west, south, east, north = coverage_bbox
        GeoPoint(south, west)
        GeoPoint(north, east)
        if west >= east or south >= north:
            raise ValueError("Invalid coverage bbox")
        self._bbox = (west, south, east, north)
        if (isinstance(max_snap_distance_m, bool)
                or not isinstance(max_snap_distance_m, Real)
                or not math.isfinite(max_snap_distance_m)
                or not 0 < max_snap_distance_m <= 300):
            raise ValueError("Invalid snap limit")
        self._max_snap = float(max_snap_distance_m)

        # Unconnected nodes cannot be used as road access points.
        self._nodes = tuple(n for n in graph if graph.degree(n) > 0)
        self._points = tuple(GeoPoint(graph.nodes[n]["y"], graph.nodes[n]["x"])
                             for n in self._nodes)
        self._point_by_id = dict(zip(self._nodes, self._points))
        self._lat = np.array([p.latitude for p in self._points], dtype=float)
        self._lon = np.array([p.longitude for p in self._points], dtype=float)
        self._tree = cKDTree(geographic_to_ecef_batch(self._lat, self._lon),
                             copy_data=True)
        self._lat.setflags(write=False)
        self._lon.setflags(write=False)
        self._tree.data.setflags(write=False)

        # Keeping only the shortest parallel edge preserves distance optimality.
        # Unsimplified OSM edges are consecutive node pairs (no lost curve).
        network = nx.DiGraph()
        network.add_nodes_from(self._nodes)
        for u, v, data in graph.edges(data=True):
            length = data.get("length")
            if (isinstance(length, bool) or not isinstance(length, Real)
                    or not math.isfinite(length) or length < 0):
                raise ValueError("Invalid road length")
            if data.get("geometry") is not None:
                raise ValueError("Unexpected geometry on unsimplified road edge")
            previous = network.get_edge_data(u, v)
            if previous is None or length < previous["length"]:
                network.add_edge(u, v, length=float(length))
        self._graph = nx.freeze(network)

    @property
    def node_count(self):
        return len(self._nodes)

    def _snap(self, point: GeoPoint):
        west, south, east, north = self._bbox
        if not (west <= point.longitude <= east and south <= point.latitude <= north):
            raise OutsideRoutingCoverageError("Point outside routing coverage")
        # ECEF chord length is no greater than the surface geodesic distance.
        nearby = self._tree.query_ball_point(
            geographic_to_ecef(point.latitude, point.longitude), self._max_snap + 1e-6)
        if not nearby:
            raise RouteNotFoundError("No nearby road node")
        indices = np.asarray(nearby, dtype=np.intp)
        distances = geodesic_distances(point.latitude, point.longitude,
                                       self._lat[indices], self._lon[indices])
        best = min(range(len(indices)), key=lambda i: (distances[i], int(indices[i])))
        distance = float(distances[best])
        if distance > self._max_snap:
            raise RouteNotFoundError("No nearby road node")
        return self._nodes[int(indices[best])], distance

    def route(self, origin: GeoPoint, destination: GeoPoint) -> RoadRoute:
        source, origin_snap = self._snap(origin)
        target, destination_snap = self._snap(destination)
        try:
            length, path = nx.bidirectional_dijkstra(self._graph, source, target,
                                                     weight="length")
        except nx.NetworkXNoPath as exc:
            raise RouteNotFoundError("No connected road route") from exc
        speed = WALK_SPEED_MPS if self.mode == TravelMode.WALK else BIKE_SPEED_MPS
        # Connectors are estimated as walking, even for bicycle routes.
        duration = length / speed + (origin_snap + destination_snap) / WALK_SPEED_MPS
        return RoadRoute(self.mode, origin, destination,
                         tuple(self._point_by_id[node] for node in path),
                         float(length), origin_snap, destination_snap, duration)
