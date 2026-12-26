"""Generate verified GSIGEO2011 dataset metadata."""

import json
import os
import sys
import tempfile

from datetime import datetime, timezone

import numpy as np
import pyproj
import rasterio

from config import (
    ROOT_DIR,
    GRID_PATH,
    METADATA_PATH,
    DATASET_NAME,
    DATASET_VERSION,
    SOURCE_FILENAME,
    PROVIDER,
    DISTRIBUTOR,
    DOWNLOAD_URL,
    SOURCE_URL,
    README_URL,
    LICENSE,
    LICENSE_URL,
    GSI_APPROVAL_NUMBER,
    SOURCE_CRS,
    HORIZONTAL_CRS,
    VERTICAL_CRS,
    COMPOUND_CRS,
    ELLIPSOID,
    MODEL_STANDARD_DEVIATION_M,
    REFERENCE_TOLERANCE_M,
    ROUNDTRIP_TOLERANCE_M,
    TARGET_SOUTH,
    TARGET_NORTH,
    TARGET_WEST,
    TARGET_EAST,
)

from verify_geoid import verify_geoid

from inspect_geoid import (
    GeoidInspector,
    validate_reference_points,
    inspect_target_area,
    validate_height_roundtrip,
    inspect_yokohama_examples,
    INTERPOLATION_TOLERANCE_M,
)


def build_metadata() -> dict:
    """Build metadata from verified local data."""

    verification = verify_geoid(GRID_PATH)

    inspector = GeoidInspector()

    references = validate_reference_points(
        inspector
    )

    target_area = inspect_target_area(
        inspector
    )

    if not references["passed"]:
        raise ValueError(
            "Reference validation failed."
        )

    if not target_area["passed"]:
        raise ValueError(
            "Target area validation failed."
        )

    roundtrip = validate_height_roundtrip(
        inspector
    )

    if not roundtrip["passed"]:
        raise ValueError(
            "Roundtrip validation failed."
        )

    if pyproj.network.is_network_enabled():
        raise ValueError(
            "PROJ network must be disabled."
        )

    examples = inspect_yokohama_examples(
        inspector
    )

    return {
        "schema_version": 1,

        "generated_at_utc": datetime.now(
            timezone.utc
        ).isoformat(),

        "dataset": {
            "name": DATASET_NAME,
            "version": DATASET_VERSION,
            "source_filename": SOURCE_FILENAME,
            "provider": PROVIDER,
            "distributor": DISTRIBUTOR,
            "download_url": DOWNLOAD_URL,
            "source_url": SOURCE_URL,
            "documentation_url": README_URL,
        },

        "license": {
            "identifier": LICENSE,
            "url": LICENSE_URL,
            "gsi_approval_number": (
                GSI_APPROVAL_NUMBER
            ),
            "attribution": (
                "Derived from work by the "
                "Geospatial Information Authority "
                "of Japan. CC-BY 4.0. "
                "Distributed by OSGeo PROJ-data."
            ),
        },

        "file": {
            "filename": GRID_PATH.name,
            "relative_path": str(
                GRID_PATH.relative_to(ROOT_DIR)
            ),
            **verification["integrity"],
        },

        "coordinate_reference_systems": {
            "ellipsoid": ELLIPSOID,
            "geographic_3d": SOURCE_CRS,
            "geographic_2d": HORIZONTAL_CRS,
            "vertical": VERTICAL_CRS,
            "compound": COMPOUND_CRS,
        },

        "height_conversion": {
            "geoid_height_symbol": "N",
            "ellipsoid_height_symbol": "h",
            "orthometric_height_symbol": "H",
            "ellipsoid_to_orthometric": "H = h - N",
            "orthometric_to_ellipsoid": "h = H + N",
            "unit": "metre",
            "interpolation": "bilinear",
            "pixel_registration": "point",
            "missing_neighbor_policy": "reject",
        },

        "model_accuracy": {
            "reported_standard_deviation_m": (
                MODEL_STANDARD_DEVIATION_M
            ),
            "description": (
                "Reported standard deviation at "
                "GNSS/leveling sites. Numerical "
                "validation errors are not absolute "
                "survey accuracy."
            ),
        },

        "grid": verification["grid"],

        "target_area": {
            "name": "Yokohama",
            "south": TARGET_SOUTH,
            "north": TARGET_NORTH,
            "west": TARGET_WEST,
            "east": TARGET_EAST,
        },

        "validation": {
            "passed": True,
            "reference_tolerance_m": (
                REFERENCE_TOLERANCE_M
            ),
            "interpolation_tolerance_m": (
                INTERPOLATION_TOLERANCE_M
            ),
            "roundtrip_tolerance_m": (
                ROUNDTRIP_TOLERANCE_M
            ),
            "reference_validation": references,
            "target_area_validation": target_area,
            "roundtrip_validation": roundtrip,
            "yokohama_examples": examples,
            "network_enabled": False,
        },

        "software": {
            "python": sys.version.split()[0],
            "numpy": np.__version__,
            "pyproj": pyproj.__version__,
            "proj": pyproj.proj_version_str,
            "rasterio": rasterio.__version__,
            "gdal": rasterio.__gdal_version__,
        },

        "limitations": [
            (
                "Validation is based on finite "
                "reference and target-area samples."
            ),
            (
                "Numerical agreement does not imply "
                "equivalent real-world survey accuracy."
            ),
            (
                "The grid uses JGD2011 geographic "
                "coordinates and the GSIGEO2011 model."
            ),
            (
                "Compatibility with other vertical "
                "datums must be assessed separately."
            ),
            (
                "Ground elevation and observer height "
                "above ground are not provided."
            ),
        ],
    }


def save_metadata(metadata: dict) -> None:
    """Save metadata using atomic replacement."""

    METADATA_PATH.parent.mkdir(
        parents=True,
        exist_ok=True,
    )

    temporary_path = None

    try:

        with tempfile.NamedTemporaryFile(
            mode="w",
            encoding="utf-8",
            prefix="geoid.",
            suffix=".json.tmp",
            dir=METADATA_PATH.parent,
            delete=False,
        ) as file:

            temporary_path = file.name

            json.dump(
                metadata,
                file,
                indent=2,
                ensure_ascii=False,
                allow_nan=False,
            )

            file.write("\n")

        os.replace(
            temporary_path,
            METADATA_PATH,
        )

    finally:

        if (
            temporary_path is not None
            and os.path.exists(temporary_path)
        ):
            os.unlink(temporary_path)


def main() -> int:

    try:

        metadata = build_metadata()

        save_metadata(metadata)

        print("Metadata generation: PASS")
        print(f"Saved: {METADATA_PATH}")

        print(
            "Size:",
            METADATA_PATH.stat().st_size,
            "bytes",
        )

        print(
            "Reference points:",
            metadata["validation"]
            ["reference_validation"]
            ["proj_statistics"]["count"],
        )

        print(
            "Target area valid points:",
            metadata["validation"]
            ["target_area_validation"]
            ["valid_points"],
        )

        print(
            "Roundtrip cases:",
            metadata["validation"]
            ["roundtrip_validation"]
            ["statistics"]["count"],
        )

        return 0

    except Exception as error:

        print(
            f"Metadata generation failed: {error}",
            file=sys.stderr,
        )

        return 1


if __name__ == "__main__":
    sys.exit(main())