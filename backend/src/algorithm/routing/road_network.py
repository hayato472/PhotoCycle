"""Shortest-distance routing on unsimplified, directed OSM networks."""
import math
from heapq import heappop, heappush
from itertools import count
from numbers import Real

import networkx as nx
import numpy as np
from pyproj import CRS
from scipy.sparse import csr_matrix
from scipy.sparse.csgraph import dijkstra
from scipy.spatial import cKDTree

from src.algorithm.bikeshare.coordinates import (
    geographic_to_ecef, geographic_to_ecef_batch, geodesic_distances,
)
from src.algorithm.routing.routing_trees import current_alternative_tree, current_tree
from src.model.routing import GeoPoint, RoadRoute, TravelMode

WALK_SPEED_MPS = 4.8 / 3.6
BIKE_SPEED_MPS = 15.0 / 3.6
LOCAL_SEARCH_LIMIT = 128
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
        if not isinstance(graph, nx.MultiDiGraph) or graph.number_of_edges() == 0:
            raise ValueError("Expected a nonempty directed multigraph")
        if (CRS.from_user_input(graph.graph.get("crs")) != CRS.from_epsg(4326)
                or graph.graph.get("simplified", False)):
            raise ValueError("Expected an unsimplified EPSG:4326 graph")
        nodes = ((n, graph.nodes[n]["x"], graph.nodes[n]["y"])
                 for n in graph if graph.degree(n) > 0)
        self._initialize(nodes, graph.edges(data=True), mode, coverage_bbox, max_snap_distance_m)

    @classmethod
    def from_records(cls, nodes, edges, mode, *, coverage_bbox):
        """Load verified unsimplified WGS84 records without an intermediate multigraph."""
        active = {node for u, v, _ in edges for node in (u, v)}
        points = [(n, x, y) for n, x, y in nodes if n in active]
        if not active or len({n for n, _, _ in points}) != len(active) or len(points) != len(active):
            raise ValueError("Invalid road endpoints")
        records = ((u, v, {"length": length}) for u, v, length in edges)
        instance = cls.__new__(cls)
        instance._initialize(points, records, mode, coverage_bbox, MAX_SNAP_DISTANCE_M)
        return instance

    def _initialize(self, nodes, edges, mode, coverage_bbox, max_snap_distance_m):
        self.mode = TravelMode(mode)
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

        self._point_by_id = {n: GeoPoint(y, x) for n, x, y in nodes}
        self._nodes = tuple(self._point_by_id)
        self._points = tuple(self._point_by_id.values())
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
        for u, v, data in edges:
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
        self._index = {node: i for i, node in enumerate(self._nodes)}
        self._speed = WALK_SPEED_MPS if self.mode == TravelMode.WALK else BIKE_SPEED_MPS
        # Keep explicit zero-length edges. Use seconds for both roads and access.
        self._seconds = csr_matrix(nx.to_scipy_sparse_array(
            network, nodelist=self._nodes, weight="length", dtype=float, format="csr"
        ))
        self._seconds.data /= self._speed


    @property
    def node_count(self):
        return len(self._nodes)

    def _snap_candidates(self, point: GeoPoint):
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
        candidates = [
            (self._nodes[int(index)], float(distance))
            for index, distance in zip(indices, distances)
            if distance <= self._max_snap
        ]

        if not candidates:
            raise RouteNotFoundError("No nearby road node")

        candidates.sort(key=lambda item: item[1])

        return tuple(candidates)

    def _snap(self, point: GeoPoint):
        return self._snap_candidates(point)[0]

    def _alternative_route(self, origins, destinations):
        """Directed multi-source Dijkstra with connector costs."""

        sequence = count()
        queue = []
        distances = {}
        previous = {}

        origin_distances = dict(origins)
        target_distances = dict(destinations)

        for node, snap_distance in origins:

            cost = snap_distance / WALK_SPEED_MPS
            distances[node] = cost
            previous[node] = None

            heappush(
                queue,
                (cost, next(sequence), node),
            )

        best_cost = math.inf
        best_target = None

        settled = 0
        while queue:

            cost, _, node = heappop(queue)

            if cost != distances[node]:
                continue

            if cost >= best_cost:
                break

            # Restart only if the local search could not prove optimality.
            if settled >= LOCAL_SEARCH_LIMIT:
                return self._csr_route(origins, destinations)
            settled += 1

            if node in target_distances:

                total = (
                    cost
                    + target_distances[node] / WALK_SPEED_MPS
                )

                if total < best_cost:
                    best_cost = total
                    best_target = node

            for neighbor, edge in self._graph[node].items():

                next_cost = cost + edge["length"] / self._speed

                if next_cost < distances.get(neighbor, math.inf):

                    distances[neighbor] = next_cost
                    previous[neighbor] = node

                    heappush(
                        queue,
                        (next_cost, next(sequence), neighbor),
                    )

        if best_target is None:
            raise RouteNotFoundError("No connected road route")

        path = []
        node = best_target

        while node is not None:
            path.append(node)
            node = previous[node]

        path.reverse()

        length = sum(
            self._graph[u][v]["length"]
            for u, v in zip(path, path[1:])
        )

        return (
            length,
            path,
            origin_distances[path[0]],
            target_distances[path[-1]],
        )

    def _csr_tree(self, origins):
        """Append a request-local virtual source with weighted walking edges."""
        roads = self._seconds
        source = len(self._nodes)
        columns = [self._index[node] for node, _ in origins]
        costs = [distance / WALK_SPEED_MPS for _, distance in origins]
        augmented = csr_matrix((
            np.append(roads.data, costs),
            np.append(roads.indices, columns),
            np.append(roads.indptr, roads.nnz + len(columns)),
        ), shape=(source + 1, source + 1))
        return dijkstra(
            augmented, directed=True, indices=source, return_predecessors=True
        )


    def _csr_route(self, origins, destinations):
        # Keep the origin order and exact access costs, including tied nodes.
        # Target costs and path reconstruction still belong to each request.
        tree = current_alternative_tree.get()
        source = len(self._nodes)
        if tree is None:
            distances, previous = self._csr_tree(origins)
        else:
            distances, previous = tree(self, tuple(origins))
        best = math.inf
        target = None
        for node, snap in destinations:
            idx = self._index[node]
            total = distances[idx] + snap / WALK_SPEED_MPS
            if total < best:
                best, target, destination_snap = total, idx, snap
        if target is None:
            raise RouteNotFoundError("No connected road route")

        path = []
        while target != source:
            path.append(self._nodes[target])
            target = int(previous[target])
        path.reverse()
        length = sum(self._graph[u][v]["length"] for u, v in zip(path, path[1:]))
        return length, path, dict(origins)[path[0]], destination_snap

    def _nearest_route(self, source, target):
        tree = current_tree.get()
        if tree is None:
            return nx.bidirectional_dijkstra(self._graph, source, target, weight="length")
        start = self._index[source]
        node = self._index[target]
        distances, previous = tree(self, start)
        if not math.isfinite(distances[node]):
            raise nx.NetworkXNoPath
        path = [target]
        while node != start:
            node = int(previous[node])
            path.append(self._nodes[node])
        path.reverse()
        length = sum(self._graph[u][v]["length"] for u, v in zip(path, path[1:]))
        return length, path

    def route(
        self,
        origin: GeoPoint,
        destination: GeoPoint,
    ) -> RoadRoute:

        origins = self._snap_candidates(origin)
        destinations = self._snap_candidates(destination)

        source, origin_snap = origins[0]
        target, destination_snap = destinations[0]

        speed = self._speed

        strategy = "nearest"

        try:

            length, path = self._nearest_route(source, target)

        except nx.NetworkXNoPath:

            (
                length,
                path,
                origin_snap,
                destination_snap,
            ) = self._alternative_route(
                origins,
                destinations,
            )

            strategy = "alternative"

        duration = (
            length / speed
            + (origin_snap + destination_snap) / WALK_SPEED_MPS
        )

        return RoadRoute(
            self.mode,
            origin,
            destination,
            tuple(self._point_by_id[node] for node in path),
            float(length),
            origin_snap,
            destination_snap,
            duration,
            snap_strategy=strategy,
        )
