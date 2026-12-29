from dataclasses import dataclass
import math

import numpy as np

from shapely.geometry import Polygon, MultiPolygon

from src.algorithm.composition.silhouette_relationship import (
    extract_openings,
)


OFFSET_FACTORS = (
    -2.0,
    -1.0,
    -0.5,
    0.0,
    0.5,
    1.0,
    2.0,
)


@dataclass(frozen=True, slots=True)
class ContinuityTestPosition:

    name: str
    source: str

    x: float
    y: float

    normal_x: float
    normal_y: float

    reference_radius: float
    offset_factor: float


def _polygon_components(geometry):

    if geometry.is_empty:
        return []

    if isinstance(geometry, Polygon):
        return [geometry]

    if isinstance(geometry, MultiPolygon):
        return list(geometry.geoms)

    raise ValueError("Invalid polygon geometry")


def _sample_ring(ring, sample_count):

    coordinates = np.asarray(
        ring.coords,
        dtype=np.float64,
    )

    starts = coordinates[:-1]
    vectors = coordinates[1:] - starts

    lengths = np.linalg.norm(
        vectors,
        axis=1,
    )

    valid = lengths > 0.0

    starts = starts[valid]
    vectors = vectors[valid]
    lengths = lengths[valid]

    if len(lengths) == 0:
        return []

    cumulative = np.cumsum(lengths)

    total_length = float(cumulative[-1])

    if not math.isfinite(total_length):
        raise ValueError("Invalid ring length")

    samples = []

    for index in range(sample_count):

        target = (
            (index + 0.5)
            / sample_count
            * total_length
        )

        segment_index = int(
            np.searchsorted(
                cumulative,
                target,
                side="right",
            )
        )

        segment_index = min(
            segment_index,
            len(lengths) - 1,
        )

        previous = (
            cumulative[segment_index - 1]
            if segment_index > 0
            else 0.0
        )

        fraction = (
            (target - previous)
            / lengths[segment_index]
        )

        fraction = float(
            np.clip(fraction, 0.0, 1.0)
        )

        point = (
            starts[segment_index]
            + fraction * vectors[segment_index]
        )

        tangent = (
            vectors[segment_index]
            / lengths[segment_index]
        )

        normal = np.array([
            -tangent[1],
            tangent[0],
        ])

        samples.append((
            point,
            normal,
        ))

    return samples


def create_continuity_test_positions(
    silhouette,
    diameter_deg,
    outer_samples=4,
    opening_samples=2,
    max_openings=3,
):

    geometry = silhouette.geometry

    if (
        geometry.is_empty
        or not geometry.is_valid
        or geometry.area <= 0.0
    ):
        raise ValueError("Invalid silhouette")

    if (
        not math.isfinite(diameter_deg)
        or not 0.0 < diameter_deg < 180.0
    ):
        raise ValueError("Invalid diameter")

    for value in (
        outer_samples,
        opening_samples,
        max_openings,
    ):

        if (
            isinstance(value, bool)
            or not isinstance(value, int)
            or value < 1
        ):
            raise ValueError("Invalid sample count")

    radius = math.tan(
        math.radians(diameter_deg / 2.0)
    )

    disk_area = math.pi * radius ** 2

    positions = []

    def append_ring(
        ring,
        prefix,
        source,
        sample_count,
    ):

        samples = _sample_ring(
            ring,
            sample_count,
        )

        for index, (point, normal) in enumerate(
            samples
        ):

            for factor in OFFSET_FACTORS:

                center = (
                    point
                    + factor * radius * normal
                )

                positions.append(
                    ContinuityTestPosition(
                        name=(
                            f"{prefix}_{index}"
                            f"_offset_{factor:g}"
                        ),
                        source=source,
                        x=float(center[0]),
                        y=float(center[1]),
                        normal_x=float(normal[0]),
                        normal_y=float(normal[1]),
                        reference_radius=radius,
                        offset_factor=factor,
                    )
                )

    # 1. Actual exterior contours.

    components = _polygon_components(
        geometry
    )

    for index, polygon in enumerate(
        components
    ):

        append_ring(
            polygon.exterior,
            prefix=f"outer_{index}",
            source="outer",
            sample_count=outer_samples,
        )

    # 2. Actual opening contours.

    openings = extract_openings(
        geometry
    )

    opening_components = sorted(
        (
            polygon
            for polygon in _polygon_components(
                openings
            )
            if polygon.area >= disk_area * 0.01
        ),
        key=lambda polygon: polygon.area,
        reverse=True,
    )

    for index, polygon in enumerate(
        opening_components[:max_openings]
    ):

        append_ring(
            polygon.exterior,
            prefix=f"opening_{index}",
            source="opening",
            sample_count=opening_samples,
        )

        # Solid islands inside openings.

        for hole_index, ring in enumerate(
            polygon.interiors
        ):

            append_ring(
                ring,
                prefix=(
                    f"opening_{index}"
                    f"_island_{hole_index}"
                ),
                source="opening_island",
                sample_count=opening_samples,
            )

    # 3. Validate generated positions.

    names = set()

    for position in positions:

        if position.name in names:
            raise ValueError(
                "Duplicate test position"
            )

        names.add(position.name)

        values = (
            position.x,
            position.y,
            position.normal_x,
            position.normal_y,
            position.reference_radius,
        )

        if not np.isfinite(values).all():
            raise ValueError(
                "Non-finite test position"
            )

        normal_length = math.hypot(
            position.normal_x,
            position.normal_y,
        )

        if not math.isclose(
            normal_length,
            1.0,
            rel_tol=0.0,
            abs_tol=1e-12,
        ):
            raise ValueError(
                "Invalid unit normal"
            )

    return positions