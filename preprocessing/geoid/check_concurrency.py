"""Validate concurrent geoid interpolation and height conversion."""

import hashlib
import sys

from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from time import perf_counter

import numpy as np


ROOT_DIR = Path(__file__).resolve().parents[2]
BACKEND_DIR = ROOT_DIR / "backend"

sys.path.insert(0, str(BACKEND_DIR))

from src.config.settings import get_settings

from src.model.vertical_datum import HeightReference

from src.repository.geoid_repository import (
    GeoidCoverageError,
    GeoidRepository,
)

from src.utils.vertical_datum import (
    VerticalDatumConverter,
)


WORKER_COUNTS = (1, 2, 4, 8, 16)

TASK_COUNT = 200
POINT_COUNT = 256

ATOL = 1e-9


def print_section(title):

    print()
    print("=" * 60)
    print(title)
    print("=" * 60)


def array_digest(array):

    return hashlib.sha256(
        array.tobytes()
    ).hexdigest()


def capture_repository_state(repository):

    return {
        "values_hash": array_digest(
            repository._values
        ),
        "mask_hash": array_digest(
            repository._valid_mask
        ),
        "values_writeable": (
            repository._values.flags.writeable
        ),
        "mask_writeable": (
            repository._valid_mask.flags.writeable
        ),
        "array_memory_bytes": (
            repository.array_memory_bytes
        ),
        "loaded": repository.is_loaded,
        "info": repository.info,
    }


def build_tasks():

    rng = np.random.default_rng(42)

    tasks = []

    for index in range(TASK_COUNT):

        latitudes = rng.uniform(
            35.440,
            35.470,
            POINT_COUNT,
        )

        longitudes = rng.uniform(
            139.620,
            139.660,
            POINT_COUNT,
        )

        heights = rng.uniform(
            -10.0,
            300.0,
            POINT_COUNT,
        )

        reference = (
            HeightReference.ELLIPSOID
            if index % 2 == 0
            else HeightReference.ORTHOMETRIC
        )

        task_type = (
            "repository",
            "ellipsoid",
            "orthometric",
            "single",
            "outside",
            "repository",
            "ellipsoid",
            "orthometric",
            "single",
            "nodata",
        )[index % 10]

        if task_type == "outside":

            latitudes[POINT_COUNT // 2] = 0.0

        elif task_type == "nodata":

            latitudes[POINT_COUNT // 2] = (
                29.658333166686
            )

            longitudes[POINT_COUNT // 2] = (
                146.9875
            )

        elif task_type == "ellipsoid":

            reference = HeightReference.ELLIPSOID

        elif task_type == "orthometric":

            reference = HeightReference.ORTHOMETRIC

        latitudes.setflags(write=False)
        longitudes.setflags(write=False)
        heights.setflags(write=False)

        tasks.append({
            "index": index,
            "type": task_type,
            "latitudes": latitudes,
            "longitudes": longitudes,
            "heights": heights,
            "reference": reference,
        })

    return tasks


def capture_input_state(tasks):

    return tuple(
        (
            array_digest(task["latitudes"]),
            array_digest(task["longitudes"]),
            array_digest(task["heights"]),
        )
        for task in tasks
    )


def execute_task(
    repository,
    converter,
    task,
):

    task_type = task["type"]

    latitudes = task["latitudes"]
    longitudes = task["longitudes"]
    heights = task["heights"]

    try:

        if task_type == "repository":

            result = repository.get_geoid_heights(
                latitudes=latitudes,
                longitudes=longitudes,
            )

        elif task_type == "single":

            result = np.array([
                repository.get_geoid_height(
                    latitude=float(latitude),
                    longitude=float(longitude),
                )
                for latitude, longitude in zip(
                    latitudes,
                    longitudes,
                    strict=True,
                )
            ])

        elif task_type in (
            "ellipsoid",
            "orthometric",
        ):

            converted = converter.convert_many(
                latitudes=latitudes,
                longitudes=longitudes,
                heights_m=heights,
                reference=task["reference"],
            )

            result = np.array([
                [
                    item.ellipsoid_height_m,
                    item.orthometric_height_m,
                    item.geoid_height_m,
                ]
                for item in converted
            ])

        elif task_type == "outside":

            result = repository.get_geoid_heights(
                latitudes=latitudes,
                longitudes=longitudes,
            )

        elif task_type == "nodata":

            converted = converter.convert_many(
                latitudes=latitudes,
                longitudes=longitudes,
                heights_m=heights,
                reference=task["reference"],
            )

            result = np.array([
                item.geoid_height_m
                for item in converted
            ])

        else:

            raise RuntimeError(
                f"Unknown task type: {task_type}"
            )

    except GeoidCoverageError as exc:

        return {
            "index": task["index"],
            "status": "coverage_error",
            "message": str(exc),
        }

    except Exception as exc:

        return {
            "index": task["index"],
            "status": "unexpected_error",
            "message": (
                f"{type(exc).__name__}: {exc}"
            ),
        }

    return {
        "index": task["index"],
        "status": "success",
        "result": result,
    }


def validate_baseline(tasks, results):

    for task, result in zip(
        tasks,
        results,
        strict=True,
    ):

        expected_error = task["type"] in (
            "outside",
            "nodata",
        )

        if expected_error:

            assert result["status"] == "coverage_error"

            expected_message = (
                "Coordinate outside geoid grid"
                if task["type"] == "outside"
                else "Missing neighboring grid values"
            )

            assert expected_message in result["message"]

            assert (
                f"index {POINT_COUNT // 2}."
                in result["message"]
            )

        else:

            assert result["status"] == "success"

            values = result["result"]

            expected_shape = (
                (POINT_COUNT, 3)
                if task["type"] in (
                    "ellipsoid",
                    "orthometric",
                )
                else (POINT_COUNT,)
            )

            assert values.shape == expected_shape

            assert np.all(np.isfinite(values))

            if task["type"] in (
                "ellipsoid",
                "orthometric",
            ):

                np.testing.assert_allclose(
                    values[:, 0] - values[:, 1],
                    values[:, 2],
                    rtol=0,
                    atol=ATOL,
                )

                input_column = (
                    0
                    if task["reference"]
                    == HeightReference.ELLIPSOID
                    else 1
                )

                np.testing.assert_allclose(
                    values[:, input_column],
                    task["heights"],
                    rtol=0,
                    atol=ATOL,
                )


def compare_results(expected, actual):

    if expected["index"] != actual["index"]:

        return False, 0.0

    if expected["status"] != actual["status"]:

        return False, 0.0

    if expected["status"] == "coverage_error":

        return (
            expected["message"] == actual["message"],
            0.0,
        )

    if expected["status"] != "success":

        return False, 0.0

    expected_values = expected["result"]
    actual_values = actual["result"]

    if expected_values.shape != actual_values.shape:

        return False, 0.0

    if not np.all(np.isfinite(actual_values)):

        return False, 0.0

    max_error = float(
        np.max(
            np.abs(
                expected_values - actual_values
            )
        )
    )

    return max_error <= ATOL, max_error


def run_concurrent(
    repository,
    converter,
    tasks,
    baseline,
    workers,
):

    print_section(
        f"Concurrent execution: {workers} workers"
    )

    def run(task):

        return execute_task(
            repository,
            converter,
            task,
        )

    start = perf_counter()

    with ThreadPoolExecutor(
        max_workers=workers
    ) as executor:

        results = list(
            executor.map(
                run,
                tasks,
            )
        )

    elapsed = perf_counter() - start

    successful = 0
    rejected = 0
    unexpected = 0
    mismatches = 0

    max_error = 0.0

    for expected, actual in zip(
        baseline,
        results,
        strict=True,
    ):

        if actual["status"] == "success":

            successful += 1

        elif actual["status"] == "coverage_error":

            rejected += 1

        else:

            unexpected += 1

        matched, error = compare_results(
            expected,
            actual,
        )

        max_error = max(
            max_error,
            error,
        )

        if not matched:

            mismatches += 1

            if mismatches <= 3:

                print(
                    "Mismatch:",
                    actual["index"],
                    actual["status"],
                    actual.get("message", ""),
                )

    print(f"Tasks: {len(results):,}")
    print(f"Successful tasks: {successful:,}")
    print(f"Expected rejections: {rejected:,}")
    print(f"Unexpected errors: {unexpected:,}")
    print(f"Result mismatches: {mismatches:,}")
    print(f"Maximum difference: {max_error:.12e} m")
    print(f"Elapsed: {elapsed:.6f} s")

    print(
        f"Throughput: "
        f"{len(results) / elapsed:.2f} tasks/s"
    )

    passed = (
        successful == 160
        and rejected == 40
        and unexpected == 0
        and mismatches == 0
    )

    print(
        f"Result: {'PASS' if passed else 'FAIL'}"
    )

    return {
        "workers": workers,
        "tasks": len(results),
        "successful": successful,
        "rejected": rejected,
        "unexpected": unexpected,
        "mismatches": mismatches,
        "max_error": max_error,
        "elapsed": elapsed,
        "passed": passed,
    }


def main():

    settings = get_settings()

    repository = GeoidRepository(
        grid_path=settings.geoid_grid_path,
        metadata_path=settings.geoid_metadata_path,
    )

    repository.load()

    converter = VerticalDatumConverter(
        repository
    )

    print_section("Repository initialization")

    print(f"Loaded: {repository.is_loaded}")

    print(
        f"Dataset: {repository.info.dataset}"
    )

    print(
        f"Array memory: "
        f"{repository.array_memory_bytes / 1024**2:.6f} MiB"
    )

    initial_state = capture_repository_state(
        repository
    )

    tasks = build_tasks()

    initial_inputs = capture_input_state(
        tasks
    )

    print_section("Sequential baseline")

    start = perf_counter()

    baseline = [
        execute_task(
            repository,
            converter,
            task,
        )
        for task in tasks
    ]

    validate_baseline(
        tasks,
        baseline,
    )

    elapsed = perf_counter() - start

    print(f"Tasks: {len(baseline):,}")
    print("Successful tasks: 160")
    print("Expected rejections: 40")
    print(f"Elapsed: {elapsed:.6f} s")
    print("Baseline: PASS")

    results = []

    for workers in WORKER_COUNTS:

        result = run_concurrent(
            repository,
            converter,
            tasks,
            baseline,
            workers,
        )

        results.append(result)

    print_section("State preservation")

    final_state = capture_repository_state(
        repository
    )

    final_inputs = capture_input_state(
        tasks
    )

    state_unchanged = (
        initial_state == final_state
    )

    inputs_unchanged = (
        initial_inputs == final_inputs
    )

    recovery_value = repository.get_geoid_height(
        latitude=35.4549,
        longitude=139.6314,
    )

    recovery_passed = bool(
        np.isclose(
            recovery_value,
            36.3531849870862,
            rtol=0,
            atol=ATOL,
        )
    )

    print(
        f"Repository state unchanged: "
        f"{state_unchanged}"
    )

    print(
        f"Input arrays unchanged: "
        f"{inputs_unchanged}"
    )

    print(
        f"Values read-only: "
        f"{not repository._values.flags.writeable}"
    )

    print(
        f"Mask read-only: "
        f"{not repository._valid_mask.flags.writeable}"
    )

    print(
        f"Recovery geoid height: "
        f"{recovery_value:.12f} m"
    )

    print(
        f"Recovery check: "
        f"{'PASS' if recovery_passed else 'FAIL'}"
    )

    print_section("Concurrency summary")

    total_tasks = sum(
        result["tasks"]
        for result in results
    )

    total_successful = sum(
        result["successful"]
        for result in results
    )

    total_rejected = sum(
        result["rejected"]
        for result in results
    )

    total_unexpected = sum(
        result["unexpected"]
        for result in results
    )

    total_mismatches = sum(
        result["mismatches"]
        for result in results
    )

    max_error = max(
        result["max_error"]
        for result in results
    )

    print(f"Total concurrent tasks: {total_tasks:,}")
    print(f"Successful tasks: {total_successful:,}")
    print(f"Expected rejections: {total_rejected:,}")
    print(f"Unexpected errors: {total_unexpected:,}")
    print(f"Result mismatches: {total_mismatches:,}")
    print(f"Maximum difference: {max_error:.12e} m")

    passed = (
        all(result["passed"] for result in results)
        and state_unchanged
        and inputs_unchanged
        and recovery_passed
        and not repository._values.flags.writeable
        and not repository._valid_mask.flags.writeable
    )

    if not passed:

        raise SystemExit(
            "Concurrency validation FAILED."
        )

    print("Concurrency validation PASSED.")


if __name__ == "__main__":

    main()