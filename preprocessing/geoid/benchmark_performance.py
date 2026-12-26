"""Benchmark geoid interpolation and vertical datum conversion."""

import gc
import os
import platform
import sys

from pathlib import Path
from time import perf_counter_ns

import numpy as np
import rasterio
import pyproj


ROOT_DIR = Path(__file__).resolve().parents[2]
BACKEND_DIR = ROOT_DIR / "backend"

sys.path.insert(0, str(BACKEND_DIR))

from src.config.settings import get_settings
from src.model.vertical_datum import HeightReference
from src.repository.geoid_repository import GeoidRepository
from src.utils.vertical_datum import VerticalDatumConverter


BATCH_SIZES = (
    1,
    10,
    100,
    1_000,
    10_000,
    100_000,
)

WARMUP_COUNT = 5
REPEAT_COUNT = 30
INITIALIZATION_COUNT = 10

COMPARISON_SIZES = (
    10,
    100,
    1_000,
)

COMPARISON_REPEATS = 10

ATOL = 1e-9


def print_section(title):

    print()
    print("=" * 72)
    print(title)
    print("=" * 72)


def print_environment():

    print_section("Benchmark environment")

    print(f"Python: {platform.python_version()}")
    print(f"Platform: {platform.platform()}")
    print(f"Architecture: {platform.machine()}")
    print(f"Logical CPUs: {os.cpu_count()}")

    if hasattr(os, "sched_getaffinity"):

        print(
            "Available CPUs:",
            len(os.sched_getaffinity(0)),
        )

    print(f"NumPy: {np.__version__}")
    print(f"Rasterio: {rasterio.__version__}")
    print(f"PyProj: {pyproj.__version__}")
    print(f"PROJ: {pyproj.proj_version_str}")

    print(f"Warmup count: {WARMUP_COUNT}")
    print(f"Repeat count: {REPEAT_COUNT}")
    print(f"GC enabled: {gc.isenabled()}")


def summarize(samples_ms, point_count):

    samples = np.asarray(
        samples_ms,
        dtype=np.float64,
    )

    median_ms = float(np.median(samples))

    return {
        "count": len(samples),
        "mean_ms": float(np.mean(samples)),
        "median_ms": median_ms,
        "p95_ms": float(
            np.percentile(samples, 95)
        ),
        "min_ms": float(np.min(samples)),
        "max_ms": float(np.max(samples)),
        "std_ms": float(np.std(samples)),
        "points_per_second": (
            point_count * 1000 / median_ms
        ),
    }


def print_result(name, point_count, result):

    print()
    print(f"Case: {name}")
    print(f"Points: {point_count:,}")
    print(f"Samples: {result['count']}")

    print(
        f"Mean: "
        f"{result['mean_ms']:.6f} ms"
    )

    print(
        f"Median: "
        f"{result['median_ms']:.6f} ms"
    )

    print(
        f"p95: "
        f"{result['p95_ms']:.6f} ms"
    )

    print(
        f"Minimum: "
        f"{result['min_ms']:.6f} ms"
    )

    print(
        f"Maximum: "
        f"{result['max_ms']:.6f} ms"
    )

    print(
        f"Std dev: "
        f"{result['std_ms']:.6f} ms"
    )

    print(
        f"Throughput: "
        f"{result['points_per_second']:,.2f} points/s"
    )


def benchmark(
    function,
    point_count,
    repeats=REPEAT_COUNT,
):

    for _ in range(WARMUP_COUNT):

        result = function()

        del result

    gc.collect()

    samples = []

    for _ in range(repeats):

        start = perf_counter_ns()

        result = function()

        end = perf_counter_ns()

        samples.append(
            (end - start) / 1_000_000
        )

        del result

    return summarize(
        samples,
        point_count,
    )


def create_repository(settings):

    repository = GeoidRepository(
        grid_path=settings.geoid_grid_path,
        metadata_path=settings.geoid_metadata_path,
    )

    repository.load()

    return repository


def benchmark_initialization(settings):

    print_section("Repository initialization")

    samples = []

    for index in range(INITIALIZATION_COUNT):

        gc.collect()

        start = perf_counter_ns()

        repository = create_repository(settings)

        end = perf_counter_ns()

        elapsed_ms = (
            end - start
        ) / 1_000_000

        samples.append(elapsed_ms)

        assert repository.is_loaded

        print(
            f"Run {index + 1:02d}: "
            f"{elapsed_ms:.6f} ms"
        )

        del repository

    result = summarize(
        samples,
        1,
    )

    print()
    print(
        f"First load: {samples[0]:.6f} ms"
    )

    print(
        f"Mean: {result['mean_ms']:.6f} ms"
    )

    print(
        f"Median: {result['median_ms']:.6f} ms"
    )

    print(
        f"p95: {result['p95_ms']:.6f} ms"
    )

    print(
        f"Maximum: {result['max_ms']:.6f} ms"
    )

    return result


def build_inputs():

    rng = np.random.default_rng(42)

    size = max(BATCH_SIZES)

    latitudes = rng.uniform(
        35.440,
        35.470,
        size,
    )

    longitudes = rng.uniform(
        139.620,
        139.660,
        size,
    )

    heights = rng.uniform(
        -10.0,
        300.0,
        size,
    )

    latitudes.setflags(write=False)
    longitudes.setflags(write=False)
    heights.setflags(write=False)

    return latitudes, longitudes, heights


def validate_results(
    repository,
    converter,
    latitudes,
    longitudes,
    heights,
):

    print_section("Correctness validation")

    geoid_heights = repository.get_geoid_heights(
        latitudes=latitudes,
        longitudes=longitudes,
    )

    assert geoid_heights.shape == latitudes.shape

    assert np.all(
        np.isfinite(geoid_heights)
    )

    for reference in (
        HeightReference.ELLIPSOID,
        HeightReference.ORTHOMETRIC,
    ):

        results = converter.convert_many(
            latitudes=latitudes,
            longitudes=longitudes,
            heights_m=heights,
            reference=reference,
        )

        assert len(results) == len(latitudes)

        ellipsoid = np.fromiter(
            (
                item.ellipsoid_height_m
                for item in results
            ),
            dtype=np.float64,
            count=len(results),
        )

        orthometric = np.fromiter(
            (
                item.orthometric_height_m
                for item in results
            ),
            dtype=np.float64,
            count=len(results),
        )

        converted_geoid = np.fromiter(
            (
                item.geoid_height_m
                for item in results
            ),
            dtype=np.float64,
            count=len(results),
        )

        np.testing.assert_allclose(
            converted_geoid,
            geoid_heights,
            rtol=0,
            atol=ATOL,
        )

        np.testing.assert_allclose(
            ellipsoid - orthometric,
            geoid_heights,
            rtol=0,
            atol=ATOL,
        )

        actual_input = (
            ellipsoid
            if reference == HeightReference.ELLIPSOID
            else orthometric
        )

        np.testing.assert_allclose(
            actual_input,
            heights,
            rtol=0,
            atol=ATOL,
        )

        print(
            f"{reference.value}: "
            f"{len(results):,} points | PASS"
        )

        del results

    print("Correctness validation PASSED.")


def benchmark_single(
    repository,
    converter,
    latitudes,
    longitudes,
    heights,
):

    print_section("Single point operations")

    latitude = float(latitudes[0])
    longitude = float(longitudes[0])
    height = float(heights[0])

    cases = {
        "repository_single": lambda: (
            repository.get_geoid_height(
                latitude=latitude,
                longitude=longitude,
            )
        ),
        "ellipsoid_single": lambda: (
            converter.convert(
                latitude=latitude,
                longitude=longitude,
                height_m=height,
                reference=HeightReference.ELLIPSOID,
            )
        ),
        "orthometric_single": lambda: (
            converter.convert(
                latitude=latitude,
                longitude=longitude,
                height_m=height,
                reference=HeightReference.ORTHOMETRIC,
            )
        ),
    }

    results = {}

    for name, function in cases.items():

        result = benchmark(
            function,
            point_count=1,
        )

        print_result(
            name,
            1,
            result,
        )

        results[name] = result

    return results


def benchmark_batches(
    repository,
    converter,
    latitudes,
    longitudes,
    heights,
):

    print_section("Batch operations")

    results = {}

    for size in BATCH_SIZES:

        batch_latitudes = latitudes[:size]
        batch_longitudes = longitudes[:size]
        batch_heights = heights[:size]

        cases = {
            "repository": lambda: (
                repository.get_geoid_heights(
                    latitudes=batch_latitudes,
                    longitudes=batch_longitudes,
                )
            ),
            "ellipsoid": lambda: (
                converter.convert_many(
                    latitudes=batch_latitudes,
                    longitudes=batch_longitudes,
                    heights_m=batch_heights,
                    reference=HeightReference.ELLIPSOID,
                )
            ),
            "orthometric": lambda: (
                converter.convert_many(
                    latitudes=batch_latitudes,
                    longitudes=batch_longitudes,
                    heights_m=batch_heights,
                    reference=HeightReference.ORTHOMETRIC,
                )
            ),
        }

        for name, function in cases.items():

            result = benchmark(
                function,
                point_count=size,
            )

            print_result(
                name,
                size,
                result,
            )

            results[(name, size)] = result

    return results


def benchmark_individual_vs_batch(
    repository,
    converter,
    latitudes,
    longitudes,
    heights,
):

    print_section(
        "Individual vs batch operations"
    )

    results = []

    for size in COMPARISON_SIZES:

        batch_latitudes = latitudes[:size]
        batch_longitudes = longitudes[:size]
        batch_heights = heights[:size]

        def repository_individual():

            return np.array([
                repository.get_geoid_height(
                    latitude=float(latitude),
                    longitude=float(longitude),
                )
                for latitude, longitude in zip(
                    batch_latitudes,
                    batch_longitudes,
                    strict=True,
                )
            ])

        def repository_batch():

            return repository.get_geoid_heights(
                latitudes=batch_latitudes,
                longitudes=batch_longitudes,
            )

        def converter_individual():

            return [
                converter.convert(
                    latitude=float(latitude),
                    longitude=float(longitude),
                    height_m=float(height),
                    reference=HeightReference.ORTHOMETRIC,
                )
                for latitude, longitude, height in zip(
                    batch_latitudes,
                    batch_longitudes,
                    batch_heights,
                    strict=True,
                )
            ]

        def converter_batch():

            return converter.convert_many(
                latitudes=batch_latitudes,
                longitudes=batch_longitudes,
                heights_m=batch_heights,
                reference=HeightReference.ORTHOMETRIC,
            )

        np.testing.assert_allclose(
            repository_individual(),
            repository_batch(),
            rtol=0,
            atol=ATOL,
        )

        individual_converted = converter_individual()
        batch_converted = converter_batch()

        for individual, batch in zip(
            individual_converted,
            batch_converted,
            strict=True,
        ):

            np.testing.assert_allclose(
                [
                    individual.ellipsoid_height_m,
                    individual.orthometric_height_m,
                    individual.geoid_height_m,
                ],
                [
                    batch.ellipsoid_height_m,
                    batch.orthometric_height_m,
                    batch.geoid_height_m,
                ],
                rtol=0,
                atol=ATOL,
            )

        del individual_converted
        del batch_converted

        cases = (
            (
                "repository",
                repository_individual,
                repository_batch,
            ),
            (
                "converter",
                converter_individual,
                converter_batch,
            ),
        )

        for name, individual_fn, batch_fn in cases:

            individual = benchmark(
                individual_fn,
                point_count=size,
                repeats=COMPARISON_REPEATS,
            )

            batch = benchmark(
                batch_fn,
                point_count=size,
                repeats=COMPARISON_REPEATS,
            )

            speedup = (
                individual["median_ms"]
                / batch["median_ms"]
            )

            print()
            print(f"Case: {name}")
            print(f"Points: {size:,}")

            print(
                f"Individual median: "
                f"{individual['median_ms']:.6f} ms"
            )

            print(
                f"Individual p95: "
                f"{individual['p95_ms']:.6f} ms"
            )

            print(
                f"Batch median: "
                f"{batch['median_ms']:.6f} ms"
            )

            print(
                f"Batch p95: "
                f"{batch['p95_ms']:.6f} ms"
            )

            print(
                f"Batch speedup: {speedup:.2f}x"
            )

            results.append({
                "name": name,
                "size": size,
                "individual": individual,
                "batch": batch,
                "speedup": speedup,
            })

    return results


def print_batch_summary(results):

    print_section("Batch performance summary")

    print(
        f"{'Operation':<15}"
        f"{'Points':>10}"
        f"{'Median ms':>14}"
        f"{'p95 ms':>14}"
        f"{'Points/s':>17}"
    )

    print("-" * 70)

    for size in BATCH_SIZES:

        for name in (
            "repository",
            "ellipsoid",
            "orthometric",
        ):

            result = results[(name, size)]

            print(
                f"{name:<15}"
                f"{size:>10,}"
                f"{result['median_ms']:>14.6f}"
                f"{result['p95_ms']:>14.6f}"
                f"{result['points_per_second']:>17,.2f}"
            )


def evaluate_targets(
    initialization,
    single_results,
    batch_results,
):

    print_section("Performance target evaluation")

    targets = [
        (
            "initialization",
            initialization["p95_ms"],
            1000.0,
        ),
    ]

    for name, result in single_results.items():

        targets.append((
            name,
            result["p95_ms"],
            1.0,
        ))

    repository_targets = {
        100: 2.0,
        1_000: 5.0,
        10_000: 20.0,
        100_000: 100.0,
    }

    converter_targets = {
        100: 5.0,
        1_000: 20.0,
        10_000: 100.0,
        100_000: 1000.0,
    }

    for size, target in repository_targets.items():

        targets.append((
            f"repository_{size}",
            batch_results[
                ("repository", size)
            ]["p95_ms"],
            target,
        ))

    for name in (
        "ellipsoid",
        "orthometric",
    ):

        for size, target in converter_targets.items():

            targets.append((
                f"{name}_{size}",
                batch_results[
                    (name, size)
                ]["p95_ms"],
                target,
            ))

    passed = 0

    for name, actual, target in targets:

        success = actual <= target

        passed += int(success)

        print(
            f"{name:<25}"
            f"p95={actual:>11.6f} ms | "
            f"target={target:>8.2f} ms | "
            f"{'PASS' if success else 'MISS'}"
        )

    print()
    print(f"Targets passed: {passed}/{len(targets)}")

    print(
        f"Targets missed: {len(targets) - passed}"
    )


def main():

    total_start = perf_counter_ns()

    print_environment()

    settings = get_settings()

    initialization = benchmark_initialization(
        settings
    )

    repository = create_repository(settings)

    converter = VerticalDatumConverter(
        repository
    )

    print_section("Loaded repository")

    print(f"Dataset: {repository.info.dataset}")

    print(
        f"Array memory: "
        f"{repository.array_memory_bytes / 1024**2:.6f} MiB"
    )

    latitudes, longitudes, heights = build_inputs()

    validate_results(
        repository,
        converter,
        latitudes,
        longitudes,
        heights,
    )

    single_results = benchmark_single(
        repository,
        converter,
        latitudes,
        longitudes,
        heights,
    )

    batch_results = benchmark_batches(
        repository,
        converter,
        latitudes,
        longitudes,
        heights,
    )

    comparison_results = benchmark_individual_vs_batch(
        repository,
        converter,
        latitudes,
        longitudes,
        heights,
    )

    print_batch_summary(
        batch_results
    )

    print_section("Batch speedup summary")

    for result in comparison_results:

        print(
            f"{result['name']:<15}"
            f"{result['size']:>8,} points | "
            f"{result['speedup']:>10.2f}x"
        )

    evaluate_targets(
        initialization,
        single_results,
        batch_results,
    )

    elapsed = (
        perf_counter_ns() - total_start
    ) / 1_000_000_000

    print_section("Benchmark completed")

    print(
        f"Total elapsed: {elapsed:.6f} s"
    )

    print("Correctness validation: PASS")
    print("Performance measurement: COMPLETED")


if __name__ == "__main__":

    main()