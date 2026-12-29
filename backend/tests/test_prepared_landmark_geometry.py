
import math
from types import SimpleNamespace

import numpy as np
import pytest

from shapely.geometry import (
    Polygon,
    MultiPolygon,
    Point,
    LineString,
    box,
)

from shapely.ops import unary_union

from src.algorithm.composition.prepared_landmark_geometry import (
    prepare_landmark_geometry,
)

from src.algorithm.composition.silhouette_relationship import (
    extract_openings,
)


def make_landmark(geometry):

    return SimpleNamespace(
        geometry=geometry
    )


def create_geometries():

    solid = box(-5, -5, 5, 5)

    multiple_openings = solid.difference(
        unary_union([
            box(-4, -3, -2, 3),
            box(0, -3, 2, 3),
            box(3, -1, 4, 1),
        ])
    )

    asymmetric = solid.difference(
        box(0, 0, 6, 6)
    )

    disconnected = MultiPolygon([
        box(-5, -2, -1, 2),
        box(1, -3, 5, 3),
    ])

    nested_island = unary_union([
        solid.difference(
            box(-3, -3, 3, 3)
        ),
        box(-1, -1, 1, 1),
    ])

    tiny_opening = solid.difference(
        box(
            -0.00001,
            -0.00001,
            0.00001,
            0.00001,
        )
    )

    complex_openings = solid.difference(
        unary_union([
            box(
                x - 0.2,
                y - 0.2,
                x + 0.2,
                y + 0.2,
            )
            for x in range(-4, 5)
            for y in range(-4, 5)
        ])
    )

    return [
        ("solid", solid, 0),
        ("multiple", multiple_openings, 3),
        ("asymmetric", asymmetric, 0),
        ("disconnected", disconnected, 0),
        ("nested_island", nested_island, 1),
        ("tiny_opening", tiny_opening, 1),
        ("complex", complex_openings, 81),
    ]


GEOMETRIES = create_geometries()


@pytest.mark.parametrize(
    "name,geometry,expected_count",
    GEOMETRIES,
)
def test_geometry_preservation(
    name,
    geometry,
    expected_count,
):

    prepared = prepare_landmark_geometry(
        make_landmark(geometry)
    )

    assert prepared.geometry is geometry

    assert prepared.geometry.wkb == geometry.wkb

    assert prepared.area == geometry.area

    assert prepared.bounds == geometry.bounds

    assert prepared.boundary.equals(
        geometry.boundary
    )

    assert prepared.opening_count == expected_count

    expected_openings = extract_openings(
        geometry
    )

    assert prepared.openings.equals(
        expected_openings
    )

    assert prepared.filled_geometry.equals(
        geometry.union(expected_openings)
    )

    xmin, ymin, xmax, ymax = geometry.bounds

    assert prepared.width == xmax - xmin
    assert prepared.height == ymax - ymin

    assert prepared.equivalent_diameter == (
        2.0 * math.sqrt(
            geometry.area / math.pi
        )
    )

    assert prepared.fill_ratio == pytest.approx(
        geometry.area
        / ((xmax - xmin) * (ymax - ymin)),
        abs=1e-12,
    )


@pytest.mark.parametrize(
    "name,geometry,expected_count",
    GEOMETRIES,
)
def test_opening_information(
    name,
    geometry,
    expected_count,
):

    prepared = prepare_landmark_geometry(
        make_landmark(geometry)
    )

    assert len(
        prepared.opening_boundaries
    ) == expected_count

    assert len(
        prepared.opening_areas
    ) == expected_count

    for index, opening in enumerate(
        prepared.opening_components
    ):

        assert prepared.opening_areas[index] == (
            opening.area
        )

        assert prepared.opening_boundaries[
            index
        ].equals(opening.boundary)

    assert math.fsum(
        prepared.opening_areas
    ) == pytest.approx(
        prepared.openings.area,
        rel=1e-12,
        abs=1e-15,
    )


@pytest.mark.parametrize(
    "name,geometry,expected_count",
    GEOMETRIES,
)
def test_segment_information(
    name,
    geometry,
    expected_count,
):

    prepared = prepare_landmark_geometry(
        make_landmark(geometry)
    )

    starts = prepared.segment_starts
    vectors = prepared.segment_vectors
    lengths = prepared.segment_squared_lengths

    assert starts.shape == vectors.shape

    assert starts.shape == (
        prepared.segment_count,
        2,
    )

    assert lengths.shape == (
        prepared.segment_count,
    )

    assert np.all(lengths > 0.0)

    np.testing.assert_allclose(
        lengths,
        np.sum(vectors ** 2, axis=1),
        rtol=1e-14,
        atol=0.0,
    )

    segments = [
        LineString([
            start,
            start + vector,
        ])
        for start, vector in zip(
            starts,
            vectors,
        )
    ]

    reconstructed = unary_union(
        segments
    )

    assert reconstructed.equals(
        geometry.boundary
    )

    assert np.sqrt(lengths).sum() == pytest.approx(
        geometry.boundary.length,
        rel=1e-12,
        abs=1e-12,
    )


@pytest.mark.parametrize(
    "name,geometry,expected_count",
    GEOMETRIES,
)
def test_readonly_arrays(
    name,
    geometry,
    expected_count,
):

    prepared = prepare_landmark_geometry(
        make_landmark(geometry)
    )

    arrays = (
        prepared.opening_areas,
        prepared.segment_starts,
        prepared.segment_vectors,
        prepared.segment_squared_lengths,
    )

    for array in arrays:

        assert array.dtype == np.float64

        assert not array.flags.writeable

        assert np.isfinite(array).all()

        if array.size:

            with pytest.raises(ValueError):

                array.flat[0] = 0.0


@pytest.mark.parametrize(
    "name,geometry,expected_count",
    GEOMETRIES,
)
def test_strtree_against_exhaustive_search(
    name,
    geometry,
    expected_count,
):

    prepared = prepare_landmark_geometry(
        make_landmark(geometry)
    )

    rng = np.random.default_rng(42)

    for _ in range(1000):

        x, y = rng.uniform(
            -7.0,
            7.0,
            size=2,
        )

        radius = rng.uniform(
            0.001,
            3.0,
        )

        target = Point(
            x,
            y,
        ).buffer(
            radius,
            quad_segs=32,
        )

        expected = [
            index
            for index, opening in enumerate(
                prepared.opening_components
            )
            if opening.intersects(target)
        ]

        actual = prepared.query_opening_indices(
            target
        )

        assert actual.tolist() == expected

        assert actual.dtype == np.int64

        assert not actual.flags.writeable


def test_opening_boundary_contact():

    geometry = box(
        -5, -5, 5, 5
    ).difference(
        box(-1, -1, 1, 1)
    )

    prepared = prepare_landmark_geometry(
        make_landmark(geometry)
    )

    target = box(
        1, -0.5, 2, 0.5
    )

    assert prepared.query_opening_indices(
        target
    ).tolist() == [0]


def test_nested_island_exclusion():

    geometry = unary_union([
        box(-5, -5, 5, 5).difference(
            box(-3, -3, 3, 3)
        ),
        box(-1, -1, 1, 1),
    ])

    prepared = prepare_landmark_geometry(
        make_landmark(geometry)
    )

    assert prepared.opening_count == 1

    assert prepared.openings.area == 32.0

    target = box(
        -0.5, -0.5, 0.5, 0.5
    )

    assert prepared.query_opening_indices(
        target
    ).tolist() == []


def test_tiny_opening_preservation():

    geometry = box(
        -5, -5, 5, 5
    ).difference(
        box(
            -0.00001,
            -0.00001,
            0.00001,
            0.00001,
        )
    )

    prepared = prepare_landmark_geometry(
        make_landmark(geometry)
    )

    assert prepared.opening_count == 1

    assert prepared.opening_areas[0] == pytest.approx(
        4e-10,
        rel=1e-12,
        abs=0.0,
    )

    assert prepared.query_opening_indices(
        Point(0, 0)
    ).tolist() == [0]


@pytest.mark.parametrize(
    "geometry",
    [
        Polygon(),
        Point(0, 0),
        LineString([(0, 0), (1, 1)]),
        Polygon([
            (0, 0),
            (2, 2),
            (0, 2),
            (2, 0),
        ]),
    ],
)
def test_invalid_geometry(geometry):

    with pytest.raises(ValueError):

        prepare_landmark_geometry(
            make_landmark(geometry)
        )
