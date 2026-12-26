
"""Experimental equal-solid-angle disk transformations.

The source coordinates belong to a unit disk.
The transformed coordinates can be passed to the
azimuthal-equidistant mapping of CelestialDisk.
"""

from numbers import Real

import numpy as np

from .sampling_candidates import (
    FloatArray,
    validate_disk_coordinates,
)


def _validate_angular_radius(
    angular_diameter_deg: float,
) -> float:
    """Validate angular diameter and return radius in radians."""

    if isinstance(
        angular_diameter_deg,
        (bool, np.bool_),
    ):
        raise ValueError(
            "Angular diameter must be a real number."
        )

    if not isinstance(angular_diameter_deg, Real):
        raise ValueError(
            "Angular diameter must be a real number."
        )

    try:
        diameter = float(angular_diameter_deg)
    except (TypeError, ValueError, OverflowError) as exc:
        raise ValueError(
            "Invalid angular diameter."
        ) from exc

    if not np.isfinite(diameter):
        raise ValueError(
            "Angular diameter must be finite."
        )

    if not 0.0 < diameter < 180.0:
        raise ValueError(
            "Angular diameter must be between 0 and 180 degrees."
        )

    radius = float(
        np.deg2rad(diameter * 0.5)
    )

    if radius <= 0.0:
        raise ValueError(
            "Angular radius underflows float64."
        )

    return radius


def spherical_cap_solid_angle(
    angular_diameter_deg: float,
) -> float:
    """Return the spherical cap solid angle in steradians."""

    radius = _validate_angular_radius(
        angular_diameter_deg
    )

    half_sine = np.sin(radius * 0.5)

    return float(
        4.0 * np.pi * half_sine**2
    )


def equal_solid_angle_coordinates(
    coordinates: FloatArray,
    angular_diameter_deg: float,
) -> FloatArray:
    """Map unit-disk area coordinates to angular disk coordinates.

    The radial mapping is:

        theta = 2 * asin(r * sin(rho / 2))
        corrected_radius = theta / rho

    The angular orientation and sample order are preserved.

    For extremely small angular radii, the identity mapping
    is used when the correction is below float64 resolution.
    """

    rho = _validate_angular_radius(
        angular_diameter_deg
    )

    points = validate_disk_coordinates(
        coordinates
    )

    # For small rho, the radial scale differs from 1
    # by at most approximately rho**2 / 24.
    if rho <= 1e-8:
        return points

    radii = np.hypot(
        points[:, 0],
        points[:, 1],
    )

    radii = np.minimum(radii, 1.0)

    half_sine = np.sin(rho * 0.5)

    arguments = np.clip(
        radii * half_sine,
        0.0,
        1.0,
    )

    theta = 2.0 * np.arcsin(arguments)

    corrected_radii = theta / rho

    scales = np.ones_like(radii)

    np.divide(
        corrected_radii,
        radii,
        out=scales,
        where=radii > 0.0,
    )

    # Preserve the disk boundary explicitly.
    scales[radii == 1.0] = 1.0

    corrected = points * scales[:, None]

    if not np.all(np.isfinite(corrected)):
        raise RuntimeError(
            "Solid-angle transformation produced non-finite coordinates."
        )

    return validate_disk_coordinates(
        corrected
    )


def inverse_equal_solid_angle_coordinates(
    coordinates: FloatArray,
    angular_diameter_deg: float,
) -> FloatArray:
    """Invert the equal-solid-angle radial transformation."""

    rho = _validate_angular_radius(
        angular_diameter_deg
    )

    points = validate_disk_coordinates(
        coordinates
    )

    if rho <= 1e-8:
        return points

    radii = np.hypot(
        points[:, 0],
        points[:, 1],
    )

    radii = np.minimum(radii, 1.0)

    half_sine = np.sin(rho * 0.5)

    original_radii = (
        np.sin(rho * radii * 0.5)
        / half_sine
    )

    scales = np.ones_like(radii)

    np.divide(
        original_radii,
        radii,
        out=scales,
        where=radii > 0.0,
    )

    scales[radii == 1.0] = 1.0

    original = points * scales[:, None]

    if not np.all(np.isfinite(original)):
        raise RuntimeError(
            "Inverse transformation produced non-finite coordinates."
        )

    return validate_disk_coordinates(
        original
    )
