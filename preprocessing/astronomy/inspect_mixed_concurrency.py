
import sys
import time
import math
from pathlib import Path
from datetime import datetime, timedelta, timezone
from concurrent.futures import ThreadPoolExecutor
from dataclasses import asdict, is_dataclass

import numpy as np


ROOT_DIR = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT_DIR / "backend"))


from src.config.settings import get_settings
from src.model.astronomy import CelestialBody, Observer
from src.repository.ephemeris_repository import EphemerisRepository
from src.service.astronomy_service import AstronomyService


JST = timezone(timedelta(hours=9))

BASE_DATETIME = datetime(
    2027, 1, 1, 0, 0, tzinfo=JST
)

WORKER_COUNTS = [2, 4, 8, 16]
REPEAT_COUNT = 3
TASKS_PER_TYPE = 10

TASK_TYPES = [
    "sun_position",
    "moon_position",
    "batch_positions",
    "sun_events",
    "moon_events",
    "time_windows",
    "daily_summary",
    "invalid_datetime",
]


def create_tasks():

    tasks = []

    for index in range(TASKS_PER_TYPE):

        observer = Observer(
            latitude=35.445 + index * 0.002,
            longitude=139.625 + index * 0.002,
            ellipsoid_height_m=10.0,
        )

        start = BASE_DATETIME + timedelta(days=index)
        end = start + timedelta(days=1)

        for task_type in TASK_TYPES:

            tasks.append({
                "id": len(tasks),
                "type": task_type,
                "observer": observer,
                "start": start,
                "end": end,
            })

    return tasks


def normalize(value):

    if is_dataclass(value):
        return normalize(asdict(value))

    if isinstance(value, dict):
        return {
            key: normalize(item)
            for key, item in value.items()
        }

    if isinstance(value, (list, tuple)):
        return [normalize(item) for item in value]

    return value


def compare(expected, actual):

    if isinstance(expected, float):

        return (
            isinstance(actual, (float, int))
            and math.isfinite(expected)
            and math.isfinite(actual)
            and math.isclose(
                expected,
                actual,
                rel_tol=1e-12,
                abs_tol=1e-8,
            )
        )

    if isinstance(expected, dict):

        return (
            isinstance(actual, dict)
            and expected.keys() == actual.keys()
            and all(
                compare(expected[key], actual[key])
                for key in expected
            )
        )

    if isinstance(expected, list):

        return (
            isinstance(actual, list)
            and len(expected) == len(actual)
            and all(
                compare(a, b)
                for a, b in zip(expected, actual)
            )
        )

    return expected == actual


def execute_task(service, task):

    task_type = task["type"]
    observer = task["observer"]
    start = task["start"]
    end = task["end"]

    if task_type == "sun_position":

        result = service.get_position(
            CelestialBody.SUN,
            observer,
            start + timedelta(hours=12),
        )

    elif task_type == "moon_position":

        result = service.get_position(
            CelestialBody.MOON,
            observer,
            start + timedelta(hours=6),
        )

    elif task_type == "batch_positions":

        datetimes = [
            start + timedelta(minutes=10 * i)
            for i in range(144)
        ]

        result = service.get_positions(
            CelestialBody.SUN,
            observer,
            datetimes,
        )

    elif task_type == "sun_events":

        result = service.get_events(
            CelestialBody.SUN,
            observer,
            start,
            end,
        )

    elif task_type == "moon_events":

        result = service.get_events(
            CelestialBody.MOON,
            observer,
            start,
            end,
        )

    elif task_type == "time_windows":

        result = service.get_time_windows(
            observer,
            start,
            end,
        )

    elif task_type == "daily_summary":

        result = service.get_daily_summary(
            observer,
            start.date(),
            "Asia/Tokyo",
        )

    elif task_type == "invalid_datetime":

        try:

            service.get_position(
                CelestialBody.SUN,
                observer,
                datetime(
                    2200, 1, 1,
                    tzinfo=timezone.utc,
                ),
            )

        except ValueError as exc:

            if "outside safe ephemeris coverage" not in str(exc):
                raise

            result = {
                "status": "expected_rejection",
                "message": str(exc),
            }

        else:

            raise AssertionError(
                "Invalid datetime was accepted."
            )

    else:

        raise ValueError(
            f"Unknown task type: {task_type}"
        )

    return task["id"], normalize(result)


def run_concurrent(
    service,
    tasks,
    baseline,
    workers,
):

    errors = []
    mismatches = []
    completed = 0

    started = time.perf_counter()

    with ThreadPoolExecutor(
        max_workers=workers
    ) as executor:

        futures = [
            (
                task,
                executor.submit(
                    execute_task,
                    service,
                    task,
                ),
            )
            for task in tasks
        ]

        for task, future in futures:

            try:

                task_id, result = future.result()

                completed += 1

                if not compare(
                    baseline[task_id],
                    result,
                ):

                    mismatches.append(
                        (task_id, task["type"])
                    )

            except Exception as exc:

                errors.append({
                    "id": task["id"],
                    "type": task["type"],
                    "exception": type(exc).__name__,
                    "message": str(exc),
                })

    elapsed = time.perf_counter() - started

    return {
        "completed": completed,
        "errors": errors,
        "mismatches": mismatches,
        "elapsed": elapsed,
        "throughput": completed / elapsed,
    }


def main():

    settings = get_settings()

    repository = EphemerisRepository(
        settings.ephemeris_path,
        settings.astronomy_metadata_path,
    )

    repository.load()

    try:

        service = AstronomyService(repository)
        tasks = create_tasks()

        print("\n" + "=" * 70)
        print("MIXED ASTRONOMY CONCURRENCY")
        print("=" * 70)

        print("Tasks per run:", len(tasks))
        print("Task types:", len(TASK_TYPES))
        print("Worker counts:", WORKER_COUNTS)
        print("Repeats:", REPEAT_COUNT)

        print("\nCreating sequential baseline...")

        started = time.perf_counter()

        baseline = dict(
            execute_task(service, task)
            for task in tasks
        )

        baseline_elapsed = (
            time.perf_counter() - started
        )

        print(
            f"Baseline elapsed: "
            f"{baseline_elapsed:.6f}s"
        )

        total_completed = 0
        total_errors = 0
        total_mismatches = 0

        for workers in WORKER_COUNTS:

            print("\n" + "-" * 70)
            print(f"Workers: {workers}")
            print("-" * 70)

            elapsed_values = []
            throughput_values = []

            for repeat in range(REPEAT_COUNT):

                result = run_concurrent(
                    service,
                    tasks,
                    baseline,
                    workers,
                )

                errors = len(result["errors"])
                mismatches = len(result["mismatches"])

                total_completed += result["completed"]
                total_errors += errors
                total_mismatches += mismatches

                elapsed_values.append(
                    result["elapsed"]
                )

                throughput_values.append(
                    result["throughput"]
                )

                print(
                    f"Run {repeat + 1}: "
                    f"completed={result['completed']}, "
                    f"errors={errors}, "
                    f"mismatches={mismatches}, "
                    f"elapsed={result['elapsed']:.6f}s, "
                    f"throughput={result['throughput']:.2f} tasks/s"
                )

                for error in result["errors"]:
                    print("ERROR:", error)

                for mismatch in result["mismatches"]:
                    print("MISMATCH:", mismatch)

            median_elapsed = np.median(elapsed_values)

            print(
                f"Median elapsed: "
                f"{median_elapsed:.6f}s"
            )

            print(
                f"Median throughput: "
                f"{np.median(throughput_values):.2f} tasks/s"
            )

            print(
                f"Speedup: "
                f"{baseline_elapsed / median_elapsed:.3f}x"
            )

        expected_total = (
            len(tasks)
            * len(WORKER_COUNTS)
            * REPEAT_COUNT
        )

        passed = (
            total_completed == expected_total
            and total_errors == 0
            and total_mismatches == 0
        )

        print("\n" + "=" * 70)
        print("FINAL SUMMARY")
        print("=" * 70)

        print("Expected tasks:", expected_total)
        print("Completed tasks:", total_completed)
        print("Unexpected errors:", total_errors)
        print("Result mismatches:", total_mismatches)

        print(
            "Overall result:",
            "PASS" if passed else "FAIL",
        )

        return 0 if passed else 1

    finally:

        repository.close()

        print(
            "\nRepository closed:",
            not repository.is_loaded,
        )


if __name__ == "__main__":

    sys.exit(main())
