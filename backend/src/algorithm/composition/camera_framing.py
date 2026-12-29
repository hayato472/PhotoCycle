"""Geometric camera framing without mesh simplification."""

from dataclasses import dataclass
import math

import numpy as np

from src.utils.numeric_validation import (
    validate_real_scalar,
    validate_real_array,
)


DEFAULT_ASPECT_RATIO = 4.0 / 3.0

DEFAULT_MARGIN_RATIO = 0.10


@dataclass(frozen=True, slots=True)
class FramingBounds:

    min_x: float
    min_y: float
    max_x: float
    max_y: float

    def __post_init__(self):

        for name in (
            "min_x",
            "min_y",
            "max_x",
            "max_y",
        ):

            value = validate_real_scalar(
                getattr(self, name),
                name,
            )

            object.__setattr__(
                self,
                name,
                value,
            )

        if (
            self.min_x > self.max_x
            or self.min_y > self.max_y
        ):

            raise ValueError(
                "Invalid framing bounds"
            )

    @property
    def bounds(self):

        return (
            self.min_x,
            self.min_y,
            self.max_x,
            self.max_y,
        )

    @property
    def width(self):

        return self.max_x - self.min_x

    @property
    def height(self):

        return self.max_y - self.min_y

    @property
    def center(self):

        return (
            self.min_x / 2.0 + self.max_x / 2.0,
            self.min_y / 2.0 + self.max_y / 2.0,
        )


@dataclass(frozen=True, slots=True)
class FramingResult:

    landmark_bounds: FramingBounds
    celestial_bounds: FramingBounds
    combined_bounds: FramingBounds

    aspect_ratio: float
    margin_ratio: float

    minimum_horizontal_half_extent: float
    minimum_vertical_half_extent: float

    recommended_horizontal_half_extent: float
    recommended_vertical_half_extent: float

    minimum_horizontal_fov_deg: float
    minimum_vertical_fov_deg: float

    recommended_horizontal_fov_deg: float
    recommended_vertical_fov_deg: float

    landmark_image_bounds: FramingBounds
    celestial_image_bounds: FramingBounds

    framing_verified: bool

    visibility_verified: bool = False


def _as_bounds(values) -> FramingBounds:

    if isinstance(values, FramingBounds):

        return values

    array = validate_real_array(
        values,
        "bounds",
    )

    if array.shape != (4,):

        raise ValueError(
            "Expected four bounds coordinates"
        )

    return FramingBounds(
        *map(float, array)
    )


def combine_framing_bounds(
    landmark_bounds,
    celestial_bounds,
) -> FramingBounds:

    landmark = _as_bounds(
        landmark_bounds
    )

    celestial = _as_bounds(
        celestial_bounds
    )

    return FramingBounds(
        min_x=min(
            landmark.min_x,
            celestial.min_x,
        ),
        min_y=min(
            landmark.min_y,
            celestial.min_y,
        ),
        max_x=max(
            landmark.max_x,
            celestial.max_x,
        ),
        max_y=max(
            landmark.max_y,
            celestial.max_y,
        ),
    )


def _half_extent_to_fov(
    half_extent: float,
) -> float:

    fov = math.degrees(
        2.0 * math.atan(half_extent)
    )

    if not 0.0 < fov < 180.0:

        raise ValueError(
            "Field of view cannot be represented"
        )

    return fov


def contains_bounds(
    bounds,
    horizontal_half_extent: float,
    vertical_half_extent: float,
) -> bool:

    bounds = _as_bounds(bounds)

    horizontal = validate_real_scalar(
        horizontal_half_extent,
        "horizontal_half_extent",
    )

    vertical = validate_real_scalar(
        vertical_half_extent,
        "vertical_half_extent",
    )

    if horizontal <= 0.0 or vertical <= 0.0:

        raise ValueError(
            "Half extents must be positive"
        )

    return (
        bounds.min_x >= -horizontal
        and bounds.max_x <= horizontal
        and bounds.min_y >= -vertical
        and bounds.max_y <= vertical
    )


def normalize_image_bounds(
    bounds,
    horizontal_half_extent: float,
    vertical_half_extent: float,
) -> FramingBounds:

    bounds = _as_bounds(bounds)

    horizontal = validate_real_scalar(
        horizontal_half_extent,
        "horizontal_half_extent",
    )

    vertical = validate_real_scalar(
        vertical_half_extent,
        "vertical_half_extent",
    )

    if horizontal <= 0.0 or vertical <= 0.0:

        raise ValueError(
            "Half extents must be positive"
        )

    return FramingBounds(
        min_x=0.5 + 0.5 * (
            bounds.min_x / horizontal
        ),
        min_y=0.5 - 0.5 * (
            bounds.max_y / vertical
        ),
        max_x=0.5 + 0.5 * (
            bounds.max_x / horizontal
        ),
        max_y=0.5 - 0.5 * (
            bounds.min_y / vertical
        ),
    )


def calculate_framing(
    landmark_bounds,
    celestial_bounds,
    *,
    aspect_ratio: float = DEFAULT_ASPECT_RATIO,
    margin_ratio: float = DEFAULT_MARGIN_RATIO,
) -> FramingResult:
    """Calculate centered perspective framing.

    Minimum FOV refers to the supplied camera
    orientation, not a globally optimized direction.

    Verification is relative to the supplied bounds.
    It does not verify visibility or real-world geometry.
    """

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

    # Correct floating-point rounding without
    # changing the mathematical framing formula.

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

    return FramingResult(
        landmark_bounds=landmark,
        celestial_bounds=celestial,
        combined_bounds=combined,

        aspect_ratio=aspect_ratio,
        margin_ratio=margin_ratio,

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

        minimum_horizontal_fov_deg=(
            _half_extent_to_fov(
                minimum_horizontal
            )
        ),
        minimum_vertical_fov_deg=(
            _half_extent_to_fov(
                minimum_vertical
            )
        ),

        recommended_horizontal_fov_deg=(
            _half_extent_to_fov(
                recommended_horizontal
            )
        ),
        recommended_vertical_fov_deg=(
            _half_extent_to_fov(
                recommended_vertical
            )
        ),

        landmark_image_bounds=(
            normalize_image_bounds(
                landmark,
                recommended_horizontal,
                recommended_vertical,
            )
        ),

        celestial_image_bounds=(
            normalize_image_bounds(
                celestial,
                recommended_horizontal,
                recommended_vertical,
            )
        ),

        framing_verified=True,
        visibility_verified=False,
    )
