from dataclasses import dataclass
import math
from typing import TYPE_CHECKING

from shapely.geometry import (
    Polygon,
    MultiPolygon,
)

from shapely.ops import unary_union

from src.algorithm.composition.landmark_silhouette import (
    LandmarkSilhouette,
)

from src.algorithm.composition.celestial_projection import (
    CelestialProjection,
)


if TYPE_CHECKING:
    from src.algorithm.composition.prepared_landmark_geometry import (
        PreparedLandmarkGeometry,
    )


AREA_RATIO_TOLERANCE = 1e-9


@dataclass(frozen=True, slots=True)
class SilhouetteRelationship:

    celestial_area: float
    landmark_area: float

    overlap_area: float
    opening_overlap_area: float
    outside_area: float

    overlap_fraction: float
    opening_fraction: float
    outside_fraction: float

    region_distance: float
    boundary_distance: float
    normalized_boundary_distance: float

    equivalent_celestial_diameter: float

    center_inside_landmark: bool
    center_inside_opening: bool

    intersects_landmark: bool
    intersects_opening: bool

    fully_inside_landmark: bool
    fully_inside_opening: bool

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


def extract_openings(geometry):

    _validate_geometry(
        geometry,
        "landmark",
    )

    if isinstance(geometry, Polygon):
        polygons = [geometry]
    else:
        polygons = list(geometry.geoms)

    openings = []

    for polygon in polygons:

        for interior in polygon.interiors:

            hole = Polygon(interior)

            if (
                not hole.is_empty
                and hole.area > 0.0
            ):
                openings.append(hole)

    if not openings:
        return Polygon()

    # Remove any solid components located
    # inside the holes of other components.
    result = unary_union(
        openings
    ).difference(geometry)

    if not result.is_valid:
        raise ValueError(
            "Invalid opening geometry"
        )

    return result


def _validate_fraction(value, name):

    value = float(value)

    if (
        not math.isfinite(value)
        or value < -AREA_RATIO_TOLERANCE
        or value > 1.0 + AREA_RATIO_TOLERANCE
    ):
        raise ValueError(
            f"Invalid {name}"
        )

    return min(
        1.0,
        max(0.0, value),
    )


def calculate_silhouette_relationship(
    landmark: LandmarkSilhouette,
    celestial: CelestialProjection,
    *,
    prepared: "PreparedLandmarkGeometry | None" = None,
) -> SilhouetteRelationship:

    from shapely.geometry import Point

    landmark_geometry = landmark.geometry
    celestial_geometry = celestial.geometry

    _validate_geometry(
        celestial_geometry,
        "celestial",
    )

    celestial_area = float(
        celestial_geometry.area
    )

    if prepared is None:

        _validate_geometry(
            landmark_geometry,
            "landmark",
        )

        landmark_area = float(
            landmark_geometry.area
        )

        openings = extract_openings(
            landmark_geometry
        )

        filled_geometry = landmark_geometry.union(
            openings
        )

        landmark_boundary = landmark_geometry.boundary

    else:

        if prepared.geometry is not landmark_geometry:
            raise ValueError(
                "Prepared geometry does not match landmark"
            )

        landmark_area = prepared.area

        openings = prepared.openings

        filled_geometry = prepared.filled_geometry

        landmark_boundary = prepared.boundary

    overlap_area = float(
        celestial_geometry.intersection(
            landmark_geometry
        ).area
    )

    opening_overlap_area = float(
        celestial_geometry.intersection(
            openings
        ).area
    )

    outside_area = float(
        celestial_geometry.difference(
            filled_geometry
        ).area
    )

    overlap_fraction = _validate_fraction(
        overlap_area / celestial_area,
        "overlap_fraction",
    )

    opening_fraction = _validate_fraction(
        opening_overlap_area / celestial_area,
        "opening_fraction",
    )

    outside_fraction = _validate_fraction(
        outside_area / celestial_area,
        "outside_fraction",
    )

    fraction_sum = (
        overlap_fraction
        + opening_fraction
        + outside_fraction
    )

    if not math.isclose(
        fraction_sum,
        1.0,
        rel_tol=0.0,
        abs_tol=AREA_RATIO_TOLERANCE,
    ):
        raise ValueError(
            "Inconsistent area partition"
        )

    region_distance = float(
        celestial_geometry.distance(
            landmark_geometry
        )
    )

    boundary_distance = float(
        celestial_geometry.boundary.distance(
            landmark_boundary
        )
    )

    equivalent_diameter = (
        2.0 * math.sqrt(
            celestial_area / math.pi
        )
    )

    normalized_distance = (
        boundary_distance
        / equivalent_diameter
    )

    center = Point(
        float(celestial.center[0]),
        float(celestial.center[1]),
    )

    return SilhouetteRelationship(
        celestial_area=celestial_area,
        landmark_area=landmark_area,

        overlap_area=overlap_area,
        opening_overlap_area=opening_overlap_area,
        outside_area=outside_area,

        overlap_fraction=overlap_fraction,
        opening_fraction=opening_fraction,
        outside_fraction=outside_fraction,

        region_distance=region_distance,
        boundary_distance=boundary_distance,
        normalized_boundary_distance=(
            normalized_distance
        ),

        equivalent_celestial_diameter=(
            equivalent_diameter
        ),

        center_inside_landmark=bool(
            landmark_geometry.contains(center)
        ),

        center_inside_opening=bool(
            openings.contains(center)
        ),

        intersects_landmark=bool(
            celestial_geometry.intersects(
                landmark_geometry
            )
        ),

        intersects_opening=bool(
            celestial_geometry.intersects(
                openings
            )
        ),

        fully_inside_landmark=bool(
            landmark_geometry.covers(
                celestial_geometry
            )
        ),

        fully_inside_opening=bool(
            openings.covers(
                celestial_geometry
            )
        ),
    )