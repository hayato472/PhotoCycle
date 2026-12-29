
from dataclasses import dataclass

import math
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from src.algorithm.composition.prepared_landmark_geometry import (
        PreparedLandmarkGeometry,
    )

from shapely.geometry import Polygon, MultiPolygon

from src.algorithm.composition.silhouette_relationship import (
    extract_openings,
)


@dataclass(frozen=True, slots=True)
class OpeningScore:

    score: float

    opening_fraction: float

    fill_score: float | None

    clearance_score: float | None

    contributing_opening_count: int

    approximate: bool = True


def _clip(value):

    if not math.isfinite(value):
        raise ValueError("Non-finite opening score")

    return min(1.0, max(0.0, value))


def _components(geometry):

    if geometry.is_empty:
        return []

    if isinstance(geometry, Polygon):
        return [geometry]

    if isinstance(geometry, MultiPolygon):
        return list(geometry.geoms)

    raise ValueError("Invalid opening geometry")


def _fill_score(ratio):

    if ratio <= 0.0:
        return 0.0

    return math.exp(
        -0.5 * (
            math.log(ratio / 0.35)
        ) ** 2
    )


def _clearance_score(clearance):

    return -math.expm1(
        -clearance / 0.15
    )


def calculate_opening_score(
    landmark,
    celestial,
    *,
    prepared: "PreparedLandmarkGeometry | None" = None,
) -> OpeningScore:

    disk = celestial.geometry

    disk_area = float(disk.area)

    if (
        disk.is_empty
        or not disk.is_valid
        or not math.isfinite(disk_area)
        or disk_area <= 0.0
    ):

        raise ValueError(
            "Invalid celestial geometry"
        )

    diameter = (
        2.0 * math.sqrt(
            disk_area / math.pi
        )
    )

    if prepared is None:
        components = _components(extract_openings(landmark.geometry))
        indices = range(len(components))
    else:
        if prepared.geometry is not landmark.geometry:
            raise ValueError("Prepared geometry does not match landmark")
        components = prepared.opening_components
        indices = prepared.query_opening_indices(disk)

    contributions = []
    fractions = []
    weighted_fills = []
    weighted_clearances = []

    for index in indices:
        opening = components[index]

        if prepared is None and not opening.intersects(disk):
            continue

        intersection_area = float(
            opening.intersection(disk).area
        )

        if intersection_area <= 0.0:
            continue

        fraction = _clip(
            intersection_area / disk_area
        )

        opening_area = (
            opening.area if prepared is None
            else float(prepared.opening_areas[index])
        )
        fill_ratio = _clip(intersection_area / opening_area)

        fill = _fill_score(
            fill_ratio
        )

        clearance = 0.0

        if opening.covers(disk):

            clearance = (
                disk.boundary.distance(
                    opening.boundary if prepared is None
                    else prepared.opening_boundaries[index]
                )
                / diameter
            )

        clearance_quality = (
            _clearance_score(clearance)
        )

        quality = (
            0.60
            + 0.25 * fill
            + 0.15 * clearance_quality
        )

        contributions.append(
            fraction * quality
        )

        fractions.append(fraction)

        weighted_fills.append(
            fraction * fill
        )

        weighted_clearances.append(
            fraction * clearance_quality
        )

    total_fraction = math.fsum(
        fractions
    )

    if total_fraction > 1.0 + 1e-9:

        raise ValueError(
            "Inconsistent opening fractions"
        )

    if total_fraction <= 0.0:

        return OpeningScore(
            score=0.0,
            opening_fraction=0.0,
            fill_score=None,
            clearance_score=None,
            contributing_opening_count=0,
        )

    return OpeningScore(
        score=_clip(
            math.fsum(contributions)
        ),

        opening_fraction=_clip(
            total_fraction
        ),

        fill_score=_clip(
            math.fsum(weighted_fills)
            / total_fraction
        ),

        clearance_score=_clip(
            math.fsum(weighted_clearances)
            / total_fraction
        ),

        contributing_opening_count=len(
            fractions
        ),
    )
