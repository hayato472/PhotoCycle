"""Benchmark nationwide bikeshare spatial search."""

import gc
import json
import platform
import statistics
import sys

from pathlib import Path
from time import perf_counter_ns

import numpy as np
import scipy
import pyproj

from pyproj import Geod


ROOT = Path(__file__).resolve().parents[2]

sys.path.insert(
    0,
    str(ROOT / "backend"),
)

from src.algorithm.bikeshare.coordinates import (
    geographic_to_ecef_batch,
)
from src.algorithm.bikeshare.nearby_stations import (
    StationSpatialIndex,
    BOUNDARY_TOLERANCE_M,
)
from src.model.bikeshare import (
    BikeShareProvider,
    StationInformation,
)


RAW_DIR = (
    ROOT / "data/cache/bikeshare/raw"
)

OUTPUT_PATH = (
    ROOT
    / "data/cache/bikeshare/performance/spatial.json"
)

SEED = 20261230

RADII = (
    100.0,
    500.0,
    1000.0,
    2000.0,
    5000.0,
    10000.0,
)

GEOD = Geod(ellps="WGS84")


def measure(function):

    start = perf_counter_ns()

    result = function()

    elapsed_ms = (
        perf_counter_ns() - start
    ) / 1_000_000

    return result, elapsed_ms


def summarize(values):

    values = list(values)

    return {
        "count": len(values),
        "mean_ms": statistics.mean(values),
        "median_ms": statistics.median(values),
        "p95_ms": float(
            np.percentile(values, 95)
        ),
        "min_ms": min(values),
        "max_ms": max(values),
    }


def load_stations():

    stations = []
    provider_counts = {}

    for provider in BikeShareProvider:

        path = (
            RAW_DIR
            / provider.value
            / "station_information.json"
        )

        with path.open(
            encoding="utf-8",
        ) as file:

            payload = json.load(file)

        records = payload["data"]["stations"]

        provider_counts[provider.value] = len(
            records
        )

        for record in records:

            stations.append(
                StationInformation(
                    provider=provider,
                    station_id=record["station_id"],
                    name=record["name"],
                    latitude=float(record["lat"]),
                    longitude=float(record["lon"]),
                )
            )

        del payload
        del records

    keys = {
        station.station_key
        for station in stations
    }

    if len(keys) != len(stations):

        raise RuntimeError(
            "Duplicate station keys"
        )

    return tuple(stations), provider_counts


def build_queries(stations):

    rng = np.random.default_rng(SEED)

    centers = [
        (35.4658, 139.6223),
        (35.4578, 139.6329),
        (35.4526, 139.6429),
        (35.4442, 139.6380),
        (35.4500, 139.6350),
    ]

    queries = [
        (latitude, longitude, radius)
        for latitude, longitude in centers
        for radius in RADII
    ]

    while len(queries) < 100:

        index = int(
            rng.integers(len(stations))
        )

        station = stations[index]

        radius = float(
            rng.choice(RADII)
        )

        queries.append(
            (
                station.latitude,
                station.longitude,
                radius,
            )
        )

    return tuple(queries)


def brute_force(
    stations,
    latitudes,
    longitudes,
    latitude,
    longitude,
    radius_m,
):

    origin_latitudes = np.full(
        latitudes.shape,
        latitude,
        dtype=np.float64,
    )

    origin_longitudes = np.full(
        longitudes.shape,
        longitude,
        dtype=np.float64,
    )

    _, _, distances = GEOD.inv(
        origin_longitudes,
        origin_latitudes,
        longitudes,
        latitudes,
    )

    indices = np.flatnonzero(
        distances
        <= radius_m + BOUNDARY_TOLERANCE_M
    )

    results = [
        (
            stations[int(index)].station_key,
            float(distances[index]),
        )
        for index in indices
    ]

    results.sort(
        key=lambda item: (
            item[1],
            item[0],
        )
    )

    return results


def benchmark_conversion(
    latitudes,
    longitudes,
):

    timings = []

    for _ in range(3):

        geographic_to_ecef_batch(
            latitudes,
            longitudes,
        )

    for _ in range(30):

        _, elapsed = measure(
            lambda: geographic_to_ecef_batch(
                latitudes,
                longitudes,
            )
        )

        timings.append(elapsed)

    return summarize(timings)


def benchmark_index_build(stations):

    timings = []

    for _ in range(3):

        index = StationSpatialIndex(stations)
        del index

    for _ in range(30):

        index, elapsed = measure(
            lambda: StationSpatialIndex(
                stations,
            )
        )

        timings.append(elapsed)

        del index

    return summarize(timings)


def benchmark_search(
    index,
    queries,
):

    timings = []
    result_counts = []

    for query in queries[:10]:

        index.search_nearby(*query)

    for _ in range(5):

        for query in queries:

            results, elapsed = measure(
                lambda: index.search_nearby(
                    *query
                )
            )

            timings.append(elapsed)
            result_counts.append(len(results))

    return {
        **summarize(timings),
        "mean_result_count": statistics.mean(
            result_counts
        ),
        "max_result_count": max(
            result_counts
        ),
    }


def compare_search(
    index,
    stations,
    latitudes,
    longitudes,
    queries,
):

    indexed_times = []
    brute_times = []

    matched_queries = 0
    compared_stations = 0

    max_distance_error_m = 0.0

    mismatches = []

    for query_number, query in enumerate(
        queries,
        start=1,
    ):

        indexed, indexed_ms = measure(
            lambda: index.search_nearby(
                *query
            )
        )

        expected, brute_ms = measure(
            lambda: brute_force(
                stations,
                latitudes,
                longitudes,
                *query,
            )
        )

        actual = [
            (
                item.station_key,
                item.distance_m,
            )
            for item in indexed
        ]

        indexed_times.append(indexed_ms)
        brute_times.append(brute_ms)

        actual_keys = [
            item[0]
            for item in actual
        ]

        expected_keys = [
            item[0]
            for item in expected
        ]

        if actual_keys != expected_keys:

            mismatches.append({
                "query_number": query_number,
                "query": query,
                "reason": "station_key_mismatch",
                "actual_count": len(actual),
                "expected_count": len(expected),
            })

            continue

        errors = [
            abs(a[1] - b[1])
            for a, b in zip(
                actual,
                expected,
            )
        ]

        query_max_error = max(
            errors,
            default=0.0,
        )

        max_distance_error_m = max(
            max_distance_error_m,
            query_max_error,
        )

        compared_stations += len(actual)

        if query_max_error > 1e-6:

            mismatches.append({
                "query_number": query_number,
                "query": query,
                "reason": "distance_mismatch",
                "max_error_m": query_max_error,
            })

            continue

        matched_queries += 1

    indexed_summary = summarize(
        indexed_times
    )

    brute_summary = summarize(
        brute_times
    )

    return {
        "query_count": len(queries),
        "matched_queries": matched_queries,
        "match_rate_percent": (
            100.0
            * matched_queries
            / len(queries)
        ),
        "compared_stations": compared_stations,
        "max_distance_error_m": (
            max_distance_error_m
        ),
        "indexed_search": indexed_summary,
        "brute_force": brute_summary,
        "median_speedup": (
            brute_summary["median_ms"]
            / indexed_summary["median_ms"]
        ),
        "mismatches": mismatches,
    }


def main():

    print("Loading saved GBFS data...")

    stations, provider_counts = (
        load_stations()
    )

    latitudes = np.array(
        [
            station.latitude
            for station in stations
        ],
        dtype=np.float64,
    )

    longitudes = np.array(
        [
            station.longitude
            for station in stations
        ],
        dtype=np.float64,
    )

    queries = build_queries(stations)

    gc.collect()

    print(
        f"Stations: {len(stations)}"
    )

    print(
        "Benchmarking ECEF conversion..."
    )

    conversion = benchmark_conversion(
        latitudes,
        longitudes,
    )

    print(
        "Benchmarking index construction..."
    )

    index_build = benchmark_index_build(
        stations,
    )

    index = StationSpatialIndex(stations)

    print(
        "Benchmarking cached spatial search..."
    )

    search = benchmark_search(
        index,
        queries,
    )

    print(
        "Comparing with brute-force search..."
    )

    comparison = compare_search(
        index,
        stations,
        latitudes,
        longitudes,
        queries,
    )

    targets = {
        "ecef_p95_le_20ms": (
            conversion["p95_ms"] <= 20.0
        ),
        "index_build_p95_le_50ms": (
            index_build["p95_ms"] <= 50.0
        ),
        "search_p95_le_10ms": (
            search["p95_ms"] <= 10.0
        ),
        "exact_station_match": (
            comparison["matched_queries"]
            == len(queries)
        ),
        "distance_error_le_1e_6m": (
            comparison["max_distance_error_m"]
            <= 1e-6
        ),
    }

    report = {
        "environment": {
            "python": platform.python_version(),
            "numpy": np.__version__,
            "scipy": scipy.__version__,
            "pyproj": pyproj.__version__,
            "architecture": platform.machine(),
        },
        "seed": SEED,
        "station_count": len(stations),
        "provider_counts": provider_counts,
        "network_requests": 0,
        "query_radii_m": RADII,
        "ecef_conversion": conversion,
        "index_build": index_build,
        "cached_spatial_search": search,
        "brute_force_comparison": comparison,
        "targets": targets,
    }

    OUTPUT_PATH.parent.mkdir(
        parents=True,
        exist_ok=True,
    )

    OUTPUT_PATH.write_text(
        json.dumps(
            report,
            ensure_ascii=False,
            indent=2,
            allow_nan=False,
        ),
        encoding="utf-8",
    )

    print(
        json.dumps(
            report,
            ensure_ascii=False,
            indent=2,
        )
    )

    print(
        f"\nReport saved: {OUTPUT_PATH}"
    )

    if comparison["mismatches"]:

        raise SystemExit(
            "Spatial correctness validation failed"
        )


if __name__ == "__main__":

    main()
