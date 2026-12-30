"""Benchmark repeated shooting searches with production caches."""

import json
from dataclasses import asdict
from pathlib import Path
from statistics import mean, median
from time import perf_counter

from fastapi.testclient import TestClient

from src.main import app


REPEAT = 10

OUTPUT = Path(
    "data/cache/performance/cached/visibility_cache.json"
)

QUERY = {
    "latitude": 35.45,
    "longitude": 139.635,
    "datetime_value": "2026-12-29T16:00:00+09:00",
    "body": "sun",
    "radius_m": 2000,
    "quality": "standard",
    "limit": 50,
}


def remove_timings(value):

    if isinstance(value, dict):
        return {
            key: remove_timings(item)
            for key, item in value.items()
            if not key.endswith("elapsed_ms")
        }

    if isinstance(value, list):
        return [
            remove_timings(item)
            for item in value
        ]

    return value


def benchmark(client, include_terrain):

    service = client.app.state.shooting_service

    service.clear_visibility_caches()
    service.astronomy.clear_position_cache()

    payload = {
        **QUERY,
        "include_terrain": include_terrain,
    }

    expected_count = 3 if include_terrain else 14

    baseline = None
    times = []

    print(f"\n=== Terrain: {include_terrain} ===")

    for i in range(REPEAT):

        start = perf_counter()

        response = client.post(
            "/api/shooting/search",
            json=payload,
        )

        elapsed = (
            perf_counter() - start
        ) * 1000

        response.raise_for_status()

        data = response.json()
        comparable = remove_timings(data)

        assert data["eligible_count"] == expected_count

        if baseline is None:
            baseline = comparable
        else:
            assert comparable == baseline, (
                "Search results changed"
            )

        times.append(elapsed)

        print(
            f"Run {i + 1:02d}: "
            f"{elapsed:.3f} ms, "
            f"eligible={data['eligible_count']}"
        )

    position_info = (
        service.astronomy.position_cache_info()
    )

    visibility_info = (
        service.visibility_cache_info()
    )

    assert position_info.hits > 0
    assert visibility_info["celestial"].hits > 0
    assert visibility_info["landmark"].hits > 0

    warm_times = times[1:]

    report = {
        "query": payload,
        "eligible_count": expected_count,
        "cold_ms": times[0],
        "warm_mean_ms": mean(warm_times),
        "warm_median_ms": median(warm_times),
        "warm_min_ms": min(warm_times),
        "warm_max_ms": max(warm_times),
        "speedup": times[0] / mean(warm_times),
        "target_met": mean(warm_times) <= 1000,
        "all_results_identical": True,
        "times_ms": times,
        "position_cache": asdict(position_info),
        "visibility_caches": {
            name: asdict(info)
            for name, info in visibility_info.items()
        },
        "response": baseline,
    }

    print("\n--- Summary ---")
    print(f"Cold: {report['cold_ms']:.3f} ms")
    print(f"Warm mean: {report['warm_mean_ms']:.3f} ms")
    print(f"Warm median: {report['warm_median_ms']:.3f} ms")
    print(f"Warm max: {report['warm_max_ms']:.3f} ms")
    print(f"Speedup: {report['speedup']:.2f}x")
    print(f"Target met: {report['target_met']}")

    print("Position:", position_info)

    for name, info in visibility_info.items():
        print(name, info)

    print("PASS: All repeated results are identical")

    return report


def main():

    reports = []

    with TestClient(app) as client:

        service = client.app.state.shooting_service

        original_weather = service.weather
        service.weather = None

        try:

            for include_terrain in (False, True):

                reports.append(
                    benchmark(client, include_terrain)
                )

        finally:

            service.weather = original_weather

    OUTPUT.parent.mkdir(
        parents=True,
        exist_ok=True,
    )

    OUTPUT.write_text(
        json.dumps(
            reports,
            ensure_ascii=False,
            indent=2,
            allow_nan=False,
        ),
        encoding="utf-8",
    )

    print(f"\nReport saved: {OUTPUT}")
    print("PASS: Visibility cache verification")


if __name__ == "__main__":
    main()
