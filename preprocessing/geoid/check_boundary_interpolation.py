"""Inspect boundary interpolation using a synthetic geoid grid."""

import sys
from pathlib import Path

import numpy as np
import rasterio


ROOT_DIR = Path(__file__).resolve().parents[2]

sys.path.insert(
    0,
    str(ROOT_DIR / "backend"),
)

from src.model.vertical_datum import GeoidInfo

from src.repository.geoid_repository import (
    GeoidRepository,
    GeoidCoverageError,
)


GRID_PATH = (
    ROOT_DIR
    / "data"
    / "raw"
    / "geoid"
    / "jp_gsi_gsigeo2011.tif"
)

METADATA_PATH = (
    ROOT_DIR
    / "data"
    / "metadata"
    / "geoid.json"
)

CANDIDATE_TOLERANCE = 1e-11


def create_synthetic_repository():

    repository = GeoidRepository(
        grid_path=GRID_PATH,
        metadata_path=METADATA_PATH,
    )

    repository.load()

    with rasterio.open(GRID_PATH) as dataset:

        transform = dataset.transform
        width = dataset.width
        height = dataset.height

    # A planar function with known analytical values.
    #
    # N(u, v) = 20 + u / 64 + v / 128
    #
    # Binary-exact coefficients avoid unnecessary
    # float32 rounding errors in the synthetic grid.

    columns = np.arange(
        width,
        dtype=np.float64,
    )

    rows = np.arange(
        height,
        dtype=np.float64,
    )

    values = (
        20.0
        + columns[None, :] / 64.0
        + rows[:, None] / 128.0
    ).astype(np.float32)

    valid_mask = np.ones(
        values.shape,
        dtype=bool,
    )

    values.setflags(write=False)
    valid_mask.setflags(write=False)

    original_info = repository.info

    repository._values = values
    repository._valid_mask = valid_mask

    repository._info = GeoidInfo(
        dataset="Synthetic boundary grid",
        version="1.0",
        provider="PhotoCycle test",
        filename=original_info.filename,
        size_bytes=original_info.size_bytes,
        sha256=original_info.sha256,
        geographic_crs=original_info.geographic_crs,
        vertical_crs=original_info.vertical_crs,
        compound_crs=original_info.compound_crs,
        width=width,
        height=height,
        longitude_resolution_deg=transform.a,
        latitude_resolution_deg=abs(transform.e),
        west=original_info.west,
        south=original_info.south,
        east=original_info.east,
        north=original_info.north,
        nodata=original_info.nodata,
        valid_cells=width * height,
        reported_standard_deviation_m=0.0,
    )

    return repository, transform, width, height


def inspect_boundary(
    name,
    repository,
    transform,
    expected_u,
    expected_v,
):

    expected_u = np.asarray(
        expected_u,
        dtype=np.float64,
    )

    expected_v = np.asarray(
        expected_v,
        dtype=np.float64,
    )

    longitudes, latitudes = transform @ (
        expected_u + 0.5,
        expected_v + 0.5,
    )

    expected_values = (
        20.0
        + expected_u / 64.0
        + expected_v / 128.0
    )

    accepted = 0
    rejected = 0
    unexpected_errors = 0

    errors = []

    print(f"\n{name}")
    print("-" * 60)

    for latitude, longitude, expected in zip(
        latitudes,
        longitudes,
        expected_values,
        strict=True,
    ):

        try:

            actual = repository.get_geoid_height(
                latitude=float(latitude),
                longitude=float(longitude),
            )

            accepted += 1

            errors.append(
                abs(actual - expected)
            )

        except GeoidCoverageError:

            rejected += 1

        except Exception as exc:

            unexpected_errors += 1

            if unexpected_errors <= 3:
                print(
                    f"Unexpected error: "
                    f"{type(exc).__name__}: {exc}"
                )

    print(f"Points: {expected_u.size}")
    print(f"Accepted: {accepted}")
    print(f"Rejected: {rejected}")
    print(f"Unexpected errors: {unexpected_errors}")

    if errors:

        print(
            f"Maximum interpolation error: "
            f"{max(errors):.15e} m"
        )

    else:

        print(
            "Maximum interpolation error: N/A"
        )

    print("Batch interpolation:")

    try:

        actual_values = repository.get_geoid_heights(
            latitudes=latitudes,
            longitudes=longitudes,
        )

        maximum_error = np.max(
            np.abs(
                actual_values - expected_values
            )
        )

        print("  Status: ACCEPTED")

        print(
            f"  Maximum error: "
            f"{maximum_error:.15e} m"
        )

    except GeoidCoverageError as exc:

        print("  Status: REJECTED")
        print(f"  Message: {exc}")

    except Exception as exc:

        print("  Status: UNEXPECTED ERROR")

        print(
            f"  Message: "
            f"{type(exc).__name__}: {exc}"
        )

    return {
        "points": expected_u.size,
        "accepted": accepted,
        "rejected": rejected,
        "unexpected_errors": unexpected_errors,
        "maximum_error": (
            max(errors) if errors else 0.0
        ),
    }


def inspect_tolerance(
    transform,
    width,
    height,
):

    print("\n" + "=" * 60)
    print("Candidate tolerance simulation")
    print("=" * 60)

    columns, rows = np.meshgrid(
        np.arange(width, dtype=np.float64),
        np.arange(height, dtype=np.float64),
    )

    expected_u = columns.ravel()
    expected_v = rows.ravel()

    longitudes, latitudes = transform @ (
        expected_u + 0.5,
        expected_v + 0.5,
    )

    actual_u, actual_v = (~transform) @ (
        longitudes,
        latitudes,
    )

    actual_u -= 0.5
    actual_v -= 0.5

    tolerances = [
        0.0,
        1e-14,
        1e-13,
        1e-12,
        CANDIDATE_TOLERANCE,
        1e-10,
    ]

    for tolerance in tolerances:

        inside = (
            (actual_u >= -tolerance)
            & (actual_u <= width - 1 + tolerance)
            & (actual_v >= -tolerance)
            & (actual_v <= height - 1 + tolerance)
        )

        rejected = np.count_nonzero(~inside)

        print(
            f"Tolerance={tolerance:.1e} | "
            f"Rejected={rejected:,}"
        )

    corrected_u = np.clip(
        actual_u,
        0.0,
        width - 1,
    )

    corrected_v = np.clip(
        actual_v,
        0.0,
        height - 1,
    )

    expected_values = (
        20.0
        + expected_u / 64.0
        + expected_v / 128.0
    )

    corrected_values = (
        20.0
        + corrected_u / 64.0
        + corrected_v / 128.0
    )

    print(
        f"\nMaximum simulated interpolation error: "
        f"{np.max(np.abs(corrected_values - expected_values)):.15e} m"
    )

    print(
        f"Corrected columns: "
        f"{np.count_nonzero(corrected_u != actual_u):,}"
    )

    print(
        f"Corrected rows: "
        f"{np.count_nonzero(corrected_v != actual_v):,}"
    )


def main():

    print("=" * 60)
    print("Synthetic geoid boundary interpolation")
    print("=" * 60)

    (
        repository,
        transform,
        width,
        height,
    ) = create_synthetic_repository()

    print(f"Width: {width}")
    print(f"Height: {height}")
    print(f"Valid cells: {width * height:,}")

    print(
        f"Candidate tolerance: "
        f"{CANDIDATE_TOLERANCE:.1e}"
    )

    results = []

    cases = [
        (
            "Four corners",
            [0, width - 1, 0, width - 1],
            [0, 0, height - 1, height - 1],
        ),
        (
            "North boundary",
            np.arange(width),
            np.zeros(width),
        ),
        (
            "South boundary",
            np.arange(width),
            np.full(width, height - 1),
        ),
        (
            "West boundary",
            np.zeros(height),
            np.arange(height),
        ),
        (
            "East boundary",
            np.full(height, width - 1),
            np.arange(height),
        ),
    ]

    for name, expected_u, expected_v in cases:

        results.append(
            inspect_boundary(
                name,
                repository,
                transform,
                expected_u,
                expected_v,
            )
        )

    print("\n" + "=" * 60)
    print("Repository summary")
    print("=" * 60)

    for key in (
        "points",
        "accepted",
        "rejected",
        "unexpected_errors",
    ):

        total = sum(
            result[key]
            for result in results
        )

        print(f"{key}: {total:,}")

    print(
        f"Maximum interpolation error: "
        f"{max(r['maximum_error'] for r in results):.15e} m"
    )

    inspect_tolerance(
        transform,
        width,
        height,
    )

    print("\nInspection completed.")


if __name__ == "__main__":

    main()