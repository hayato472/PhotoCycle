"""Validate the GSIGEO2011 geoid grid."""

import hashlib
import json
import math
import sys
from pathlib import Path

import numpy as np
import rasterio
from pyproj import CRS

from config import (
    GRID_PATH,
    EXPECTED_SIZE_BYTES,
    EXPECTED_SHA256,
    HORIZONTAL_CRS,
    SOURCE_CRS,
    LATITUDE_RESOLUTION_DEG,
    LONGITUDE_RESOLUTION_DEG,
    TARGET_SOUTH,
    TARGET_NORTH,
    TARGET_WEST,
    TARGET_EAST,
)


def calculate_sha256(path: Path) -> str:
    """Calculate the SHA-256 checksum of a file."""

    digest = hashlib.sha256()

    with path.open("rb") as file:
        while chunk := file.read(1024 * 1024):
            digest.update(chunk)

    return digest.hexdigest()


def verify_integrity(path: Path) -> dict:
    """Verify file size and SHA-256 checksum."""

    if not path.is_file():
        raise FileNotFoundError(
            f"Geoid grid not found: {path}"
        )

    size_bytes = path.stat().st_size

    if size_bytes != EXPECTED_SIZE_BYTES:
        raise ValueError(
            f"Unexpected file size: {size_bytes}. "
            f"Expected: {EXPECTED_SIZE_BYTES}"
        )

    sha256 = calculate_sha256(path)

    if sha256 != EXPECTED_SHA256:
        raise ValueError(
            f"SHA-256 mismatch: {sha256}"
        )

    return {
        "size_bytes": size_bytes,
        "sha256": sha256,
    }


def inspect_grid(path: Path) -> dict:
    """Inspect and validate GeoTIFF structure."""

    with rasterio.open(path) as dataset:

        if dataset.driver != "GTiff":
            raise ValueError(
                f"Unexpected driver: {dataset.driver}"
            )

        if dataset.count != 1:
            raise ValueError(
                f"Unexpected band count: {dataset.count}"
            )

        if dataset.crs is None:
            raise ValueError(
                "Grid CRS is missing."
            )

        actual_crs = CRS.from_user_input(
            dataset.crs
        )

        expected_crs = CRS.from_user_input(
            HORIZONTAL_CRS
        )

        source_crs = CRS.from_user_input(
            SOURCE_CRS
        )

        valid_crs = (
            actual_crs.equals(
                expected_crs,
                ignore_axis_order=True,
            )
            or actual_crs.equals(
                source_crs,
                ignore_axis_order=True,
            )
        )

        if not valid_crs:
            raise ValueError(
                f"Unexpected CRS: {actual_crs}"
            )

        if not actual_crs.is_geographic:
            raise ValueError(
                "Grid CRS must be geographic."
            )

        if dataset.width < 2 or dataset.height < 2:
            raise ValueError(
                "Grid dimensions are too small."
            )

        resolution_x, resolution_y = dataset.res

        if not math.isclose(
            resolution_x,
            LONGITUDE_RESOLUTION_DEG,
            rel_tol=0.0,
            abs_tol=1e-8,
        ):
            raise ValueError(
                f"Unexpected longitude resolution: "
                f"{resolution_x}"
            )

        if not math.isclose(
            resolution_y,
            LATITUDE_RESOLUTION_DEG,
            rel_tol=0.0,
            abs_tol=1e-8,
        ):
            raise ValueError(
                f"Unexpected latitude resolution: "
                f"{resolution_y}"
            )

        bounds = dataset.bounds

        target_inside_bounds = (
            bounds.left <= TARGET_WEST
            and bounds.right >= TARGET_EAST
            and bounds.bottom <= TARGET_SOUTH
            and bounds.top >= TARGET_NORTH
        )

        if not target_inside_bounds:
            raise ValueError(
                "PhotoCycle target area is outside "
                "the grid bounds."
            )

        values = dataset.read(
            1,
            masked=True,
        )

        valid_values = values.compressed()

        if valid_values.size == 0:
            raise ValueError(
                "Grid contains no valid values."
            )

        if not np.isfinite(valid_values).all():
            raise ValueError(
                "Grid contains non-finite valid values."
            )

        valid_count = int(valid_values.size)
        total_count = int(values.size)

        return {
            "driver": dataset.driver,
            "crs": dataset.crs.to_string(),
            "width": dataset.width,
            "height": dataset.height,
            "band_count": dataset.count,
            "dtype": dataset.dtypes[0],
            "nodata": dataset.nodata,
            "resolution_deg": {
                "longitude": resolution_x,
                "latitude": resolution_y,
            },
            "bounds": {
                "west": bounds.left,
                "south": bounds.bottom,
                "east": bounds.right,
                "north": bounds.top,
            },
            "statistics": {
                "total_cells": total_count,
                "valid_cells": valid_count,
                "invalid_cells": (
                    total_count - valid_count
                ),
                "valid_ratio": (
                    valid_count / total_count
                ),
                "minimum_m": float(
                    valid_values.min()
                ),
                "maximum_m": float(
                    valid_values.max()
                ),
                "mean_m": float(
                    valid_values.mean(
                        dtype=np.float64
                    )
                ),
            },
            "target_inside_bounds": (
                target_inside_bounds
            ),
            "metadata": dataset.tags(),
            "band_metadata": dataset.tags(1),
            "band_description": (
                dataset.descriptions[0]
            ),
            "band_unit": dataset.units[0],
        }


def verify_geoid(
    path: Path = GRID_PATH,
) -> dict:
    """Perform all grid validation checks."""

    path = Path(path)

    integrity = verify_integrity(path)
    grid = inspect_grid(path)

    return {
        "status": "verified",
        "filename": path.name,
        "integrity": integrity,
        "grid": grid,
    }


def main() -> int:

    try:
        result = verify_geoid()

        print(
            json.dumps(
                result,
                indent=2,
                ensure_ascii=False,
            )
        )

        print("\nGeoid verification: PASS")

        return 0

    except Exception as error:

        print(
            f"Geoid verification: FAIL\n{error}",
            file=sys.stderr,
        )

        return 1


if __name__ == "__main__":
    sys.exit(main())