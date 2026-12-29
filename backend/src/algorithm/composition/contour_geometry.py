from dataclasses import dataclass

import math

import numpy as np

from shapely.geometry import (
    Point,
    Polygon,
    MultiPolygon,
)

from shapely.ops import nearest_points

from src.algorithm.composition.landmark_silhouette import (
    LandmarkSilhouette,
)

from src.algorithm.composition.celestial_projection import (
    CelestialProjection,
)


DIRECTION_TOLERANCE = 1e-10


@dataclass(frozen=True, slots=True)
class ContourGeometry:

    landmark_boundary_point: tuple[float, float]
    celestial_boundary_point: tuple[float, float]

    center_nearest_boundary_point: tuple[float, float]
    celestial_center: tuple[float, float]

    boundary_distance: float
    center_boundary_distance: float

    boundary_vector: tuple[float, float]
    center_vector: tuple[float, float]

    boundary_direction_deg: float | None
    center_direction_deg: float | None

    normalized_boundary_distance: float
    normalized_center_distance: float

    equivalent_celestial_diameter: float

    boundaries_intersect: bool

    center_inside_landmark: bool
    center_on_boundary: bool

    approximate: bool = True


def _validate_geometry(geometry, name):

    if not isinstance(
        geometry,
        (Polygon, MultiPolygon),
    ):
        raise ValueError(
            f"Invalid {name} geometry type"
        )

    if (
        geometry.is_empty
        or not geometry.is_valid
        or not math.isfinite(geometry.area)
        or geometry.area <= 0.0
    ):
        raise ValueError(
            f"Invalid {name} geometry"
        )


def _point_tuple(point):

    result = (
        float(point.x),
        float(point.y),
    )

    if not np.isfinite(result).all():
        raise ValueError(
            "Non-finite nearest point"
        )

    return result


def _vector(start, end):

    return (
        end[0] - start[0],
        end[1] - start[1],
    )


def _length(vector):

    return math.hypot(
        vector[0],
        vector[1],
    )


def _direction(vector, tolerance):

    if _length(vector) <= tolerance:
        return None

    return math.degrees(
        math.atan2(
            vector[1],
            vector[0],
        )
    ) % 360.0


def calculate_contour_geometry(
    landmark: LandmarkSilhouette,
    celestial: CelestialProjection,
) -> ContourGeometry:

    landmark_geometry = landmark.geometry
    celestial_geometry = celestial.geometry

    _validate_geometry(
        landmark_geometry,
        "landmark",
    )

    _validate_geometry(
        celestial_geometry,
        "celestial",
    )

    landmark_boundary = (
        landmark_geometry.boundary
    )

    celestial_boundary = (
        celestial_geometry.boundary
    )

    center_coordinates = np.asarray(
        celestial.center,
        dtype=np.float64,
    )

    if (
        center_coordinates.shape != (2,)
        or not np.isfinite(
            center_coordinates
        ).all()
    ):
        raise ValueError(
            "Invalid celestial center"
        )

    center = Point(
        float(center_coordinates[0]),
        float(center_coordinates[1]),
    )

    if not celestial_geometry.covers(center):
        raise ValueError(
            "Celestial center outside disk"
        )

    equivalent_diameter = (
        2.0 * math.sqrt(
            celestial_geometry.area / math.pi
        )
    )

    tolerance = (
        DIRECTION_TOLERANCE
        * equivalent_diameter
    )

    # Nearest pair between both boundaries.
    landmark_point, celestial_point = (
        nearest_points(
            landmark_boundary,
            celestial_boundary,
        )
    )

    # Nearest landmark boundary point
    # relative to the celestial center.
    center_nearest, _ = nearest_points(
        landmark_boundary,
        center,
    )

    landmark_xy = _point_tuple(
        landmark_point
    )

    celestial_xy = _point_tuple(
        celestial_point
    )

    center_nearest_xy = _point_tuple(
        center_nearest
    )

    center_xy = _point_tuple(center)

    boundary_vector = _vector(
        landmark_xy,
        celestial_xy,
    )

    center_vector = _vector(
        center_nearest_xy,
        center_xy,
    )

    boundary_distance = _length(
        boundary_vector
    )

    center_distance = _length(
        center_vector
    )

    return ContourGeometry(
        landmark_boundary_point=landmark_xy,

        celestial_boundary_point=celestial_xy,

        center_nearest_boundary_point=(
            center_nearest_xy
        ),

        celestial_center=center_xy,

        boundary_distance=boundary_distance,

        center_boundary_distance=(
            center_distance
        ),

        boundary_vector=boundary_vector,

        center_vector=center_vector,

        boundary_direction_deg=_direction(
            boundary_vector,
            tolerance,
        ),

        center_direction_deg=_direction(
            center_vector,
            tolerance,
        ),

        normalized_boundary_distance=(
            boundary_distance
            / equivalent_diameter
        ),

        normalized_center_distance=(
            center_distance
            / equivalent_diameter
        ),

        equivalent_celestial_diameter=(
            equivalent_diameter
        ),

        boundaries_intersect=bool(
            landmark_boundary.intersects(
                celestial_boundary
            )
        ),

        center_inside_landmark=bool(
            landmark_geometry.contains(
                center
            )
        ),

        center_on_boundary=bool(
            landmark_boundary.covers(
                center
            )
        ),
    )