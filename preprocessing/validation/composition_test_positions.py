
import math

import numpy as np

from shapely.geometry import Polygon, MultiPolygon

from verify_silhouette_convergence import (
    create_test_positions,
)

from src.algorithm.composition.silhouette_relationship import (
    extract_openings,
)


# Distances expressed in apparent celestial diameters.
DISTANCE_FACTORS = (
    0.0,
    0.25,
    0.5,
    1.0,
    2.0,
    4.0,
    8.0,
    16.0,
)

DIRECTIONS = tuple(range(0, 360, 45))


def create_extended_test_positions(
    silhouette,
    diameter_deg,
    rng,
):

    geometry = silhouette.geometry

    if geometry.is_empty or not geometry.is_valid:
        raise ValueError("Invalid silhouette")

    if not math.isfinite(diameter_deg):
        raise ValueError("Invalid diameter")

    if not 0.0 < diameter_deg < 180.0:
        raise ValueError("Invalid diameter")

    xmin, ymin, xmax, ymax = silhouette.bounds

    xmid = (xmin + xmax) / 2.0
    ymid = (ymin + ymax) / 2.0

    radius = math.tan(
        math.radians(diameter_deg / 2.0)
    )

    diameter = 2.0 * radius

    # Preserve the original convergence test cases.
    positions = list(
        create_test_positions(
            silhouette,
            diameter_deg,
            rng,
        )
    )

    # 1. Interior reference points.
    point = geometry.representative_point()

    positions.append((
        "solid_interior",
        point.x,
        point.y,
    ))

    positions.append((
        "bounds_center",
        xmid,
        ymid,
    ))

    # 2. Eight-direction distance sweeps.
    #
    # Start at the support plane of the
    # silhouette's bounding rectangle.
    #
    # These are controlled test placements,
    # not exact contour-distance constraints.

    half_width = (xmax - xmin) / 2.0
    half_height = (ymax - ymin) / 2.0

    for angle_deg in DIRECTIONS:

        angle = math.radians(angle_deg)

        ux = math.cos(angle)
        uy = math.sin(angle)

        support = (
            abs(ux) * half_width
            + abs(uy) * half_height
        )

        for factor in DISTANCE_FACTORS:

            offset = (
                support
                + radius
                + factor * diameter
            )

            positions.append((
                f"direction_{angle_deg}_gap_{factor:g}",
                xmid + ux * offset,
                ymid + uy * offset,
            ))

    # 3. Actual contour samples.
    boundary = geometry.boundary

    for index in range(8):

        point = boundary.interpolate(
            (index + 0.5) / 8.0,
            normalized=True,
        )

        positions.append((
            f"contour_{index}",
            point.x,
            point.y,
        ))

    # 4. Opening-specific placements.
    openings = extract_openings(geometry)

    if isinstance(openings, Polygon):

        components = (
            [] if openings.is_empty
            else [openings]
        )

    elif isinstance(openings, MultiPolygon):

        components = list(openings.geoms)

    else:

        raise ValueError("Invalid opening geometry")

    disk_area = math.pi * radius ** 2

    meaningful_openings = sorted(
        (
            polygon
            for polygon in components
            if polygon.area >= disk_area * 0.01
        ),
        key=lambda polygon: polygon.area,
        reverse=True,
    )

    # Limit only the number of generated
    # test positions, not the geometry used
    # by the scoring algorithm.

    for index, opening in enumerate(
        meaningful_openings[:3]
    ):

        point = opening.representative_point()

        positions.append((
            f"opening_{index}_interior",
            point.x,
            point.y,
        ))

        for fraction in (0.125, 0.375, 0.625, 0.875):

            point = opening.boundary.interpolate(
                fraction,
                normalized=True,
            )

            positions.append((
                f"opening_{index}_boundary_{fraction:g}",
                point.x,
                point.y,
            ))

    # 5. Validate every generated position.
    names = set()

    for name, x, y in positions:

        if name in names:
            raise ValueError(
                f"Duplicate test name: {name}"
            )

        names.add(name)

        if not (
            np.isfinite(x)
            and np.isfinite(y)
        ):
            raise ValueError(
                f"Invalid test position: {name}"
            )

    return positions
