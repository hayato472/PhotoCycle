
import sys
import time
from pathlib import Path
from datetime import datetime, timedelta, timezone
from concurrent.futures import ThreadPoolExecutor
from dataclasses import asdict

import numpy as np


ROOT_DIR = Path(__file__).resolve().parents[2]

sys.path.insert(
    0,
    str(ROOT_DIR / "backend"),
)


from src.config.settings import get_settings
from src.model.astronomy import (
    CelestialBody,
    Observer,
)
from src.repository.ephemeris_repository import (
    EphemerisRepository,
)
from src.service.astronomy_service import (
    AstronomyService,
)


JST = timezone(timedelta(hours=9))

BASE_DATETIME = datetime(
    2027, 1, 1, 0, 0,
    tzinfo=JST,
)

WORKER_COUNTS = [1, 2, 4, 8, 16]

TASK_COUNT = 100

REPEAT_COUNT = 3

FLOAT_ATOL = 1e-8
FLOAT_RTOL = 1e-12


def create_tasks():

    tasks = []

    for index in range(TASK_COUNT):

        observer = Observer(
            latitude=35.445 + (index % 10) * 0.002,
            longitude=139.625 + (index % 8) * 0.003,
            ellipsoid_height_m=10.0,
        )

        datetime_value = (
            BASE_DATETIME
            + timedelta(minutes=index * 17)
        )

        body = (
            CelestialBody.SUN
            if index % 2 == 0
            else CelestialBody.MOON
        )

        tasks.append(
            (
                index,
                body,
                observer,
                datetime_value,
            )
        )

    return tasks


def execute_task(service, task):

    index, body, observer, datetime_value = task

    result = service.get_position(
        body,
        observer,
        datetime_value,
    )

    return index, asdict(result)


def compare_results(expected, actual):

    if expected.keys() != actual.keys():
        return False

    for key, expected_value in expected.items():

        actual_value = actual[key]

        if isinstance(expected_value, float):

            if not np.isclose(
                expected_value,
                actual_value,
                atol=FLOAT_ATOL,
                rtol=FLOAT_RTOL,
            ):
                return False

        elif expected_value != actual_value:
            return False

    return True


def create_baseline(service, tasks):

    started = time.perf_counter()

    results = dict(
        execute_task(service, task)
        for task in tasks
    )

    elapsed = time.perf_counter() - started

    return results, elapsed


def run_concurrent(
    service,
    tasks,
    baseline,
    workers,
):

    started = time.perf_counter()

    results = {}
    errors = []

    with ThreadPoolExecutor(
        max_workers=workers
    ) as executor:

        futures = [
            (
                task[0],
                executor.submit(
                    execute_task,
                    service,
                    task,
                ),
            )
            for task in tasks
        ]

        for task_id, future in futures:

            try:

                index, result = future.result()

                results[index] = result

            except Exception as exc:

                errors.append(
                    (
                        task_id,
                        type(exc).__name__,
                        str(exc),
                    )
                )

    elapsed = time.perf_counter() - started

    mismatches = []

    for index, result in results.items():

        if not compare_results(
            baseline[index],
            result,
        ):

            mismatches.append(index)

    return {
        "workers": workers,
        "tasks": len(tasks),
        "completed": len(results),
        "errors": errors,
        "mismatches": mismatches,
        "elapsed_seconds": elapsed,
        "throughput": len(results) / elapsed,
    }


def main():

    settings = get_settings()

    repository = EphemerisRepository(
        settings.ephemeris_path,
        settings.astronomy_metadata_path,
    )

    repository.load()

    try:

        service = AstronomyService(
            repository
        )

        tasks = create_tasks()

        print("\n" + "=" * 70)
        print("ASTRONOMY CONCURRENCY INSPECTION")
        print("=" * 70)

        print(f"Tasks per run: {TASK_COUNT}")
        print(f"Worker counts: {WORKER_COUNTS}")
        print(f"Repeats: {REPEAT_COUNT}")

        baseline, baseline_elapsed = (
            create_baseline(
                service,
                tasks,
            )
        )

        print("\nSequential baseline")

        print(
            f"Elapsed: "
            f"{baseline_elapsed:.6f}s"
        )

        print(
            f"Throughput: "
            f"{TASK_COUNT / baseline_elapsed:.2f} tasks/s"
        )

        total_errors = 0
        total_mismatches = 0
        total_completed = 0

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

                error_count = len(
                    result["errors"]
                )

                mismatch_count = len(
                    result["mismatches"]
                )

                total_errors += error_count

                total_mismatches += (
                    mismatch_count
                )

                total_completed += (
                    result["completed"]
                )

                elapsed_values.append(
                    result["elapsed_seconds"]
                )

                throughput_values.append(
                    result["throughput"]
                )

                print(
                    f"Run {repeat + 1}: "
                    f"completed={result['completed']}, "
                    f"errors={error_count}, "
                    f"mismatches={mismatch_count}, "
                    f"elapsed={result['elapsed_seconds']:.6f}s, "
                    f"throughput={result['throughput']:.2f} tasks/s"
                )

                for error in result["errors"]:
                    print("ERROR:", error)

                for index in result["mismatches"]:
                    print("MISMATCH:", index)

            print(
                f"Median elapsed: "
                f"{np.median(elapsed_values):.6f}s"
            )

            print(
                f"Median throughput: "
                f"{np.median(throughput_values):.2f} tasks/s"
            )

            print(
                f"Speedup: "
                f"{baseline_elapsed / np.median(elapsed_values):.3f}x"
            )

        expected_total = (
            TASK_COUNT
            * len(WORKER_COUNTS)
            * REPEAT_COUNT
        )

        print("\n" + "=" * 70)
        print("FINAL SUMMARY")
        print("=" * 70)

        print(
            f"Expected tasks: {expected_total}"
        )

        print(
            f"Completed tasks: {total_completed}"
        )

        print(f"Errors: {total_errors}")

        print(
            f"Result mismatches: {total_mismatches}"
        )

        passed = (
            total_completed == expected_total
            and total_errors == 0
            and total_mismatches == 0
        )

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
