"""Inspect GSIGEO2011 interpolation and height conversion."""

import json
import math
import sys

import numpy as np
import rasterio

from pyproj import Transformer, network
from pyproj.enums import TransformDirection

from config import (
    GRID_PATH,
    REFERENCE_POINTS,
    REFERENCE_TOLERANCE_M,
    ROUNDTRIP_TOLERANCE_M,
    TARGET_SOUTH,
    TARGET_NORTH,
    TARGET_WEST,
    TARGET_EAST,
)

from verify_geoid import verify_geoid


TARGET_SAMPLE_COUNT = 41
INTERPOLATION_TOLERANCE_M = 0.001


class GeoidInspector:
    """Compare explicit PROJ and NumPy interpolation."""

    def __init__(self):

        verify_geoid(GRID_PATH)

        # Disable remote grid retrieval.
        network.set_network_enabled(False)

        # Explicitly select the local GSIGEO2011 grid.
        pipeline = (
            "+proj=pipeline "
            "+step +proj=unitconvert "
            "+xy_in=deg +xy_out=rad "
            "+step +proj=vgridshift "
            f"+grids={GRID_PATH.resolve()} "
            "+multiplier=-1 "
            "+step +proj=unitconvert "
            "+xy_in=rad +xy_out=deg"
        )

        self.transformer = Transformer.from_pipeline(
            pipeline
        )

        with rasterio.open(GRID_PATH) as dataset:

            self.values = dataset.read(
                1,
                masked=True,
            ).astype(np.float64)

            self.transform = dataset.transform
            self.inverse_transform = (
                ~dataset.transform
            )

            self.width = dataset.width
            self.height = dataset.height

            if (
                self.transform.b != 0
                or self.transform.d != 0
            ):
                raise ValueError(
                    "Rotated grids are not supported."
                )

    @staticmethod
    def validate_coordinates(
        latitude: float,
        longitude: float,
    ) -> None:

        if not math.isfinite(latitude):
            raise ValueError("Invalid latitude.")

        if not math.isfinite(longitude):
            raise ValueError("Invalid longitude.")

        if not -90 <= latitude <= 90:
            raise ValueError("Latitude out of range.")

        if not -180 <= longitude <= 180:
            raise ValueError("Longitude out of range.")

    def interpolate_numpy(
        self,
        latitude: float,
        longitude: float,
    ) -> float:

        self.validate_coordinates(
            latitude,
            longitude,
        )

        # Convert coordinates to pixel coordinates.
        column, row = self.inverse_transform * (
            longitude,
            latitude,
        )

        # Pixel centers correspond to grid points.
        column -= 0.5
        row -= 0.5

        if not (
            0 <= column <= self.width - 1
            and 0 <= row <= self.height - 1
        ):
            raise ValueError(
                "Coordinates outside grid."
            )

        column0 = min(
            math.floor(column),
            self.width - 2,
        )

        row0 = min(
            math.floor(row),
            self.height - 2,
        )

        column1 = column0 + 1
        row1 = row0 + 1

        u = column - column0
        v = row - row0

        corners = self.values[
            row0:row1 + 1,
            column0:column1 + 1,
        ]

        if np.ma.getmaskarray(corners).any():
            raise ValueError(
                "Missing neighboring grid values."
            )

        n00 = float(corners[0, 0])
        n10 = float(corners[0, 1])
        n01 = float(corners[1, 0])
        n11 = float(corners[1, 1])

        result = (
            (1 - u) * (1 - v) * n00
            + u * (1 - v) * n10
            + (1 - u) * v * n01
            + u * v * n11
        )

        if not math.isfinite(result):
            raise ValueError(
                "Non-finite interpolation result."
            )

        return result

    def ellipsoid_to_orthometric(
        self,
        latitude: float,
        longitude: float,
        ellipsoid_height_m: float,
    ) -> float:

        self.validate_coordinates(
            latitude,
            longitude,
        )

        if not math.isfinite(ellipsoid_height_m):
            raise ValueError("Invalid height.")

        # Reject missing grid neighborhoods.
        self.interpolate_numpy(
            latitude,
            longitude,
        )

        _, _, height = self.transformer.transform(
            longitude,
            latitude,
            ellipsoid_height_m,
            errcheck=True,
        )

        if not math.isfinite(height):
            raise ValueError(
                "Non-finite transformed height."
            )

        return float(height)

    def orthometric_to_ellipsoid(
        self,
        latitude: float,
        longitude: float,
        orthometric_height_m: float,
    ) -> float:

        self.validate_coordinates(
            latitude,
            longitude,
        )

        if not math.isfinite(orthometric_height_m):
            raise ValueError("Invalid height.")

        self.interpolate_numpy(
            latitude,
            longitude,
        )

        _, _, height = self.transformer.transform(
            longitude,
            latitude,
            orthometric_height_m,
            direction=TransformDirection.INVERSE,
            errcheck=True,
        )

        if not math.isfinite(height):
            raise ValueError(
                "Non-finite transformed height."
            )

        return float(height)

    def interpolate_proj(
        self,
        latitude: float,
        longitude: float,
    ) -> float:

        # H = h - N
        # When h = 0, N = -H.

        return -self.ellipsoid_to_orthometric(
            latitude,
            longitude,
            0.0,
        )


def calculate_error_statistics(
    errors: list[float],
) -> dict:

    values = np.asarray(
        errors,
        dtype=np.float64,
    )

    if values.size == 0:
        raise ValueError(
            "No error samples available."
        )

    return {
        "count": int(values.size),
        "max_absolute_error_m": float(
            np.max(np.abs(values))
        ),
        "mae_m": float(
            np.mean(np.abs(values))
        ),
        "rmse_m": float(
            np.sqrt(np.mean(values ** 2))
        ),
    }


def validate_reference_points(
    inspector: GeoidInspector,
) -> dict:

    results = []

    proj_errors = []
    numpy_errors = []
    interpolation_errors = []

    for latitude, longitude, reference in REFERENCE_POINTS:

        proj_value = inspector.interpolate_proj(
            latitude,
            longitude,
        )

        numpy_value = inspector.interpolate_numpy(
            latitude,
            longitude,
        )

        proj_error = proj_value - reference
        numpy_error = numpy_value - reference

        interpolation_error = (
            numpy_value - proj_value
        )

        proj_errors.append(proj_error)
        numpy_errors.append(numpy_error)

        interpolation_errors.append(
            interpolation_error
        )

        results.append({
            "latitude": latitude,
            "longitude": longitude,
            "reference_m": reference,
            "proj_m": proj_value,
            "numpy_m": numpy_value,
            "proj_error_mm": proj_error * 1000,
            "numpy_error_mm": numpy_error * 1000,
            "interpolation_difference_mm": (
                interpolation_error * 1000
            ),
        })

    proj_stats = calculate_error_statistics(
        proj_errors
    )

    numpy_stats = calculate_error_statistics(
        numpy_errors
    )

    interpolation_stats = (
        calculate_error_statistics(
            interpolation_errors
        )
    )

    passed = (
        proj_stats["max_absolute_error_m"]
        <= REFERENCE_TOLERANCE_M

        and numpy_stats["max_absolute_error_m"]
        <= REFERENCE_TOLERANCE_M

        and interpolation_stats[
            "max_absolute_error_m"
        ]
        <= INTERPOLATION_TOLERANCE_M
    )

    return {
        "passed": passed,
        "points": results,
        "proj_statistics": proj_stats,
        "numpy_statistics": numpy_stats,
        "interpolation_statistics": (
            interpolation_stats
        ),
    }


def inspect_target_area(
    inspector: GeoidInspector,
) -> dict:

    latitudes = np.linspace(
        TARGET_SOUTH,
        TARGET_NORTH,
        TARGET_SAMPLE_COUNT,
    )

    longitudes = np.linspace(
        TARGET_WEST,
        TARGET_EAST,
        TARGET_SAMPLE_COUNT,
    )

    geoid_heights = []
    interpolation_errors = []

    invalid_points = []

    for latitude in latitudes:

        for longitude in longitudes:

            latitude = float(latitude)
            longitude = float(longitude)

            try:

                numpy_value = (
                    inspector.interpolate_numpy(
                        latitude,
                        longitude,
                    )
                )

            except ValueError as error:

                invalid_points.append({
                    "latitude": latitude,
                    "longitude": longitude,
                    "reason": str(error),
                })

                continue

            proj_value = inspector.interpolate_proj(
                latitude,
                longitude,
            )

            geoid_heights.append(proj_value)

            interpolation_errors.append(
                numpy_value - proj_value
            )

    total_points = (
        TARGET_SAMPLE_COUNT ** 2
    )

    valid_points = len(geoid_heights)

    statistics = None
    interpolation_statistics = None

    if valid_points:

        statistics = {
            "minimum_m": min(geoid_heights),
            "maximum_m": max(geoid_heights),
            "mean_m": float(
                np.mean(geoid_heights)
            ),
            "range_m": (
                max(geoid_heights)
                - min(geoid_heights)
            ),
        }

        interpolation_statistics = (
            calculate_error_statistics(
                interpolation_errors
            )
        )

    passed = (
        valid_points == total_points

        and interpolation_statistics is not None

        and interpolation_statistics[
            "max_absolute_error_m"
        ]
        <= INTERPOLATION_TOLERANCE_M
    )

    return {
        "passed": passed,
        "sample_count": total_points,
        "valid_points": valid_points,
        "invalid_points": len(invalid_points),
        "valid_ratio": (
            valid_points / total_points
        ),
        "geoid_statistics": statistics,
        "interpolation_statistics": (
            interpolation_statistics
        ),
        "invalid_point_examples": (
            invalid_points[:10]
        ),
    }


def validate_height_roundtrip(
    inspector: GeoidInspector,
) -> dict:

    locations = (
        (35.4549, 139.6314),
        (35.4550, 139.6350),
        (35.4400, 139.6200),
        (35.4700, 139.6600),
    )

    heights = (
        -10.0,
        0.0,
        1.7,
        10.0,
        50.0,
        100.0,
        300.0,
        1000.0,
    )

    errors = []
    formula_errors = []

    for latitude, longitude in locations:

        geoid_height = inspector.interpolate_numpy(
            latitude,
            longitude,
        )

        for original_height in heights:

            orthometric_height = (
                inspector.ellipsoid_to_orthometric(
                    latitude,
                    longitude,
                    original_height,
                )
            )

            restored_height = (
                inspector.orthometric_to_ellipsoid(
                    latitude,
                    longitude,
                    orthometric_height,
                )
            )

            errors.append(
                restored_height - original_height
            )

            expected_height = (
                original_height - geoid_height
            )

            formula_errors.append(
                orthometric_height
                - expected_height
            )

    statistics = calculate_error_statistics(
        errors
    )

    formula_statistics = (
        calculate_error_statistics(
            formula_errors
        )
    )

    passed = (
        statistics["max_absolute_error_m"]
        <= ROUNDTRIP_TOLERANCE_M

        and formula_statistics[
            "max_absolute_error_m"
        ]
        <= INTERPOLATION_TOLERANCE_M
    )

    return {
        "passed": passed,
        "location_count": len(locations),
        "height_count": len(heights),
        "statistics": statistics,
        "formula_statistics": formula_statistics,
    }


def inspect_yokohama_examples(
    inspector: GeoidInspector,
) -> list[dict]:

    locations = (
        (
            "Landmark Tower reference",
            35.4549,
            139.6314,
        ),
        (
            "Local coordinate origin",
            35.4550,
            139.6350,
        ),
        (
            "Target southwest",
            TARGET_SOUTH,
            TARGET_WEST,
        ),
        (
            "Target northeast",
            TARGET_NORTH,
            TARGET_EAST,
        ),
    )

    results = []

    for name, latitude, longitude in locations:

        geoid_height = inspector.interpolate_proj(
            latitude,
            longitude,
        )

        orthometric_height = 10.0

        ellipsoid_height = (
            inspector.orthometric_to_ellipsoid(
                latitude,
                longitude,
                orthometric_height,
            )
        )

        results.append({
            "name": name,
            "latitude": latitude,
            "longitude": longitude,
            "geoid_height_m": geoid_height,
            "example_orthometric_height_m": (
                orthometric_height
            ),
            "example_ellipsoid_height_m": (
                ellipsoid_height
            ),
        })

    return results


def main() -> int:

    try:

        inspector = GeoidInspector()

        references = validate_reference_points(
            inspector
        )

        target_area = inspect_target_area(
            inspector
        )

        # Print coverage results before other tests.
        print("Target area inspection:")

        print(json.dumps(
            target_area,
            indent=2,
            ensure_ascii=False,
            allow_nan=False,
        ))

        if not target_area["passed"]:
            raise ValueError(
                "Target area validation failed."
            )

        roundtrip = validate_height_roundtrip(
            inspector
        )

        examples = inspect_yokohama_examples(
            inspector
        )

        passed = (
            references["passed"]
            and target_area["passed"]
            and roundtrip["passed"]
            and not network.is_network_enabled()
        )

        result = {
            "passed": passed,
            "grid_path": str(GRID_PATH),
            "network_enabled": (
                network.is_network_enabled()
            ),
            "pipeline": (
                inspector.transformer.definition
            ),
            "reference_validation": references,
            "target_area_validation": target_area,
            "roundtrip_validation": roundtrip,
            "yokohama_examples": examples,
        }

        print(json.dumps(
            result,
            indent=2,
            ensure_ascii=False,
            allow_nan=False,
        ))

        if passed:

            print("\nGeoid inspection: PASS")

            return 0

        print("\nGeoid inspection: FAIL")

        return 1

    except Exception as error:

        print(
            f"Geoid inspection failed: {error}",
            file=sys.stderr,
        )

        return 1


if __name__ == "__main__":
    sys.exit(main())