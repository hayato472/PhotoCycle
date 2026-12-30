"""単一地点における天体位置の時間方向バッチ計算を検証する。"""

import json
import math

from datetime import datetime, timedelta
from pathlib import Path
from statistics import median
from time import perf_counter

from fastapi.testclient import TestClient

from src.main import app
from src.model.astronomy import Observer, CelestialBody


CANDIDATE_ID = "5b2154e06a7bdcb7119d8514"

REPEAT = 5

ANGLE_TOLERANCE = 1e-8
DISTANCE_TOLERANCE = 1e-5

OUTPUT = Path(
    "data/cache/performance/time_search/"
    "final/time_position_batch.json"
)


def angle_difference(a, b):

    return abs((a - b + 180.0) % 360.0 - 180.0)


def compare_positions(expected, actual):

    assert len(expected) == len(actual)

    errors = {
        "azimuth_deg": 0.0,
        "altitude_deg": 0.0,
        "distance_km": 0.0,
        "angular_diameter_deg": 0.0,
        "phase_angle_deg": 0.0,
        "illumination_percent": 0.0,
    }

    for reference, position in zip(expected, actual):

        assert reference.body == position.body
        assert reference.observer == position.observer

        assert (
            reference.datetime_utc
            == position.datetime_utc
        )

        assert (
            reference.above_geometric_horizon
            == position.above_geometric_horizon
        )

        assert (
            reference.refraction_applied
            == position.refraction_applied
        )

        for name in errors:

            a = getattr(reference, name)
            b = getattr(position, name)

            if a is None or b is None:

                assert a is None and b is None
                continue

            assert math.isfinite(a)
            assert math.isfinite(b)

            difference = (
                angle_difference(a, b)
                if name == "azimuth_deg"
                else abs(a - b)
            )

            errors[name] = max(
                errors[name],
                difference,
            )

            tolerance = (
                DISTANCE_TOLERANCE
                if name == "distance_km"
                else ANGLE_TOLERANCE
            )

            assert difference <= tolerance, (
                name,
                difference,
                tolerance,
            )

    return errors


def benchmark(astronomy, observer, body, count):

    start = datetime.fromisoformat(
        "2026-12-29T14:00:00+09:00"
        if body == CelestialBody.SUN
        else "2026-12-29T19:00:00+09:00"
    )

    timestamps = [
        start + timedelta(minutes=index)
        for index in range(count)
    ]

    calculator = astronomy.position_calculator

    scalar_times = []
    batch_times = []

    maximum_errors = {}

    for index in range(REPEAT):

        started = perf_counter()

        expected = [
            calculator.calculate(
                body=body,
                observer=observer,
                datetime_value=timestamp,
            )
            for timestamp in timestamps
        ]

        scalar_ms = (
            perf_counter() - started
        ) * 1000.0

        started = perf_counter()

        actual = calculator.calculate_many(
            body=body,
            observer=observer,
            datetimes=timestamps,
        )

        batch_ms = (
            perf_counter() - started
        ) * 1000.0

        errors = compare_positions(
            expected,
            actual,
        )

        for name, error in errors.items():

            maximum_errors[name] = max(
                maximum_errors.get(name, 0.0),
                error,
            )

        scalar_times.append(scalar_ms)
        batch_times.append(batch_ms)

        print(
            f"{body.value} "
            f"count={count} "
            f"run={index + 1} "
            f"scalar={scalar_ms:.3f}ms "
            f"batch={batch_ms:.3f}ms "
            f"speedup={scalar_ms / batch_ms:.2f}x",
            flush=True,
        )

    scalar_median = median(scalar_times)
    batch_median = median(batch_times)

    return {
        "body": body.value,
        "count": count,
        "scalar_median_ms": scalar_median,
        "batch_median_ms": batch_median,
        "speedup": scalar_median / batch_median,
        "scalar_times_ms": scalar_times,
        "batch_times_ms": batch_times,
        "maximum_errors": maximum_errors,
        "all_checks_passed": True,
    }


def main():

    reports = []

    with TestClient(app):

        shooting = app.state.shooting_service

        assert shooting.is_ready

        candidate = shooting.candidates.get_candidate(
            CANDIDATE_ID
        )

        assert candidate is not None

        observer = Observer(
            latitude=candidate.latitude,
            longitude=candidate.longitude,
            ellipsoid_height_m=(
                candidate.ellipsoid_height_m
            ),
        )

        for body in [
            CelestialBody.SUN,
            CelestialBody.MOON,
        ]:

            for count in [60, 180, 300]:

                reports.append(
                    benchmark(
                        shooting.astronomy,
                        observer,
                        body,
                        count,
                    )
                )

    OUTPUT.parent.mkdir(
        parents=True,
        exist_ok=True,
    )

    OUTPUT.write_text(
        json.dumps(
            reports,
            indent=2,
            allow_nan=False,
        ),
        encoding="utf-8",
    )

    print("\n=== Summary ===")

    for report in reports:

        print(
            report["body"],
            report["count"],
            f"scalar={report['scalar_median_ms']:.3f}ms",
            f"batch={report['batch_median_ms']:.3f}ms",
            f"speedup={report['speedup']:.2f}x",
        )

        print(
            "Maximum errors:",
            report["maximum_errors"],
        )

    print(f"\nSaved: {OUTPUT}")
    print("All consistency checks passed.")


if __name__ == "__main__":
    main()
