from dataclasses import dataclass
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from src.algorithm.composition.prepared_landmark_geometry import (
        PreparedLandmarkGeometry,
    )

import math

import numpy as np

from shapely.geometry import (
    Polygon,
    MultiPolygon,
)


DEFAULT_DISTANCE_TOLERANCE = 1e-4

DEFAULT_DIRECTION_TOLERANCE_DEG = 5.0

ZERO_DISTANCE_TOLERANCE = 1e-10


@dataclass(frozen=True, slots=True)
class ContourDirection:

    minimum_distance: float

    normalized_minimum_distance: float

    nearest_segment_count: int

    direction_deg: float | None

    direction_spread_deg: float | None

    ambiguous: bool

    center_on_boundary: bool

    approximate: bool = True


def _get_segments(geometry):

    if isinstance(geometry, Polygon):
        polygons = [geometry]

    elif isinstance(geometry, MultiPolygon):
        polygons = list(geometry.geoms)

    else:
        raise ValueError(
            "Invalid landmark geometry type"
        )

    starts = []
    ends = []

    for polygon in polygons:

        rings = [
            polygon.exterior,
            *polygon.interiors,
        ]

        for ring in rings:

            coordinates = np.asarray(
                ring.coords,
                dtype=np.float64,
            )[:, :2]

            starts.append(
                coordinates[:-1]
            )

            ends.append(
                coordinates[1:]
            )

    if not starts:
        raise ValueError(
            "No boundary segments"
        )

    return (
        np.concatenate(starts, axis=0),
        np.concatenate(ends, axis=0),
    )


def _angular_difference(angles, reference):

    return np.abs(
        (angles - reference + 180.0)
        % 360.0 - 180.0
    )


def calculate_contour_direction(
    landmark,
    celestial,
    distance_tolerance=DEFAULT_DISTANCE_TOLERANCE,
    direction_tolerance_deg=DEFAULT_DIRECTION_TOLERANCE_DEG,
    *,
    prepared: "PreparedLandmarkGeometry | None" = None,
) -> ContourDirection:

    geometry = landmark.geometry

    if (
        geometry.is_empty
        or not geometry.is_valid
        or geometry.area <= 0.0
        or not math.isfinite(geometry.area)
    ):
        raise ValueError(
            "Invalid landmark geometry"
        )

    if (
        not math.isfinite(distance_tolerance)
        or distance_tolerance < 0.0
    ):
        raise ValueError(
            "Invalid distance tolerance"
        )

    if (
        not math.isfinite(direction_tolerance_deg)
        or not 0.0 <= direction_tolerance_deg < 90.0
    ):
        raise ValueError(
            "Invalid direction tolerance"
        )

    center = np.asarray(
        celestial.center,
        dtype=np.float64,
    )

    if (
        center.shape != (2,)
        or not np.isfinite(center).all()
    ):
        raise ValueError(
            "Invalid celestial center"
        )

    celestial_area = float(
        celestial.geometry.area
    )

    if (
        not math.isfinite(celestial_area)
        or celestial_area <= 0.0
    ):
        raise ValueError(
            "Invalid celestial area"
        )

    diameter = (
        2.0 * math.sqrt(
            celestial_area / math.pi
        )
    )

    if prepared is None:

        starts, ends = _get_segments(
            geometry
        )

        segments = ends - starts

        squared_lengths = np.einsum(
            "ij,ij->i",
            segments,
            segments,
        )

        valid = squared_lengths > 0.0

        starts = starts[valid]
        segments = segments[valid]
        squared_lengths = squared_lengths[valid]

    else:

        if prepared.geometry is not geometry:
            raise ValueError(
                "Prepared geometry does not match landmark"
            )

        starts = prepared.segment_starts

        segments = prepared.segment_vectors

        squared_lengths = (
            prepared.segment_squared_lengths
        )

    if len(starts) == 0:
        raise ValueError(
            "No non-degenerate segments"
        )

    offsets = center - starts

    parameters = (
        np.einsum(
            "ij,ij->i",
            offsets,
            segments,
        )
        / squared_lengths
    )

    parameters = np.clip(
        parameters,
        0.0,
        1.0,
    )

    nearest_points = (
        starts
        + parameters[:, None] * segments
    )

    vectors = center - nearest_points

    distances = np.linalg.norm(
        vectors,
        axis=1,
    )

    if not np.isfinite(distances).all():
        raise ValueError(
            "Non-finite boundary distances"
        )

    minimum = float(
        np.min(distances)
    )

    tolerance = (
        distance_tolerance * diameter
    )

    selected = (
        distances <= minimum + tolerance
    )

    selected_count = int(
        np.count_nonzero(selected)
    )

    normalized_minimum = (
        minimum / diameter
    )

    if (
        normalized_minimum
        <= ZERO_DISTANCE_TOLERANCE
    ):

        return ContourDirection(
            minimum_distance=minimum,
            normalized_minimum_distance=normalized_minimum,
            nearest_segment_count=selected_count,
            direction_deg=None,
            direction_spread_deg=None,
            ambiguous=True,
            center_on_boundary=True,
        )

    selected_vectors = vectors[selected]

    angles = np.degrees(
        np.arctan2(
            selected_vectors[:, 1],
            selected_vectors[:, 0],
        )
    ) % 360.0

    # Find the smallest circular arc
    # containing all selected directions.

    sorted_angles = np.sort(angles)

    circular_angles = np.concatenate([
        sorted_angles,
        [sorted_angles[0] + 360.0],
    ])

    gaps = np.diff(circular_angles)

    largest_gap_index = int(
        np.argmax(gaps)
    )

    spread = max(
        0.0,
        360.0 - float(
            gaps[largest_gap_index]
        ),
    )

    arc_start = float(
        sorted_angles[
            (largest_gap_index + 1)
            % len(sorted_angles)
        ]
    )

    direction = (
        arc_start + spread / 2.0
    ) % 360.0

    ambiguous = (
        spread > direction_tolerance_deg
    )

    return ContourDirection(
        minimum_distance=minimum,
        normalized_minimum_distance=normalized_minimum,
        nearest_segment_count=selected_count,
        direction_deg=(
            None if ambiguous else direction
        ),
        direction_spread_deg=spread,
        ambiguous=ambiguous,
        center_on_boundary=False,
    )