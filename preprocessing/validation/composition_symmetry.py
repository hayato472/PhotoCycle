from dataclasses import dataclass
from types import SimpleNamespace
import math

import numpy as np

from shapely.affinity import scale

from verify_silhouette_convergence import (
    create_disk,
)

from src.algorithm.composition.celestial_projection import (
    project_celestial_disk,
)

from src.algorithm.scoring.composition_score import (
    calculate_composition_score,
)


SYMMETRY_TOLERANCE = 1e-9

DEFAULT_BOUNDARY_COUNT = 2048

SCORE_FIELDS = (
    "score",
    "proximity_score",
    "size_score",
    "overlap_score",
    "opening_fill_score",
    "opening_clearance_score",
    "near_score",
    "partial_overlap_score",
    "opening_score",
    "partial_opening_score",
    "scenic_score",
)


@dataclass(frozen=True, slots=True)
class SymmetryResult:

    position_name: str

    original_score: float
    reflected_score: float

    score_error: float
    maximum_component_error: float

    component_errors: dict[str, float]

    original_type: str
    reflected_type: str
    expected_reflected_type: str

    classification_consistent: bool

    landmark_area_error: float
    celestial_area_error: float

    passed: bool


def reflect_geometry(geometry):

    reflected = scale(
        geometry,
        xfact=-1.0,
        yfact=1.0,
        origin=(0.0, 0.0),
    )

    if (
        reflected.is_empty
        or not reflected.is_valid
        or reflected.area <= 0.0
    ):
        raise ValueError(
            "Invalid reflected geometry"
        )

    return reflected


def reflect_silhouette(silhouette):

    geometry = reflect_geometry(
        silhouette.geometry
    )

    return SimpleNamespace(
        geometry=geometry,
        bounds=geometry.bounds,
        area=geometry.area,
    )


def reflect_celestial_projection(projection):

    geometry = reflect_geometry(
        projection.geometry
    )

    center = np.asarray(
        projection.center,
        dtype=np.float64,
    ).copy()

    center[0] *= -1.0

    boundary = np.asarray(
        projection.boundary,
        dtype=np.float64,
    ).copy()

    boundary[:, 0] *= -1.0

    center.setflags(write=False)
    boundary.setflags(write=False)

    return SimpleNamespace(
        geometry=geometry,
        center=center,
        boundary=boundary,
        area=geometry.area,
        bounds=geometry.bounds,
        boundary_count=projection.boundary_count,
        angular_diameter_deg=(
            projection.angular_diameter_deg
        ),
        minimum_forward_depth=(
            projection.minimum_forward_depth
        ),
        approximate=True,
    )


def expected_reflected_type(original_type):

    return {
        "left": "right",
        "right": "left",
    }.get(
        original_type,
        original_type,
    )


def relative_area_error(first, second):

    return abs(first - second) / max(
        abs(first),
        abs(second),
    )


def evaluate_symmetry(
    silhouette,
    frame,
    position,
    diameter_deg,
    boundary_count=DEFAULT_BOUNDARY_COUNT,
    tolerance=SYMMETRY_TOLERANCE,
):

    if (
        not math.isfinite(tolerance)
        or tolerance <= 0.0
    ):
        raise ValueError(
            "Invalid tolerance"
        )

    disk = create_disk(
        frame,
        position.x,
        position.y,
        diameter_deg,
    )

    projection = project_celestial_disk(
        frame,
        disk,
        boundary_count=boundary_count,
    )

    reflected_landmark = (
        reflect_silhouette(silhouette)
    )

    reflected_celestial = (
        reflect_celestial_projection(
            projection
        )
    )

    original = calculate_composition_score(
        silhouette,
        projection,
    )

    reflected = calculate_composition_score(
        reflected_landmark,
        reflected_celestial,
    )

    component_errors = {}

    for field in SCORE_FIELDS:

        first_value = getattr(original, field)
        second_value = getattr(reflected, field)

        # Preserve the distinction between
        # unavailable values and numeric zero.
        if first_value is None and second_value is None:

            component_errors[field] = 0.0
            continue

        if first_value is None or second_value is None:

            component_errors[field] = math.inf

            print(
                "OPTIONAL VALUE MISMATCH:",
                field,
                "original:", first_value,
                "reflected:", second_value,
            )

            continue

        first = float(first_value)
        second = float(second_value)

        if not (
            math.isfinite(first)
            and math.isfinite(second)
        ):
            raise ValueError(
                f"Invalid score field: {field}"
            )

        component_errors[field] = abs(
            first - second
        )

    original_type = (
        original.composition_type.value
    )

    reflected_type = (
        reflected.composition_type.value
    )

    expected_type = (
        expected_reflected_type(
            original_type
        )
    )

    landmark_area_error = relative_area_error(
        silhouette.geometry.area,
        reflected_landmark.geometry.area,
    )

    celestial_area_error = relative_area_error(
        projection.geometry.area,
        reflected_celestial.geometry.area,
    )

    score_error = component_errors["score"]

    maximum_component_error = max(
        component_errors.values()
    )

    return SymmetryResult(
        position_name=position.name,

        original_score=float(original.score),
        reflected_score=float(reflected.score),

        score_error=score_error,

        maximum_component_error=(
            maximum_component_error
        ),

        component_errors=component_errors,

        original_type=original_type,
        reflected_type=reflected_type,

        expected_reflected_type=expected_type,

        classification_consistent=(
            reflected_type == expected_type
        ),

        landmark_area_error=landmark_area_error,
        celestial_area_error=celestial_area_error,

        passed=(
            maximum_component_error <= tolerance
            and landmark_area_error <= tolerance
            and celestial_area_error <= tolerance
        ),
    )