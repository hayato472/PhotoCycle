"""Lightweight framing objective evaluation.

Preserves the existing framing formula,
rounding correction and validation.
"""

from dataclasses import dataclass
import math

from src.algorithm.composition.camera_framing import (
    DEFAULT_ASPECT_RATIO,
    DEFAULT_MARGIN_RATIO,
    FramingBounds,
    _as_bounds,
    _half_extent_to_fov,
    combine_framing_bounds,
    contains_bounds,
)

from src.utils.numeric_validation import (
    validate_real_scalar,
)


@dataclass(frozen=True, slots=True)
class FramingObjective:

    combined_bounds: FramingBounds

    minimum_horizontal_half_extent: float
    minimum_vertical_half_extent: float

    recommended_horizontal_half_extent: float
    recommended_vertical_half_extent: float

    @property
    def objective(self) -> float:

        return self.minimum_vertical_half_extent


def calculate_framing_objective(
    landmark_bounds,
    celestial_bounds,
    *,
    aspect_ratio: float = DEFAULT_ASPECT_RATIO,
    margin_ratio: float = DEFAULT_MARGIN_RATIO,
) -> FramingObjective:

    aspect_ratio = validate_real_scalar(
        aspect_ratio,
        "aspect_ratio",
    )

    margin_ratio = validate_real_scalar(
        margin_ratio,
        "margin_ratio",
    )

    if aspect_ratio <= 0.0:

        raise ValueError(
            "aspect_ratio must be positive"
        )

    if margin_ratio < 0.0:

        raise ValueError(
            "margin_ratio must be non-negative"
        )

    landmark = _as_bounds(
        landmark_bounds
    )

    celestial = _as_bounds(
        celestial_bounds
    )

    combined = combine_framing_bounds(
        landmark,
        celestial,
    )

    required_horizontal = max(
        abs(combined.min_x),
        abs(combined.max_x),
    )

    required_vertical = max(
        abs(combined.min_y),
        abs(combined.max_y),
    )

    minimum_vertical = max(
        required_vertical,
        required_horizontal / aspect_ratio,
    )

    minimum_horizontal = (
        minimum_vertical * aspect_ratio
    )

    if (
        not math.isfinite(minimum_horizontal)
        or not math.isfinite(minimum_vertical)
        or minimum_horizontal <= 0.0
        or minimum_vertical <= 0.0
    ):

        raise ValueError(
            "Invalid minimum framing extents"
        )

    for _ in range(8):

        if contains_bounds(
            combined,
            minimum_horizontal,
            minimum_vertical,
        ):

            break

        minimum_vertical = math.nextafter(
            minimum_vertical,
            math.inf,
        )

        minimum_horizontal = (
            minimum_vertical * aspect_ratio
        )

    else:

        raise ArithmeticError(
            "Minimum framing containment failed"
        )

    recommended_vertical = (
        minimum_vertical
        * (1.0 + margin_ratio)
    )

    recommended_horizontal = (
        recommended_vertical
        * aspect_ratio
    )

    if (
        not math.isfinite(recommended_horizontal)
        or not math.isfinite(recommended_vertical)
    ):

        raise ValueError(
            "Invalid recommended framing extents"
        )

    framing_verified = (
        contains_bounds(
            landmark,
            recommended_horizontal,
            recommended_vertical,
        )
        and contains_bounds(
            celestial,
            recommended_horizontal,
            recommended_vertical,
        )
    )

    if not framing_verified:

        raise ArithmeticError(
            "Recommended framing containment failed"
        )

    # Preserve the original FOV validity checks.
    # Do not retain the calculated angles.

    _half_extent_to_fov(
        minimum_horizontal
    )

    _half_extent_to_fov(
        minimum_vertical
    )

    _half_extent_to_fov(
        recommended_horizontal
    )

    _half_extent_to_fov(
        recommended_vertical
    )

    return FramingObjective(
        combined_bounds=combined,

        minimum_horizontal_half_extent=(
            minimum_horizontal
        ),

        minimum_vertical_half_extent=(
            minimum_vertical
        ),

        recommended_horizontal_half_extent=(
            recommended_horizontal
        ),

        recommended_vertical_half_extent=(
            recommended_vertical
        ),
    )
