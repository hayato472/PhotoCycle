
"""Benchmark walking and cycling routes using local OSM graphs."""

import gc
import json
import sys
from collections import Counter
from pathlib import Path
from time import perf_counter

import networkx as nx
import numpy as np


ROOT = Path(__file__).resolve().parents[2]

sys.path.insert(0, str(ROOT / "backend"))

from src.algorithm.routing.road_network import (
    RoadNetwork,
    RouteNotFoundError,
    WALK_SPEED_MPS,
    BIKE_SPEED_MPS,
)
from src.model.routing import GeoPoint, TravelMode
from src.repository.road_network_repository import (
    load_road_network,
)


DATA_DIR = ROOT / "data/processed/routing"

OUTPUT = (
    ROOT
    / "data/cache/routing/performance/road_network.json"
)

SEED = 20261230
QUERY_COUNT = 100
REPEATS = 3
EXHAUSTIVE_COUNT = 5

A = GeoPoint(35.4657, 139.6223)
B = GeoPoint(35.4550, 139.6310)
C = GeoPoint(35.45249694580158, 139.64357583944025)
D = GeoPoint(35.4450, 139.6500)


def summarize(values):
    if not values:
        return None

    values = np.asarray(values, dtype=float)

    return {
        "count": len(values),
        "mean_ms": float(np.mean(values)),
        "median_ms": float(np.median(values)),
        "p95_ms": float(np.percentile(values, 95)),
        "max_ms": float(np.max(values)),
    }


def build_queries():
    rng = np.random.default_rng(SEED)

    queries = [
        (A, C),
        (B, C),
        (C, D),
        (C, A),
        (C, B),
        (D, C),
    ]

    while len(queries) < QUERY_COUNT:
        origin = GeoPoint(
            float(rng.uniform(35.440, 35.470)),
            float(rng.uniform(139.620, 139.660)),
        )

        destination = GeoPoint(
            float(rng.uniform(35.440, 35.470)),
            float(rng.uniform(139.620, 139.660)),
        )

        queries.append((origin, destination))

    return queries


def exhaustive_cost(network, origin, destination):
    origins = network._snap_candidates(origin)
    destinations = network._snap_candidates(destination)

    speed = (
        WALK_SPEED_MPS
        if network.mode == TravelMode.WALK
        else BIKE_SPEED_MPS
    )

    best = float("inf")
    combinations = 0

    for u, origin_snap in origins:
        for v, destination_snap in destinations:

            combinations += 1

            try:
                length = nx.shortest_path_length(
                    network._graph,
                    u,
                    v,
                    weight="length",
                )

            except nx.NetworkXNoPath:
                continue

            cost = (
                length / speed
                + (origin_snap + destination_snap)
                / WALK_SPEED_MPS
            )

            best = min(best, cost)

    return best, combinations


def benchmark(mode, queries):
    print(f"\n=== {mode.value.upper()} ===", flush=True)

    started = perf_counter()
    network = load_road_network(DATA_DIR, mode)
    load_ms = (perf_counter() - started) * 1000

    print(f"Load: {load_ms:.3f} ms", flush=True)

    timings = {
        "nearest": [],
        "alternative": [],
        "unavailable": [],
    }

    outcomes = Counter()
    failure_reasons = Counter()
    reference = {}
    alternative_queries = []
    maximum_snap = 0.0

    for repeat in range(REPEATS):

        for index, (origin, destination) in enumerate(queries):

            started = perf_counter()

            try:
                result = network.route(origin, destination)

            except RouteNotFoundError as exc:
                elapsed = (perf_counter() - started) * 1000
                strategy = "unavailable"
                signature = (strategy, str(exc))
                failure_reasons[str(exc)] += 1

            else:
                elapsed = (perf_counter() - started) * 1000
                strategy = result.snap_strategy
                signature = result

                assert result.origin_snap_distance_m <= 100
                assert result.destination_snap_distance_m <= 100
                assert result.approximate
                assert not result.access_verified

                maximum_snap = max(
                    maximum_snap,
                    result.origin_snap_distance_m,
                    result.destination_snap_distance_m,
                )

                if repeat == 0 and strategy == "alternative":
                    alternative_queries.append(
                        (index, origin, destination, result)
                    )

            timings[strategy].append(elapsed)
            outcomes[strategy] += 1

            if repeat == 0:
                reference[index] = signature
            else:
                assert signature == reference[index], (
                    f"Non-reproducible result: {mode}, {index}"
                )

        print(
            f"Repeat {repeat + 1}/{REPEATS}: "
            f"{dict(outcomes)}",
            flush=True,
        )

    exhaustive_results = []

    for index, origin, destination, result in (
        alternative_queries[:EXHAUSTIVE_COUNT]
    ):

        started = perf_counter()

        expected, combinations = exhaustive_cost(
            network,
            origin,
            destination,
        )

        elapsed = (perf_counter() - started) * 1000

        error = abs(
            expected - result.estimated_duration_seconds
        )

        assert error <= 1e-8

        exhaustive_results.append({
            "query_index": index,
            "combinations": combinations,
            "exhaustive_ms": elapsed,
            "duration_error_seconds": error,
        })

        print(
            f"Exhaustive query {index}: "
            f"{combinations} combinations, "
            f"{elapsed:.3f} ms, "
            f"error={error:.12g}",
            flush=True,
        )

    statistics = {
        key: summarize(values)
        for key, values in timings.items()
    }

    total = QUERY_COUNT * REPEATS
    successful = (
        outcomes["nearest"] + outcomes["alternative"]
    )

    report = {
        "mode": mode.value,
        "node_count": network.node_count,
        "edge_count": network._graph.number_of_edges(),
        "load_ms": load_ms,
        "total_queries": total,
        "successful_queries": successful,
        "success_rate": successful / total,
        "outcomes": dict(outcomes),
        "failure_reasons": dict(failure_reasons),
        "maximum_snap_distance_m": maximum_snap,
        "timings": statistics,
        "repeat_results_identical": True,
        "exhaustive_comparisons": exhaustive_results,
        "targets": {
            "nearest_p95_under_100ms": (
                statistics["nearest"]["p95_ms"] <= 100
                if statistics["nearest"] else None
            ),
            "alternative_p95_under_200ms": (
                statistics["alternative"]["p95_ms"] <= 200
                if statistics["alternative"] else None
            ),
            "snap_distance_within_100m": (
                maximum_snap <= 100
            ),
            "exhaustive_comparison_passed": (
                True if exhaustive_results else None
            ),
        },
    }

    print(
        json.dumps(report, indent=2),
        flush=True,
    )

    return report


def main():
    queries = build_queries()

    report = {
        "seed": SEED,
        "query_count": QUERY_COUNT,
        "repeats": REPEATS,
        "results": {},
    }

    for mode in TravelMode:
        report["results"][mode.value] = benchmark(
            mode,
            queries,
        )

        gc.collect()

    OUTPUT.parent.mkdir(
        parents=True,
        exist_ok=True,
    )

    OUTPUT.write_text(
        json.dumps(report, indent=2),
        encoding="utf-8",
    )

    print(f"\nSaved: {OUTPUT}")
    print("BENCHMARK COMPLETED")


if __name__ == "__main__":
    main()
