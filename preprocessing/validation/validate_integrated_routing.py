
"""Validate integrated routing using saved real-world data."""

import json
from collections import Counter
from datetime import timedelta
from time import perf_counter

import numpy as np

from benchmark_bikeshare_service import (
    BenchmarkEnvironment,
    get_reference_time,
    load_payloads,
    summarize,
)

from validate_routing_real_points import build_queries

from validate_routing_connectivity import (
    DATA,
    PROVIDERS,
    load_candidates,
    load_stations,
    load_road_network,
    TravelMode,
)

from src.service.routing_service import RoutingService


OUTPUT = (
    DATA / "cache/routing/performance/integrated_routing.json"
)

QUERY_COUNT = 20
REPEATS = 2


def validate_route(route, origin, destination, departure):

    segments = route.segments

    assert segments[0].origin == origin
    assert segments[-1].destination == destination

    for first, second in zip(segments, segments[1:]):
        assert first.destination == second.origin

    for segment in segments:
        assert segment.network_path
        assert segment.network_distance_m >= 0
        assert segment.estimated_duration_seconds >= 0
        assert 0 <= segment.origin_snap_distance_m <= 100
        assert 0 <= segment.destination_snap_distance_m <= 100
        assert segment.approximate
        assert not segment.access_verified

    expected_duration = sum(
        segment.estimated_duration_seconds
        for segment in segments
    )

    expected_duration += route.rental_overhead_seconds
    expected_duration += route.return_overhead_seconds

    assert abs(
        route.estimated_duration_seconds - expected_duration
    ) <= 1e-6

    expected_arrival = departure + timedelta(
        seconds=expected_duration
    )

    assert abs(
        (route.estimated_arrival_at_utc - expected_arrival)
        .total_seconds()
    ) <= 1e-6

    if route.mode.value == "bikeshare":

        assert len(segments) == 3

        assert tuple(
            segment.mode.value for segment in segments
        ) == ("walk", "bike", "walk")

        rental = route.rental_station
        returned = route.return_station

        assert rental.availability.rentable is True
        assert returned.availability.returnable is True

        assert rental.availability.freshness.value == "fresh"
        assert returned.availability.freshness.value == "fresh"

        assert (
            rental.station.information.provider
            == returned.station.information.provider
        )

        assert (
            rental.station.station_key
            != returned.station.station_key
        )

    else:

        assert len(segments) == 1
        assert segments[0].mode.value == "walk"


def route_signature(route):

    if route is None:
        return None

    return (
        route.mode.value,
        route.estimated_duration_seconds,
        (
            route.rental_station.station.station_key
            if route.rental_station is not None
            else None
        ),
        (
            route.return_station.station.station_key
            if route.return_station is not None
            else None
        ),
        tuple(route.segments),
    )


def main():

    reference_time = get_reference_time()

    print("Reference time:", reference_time, flush=True)

    environment = BenchmarkEnvironment(
        load_payloads(),
        reference_time,
    )

    try:

        started = perf_counter()

        walking = load_road_network(
            DATA / "processed/routing",
            TravelMode.WALK,
        )

        cycling = load_road_network(
            DATA / "processed/routing",
            TravelMode.BIKE,
        )

        load_ms = (perf_counter() - started) * 1000

        print(f"Road network load: {load_ms:.3f} ms")

        service = RoutingService(
            walking_network=walking,
            cycling_network=cycling,
            bikeshare_service=environment.service,
        )

        candidates = load_candidates()

        stations = {
            provider: load_stations(provider)
            for provider in PROVIDERS
        }

        queries = build_queries(
            candidates,
            stations,
        )["station_to_candidate"][:QUERY_COUNT]

        timings = []
        outcomes = Counter()
        savings = []
        signatures = {}
        records = []

        cold_ms = None
        requests_after_first = None

        for repeat in range(REPEATS):

            print(
                f"\n=== Repeat {repeat + 1}/{REPEATS} ===",
                flush=True,
            )

            for index, (origin, destination, _) in enumerate(queries):

                started = perf_counter()

                result = service.search(
                    origin=origin["point"],
                    destination=destination["point"],
                    departure_at_utc=reference_time,
                    station_limit=5,
                    route_limit=5,
                )

                elapsed = (perf_counter() - started) * 1000

                if repeat == 0 and index == 0:

                    cold_ms = elapsed

                    requests_after_first = (
                        environment.request_count()
                    )

                else:
                    timings.append(elapsed)

                walking_route = result.walking_route
                bike_routes = result.bikeshare_routes

                routes = (
                    ((walking_route,) if walking_route else ())
                    + bike_routes
                )

                for route in routes:

                    validate_route(
                        route,
                        origin["point"],
                        destination["point"],
                        reference_time,
                    )

                bike_durations = [
                    route.estimated_duration_seconds
                    for route in bike_routes
                ]

                assert bike_durations == sorted(bike_durations)

                signature = (
                    route_signature(walking_route),
                    tuple(
                        route_signature(route)
                        for route in bike_routes
                    ),
                )

                if repeat == 0:
                    signatures[index] = signature
                else:
                    assert signature == signatures[index]

                walk_seconds = (
                    walking_route.estimated_duration_seconds
                    if walking_route is not None
                    else None
                )

                bike_seconds = (
                    bike_durations[0]
                    if bike_durations
                    else None
                )

                if walk_seconds is None and bike_seconds is None:
                    outcome = "unavailable"

                elif walk_seconds is None:
                    outcome = "bikeshare_only"

                elif bike_seconds is None:
                    outcome = "walking_only"

                elif bike_seconds < walk_seconds:
                    outcome = "bikeshare_faster"

                else:
                    outcome = "walking_faster_or_equal"

                if repeat == 0:

                    outcomes[outcome] += 1

                    if (
                        walk_seconds is not None
                        and bike_seconds is not None
                    ):
                        savings.append(
                            walk_seconds - bike_seconds
                        )

                records.append({
                    "repeat": repeat + 1,
                    "query_index": index,
                    "origin_id": origin["id"],
                    "destination_id": destination["id"],
                    "elapsed_ms": elapsed,
                    "walking_seconds": walk_seconds,
                    "bikeshare_seconds": bike_seconds,
                    "bikeshare_route_count": len(bike_routes),
                    "evaluated_combinations": (
                        result.evaluated_combinations
                    ),
                    "unavailable_combinations": (
                        result.unavailable_combinations
                    ),
                    "outcome": outcome,
                })

                print(
                    f"[{index + 1}/{len(queries)}] "
                    f"{outcome} | "
                    f"walk={walk_seconds} | "
                    f"bike={bike_seconds} | "
                    f"{elapsed:.2f} ms | "
                    f"pairs={result.evaluated_combinations}",
                    flush=True,
                )

        requests = environment.request_count()

        assert requests_after_first == 4
        assert requests == requests_after_first

        report = {
            "reference_time_utc": reference_time.isoformat(),
            "query_count": len(queries),
            "repeats": REPEATS,
            "road_network_load_ms": load_ms,
            "cold_search_ms": cold_ms,
            "cached_search": summarize(timings),
            "outcomes": dict(outcomes),
            "time_savings_seconds": {
                "mean": float(np.mean(savings)),
                "median": float(np.median(savings)),
                "max": float(np.max(savings)),
            } if savings else None,
            "mock_requests": requests,
            "additional_mock_requests": (
                requests - requests_after_first
            ),
            "external_requests": 0,
            "repeat_results_identical": True,
            "route_validation_passed": True,
            "targets": {
                "cached_p95_under_1000ms": (
                    np.percentile(timings, 95) <= 1000
                ),
                "no_redundant_gbfs_requests": True,
                "route_consistency": True,
            },
            "records": records,
        }

        report["targets"]["cached_p95_under_1000ms"] = bool(
            report["targets"]["cached_p95_under_1000ms"]
        )

        OUTPUT.parent.mkdir(
            parents=True,
            exist_ok=True,
        )

        OUTPUT.write_text(
            json.dumps(report, indent=2),
            encoding="utf-8",
        )

        print("\n=== SUMMARY ===")

        print(json.dumps({
            key: value
            for key, value in report.items()
            if key != "records"
        }, indent=2))

        print(f"\nSaved: {OUTPUT}")
        print("INTEGRATED ROUTING VALIDATION COMPLETED")

    finally:
        environment.close()


if __name__ == "__main__":
    main()
