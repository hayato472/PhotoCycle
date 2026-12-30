"""Profile cached bikeshare service searches."""

import cProfile
import json
import pstats

from time import perf_counter_ns

from benchmark_bikeshare_service import (
    ROOT,
    BenchmarkEnvironment,
    get_reference_time,
    load_payloads,
    load_stations,
    build_queries,
)

from src.model.bikeshare import StationPurpose


OUTPUT = (
    ROOT
    / "data/cache/bikeshare/performance/service_profile.json"
)

TARGET_FUNCTIONS = {
    "search_nearby",
    "_get_indexed_snapshot",
    "_provider_state",
    "get_provider_snapshot",
    "get_index",
    "get_station",
    "evaluate_availability",
    "calculate_freshness",
    "_normalize_datetime",
    "_evaluate_operation",
    "filter_nearby_stations",
    "matches_purpose",
    "geodesic_distances",
    "geographic_to_ecef",
}


def profile_scenario(
    environment,
    queries,
    purpose,
):

    service = environment.service

    # Warm up before profiling.
    for query in queries[:10]:

        service.search_nearby(
            *query,
            purpose=purpose,
            limit=20,
        )

    requests_before = (
        environment.request_count()
    )

    builds_before = (
        environment.index_builds()
    )

    profiler = cProfile.Profile()

    result_count = 0

    start = perf_counter_ns()

    profiler.enable()

    try:

        for query in queries:

            result = service.search_nearby(
                *query,
                purpose=purpose,
                limit=20,
            )

            result_count += result.count

    finally:

        profiler.disable()

    elapsed_ms = (
        perf_counter_ns() - start
    ) / 1_000_000

    stats = pstats.Stats(profiler)

    functions = []

    for key, values in stats.stats.items():

        filename, line, name = key

        if name not in TARGET_FUNCTIONS:
            continue

        if "/src/" not in filename:
            continue

        primitive_calls = values[0]
        total_calls = values[1]
        self_seconds = values[2]
        cumulative_seconds = values[3]

        functions.append({
            "file": filename,
            "line": line,
            "function": name,
            "primitive_calls": primitive_calls,
            "total_calls": total_calls,
            "self_ms": self_seconds * 1000,
            "cumulative_ms": (
                cumulative_seconds * 1000
            ),
            "self_percent": (
                self_seconds
                / stats.total_tt
                * 100
            ),
            "cumulative_percent": (
                cumulative_seconds
                / stats.total_tt
                * 100
            ),
        })

    functions.sort(
        key=lambda item: item["cumulative_ms"],
        reverse=True,
    )

    availability_calls = sum(
        item["total_calls"]
        for item in functions
        if item["function"]
        == "evaluate_availability"
    )

    additional_requests = (
        environment.request_count()
        - requests_before
    )

    assert additional_requests == 0

    assert (
        environment.index_builds()
        == builds_before
    )

    profile_path = OUTPUT.with_name(
        f"service_profile_{purpose.value}.prof"
    )

    profiler.dump_stats(
        str(profile_path)
    )

    print(
        f"\n=== PURPOSE: {purpose.value} ==="
    )

    stats.strip_dirs()

    stats.sort_stats(
        "cumulative"
    ).print_stats(30)

    return {
        "purpose": purpose.value,
        "query_count": len(queries),
        "returned_station_count": result_count,
        "availability_evaluation_count": (
            availability_calls
        ),
        "evaluations_per_returned_station": (
            availability_calls / result_count
            if result_count
            else None
        ),
        "profiled_elapsed_ms": elapsed_ms,
        "profile_total_ms": (
            stats.total_tt * 1000
        ),
        "additional_mock_requests": (
            additional_requests
        ),
        "additional_index_builds": 0,
        "functions": functions,
    }


def main():

    print("Loading saved GBFS data...")

    payloads = load_payloads()

    reference_time = get_reference_time()

    stations, provider_counts = load_stations()

    queries = build_queries(stations)

    del stations

    OUTPUT.parent.mkdir(
        parents=True,
        exist_ok=True,
    )

    environment = BenchmarkEnvironment(
        payloads,
        reference_time,
    )

    try:

        # Load all provider data and indices.
        environment.service.search_nearby(
            35.45,
            139.635,
        )

        results = {}

        for purpose in StationPurpose:

            results[purpose.value] = (
                profile_scenario(
                    environment,
                    queries,
                    purpose,
                )
            )

        report = {
            "reference_time_utc": (
                reference_time.isoformat()
            ),
            "station_count": sum(
                provider_counts.values()
            ),
            "provider_counts": provider_counts,
            "query_count": len(queries),
            "network_requests": 0,
            "results": results,
        }

        OUTPUT.write_text(
            json.dumps(
                report,
                ensure_ascii=False,
                indent=2,
                allow_nan=False,
            ),
            encoding="utf-8",
        )

        print("\n=== SUMMARY ===")

        for name, result in results.items():

            print(
                name,
                "evaluated:",
                result[
                    "availability_evaluation_count"
                ],
                "returned:",
                result[
                    "returned_station_count"
                ],
                "ratio:",
                result[
                    "evaluations_per_returned_station"
                ],
            )

        print(f"\nReport saved: {OUTPUT}")

    finally:

        environment.close()


if __name__ == "__main__":

    main()
