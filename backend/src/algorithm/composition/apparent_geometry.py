from dataclasses import dataclass
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from src.algorithm.composition.prepared_landmark_geometry import (
        PreparedLandmarkGeometry,
    )

import math

from shapely.geometry import (
    Polygon,
    MultiPolygon,
)

from src.algorithm.composition.landmark_silhouette import (
    LandmarkSilhouette,
)

from src.algorithm.composition.celestial_projection import (
    CelestialProjection,
)

from src.algorithm.composition.silhouette_relationship import (
    extract_openings,
)


@dataclass(frozen=True, slots=True)
class ApparentGeometry:

    landmark_area: float
    celestial_area: float

    landmark_width: float
    landmark_height: float

    celestial_width: float
    celestial_height: float

    landmark_equivalent_diameter: float
    celestial_equivalent_diameter: float

    area_ratio: float
    equivalent_diameter_ratio: float

    width_ratio: float
    height_ratio: float

    landmark_fill_ratio: float

    opening_count: int

    fully_inside_opening: bool

    containing_opening_area: float | None

    opening_fill_ratio: float | None

    opening_clearance: float | None

    normalized_opening_clearance: float | None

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


def _dimensions(geometry):

    min_x, min_y, max_x, max_y = (
        geometry.bounds
    )

    width = float(max_x - min_x)
    height = float(max_y - min_y)

    if (
        not math.isfinite(width)
        or not math.isfinite(height)
        or width <= 0.0
        or height <= 0.0
    ):
        raise ValueError(
            "Invalid geometry dimensions"
        )

    return width, height


def _equivalent_diameter(area):

    return 2.0 * math.sqrt(
        area / math.pi
    )


def _polygon_components(geometry):

    if geometry.is_empty:
        return []

    if isinstance(geometry, Polygon):
        return [geometry]

    if isinstance(geometry, MultiPolygon):
        return list(geometry.geoms)

    raise ValueError(
        "Unexpected opening geometry type"
    )


def calculate_apparent_geometry(
    landmark: LandmarkSilhouette,
    celestial: CelestialProjection,
    *,
    prepared: "PreparedLandmarkGeometry | None" = None,
) -> ApparentGeometry:

    landmark_geometry = landmark.geometry
    celestial_geometry = celestial.geometry

    if prepared is None:

        _validate_geometry(
            landmark_geometry,
            "landmark",
        )

    elif prepared.geometry is not landmark_geometry:

        raise ValueError(
            "Prepared geometry does not match landmark"
        )

    _validate_geometry(
        celestial_geometry,
        "celestial",
    )

    landmark_area = (
        float(landmark_geometry.area)
        if prepared is None
        else prepared.area
    )

    celestial_area = float(
        celestial_geometry.area
    )

    landmark_width, landmark_height = (
        _dimensions(landmark_geometry)
        if prepared is None
        else (prepared.width, prepared.height)
    )

    celestial_width, celestial_height = (
        _dimensions(celestial_geometry)
    )

    landmark_diameter = (
        _equivalent_diameter(landmark_area)
        if prepared is None
        else prepared.equivalent_diameter
    )

    celestial_diameter = (
        _equivalent_diameter(
            celestial_area
        )
    )

    area_ratio = (
        celestial_area
        / landmark_area
    )

    diameter_ratio = (
        celestial_diameter
        / landmark_diameter
    )

    width_ratio = (
        celestial_width
        / landmark_width
    )

    height_ratio = (
        celestial_height
        / landmark_height
    )

    landmark_fill_ratio = (
        landmark_area
        / (landmark_width * landmark_height)
        if prepared is None
        else prepared.fill_ratio
    )

    if not (
        0.0 < landmark_fill_ratio <= 1.0 + 1e-9
    ):
        raise ValueError(
            "Invalid landmark fill ratio"
        )

    landmark_fill_ratio = min(
        1.0,
        landmark_fill_ratio,
    )

    if prepared is None:

        openings = extract_openings(
            landmark_geometry
        )

        components = _polygon_components(
            openings
        )

        candidate_indices = range(
            len(components)
        )

    else:

        components = prepared.opening_components

        candidate_indices = (
            prepared.query_opening_indices(
                celestial_geometry
            )
        )

    containing_indices = [
        int(index)
        for index in candidate_indices
        if components[index].covers(
            celestial_geometry
        )
    ]

    containing_area = None
    opening_fill_ratio = None
    opening_clearance = None
    normalized_clearance = None

    if containing_indices:

        # Preserve the original selection order
        # when multiple openings have equal area.
        opening_index = min(
            containing_indices,
            key=lambda index: (
                components[index].area
                if prepared is None
                else prepared.opening_areas[index]
            ),
        )

        opening = components[opening_index]

        containing_area = (
            float(opening.area)
            if prepared is None
            else float(
                prepared.opening_areas[opening_index]
            )
        )

        opening_boundary = (
            opening.boundary
            if prepared is None
            else prepared.opening_boundaries[opening_index]
        )

        opening_fill_ratio = (
            celestial_area
            / containing_area
        )

        if not (
            0.0 < opening_fill_ratio <= 1.0 + 1e-9
        ):
            raise ValueError(
                "Invalid opening fill ratio"
            )

        opening_fill_ratio = min(
            1.0,
            opening_fill_ratio,
        )

        opening_clearance = float(
            celestial_geometry.boundary.distance(
                opening_boundary
            )
        )

        normalized_clearance = (
            opening_clearance
            / celestial_diameter
        )

    values = [
        area_ratio,
        diameter_ratio,
        width_ratio,
        height_ratio,
        landmark_fill_ratio,
    ]

    if normalized_clearance is not None:
        values.append(
            normalized_clearance
        )

    if not all(
        math.isfinite(value)
        for value in values
    ):
        raise ValueError(
            "Non-finite apparent geometry"
        )

    return ApparentGeometry(
        landmark_area=landmark_area,
        celestial_area=celestial_area,

        landmark_width=landmark_width,
        landmark_height=landmark_height,

        celestial_width=celestial_width,
        celestial_height=celestial_height,

        landmark_equivalent_diameter=(
            landmark_diameter
        ),

        celestial_equivalent_diameter=(
            celestial_diameter
        ),

        area_ratio=area_ratio,

        equivalent_diameter_ratio=(
            diameter_ratio
        ),

        width_ratio=width_ratio,
        height_ratio=height_ratio,

        landmark_fill_ratio=(
            landmark_fill_ratio
        ),

        opening_count=len(components),

        fully_inside_opening=bool(
            containing_indices
        ),

        containing_opening_area=(
            containing_area
        ),

        opening_fill_ratio=(
            opening_fill_ratio
        ),

        opening_clearance=(
            opening_clearance
        ),

        normalized_opening_clearance=(
            normalized_clearance
        ),
    )