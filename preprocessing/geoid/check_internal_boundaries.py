"""Inspect floating-point errors at internal geoid grid boundaries."""

import sys
from pathlib import Path
from time import perf_counter

import numpy as np
import rasterio


ROOT_DIR = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT_DIR / "backend"))

from src.config.settings import get_settings
from src.repository.geoid_repository import (
    GeoidCoverageError,
    GeoidRepository,
)


TOLERANCE = 1e-11
ATOL = 1e-9
EPSILON = 1e-6
BATCH_SIZE = 10000


def section(title):
    print()
    print("=" * 68)
    print(title)
    print("=" * 68)


def to_coordinates(transform, u, v):
    longitude, latitude = transform @ (
        np.asarray(u, dtype=np.float64) + 0.5,
        np.asarray(v, dtype=np.float64) + 0.5,
    )

    return latitude, longitude


def to_grid(inverse, latitudes, longitudes):
    columns = (
        inverse.a * longitudes
        + inverse.b * latitudes
        + inverse.c
        - 0.5
    )

    rows = (
        inverse.d * longitudes
        + inverse.e * latitudes
        + inverse.f
        - 0.5
    )

    return columns, rows


def snap_integer(values, tolerance=TOLERANCE):
    nearest = np.rint(values)

    return np.where(
        np.abs(values - nearest) <= tolerance,
        nearest,
        values,
    )


def select_cells(columns, rows, width, height):
    columns = np.clip(columns, 0.0, width - 1)
    rows = np.clip(rows, 0.0, height - 1)

    c = np.minimum(
        np.floor(columns).astype(np.int64),
        width - 2,
    )

    r = np.minimum(
        np.floor(rows).astype(np.int64),
        height - 2,
    )

    return c, r


def load_grid(settings):
    with rasterio.open(settings.geoid_grid_path) as dataset:
        masked = dataset.read(1, masked=True)

        values = np.asarray(masked.data)

        valid = (
            ~np.ma.getmaskarray(masked)
            & np.isfinite(values)
            & (values != dataset.nodata)
        )

        transform = dataset.transform

    valid_cells = (
        valid[:-1, :-1]
        & valid[:-1, 1:]
        & valid[1:, :-1]
        & valid[1:, 1:]
    )

    return values, valid_cells, transform


def evaluate(
    title,
    u,
    v,
    transform,
    valid_cells,
    tolerance=TOLERANCE,
):
    section(title)

    u = np.asarray(u, dtype=np.float64)
    v = np.asarray(v, dtype=np.float64)

    height = valid_cells.shape[0] + 1
    width = valid_cells.shape[1] + 1

    latitudes, longitudes = to_coordinates(
        transform, u, v
    )

    columns, rows = to_grid(
        ~transform, latitudes, longitudes
    )

    expected_c, expected_r = select_cells(
        u, v, width, height
    )

    actual_c, actual_r = select_cells(
        columns, rows, width, height
    )

    corrected_c, corrected_r = select_cells(
        snap_integer(columns, tolerance),
        snap_integer(rows, tolerance),
        width,
        height,
    )

    expected_valid = valid_cells[
        expected_r, expected_c
    ]

    actual_valid = valid_cells[
        actual_r, actual_c
    ]

    corrected_valid = valid_cells[
        corrected_r, corrected_c
    ]

    cell_mismatch = (
        (actual_c != expected_c)
        | (actual_r != expected_r)
    )

    corrected_cell_mismatch = (
        (corrected_c != expected_c)
        | (corrected_r != expected_r)
    )

    false_accept = ~expected_valid & actual_valid
    false_reject = expected_valid & ~actual_valid

    corrected_false_accept = (
        ~expected_valid & corrected_valid
    )

    corrected_false_reject = (
        expected_valid & ~corrected_valid
    )

    print(f"Points: {u.size:,}")

    print(
        "Maximum column error: "
        f"{np.max(np.abs(columns - u)):.12e}"
    )

    print(
        "Maximum row error: "
        f"{np.max(np.abs(rows - v)):.12e}"
    )

    print(f"Expected valid: {expected_valid.sum():,}")
    print(f"Expected invalid: {(~expected_valid).sum():,}")

    print()
    print("Uncorrected baseline simulation")

    print(f"Cell mismatches: {cell_mismatch.sum():,}")
    print(f"False accepts: {false_accept.sum():,}")
    print(f"False rejects: {false_reject.sum():,}")

    print()
    print(f"Corrected simulation: tolerance={tolerance:.1e}")
    print(
        "Cell mismatches: "
        f"{corrected_cell_mismatch.sum():,}"
    )

    print(
        "False accepts: "
        f"{corrected_false_accept.sum():,}"
    )

    print(
        "False rejects: "
        f"{corrected_false_reject.sum():,}"
    )

    mismatches = np.flatnonzero(
        false_accept | false_reject
    )

    if mismatches.size:
        print()
        print("Mismatch examples")

        for i in mismatches[:5]:
            print(
                f"  lat={latitudes[i]:.15f}, "
                f"lon={longitudes[i]:.15f}"
            )

            print(
                f"    Expected grid: "
                f"({u[i]:.15f}, {v[i]:.15f})"
            )

            print(
                f"    Computed grid: "
                f"({columns[i]:.15f}, {rows[i]:.15f})"
            )

            print(
                f"    Expected valid: {expected_valid[i]}"
                f" | Actual valid: {actual_valid[i]}"
            )

    return {
        "points": u.size,
        "cell_mismatches": int(cell_mismatch.sum()),
        "false_accepts": int(false_accept.sum()),
        "false_rejects": int(false_reject.sum()),
        "corrected_cell_mismatches": int(
            corrected_cell_mismatch.sum()
        ),
        "corrected_false_accepts": int(
            corrected_false_accept.sum()
        ),
        "corrected_false_rejects": int(
            corrected_false_reject.sum()
        ),
        "latitudes": latitudes,
        "longitudes": longitudes,
        "expected_valid": expected_valid,
        "actual_valid": actual_valid,
        "corrected_valid": corrected_valid,
    }


def verify_repository(repository, result):
    latitudes = result["latitudes"]
    longitudes = result["longitudes"]
    predicted_valid = result["corrected_valid"]

    accepted = 0
    rejected = 0
    mismatches = 0

    for i in range(latitudes.size):
        try:
            value = repository.get_geoid_height(
                latitude=float(latitudes[i]),
                longitude=float(longitudes[i]),
            )

            actual_valid = True
            accepted += 1

            if not np.isfinite(value):
                raise AssertionError(
                    "Non-finite repository result."
                )

        except GeoidCoverageError as exc:
            if "Missing neighboring grid values" not in str(exc):
                raise

            actual_valid = False
            rejected += 1

        if actual_valid != predicted_valid[i]:
            mismatches += 1

    print()
    print("Actual repository verification")
    print(f"Accepted: {accepted:,}")
    print(f"Rejected: {rejected:,}")
    print(f"Prediction mismatches: {mismatches:,}")

    assert mismatches == 0


def verify_valid_values(
    repository,
    values,
    transform,
    valid_cells,
):
    section("Interpolation accuracy at valid internal nodes")

    rows, columns = np.where(valid_cells)

    inside = (rows > 0) & (columns > 0)

    rows = rows[inside]
    columns = columns[inside]

    latitudes, longitudes = to_coordinates(
        transform, columns, rows
    )

    actual_c, actual_r = to_grid(
        ~transform, latitudes, longitudes
    )

    selected_c, selected_r = select_cells(
        snap_integer(actual_c),
        snap_integer(actual_r),
        values.shape[1],
        values.shape[0],
    )

    accepted = valid_cells[selected_r, selected_c]

    rows = rows[accepted]
    columns = columns[accepted]

    latitudes = latitudes[accepted]
    longitudes = longitudes[accepted]

    max_error = 0.0

    for offset in range(0, rows.size, BATCH_SIZE):
        end = offset + BATCH_SIZE

        expected = values[
            rows[offset:end],
            columns[offset:end],
        ].astype(np.float64)

        actual = repository.get_geoid_heights(
            latitudes[offset:end],
            longitudes[offset:end],
        )

        error = np.max(np.abs(actual - expected))

        max_error = max(max_error, float(error))

    print(f"Accepted nodes tested: {rows.size:,}")
    print(f"Maximum error: {max_error:.12e} m")

    assert rows.size > 0
    assert max_error <= ATOL


def verify_yokohama(
    repository,
    transform,
    valid_cells,
):
    section("Yokohama target area")

    latitudes = np.linspace(35.440, 35.470, 101)
    longitudes = np.linspace(139.620, 139.660, 101)

    lon_grid, lat_grid = np.meshgrid(
        longitudes, latitudes
    )

    latitudes = lat_grid.ravel()
    longitudes = lon_grid.ravel()

    columns, rows = to_grid(
        ~transform, latitudes, longitudes
    )

    height = valid_cells.shape[0] + 1
    width = valid_cells.shape[1] + 1

    c0, r0 = select_cells(
        columns, rows, width, height
    )

    c1, r1 = select_cells(
        snap_integer(columns),
        snap_integer(rows),
        width,
        height,
    )

    before = valid_cells[r0, c0]
    after = valid_cells[r1, c1]

    values = repository.get_geoid_heights(
        latitudes, longitudes
    )

    print(f"Points: {values.size:,}")
    print(f"Valid before correction: {before.sum():,}")
    print(f"Valid after correction: {after.sum():,}")

    print(
        "Validity changes: "
        f"{np.count_nonzero(before != after):,}"
    )

    print(f"Minimum geoid height: {values.min():.12f} m")
    print(f"Maximum geoid height: {values.max():.12f} m")

    assert before.all()
    assert after.all()
    assert np.isfinite(values).all()


def main():
    started = perf_counter()

    settings = get_settings()

    repository = GeoidRepository(
        grid_path=settings.geoid_grid_path,
        metadata_path=settings.geoid_metadata_path,
    )

    repository.load()

    values, valid_cells, transform = load_grid(
        settings
    )

    section("Dataset initialization")

    print(f"Dataset: {repository.info.dataset}")
    print(f"Grid shape: {values.shape}")
    print(f"Valid cells: {valid_cells.sum():,}")
    print(f"Tolerance: {TOLERANCE:.1e}")

    results = []

    # Vertical boundaries separating valid and invalid cells.
    r, c = np.where(
        valid_cells[:, :-1] != valid_cells[:, 1:]
    )

    vertical_u = c + 1.0
    vertical_v = r + 0.5

    vertical = evaluate(
        "Exact vertical boundaries",
        vertical_u,
        vertical_v,
        transform,
        valid_cells,
    )

    verify_repository(repository, vertical)
    results.append(vertical)

    # Horizontal boundaries separating valid and invalid cells.
    r, c = np.where(
        valid_cells[:-1, :] != valid_cells[1:, :]
    )

    horizontal_u = c + 0.5
    horizontal_v = r + 1.0

    horizontal = evaluate(
        "Exact horizontal boundaries",
        horizontal_u,
        horizontal_v,
        transform,
        valid_cells,
    )

    verify_repository(repository, horizontal)
    results.append(horizontal)

    # Internal nodes adjacent to both valid and invalid cells.
    adjacent_count = (
        valid_cells[:-1, :-1].astype(np.uint8)
        + valid_cells[:-1, 1:].astype(np.uint8)
        + valid_cells[1:, :-1].astype(np.uint8)
        + valid_cells[1:, 1:].astype(np.uint8)
    )

    r, c = np.where(
        (adjacent_count > 0)
        & (adjacent_count < 4)
    )

    nodes = evaluate(
        "Exact internal nodes near NoData",
        c + 1.0,
        r + 1.0,
        transform,
        valid_cells,
    )

    verify_repository(repository, nodes)
    results.append(nodes)

    # Points clearly separated from the exact boundary.
    offset_results = []

    for sign in (-1, 1):
        offset_results.append(
            evaluate(
                f"Vertical offset: {sign * EPSILON:+.1e}",
                vertical_u + sign * EPSILON,
                vertical_v,
                transform,
                valid_cells,
            )
        )

        offset_results.append(
            evaluate(
                f"Horizontal offset: {sign * EPSILON:+.1e}",
                horizontal_u,
                horizontal_v + sign * EPSILON,
                transform,
                valid_cells,
            )
        )

    verify_valid_values(
        repository,
        values,
        transform,
        valid_cells,
    )

    verify_yokohama(
        repository,
        transform,
        valid_cells,
    )

    section("Internal boundary summary")

    keys = (
        "points",
        "cell_mismatches",
        "false_accepts",
        "false_rejects",
        "corrected_cell_mismatches",
        "corrected_false_accepts",
        "corrected_false_rejects",
    )

    totals = {
        key: sum(result[key] for result in results)
        for key in keys
    }

    for key, value in totals.items():
        print(f"{key}: {value:,}")

    section("Offset verification summary")

    for key in keys:
        total = sum(
            result[key] for result in offset_results
        )

        print(f"{key}: {total:,}")

    section("Correction assessment")

    before = (
        totals["false_accepts"]
        + totals["false_rejects"]
    )

    after = (
        totals["corrected_false_accepts"]
        + totals["corrected_false_rejects"]
    )

    print(f"Validity mismatches before: {before:,}")
    print(f"Validity mismatches after: {after:,}")

    if before > 0 and after == 0:
        print("Correction candidate: EFFECTIVE")

    elif before == 0:
        print("No validity mismatch reproduced.")

    else:
        print("Correction candidate: NEEDS REVIEW")

    print(f"Elapsed: {perf_counter() - started:.6f} s")
    print("Internal boundary inspection COMPLETED.")


if __name__ == "__main__":
    main()