from dataclasses import dataclass

import numpy as np
from numpy.typing import NDArray

from shapely.geometry import Polygon

from src.algorithm.visibility.celestial_disk import (
    CelestialDisk,
)

from src.algorithm.composition.camera_projection import (
    CameraFrame,
    project_directions,
)


DEFAULT_BOUNDARY_COUNT = 2048
HIGH_PRECISION_BOUNDARY_COUNT = 4096

MIN_BOUNDARY_COUNT = 16
MAX_BOUNDARY_COUNT = 65536

MIN_FORWARD_DEPTH = 1e-12


@dataclass(frozen=True, slots=True)
class CelestialProjection:

    geometry: Polygon

    center: NDArray[np.float64]
    boundary: NDArray[np.float64]

    boundary_count: int

    area: float

    bounds: tuple[
        float,
        float,
        float,
        float,
    ]

    angular_diameter_deg: float
    minimum_forward_depth: float

    approximate: bool = True


def _readonly(array):

    result = np.array(
        array,
        dtype=np.float64,
        copy=True,
    )

    result.setflags(write=False)

    return result


def _validate_boundary_count(count):

    if (
        isinstance(count, (bool, np.bool_))
        or not isinstance(count, (int, np.integer))
    ):
        raise ValueError(
            "Boundary count must be an integer"
        )

    if not (
        MIN_BOUNDARY_COUNT
        <= count
        <= MAX_BOUNDARY_COUNT
    ):
        raise ValueError(
            "Boundary count out of range"
        )

    return int(count)


def generate_boundary_directions(
    disk: CelestialDisk,
    boundary_count: int = DEFAULT_BOUNDARY_COUNT,
) -> NDArray[np.float64]:

    boundary_count = _validate_boundary_count(
        boundary_count
    )

    angles = (
        2.0 * np.pi
        * np.arange(
            boundary_count,
            dtype=np.float64,
        )
        / boundary_count
    )

    coordinates = np.column_stack((
        np.cos(angles),
        np.sin(angles),
    ))

    directions = disk.directions_at(
        coordinates
    )

    return _readonly(directions)


def minimum_disk_forward_depth(
    frame: CameraFrame,
    disk: CelestialDisk,
) -> float:

    center = disk.center_direction

    forward = frame.forward

    cosine = float(
        np.clip(
            np.dot(center, forward),
            -1.0,
            1.0,
        )
    )

    sine = float(
        np.linalg.norm(
            np.cross(center, forward)
        )
    )

    separation = np.arctan2(
        sine,
        cosine,
    )

    radius = disk.angular_radius_rad

    maximum_angle = min(
        np.pi,
        separation + radius,
    )

    return float(
        np.cos(maximum_angle)
    )


def project_celestial_disk(
    frame: CameraFrame,
    disk: CelestialDisk,
    boundary_count: int = DEFAULT_BOUNDARY_COUNT,
) -> CelestialProjection:

    boundary_count = _validate_boundary_count(
        boundary_count
    )

    minimum_depth = (
        minimum_disk_forward_depth(
            frame,
            disk,
        )
    )

    # The complete disk must lie inside
    # the forward projection hemisphere.
    if minimum_depth <= MIN_FORWARD_DEPTH:

        raise ValueError(
            "Celestial disk is outside "
            "the forward projection domain"
        )

    directions = generate_boundary_directions(
        disk=disk,
        boundary_count=boundary_count,
    )

    boundary = project_directions(
        frame,
        directions,
    )

    center = project_directions(
        frame,
        disk.center_direction[None, :],
    )[0]

    if (
        not np.isfinite(boundary).all()
        or not np.isfinite(center).all()
    ):
        raise ValueError(
            "Non-finite celestial projection"
        )

    geometry = Polygon(boundary)

    area = float(geometry.area)

    if (
        geometry.is_empty
        or not geometry.is_valid
        or not np.isfinite(area)
        or area <= 0.0
    ):
        raise ValueError(
            "Invalid celestial disk polygon"
        )

    return CelestialProjection(
        geometry=geometry,
        center=_readonly(center),
        boundary=_readonly(boundary),
        boundary_count=boundary_count,
        area=area,
        bounds=tuple(
            float(value)
            for value in geometry.bounds
        ),
        angular_diameter_deg=(
            disk.angular_diameter_deg
        ),
        minimum_forward_depth=minimum_depth,
    )