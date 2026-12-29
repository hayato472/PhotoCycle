"""Analytical perspective bounds of a continuous celestial disk."""

from dataclasses import dataclass
import math

import numpy as np

from src.algorithm.composition.camera_projection import (
    CameraFrame,
)

from src.algorithm.composition.celestial_projection import (
    MIN_FORWARD_DEPTH,
    minimum_disk_forward_depth,
)

from src.algorithm.visibility.celestial_disk import (
    CelestialDisk,
)


@dataclass(frozen=True, slots=True)
class CelestialProjectionBounds:
    """Analytical bounds in normalized image coordinates."""

    min_x: float
    min_y: float
    max_x: float
    max_y: float

    minimum_forward_depth: float

    @property
    def bounds(self) -> tuple[float, float, float, float]:

        return (
            self.min_x,
            self.min_y,
            self.max_x,
            self.max_y,
        )

    @property
    def width(self) -> float:

        return self.max_x - self.min_x

    @property
    def height(self) -> float:

        return self.max_y - self.min_y


def _axis_bounds(
    axis: float,
    depth: float,
    sine_radius: float,
) -> tuple[float, float]:
    """Solve the tangent-plane equation for one image axis."""

    denominator = (
        (depth - sine_radius)
        * (depth + sine_radius)
    )

    if (
        not math.isfinite(denominator)
        or denominator <= 0.0
    ):

        raise ValueError(
            "Invalid analytical projection denominator"
        )

    radicand = (
        axis * axis + denominator
    )

    if (
        not math.isfinite(radicand)
        or radicand <= 0.0
    ):

        raise ValueError(
            "Invalid analytical projection radicand"
        )

    center_term = axis * depth

    extent_term = (
        sine_radius
        * math.sqrt(radicand)
    )

    # Stable quadratic root calculation.
    # Avoid cancellation when one bound is near zero.

    q = center_term + math.copysign(
        extent_term,
        center_term,
    )

    if q == 0.0:

        raise ValueError(
            "Analytical bounds are not representable"
        )

    first = q / denominator

    second = (
        (axis - sine_radius)
        * (axis + sine_radius)
    ) / q

    minimum = min(first, second)
    maximum = max(first, second)

    if (
        not math.isfinite(minimum)
        or not math.isfinite(maximum)
        or minimum >= maximum
    ):

        raise ValueError(
            "Invalid analytical projection bounds"
        )

    return minimum, maximum


def calculate_celestial_projection_bounds(
    frame: CameraFrame,
    disk: CelestialDisk,
) -> CelestialProjectionBounds:
    """Calculate the continuous disk's perspective extrema."""

    bounds = try_calculate_celestial_projection_bounds(frame, disk)
    if bounds is None:

        raise ValueError(
            "Celestial disk is outside "
            "the forward projection domain"
        )

    return bounds


def try_calculate_celestial_projection_bounds(
    frame: CameraFrame,
    disk: CelestialDisk,
) -> CelestialProjectionBounds | None:
    """Return None for infeasible depth. Propagate numerical errors."""
    minimum_depth = minimum_disk_forward_depth(frame=frame, disk=disk)
    if minimum_depth <= MIN_FORWARD_DEPTH:
        return None

    center = disk.center_direction

    cx = float(np.dot(center, frame.right))
    cy = float(np.dot(center, frame.up))
    cz = float(np.dot(center, frame.forward))

    if not all(
        math.isfinite(value)
        for value in (cx, cy, cz)
    ):

        raise ValueError(
            "Invalid celestial center coordinates"
        )

    sine_radius = math.sin(
        disk.angular_radius_rad
    )

    if cz <= sine_radius:

        raise ValueError(
            "Celestial disk is outside "
            "the forward projection domain"
        )

    min_x, max_x = _axis_bounds(
        axis=cx,
        depth=cz,
        sine_radius=sine_radius,
    )

    min_y, max_y = _axis_bounds(
        axis=cy,
        depth=cz,
        sine_radius=sine_radius,
    )

    return CelestialProjectionBounds(
        min_x=min_x,
        min_y=min_y,
        max_x=max_x,
        max_y=max_y,
        minimum_forward_depth=minimum_depth,
    )
