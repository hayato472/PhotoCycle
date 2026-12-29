from types import SimpleNamespace

import numpy as np
import pytest

from shapely.geometry import (
    box,
    Polygon,
    MultiPolygon,
)

from src.algorithm.composition.camera_projection import (
    create_camera_frame,
)

from src.algorithm.visibility.celestial_disk import (
    CelestialDisk,
)

from src.algorithm.composition.celestial_projection import (
    project_celestial_disk,
)

from src.algorithm.composition.silhouette_relationship import (
    calculate_silhouette_relationship,
    extract_openings,
)


def make_projection():

    frame = create_camera_frame(
        origin=np.zeros(3),
        grid_azimuth_deg=0.0,
        altitude_deg=0.0,
    )

    disk = CelestialDisk(
        azimuth_deg=0.0,
        altitude_deg=0.0,
        angular_diameter_deg=0.54,
    )

    return project_celestial_disk(
        frame,
        disk,
    )


def evaluate(geometry, celestial):

    landmark = SimpleNamespace(
        geometry=geometry,
    )

    return calculate_silhouette_relationship(
        landmark=landmark,
        celestial=celestial,
    )


def assert_fractions(
    result,
    overlap,
    opening,
    outside,
):

    actual = [
        result.overlap_fraction,
        result.opening_fraction,
        result.outside_fraction,
    ]

    np.testing.assert_allclose(
        actual,
        [overlap, opening, outside],
        rtol=0.0,
        atol=1e-10,
    )

    assert abs(
        sum(actual) - 1.0
    ) <= 1e-9


def test_completely_outside():

    celestial = make_projection()

    result = evaluate(
        box(1, 1, 2, 2),
        celestial,
    )

    assert_fractions(
        result,
        0.0,
        0.0,
        1.0,
    )

    assert result.region_distance > 0.0
    assert result.boundary_distance > 0.0
    assert not result.intersects_landmark


def test_completely_blocked():

    celestial = make_projection()

    result = evaluate(
        box(-1, -1, 1, 1),
        celestial,
    )

    assert_fractions(
        result,
        1.0,
        0.0,
        0.0,
    )

    assert result.fully_inside_landmark
    assert result.center_inside_landmark

    assert result.region_distance == 0.0
    assert result.boundary_distance > 0.0


def test_half_overlap():

    celestial = make_projection()

    result = evaluate(
        box(-1, -1, 0, 1),
        celestial,
    )

    assert_fractions(
        result,
        0.5,
        0.0,
        0.5,
    )

    assert result.intersects_landmark
    assert not result.fully_inside_landmark

    assert result.boundary_distance == 0.0


def test_completely_inside_opening():

    celestial = make_projection()

    ring = box(
        -1, -1, 1, 1
    ).difference(
        box(-0.1, -0.1, 0.1, 0.1)
    )

    result = evaluate(
        ring,
        celestial,
    )

    assert_fractions(
        result,
        0.0,
        1.0,
        0.0,
    )

    assert result.fully_inside_opening
    assert result.center_inside_opening
    assert not result.intersects_landmark


def test_half_inside_opening():

    celestial = make_projection()

    ring = box(
        -1, -1, 1, 1
    ).difference(
        box(0, -0.1, 0.1, 0.1)
    )

    result = evaluate(
        ring,
        celestial,
    )

    assert_fractions(
        result,
        0.5,
        0.5,
        0.0,
    )


def test_nested_solid_inside_opening():

    ring = box(
        -2, -2, 2, 2
    ).difference(
        box(-1, -1, 1, 1)
    )

    island = box(
        -0.5, -0.5, 0.5, 0.5
    )

    geometry = MultiPolygon([
        ring,
        island,
    ])

    openings = extract_openings(
        geometry
    )

    assert openings.area == pytest.approx(
        3.0
    )

    assert openings.intersection(
        island
    ).area == 0.0


def test_small_opening_preserved():

    geometry = Polygon(
        [
            (-1, -1),
            (1, -1),
            (1, 1),
            (-1, 1),
        ],
        holes=[
            [
                (0, 0),
                (1e-5, 0),
                (1e-5, 1e-5),
                (0, 1e-5),
            ]
        ],
    )

    openings = extract_openings(
        geometry
    )

    assert not openings.is_empty

    assert openings.area == pytest.approx(
        1e-10,
        rel=1e-9,
        abs=1e-15,
    )


def test_polygon_boundary_contact():

    celestial = make_projection()

    xmax = celestial.bounds[2]

    result = evaluate(
        box(xmax, -1, xmax + 1, 1),
        celestial,
    )

    assert_fractions(
        result,
        0.0,
        0.0,
        1.0,
    )

    assert result.intersects_landmark
    assert result.region_distance == 0.0
    assert result.boundary_distance == 0.0


@pytest.mark.parametrize(
    "geometry",
    [
        Polygon(),
        Polygon([
            (0, 0),
            (1, 1),
            (1, 0),
            (0, 1),
        ]),
    ],
)
def test_invalid_landmark_geometry(
    geometry,
):

    with pytest.raises(ValueError):

        evaluate(
            geometry,
            make_projection(),
        )