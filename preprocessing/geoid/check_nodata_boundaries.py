"""Validate geoid interpolation against real NoData regions."""

import sys
from pathlib import Path
from time import perf_counter

import numpy as np
import rasterio


ROOT_DIR = Path(__file__).resolve().parents[2]
BACKEND_DIR = ROOT_DIR / "backend"

sys.path.insert(0, str(BACKEND_DIR))

from src.config.settings import get_settings
from src.repository.geoid_repository import (
    GeoidCoverageError,
    GeoidRepository,
)


ATOL = 1e-9
BATCH_SIZE = 10000
INVALID_SAMPLE_COUNT = 1000


def print_section(title):

    print()
    print("=" * 60)
    print(title)
    print("=" * 60)


def get_cell_coordinates(transform, rows, columns):

    longitudes, latitudes = transform @ (
        columns.astype(np.float64) + 1.0,
        rows.astype(np.float64) + 1.0,
    )

    return latitudes, longitudes


def check_valid_cells(
    repository,
    values,
    transform,
    neighbor_counts,
):

    print_section("Fully valid interpolation cells")

    rows, columns = np.where(
        neighbor_counts == 4
    )

    total = rows.size

    errors = []

    start = perf_counter()

    for offset in range(0, total, BATCH_SIZE):

        end = min(
            offset + BATCH_SIZE,
            total,
        )

        r = rows[offset:end]
        c = columns[offset:end]

        latitudes, longitudes = (
            get_cell_coordinates(
                transform,
                r,
                c,
            )
        )

        expected = (
            values[r, c].astype(np.float64)
            + values[r, c + 1].astype(np.float64)
            + values[r + 1, c].astype(np.float64)
            + values[r + 1, c + 1].astype(np.float64)
        ) / 4.0

        actual = repository.get_geoid_heights(
            latitudes=latitudes,
            longitudes=longitudes,
        )

        errors.append(actual - expected)

    elapsed = perf_counter() - start

    errors = np.concatenate(errors)

    max_error = float(
        np.max(np.abs(errors))
    )

    rmse = float(
        np.sqrt(np.mean(errors**2))
    )

    failed = int(
        np.count_nonzero(
            np.abs(errors) > ATOL
        )
    )

    print(f"Tested cells: {total:,}")
    print(f"Accepted: {total:,}")
    print(f"Accuracy failures: {failed:,}")
    print(f"Maximum error: {max_error:.12e} m")
    print(f"RMSE: {rmse:.12e} m")
    print(f"Elapsed: {elapsed:.6f} s")

    return {
        "tested": total,
        "passed": total - failed,
        "failed": failed,
    }


def check_invalid_cells(
    repository,
    transform,
    neighbor_counts,
):

    print_section("NoData interpolation cells")

    rng = np.random.default_rng(42)

    total_tested = 0
    total_rejected = 0
    total_accepted = 0
    total_unexpected = 0

    for count in range(4):

        rows, columns = np.where(
            neighbor_counts == count
        )

        available = rows.size

        if count == 0:

            selected = rng.choice(
                available,
                size=min(
                    INVALID_SAMPLE_COUNT,
                    available,
                ),
                replace=False,
            )

            rows = rows[selected]
            columns = columns[selected]

        latitudes, longitudes = (
            get_cell_coordinates(
                transform,
                rows,
                columns,
            )
        )

        rejected = 0
        accepted = 0
        unexpected = 0

        start = perf_counter()

        for latitude, longitude in zip(
            latitudes,
            longitudes,
            strict=True,
        ):

            try:

                repository.get_geoid_height(
                    latitude=float(latitude),
                    longitude=float(longitude),
                )

            except GeoidCoverageError:

                rejected += 1

            except Exception as exc:

                unexpected += 1

                if unexpected <= 3:

                    print(
                        "Unexpected error:",
                        type(exc).__name__,
                        str(exc),
                    )

            else:

                accepted += 1

                if accepted <= 3:

                    print(
                        "Unexpected acceptance:",
                        latitude,
                        longitude,
                    )

        elapsed = perf_counter() - start

        tested = rows.size

        print()
        print(f"Valid neighbors: {count}")
        print(f"Available cells: {available:,}")
        print(f"Tested cells: {tested:,}")
        print(f"Correctly rejected: {rejected:,}")
        print(f"Incorrectly accepted: {accepted:,}")
        print(f"Unexpected errors: {unexpected:,}")
        print(f"Elapsed: {elapsed:.6f} s")

        total_tested += tested
        total_rejected += rejected
        total_accepted += accepted
        total_unexpected += unexpected

    print()
    print(f"Total tested: {total_tested:,}")
    print(f"Correctly rejected: {total_rejected:,}")
    print(f"Incorrectly accepted: {total_accepted:,}")
    print(f"Unexpected errors: {total_unexpected:,}")

    return {
        "tested": total_tested,
        "passed": total_rejected,
        "failed": total_accepted + total_unexpected,
    }


def check_yokohama(repository):

    print_section("Yokohama target area")

    latitudes = np.linspace(
        35.440,
        35.470,
        101,
    )

    longitudes = np.linspace(
        139.620,
        139.660,
        101,
    )

    lon_grid, lat_grid = np.meshgrid(
        longitudes,
        latitudes,
    )

    flat_latitudes = lat_grid.ravel()
    flat_longitudes = lon_grid.ravel()

    start = perf_counter()

    heights = repository.get_geoid_heights(
        latitudes=flat_latitudes,
        longitudes=flat_longitudes,
    )

    elapsed = perf_counter() - start

    total = flat_latitudes.size

    assert heights.shape == (total,)

    finite_count = int(
        np.count_nonzero(
            np.isfinite(heights)
        )
    )

    failed = total - finite_count

    print(f"Tested coordinates: {total:,}")
    print(f"Finite results: {finite_count:,}")
    print(f"Failed: {failed:,}")

    print(
        f"Minimum geoid height: "
        f"{heights.min():.12f} m"
    )

    print(
        f"Maximum geoid height: "
        f"{heights.max():.12f} m"
    )

    print(
        f"Mean geoid height: "
        f"{heights.mean():.12f} m"
    )

    print(
        f"Height range: "
        f"{np.ptp(heights):.12f} m"
    )

    print(f"Elapsed: {elapsed:.6f} s")

    return {
        "tested": total,
        "passed": finite_count,
        "failed": failed,
    }


def main():

    settings = get_settings()

    repository = GeoidRepository(
        grid_path=settings.geoid_grid_path,
        metadata_path=settings.geoid_metadata_path,
    )

    start = perf_counter()

    repository.load()

    print_section("Repository initialization")

    print(f"Loaded: {repository.is_loaded}")

    print(
        f"Dataset: "
        f"{repository.info.dataset}"
    )

    print(
        f"Array memory: "
        f"{repository.array_memory_bytes / 1024**2:.6f} MiB"
    )

    with rasterio.open(
        settings.geoid_grid_path
    ) as dataset:

        masked_values = dataset.read(
            1,
            masked=True,
        )

        values = np.asarray(
            masked_values.data
        )

        valid = (
            ~np.ma.getmaskarray(masked_values)
            & np.isfinite(values)
            & (values != dataset.nodata)
        )

        transform = dataset.transform

    neighbor_counts = (
        valid[:-1, :-1].astype(np.uint8)
        + valid[:-1, 1:].astype(np.uint8)
        + valid[1:, :-1].astype(np.uint8)
        + valid[1:, 1:].astype(np.uint8)
    )

    valid_result = check_valid_cells(
        repository,
        values,
        transform,
        neighbor_counts,
    )

    invalid_result = check_invalid_cells(
        repository,
        transform,
        neighbor_counts,
    )

    yokohama_result = check_yokohama(
        repository
    )

    results = [
        valid_result,
        invalid_result,
        yokohama_result,
    ]

    total = sum(
        result["tested"]
        for result in results
    )

    passed = sum(
        result["passed"]
        for result in results
    )

    failed = sum(
        result["failed"]
        for result in results
    )

    elapsed = perf_counter() - start

    print_section("Validation summary")

    print(f"Total tested: {total:,}")
    print(f"Passed: {passed:,}")
    print(f"Failed: {failed:,}")

    print(
        f"Success rate: "
        f"{passed / total * 100:.6f}%"
    )

    print(f"Total elapsed: {elapsed:.6f} s")

    if failed:

        raise SystemExit(
            "Validation FAILED."
        )

    print("Validation PASSED.")


if __name__ == "__main__":

    main()