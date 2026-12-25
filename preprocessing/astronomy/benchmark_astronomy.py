import json
import time
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

import numpy as np
from skyfield.api import load, load_file, wgs84

from config import EPHEMERIS_PATH, ROOT_DIR


LATITUDE = 35.4549
LONGITUDE = 139.6314
ELEVATION_M = 10.0

START_TIME = datetime(
    2027, 1, 1,
    tzinfo=ZoneInfo("Asia/Tokyo"),
)

REPEATS = 5
ANGLE_TOLERANCE_DEG = 1e-7
DISTANCE_TOLERANCE_KM = 1e-3

OUTPUT_PATH = (
    ROOT_DIR
    / "data"
    / "visualization"
    / "astronomy"
    / "astronomy_benchmark.json"
)


def calculate_positions(observer, body, times):
    altitude, azimuth, distance = (
        observer.at(times)
        .observe(body)
        .apparent()
        .altaz()
    )

    return np.stack(
        [
            azimuth.degrees,
            altitude.degrees,
            distance.km,
        ],
        axis=-1,
    )


def benchmark(function, repeats=REPEATS):
    durations = []

    for _ in range(repeats):
        start = time.perf_counter()

        result = function()

        elapsed = (
            time.perf_counter() - start
        ) * 1000

        if not np.all(np.isfinite(result)):
            raise ValueError("Non-finite result")

        durations.append(elapsed)

    return {
        "repeats": repeats,
        "min_ms": float(np.min(durations)),
        "median_ms": float(np.median(durations)),
        "max_ms": float(np.max(durations)),
    }


def validate_consistency(
    observer,
    body,
    timescale,
):
    datetimes = [
        START_TIME + timedelta(hours=i)
        for i in range(24)
    ]

    times = timescale.from_datetimes(
        datetimes
    )

    batch = calculate_positions(
        observer,
        body,
        times,
    )

    individual = np.stack([
        calculate_positions(
            observer,
            body,
            timescale.from_datetime(dt),
        )
        for dt in datetimes
    ])

    # 方位角の循環境界を考慮
    azimuth_error = np.abs(
        (
            batch[:, 0]
            - individual[:, 0]
            + 180
        ) % 360 - 180
    )

    altitude_error = np.abs(
        batch[:, 1] - individual[:, 1]
    )

    distance_error = np.abs(
        batch[:, 2] - individual[:, 2]
    )

    result = {
        "samples": len(datetimes),
        "max_azimuth_error_deg":
            float(azimuth_error.max()),
        "max_altitude_error_deg":
            float(altitude_error.max()),
        "max_distance_error_km":
            float(distance_error.max()),
    }

    passed = (
        azimuth_error.max()
        <= ANGLE_TOLERANCE_DEG
        and altitude_error.max()
        <= ANGLE_TOLERANCE_DEG
        and distance_error.max()
        <= DISTANCE_TOLERANCE_KM
    )

    result["passed"] = bool(passed)

    if not passed:
        raise ValueError(
            f"Consistency check failed: {result}"
        )

    return result


def main():
    start = time.perf_counter()

    load_start = time.perf_counter()

    ephemeris = load_file(
        str(EPHEMERIS_PATH)
    )

    try:
        timescale = load.timescale(
            builtin=True
        )

        load_elapsed = (
            time.perf_counter() - load_start
        ) * 1000

        earth = ephemeris["earth"]

        observer = earth + wgs84.latlon(
            LATITUDE,
            LONGITUDE,
            elevation_m=ELEVATION_M,
        )

        bodies = {
            "sun": ephemeris["sun"],
            "moon": ephemeris["moon"],
        }

        report = {
            "status": "success",
            "ephemeris": "DE440s",
            "initialization_ms": load_elapsed,
            "consistency": {},
            "single_location": [],
            "multiple_locations": [],
        }

        # ウォームアップ
        warmup_time = timescale.from_datetime(
            START_TIME
        )

        for body in bodies.values():
            calculate_positions(
                observer,
                body,
                warmup_time,
            )

        # 1. 個別計算と一括計算の比較
        print("=== Consistency validation ===")

        for name, body in bodies.items():
            result = validate_consistency(
                observer,
                body,
                timescale,
            )

            report["consistency"][name] = result

            print(f"{name}: PASS")
            print(result)

        # 2. 単一地点・複数時刻
        print()
        print("=== Single location ===")

        for count in (24, 144, 1440, 10000):
            datetimes = [
                START_TIME + timedelta(minutes=i)
                for i in range(count)
            ]

            times = timescale.from_datetimes(
                datetimes
            )

            for name, body in bodies.items():
                result = benchmark(
                    lambda: calculate_positions(
                        observer,
                        body,
                        times,
                    )
                )

                result.update({
                    "body": name,
                    "locations": 1,
                    "timestamps": count,
                    "positions": count,
                    "positions_per_second": (
                        count * 1000
                        / result["median_ms"]
                    ),
                })

                report["single_location"].append(
                    result
                )

                print(
                    f"{name:4s} | "
                    f"{count:5d} timestamps | "
                    f"{result['median_ms']:9.3f} ms"
                )

        # 3. 複数地点・複数時刻
        print()
        print("=== Multiple locations ===")

        times = timescale.from_datetimes([
            START_TIME + timedelta(minutes=i * 10)
            for i in range(144)
        ])

        rng = np.random.default_rng(42)

        coordinates = np.column_stack([
            rng.uniform(35.440, 35.470, 100),
            rng.uniform(139.620, 139.660, 100),
        ])

        for count in (10, 50, 100):
            observers = [
                earth + wgs84.latlon(
                    latitude,
                    longitude,
                    elevation_m=ELEVATION_M,
                )
                for latitude, longitude
                in coordinates[:count]
            ]

            for name, body in bodies.items():

                def calculate_all():
                    return np.stack([
                        calculate_positions(
                            location,
                            body,
                            times,
                        )
                        for location in observers
                    ])

                result = benchmark(
                    calculate_all
                )

                position_count = count * 144

                result.update({
                    "body": name,
                    "locations": count,
                    "timestamps": 144,
                    "positions": position_count,
                    "positions_per_second": (
                        position_count * 1000
                        / result["median_ms"]
                    ),
                })

                report["multiple_locations"].append(
                    result
                )

                print(
                    f"{name:4s} | "
                    f"{count:3d} locations | "
                    f"{position_count:5d} positions | "
                    f"{result['median_ms']:9.3f} ms"
                )

        report["total_elapsed_seconds"] = (
            time.perf_counter() - start
        )

        OUTPUT_PATH.parent.mkdir(
            parents=True,
            exist_ok=True,
        )

        OUTPUT_PATH.write_text(
            json.dumps(report, indent=2) + "\n",
            encoding="utf-8",
        )

    finally:
        ephemeris.close()

    print()
    print(f"Report saved: {OUTPUT_PATH}")
    print("Astronomy benchmark: SUCCESS")


if __name__ == "__main__":
    main()