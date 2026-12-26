"""Benchmark concurrent geoid and vertical datum operations."""

import gc
import os
import sys

from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from time import perf_counter_ns

import numpy as np


ROOT_DIR = Path(__file__).resolve().parents[2]
BACKEND_DIR = ROOT_DIR / "backend"

sys.path.insert(0, str(BACKEND_DIR))

from src.config.settings import get_settings
from src.model.vertical_datum import HeightReference
from src.repository.geoid_repository import GeoidRepository
from src.utils.vertical_datum import VerticalDatumConverter


WORKER_COUNTS = (1, 2, 4, 8, 16)
BATCH_SIZES = (100, 1_000, 10_000)

TASK_COUNT = 32
WARMUP_ROUNDS = 2
MEASURED_ROUNDS = 5

ATOL = 1e-9


def print_section(title):

    print()
    print("=" * 72)
    print(title)
    print("=" * 72)


def build_inputs(size):

    rng = np.random.default_rng(42)

    latitudes = rng.uniform(
        35.440,
        35.470,
        (TASK_COUNT, size),
    )

    longitudes = rng.uniform(
        139.620,
        139.660,
        (TASK_COUNT, size),
    )

    heights = rng.uniform(
        -10.0,
        300.0,
        (TASK_COUNT, size),
    )

    for array in (
        latitudes,
        longitudes,
        heights,
    ):

        array.setflags(write=False)

    return latitudes, longitudes, heights


def convert_to_array(results):

    return np.array([
        (
            item.ellipsoid_height_m,
            item.orthometric_height_m,
            item.geoid_height_m,
        )
        for item in results
    ], dtype=np.float64)


def create_operation(
    repository,
    converter,
    inputs,
    operation,
):

    latitudes, longitudes, heights = inputs

    def execute(index):

        if operation == "repository":

            return repository.get_geoid_heights(
                latitudes=latitudes[index],
                longitudes=longitudes[index],
            )

        return converter.convert_many(
            latitudes=latitudes[index],
            longitudes=longitudes[index],
            heights_m=heights[index],
            reference=HeightReference.ORTHOMETRIC,
        )

    return execute


def build_baseline(execute, operation):

    baseline = []

    for index in range(TASK_COUNT):

        result = execute(index)

        if operation == "converter":

            result = convert_to_array(result)

        baseline.append(result)

    return baseline


def run_round(
    executor,
    execute,
    baseline,
    operation,
):

    def timed_task(index):

        start = perf_counter_ns()

        result = execute(index)

        end = perf_counter_ns()

        latency_ms = (
            end - start
        ) / 1_000_000

        return index, result, latency_ms

    start = perf_counter_ns()

    futures = [
        executor.submit(timed_task, index)
        for index in range(TASK_COUNT)
    ]

    results = [
        future.result()
        for future in futures
    ]

    end = perf_counter_ns()

    elapsed_s = (
        end - start
    ) / 1_000_000_000

    latencies = []
    maximum_error = 0.0

    # Correctness checks are outside the timed interval.
    for index, result, latency_ms in results:

        if operation == "converter":

            result = convert_to_array(result)

        expected = baseline[index]

        np.testing.assert_allclose(
            result,
            expected,
            rtol=0,
            atol=ATOL,
        )

        error = float(
            np.max(
                np.abs(result - expected)
            )
        )

        maximum_error = max(
            maximum_error,
            error,
        )

        latencies.append(latency_ms)

    return (
        elapsed_s,
        latencies,
        maximum_error,
    )


def benchmark_case(
    execute,
    baseline,
    operation,
    size,
    workers,
):

    round_times = []
    task_latencies = []
    maximum_error = 0.0

    gc.collect()

    with ThreadPoolExecutor(
        max_workers=workers
    ) as executor:

        for _ in range(WARMUP_ROUNDS):

            run_round(
                executor,
                execute,
                baseline,
                operation,
            )

        gc.collect()

        for _ in range(MEASURED_ROUNDS):

            elapsed, latencies, error = run_round(
                executor,
                execute,
                baseline,
                operation,
            )

            round_times.append(elapsed)
            task_latencies.extend(latencies)

            maximum_error = max(
                maximum_error,
                error,
            )

    total_tasks = (
        TASK_COUNT * MEASURED_ROUNDS
    )

    total_points = total_tasks * size

    total_time = sum(round_times)

    result = {
        "operation": operation,
        "size": size,
        "workers": workers,
        "tasks": total_tasks,
        "round_median_s": float(
            np.median(round_times)
        ),
        "task_median_ms": float(
            np.median(task_latencies)
        ),
        "task_p95_ms": float(
            np.percentile(task_latencies, 95)
        ),
        "task_max_ms": float(
            np.max(task_latencies)
        ),
        "tasks_per_second": (
            total_tasks / total_time
        ),
        "points_per_second": (
            total_points / total_time
        ),
        "maximum_error": maximum_error,
    }

    return result


def print_result(result):

    print()
    print(
        f"Operation: {result['operation']}"
    )

    print(
        f"Batch size: {result['size']:,}"
    )

    print(
        f"Workers: {result['workers']}"
    )

    print(
        f"Measured tasks: {result['tasks']}"
    )

    print(
        f"Round median: "
        f"{result['round_median_s']:.6f} s"
    )

    print(
        f"Task median: "
        f"{result['task_median_ms']:.6f} ms"
    )

    print(
        f"Task p95: "
        f"{result['task_p95_ms']:.6f} ms"
    )

    print(
        f"Task maximum: "
        f"{result['task_max_ms']:.6f} ms"
    )

    print(
        f"Throughput: "
        f"{result['tasks_per_second']:,.2f} tasks/s"
    )

    print(
        f"Point throughput: "
        f"{result['points_per_second']:,.2f} points/s"
    )

    print(
        f"Maximum error: "
        f"{result['maximum_error']:.12e} m"
    )

    print("Correctness: PASS")


def print_summary(results):

    print_section("Concurrency performance summary")

    print(
        f"{'Operation':<13}"
        f"{'Points':>8}"
        f"{'Workers':>9}"
        f"{'p95 ms':>12}"
        f"{'Tasks/s':>13}"
        f"{'Speedup':>10}"
    )

    print("-" * 65)

    baselines = {
        (item["operation"], item["size"]):
        item["tasks_per_second"]
        for item in results
        if item["workers"] == 1
    }

    for item in results:

        baseline = baselines[
            (
                item["operation"],
                item["size"],
            )
        ]

        speedup = (
            item["tasks_per_second"] / baseline
        )

        print(
            f"{item['operation']:<13}"
            f"{item['size']:>8,}"
            f"{item['workers']:>9}"
            f"{item['task_p95_ms']:>12.4f}"
            f"{item['tasks_per_second']:>13.2f}"
            f"{speedup:>9.2f}x"
        )

    print_section("Best worker count by throughput")

    for operation in (
        "repository",
        "converter",
    ):

        for size in BATCH_SIZES:

            candidates = [
                item
                for item in results
                if item["operation"] == operation
                and item["size"] == size
            ]

            best = max(
                candidates,
                key=lambda item: (
                    item["tasks_per_second"]
                ),
            )

            print(
                f"{operation:<13} | "
                f"{size:>6,} points | "
                f"workers={best['workers']:>2} | "
                f"{best['tasks_per_second']:,.2f} tasks/s"
            )


def main():

    total_start = perf_counter_ns()

    print_section("Benchmark environment")

    print(f"Python: {sys.version.split()[0]}")
    print(f"Logical CPUs: {os.cpu_count()}")
    print(f"NumPy: {np.__version__}")
    print(f"Tasks per round: {TASK_COUNT}")
    print(f"Warmup rounds: {WARMUP_ROUNDS}")
    print(f"Measured rounds: {MEASURED_ROUNDS}")

    settings = get_settings()

    repository = GeoidRepository(
        grid_path=settings.geoid_grid_path,
        metadata_path=settings.geoid_metadata_path,
    )

    repository.load()

    converter = VerticalDatumConverter(
        repository
    )

    print(
        f"Array memory: "
        f"{repository.array_memory_bytes / 1024**2:.6f} MiB"
    )

    results = []

    for size in BATCH_SIZES:

        inputs = build_inputs(size)

        for operation in (
            "repository",
            "converter",
        ):

            print_section(
                f"{operation}: {size:,} points"
            )

            execute = create_operation(
                repository,
                converter,
                inputs,
                operation,
            )

            baseline = build_baseline(
                execute,
                operation,
            )

            for workers in WORKER_COUNTS:

                result = benchmark_case(
                    execute,
                    baseline,
                    operation,
                    size,
                    workers,
                )

                print_result(result)

                results.append(result)

            del baseline
            del execute

        del inputs

    print_summary(results)

    print_section("Benchmark completed")

    total_tasks = sum(
        item["tasks"]
        for item in results
    )

    maximum_error = max(
        item["maximum_error"]
        for item in results
    )

    elapsed = (
        perf_counter_ns() - total_start
    ) / 1_000_000_000

    print(f"Cases: {len(results)}")

    print(
        f"Measured tasks: {total_tasks:,}"
    )

    print(
        f"Maximum error: {maximum_error:.12e} m"
    )

    print(
        f"Total elapsed: {elapsed:.6f} s"
    )

    print("Correctness validation: PASS")
    print("Concurrency benchmark: COMPLETED")


if __name__ == "__main__":

    main()
