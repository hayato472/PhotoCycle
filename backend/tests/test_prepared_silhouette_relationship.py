from dataclasses import fields
from types import SimpleNamespace

import numpy as np
import pytest

from shapely.geometry import (
    Point,
    Polygon,
    MultiPolygon,
    box,
)

from shapely.ops import unary_union

from src.algorithm.composition.prepared_landmark_geometry import (
    prepare_landmark_geometry,
)

from src.algorithm.composition.silhouette_relationship import (
    calculate_silhouette_relationship,
)


def make_geometries():

    solid = box(-2, -2, 2, 2)

    ring = solid.difference(
        box(-1, -1, 1, 1)
    )

    asymmetric = Polygon([
        (-2, -2),
        (2, -2),
        (2, 0),
        (0, 0),
        (0, 2),
        (-2, 2),
    ])

    disconnected = MultiPolygon([
        box(-3, -1, -1, 1),
        box(1, -1, 3, 1),
    ])

    nested_island = MultiPolygon([
        ring,
        box(-0.3, -0.3, 0.3, 0.3),
    ])

    tiny_opening = solid.difference(
        box(0, 0, 1e-5, 1e-5)
    )

    holes = [
        box(
            x - 0.1,
            y - 0.1,
            x + 0.1,
            y + 0.1,
        )
        for x in np.linspace(-1.6, 1.6, 9)
        for y in np.linspace(-1.6, 1.6, 9)
    ]

    complex_geometry = solid.difference(
        unary_union(holes)
    )

    return [
        ("solid", solid),
        ("ring", ring),
        ("asymmetric", asymmetric),
        ("disconnected", disconnected),
        ("nested_island", nested_island),
        ("tiny_opening", tiny_opening),
        ("complex", complex_geometry),
    ]


GEOMETRIES = make_geometries()


def make_celestial(x, y, radius):

    geometry = Point(x, y).buffer(
        radius,
        quad_segs=512,
    )

    return SimpleNamespace(
        geometry=geometry,
        center=np.array(
            [x, y],
            dtype=np.float64,
        ),
    )


def assert_identical(reference, optimized):

    for field in fields(reference):

        expected = getattr(
            reference,
            field.name,
        )

        actual = getattr(
            optimized,
            field.name,
        )

        assert actual == expected, (
            f"Field: {field.name}, "
            f"expected={expected!r}, "
            f"actual={actual!r}"
        )


@pytest.mark.parametrize(
    "name,geometry",
    GEOMETRIES,
    ids=[name for name, _ in GEOMETRIES],
)
def test_controlled_positions(
    name,
    geometry,
):

    landmark = SimpleNamespace(
        geometry=geometry,
    )

    prepared = prepare_landmark_geometry(
        landmark
    )

    positions = [
        (0.0, 0.0, 0.2),
        (0.0, 0.0, 1.0),
        (0.0, 0.0, 3.0),
        (1.0, 0.0, 0.2),
        (-1.0, 0.0, 0.2),
        (0.0, 1.0, 0.2),
        (0.0, -1.0, 0.2),
        (2.0, 0.0, 0.2),
        (2.2, 0.0, 0.2),
        (2.5, 0.0, 0.2),
        (10.0, 10.0, 0.2),
        (5e-6, 5e-6, 1e-6),
    ]

    for x, y, radius in positions:

        celestial = make_celestial(
            x,
            y,
            radius,
        )

        reference = (
            calculate_silhouette_relationship(
                landmark,
                celestial,
            )
        )

        optimized = (
            calculate_silhouette_relationship(
                landmark,
                celestial,
                prepared=prepared,
            )
        )

        assert_identical(
            reference,
            optimized,
        )


@pytest.mark.parametrize(
    "name,geometry",
    GEOMETRIES,
    ids=[name for name, _ in GEOMETRIES],
)
def test_random_positions(
    name,
    geometry,
):

    rng = np.random.default_rng(2026)

    landmark = SimpleNamespace(
        geometry=geometry,
    )

    prepared = prepare_landmark_geometry(
        landmark
    )

    for _ in range(200):

        x, y = rng.uniform(
            -5.0,
            5.0,
            size=2,
        )

        radius = float(
            10.0 ** rng.uniform(-3.0, 0.5)
        )

        celestial = make_celestial(
            x,
            y,
            radius,
        )

        reference = (
            calculate_silhouette_relationship(
                landmark,
                celestial,
            )
        )

        optimized = (
            calculate_silhouette_relationship(
                landmark,
                celestial,
                prepared=prepared,
            )
        )

        assert_identical(
            reference,
            optimized,
        )


def test_mismatched_prepared_geometry():

    first = SimpleNamespace(
        geometry=box(-1, -1, 1, 1),
    )

    second = SimpleNamespace(
        geometry=box(-2, -2, 2, 2),
    )

    prepared = prepare_landmark_geometry(
        first
    )

    celestial = make_celestial(
        0.0,
        0.0,
        0.2,
    )

    with pytest.raises(
        ValueError,
        match="Prepared geometry does not match",
    ):

        calculate_silhouette_relationship(
            second,
            celestial,
            prepared=prepared,
        )


def test_invalid_celestial_geometry():

    landmark = SimpleNamespace(
        geometry=box(-1, -1, 1, 1),
    )

    prepared = prepare_landmark_geometry(
        landmark
    )

    celestial = SimpleNamespace(
        geometry=Polygon(),
        center=np.zeros(2),
    )

    with pytest.raises(ValueError):

        calculate_silhouette_relationship(
            landmark,
            celestial,
            prepared=prepared,
        )