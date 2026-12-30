
"""Validate routes between actual shooting candidates and GBFS stations."""

import gc
import json
from collections import Counter
from time import perf_counter

import numpy as np

from validate_routing_connectivity import (
    DATA,
    load_candidates,
    load_stations,
    PROVIDERS,
    TravelMode,
    RouteNotFoundError,
    load_road_network,
)


OUTPUT = (
    DATA / "cache/routing/performance/real_points.json"
)

SEED = 20261230
QUERY_COUNT = 100


def build_queries(candidates, stations):
    rng = np.random.default_rng(SEED)

    queries = {
        "candidate_to_station": [],
        "station_to_station": [],
        "station_to_candidate": [],
    }

    for index in range(QUERY_COUNT):
        provider = PROVIDERS[index % len(PROVIDERS)]
        ports = stations[provider]

        candidate = candidates[
            int(rng.integers(len(candidates)))
        ]

        first, second = rng.choice(
            len(ports),
            size=2,
            replace=False,
        )

        origin = ports[int(first)]
        destination = ports[int(second)]

        queries["candidate_to_station"].append(
            (candidate, origin, provider)
        )

        queries["station_to_station"].append(
            (origin, destination, provider)
        )

        queries["station_to_candidate"].append(
            (destination, candidate, provider)
        )

    return queries


def summarize(values):
    if not values:
        return None

    return {
        "mean": float(np.mean(values)),
        "median": float(np.median(values)),
        "p95": float(np.percentile(values, 95)),
        "max": float(np.max(values)),
    }


def evaluate(network, queries):
    timings = []
    successful_timings = []
    distances = []
    durations = []
    outcomes = Counter()
    failures = []
    maximum_snap = 0.0

    for origin, destination, provider in queries:
        started = perf_counter()

        try:
            result = network.route(
                origin["point"],
                destination["point"],
            )

        except RouteNotFoundError as exc:
            elapsed = (perf_counter() - started) * 1000

            outcomes["unavailable"] += 1

            failures.append({
                "provider": provider,
                "origin_id": origin["id"],
                "destination_id": destination["id"],
                "reason": str(exc),
            })

        else:
            elapsed = (perf_counter() - started) * 1000

            outcomes[result.snap_strategy] += 1
            successful_timings.append(elapsed)

            distances.append(result.network_distance_m)
            durations.append(result.estimated_duration_seconds)

            maximum_snap = max(
                maximum_snap,
                result.origin_snap_distance_m,
                result.destination_snap_distance_m,
            )

            assert result.origin_snap_distance_m <= 100
            assert result.destination_snap_distance_m <= 100
            assert result.estimated_duration_seconds >= 0
            assert result.network_distance_m >= 0
            assert result.approximate
            assert not result.access_verified

        timings.append(elapsed)

    successful = len(queries) - len(failures)

    return {
        "total_queries": len(queries),
        "successful_queries": successful,
        "success_rate_percent": (
            successful / len(queries) * 100
        ),
        "outcomes": dict(outcomes),
        "timings_ms": summarize(timings),
        "successful_timings_ms": summarize(
            successful_timings
        ),
        "network_distance_m": summarize(distances),
        "estimated_duration_seconds": summarize(durations),
        "maximum_snap_distance_m": maximum_snap,
        "failures": failures,
    }


def main():
    candidates = load_candidates()

    stations = {
        provider: load_stations(provider)
        for provider in PROVIDERS
    }

    queries = build_queries(candidates, stations)

    report = {
        "seed": SEED,
        "query_count_per_scenario": QUERY_COUNT,
        "results": {},
    }

    scenarios = {
        TravelMode.WALK: (
            "candidate_to_station",
            "station_to_candidate",
        ),
        TravelMode.BIKE: (
            "station_to_station",
        ),
    }

    for mode, names in scenarios.items():
        print(f"\n=== {mode.value.upper()} ===", flush=True)

        network = load_road_network(
            DATA / "processed/routing",
            mode,
        )

        for name in names:
            result = evaluate(
                network,
                queries[name],
            )

            report["results"][name] = result

            print(f"\n--- {name} ---")

            print(
                json.dumps(result, indent=2),
                flush=True,
            )

        del network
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
    print("REAL POINT ROUTING VALIDATION COMPLETED")


if __name__ == "__main__":
    main()
