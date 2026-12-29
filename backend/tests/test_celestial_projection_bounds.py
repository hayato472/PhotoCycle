"""Tests for analytical celestial projection bounds."""

import math

import numpy as np
import pytest

from src.algorithm.composition.camera_projection import (
    create_camera_frame,
    project_directions,
)

from src.algorithm.composition.celestial_projection import (
    generate_boundary_directions,
    minimum_disk_forward_depth,
)

from src.algorithm.composition.celestial_projection_bounds import (
    calculate_celestial_projection_bounds,
)

from src.algorithm.visibility.celestial_disk import (
    CelestialDisk,
)


def make_frame(
    azimuth=0.0,
    altitude=0.0,
):

    return create_camera_frame(
        origin=np.zeros(3),
        grid_azimuth_deg=azimuth,
        altitude_deg=altitude,
    )


@pytest.mark.parametrize(
    "diameter",
    [0.001, 0.50, 0.55, 0.57, 10.0, 60.0, 120.0],
)
def test_centered_disk(diameter):

    frame = make_frame()

    disk = CelestialDisk(
        azimuth_deg=0.0,
        altitude_deg=0.0,
        angular_diameter_deg=diameter,
    )

    result = calculate_celestial_projection_bounds(
        frame,
        disk,
    )

    expected = math.tan(
        math.radians(diameter / 2.0)
    )

    np.testing.assert_allclose(
        result.bounds,
        [-expected, -expected, expected, expected],
        rtol=1e-12,
        atol=1e-14,
    )


@pytest.mark.parametrize(
    "azimuth",
    [-70.0, -30.0, -5.0, 0.0, 5.0, 30.0, 70.0],
)
@pytest.mark.parametrize(
    "altitude",
    [-60.0, -15.0, 0.0, 15.0, 60.0],
)
@pytest.mark.parametrize(
    "diameter",
    [0.50, 0.55, 0.57],
)
def test_sampled_boundary_is_contained(
    azimuth,
    altitude,
    diameter,
):

    frame = make_frame()

    disk = CelestialDisk(
        azimuth_deg=azimuth,
        altitude_deg=altitude,
        angular_diameter_deg=diameter,
    )

    result = calculate_celestial_projection_bounds(
        frame,
        disk,
    )

    directions = generate_boundary_directions(
        disk,
        boundary_count=1024,
    )

    points = project_directions(
        frame,
        directions,
    )

    scale = max(
        1.0,
        *map(abs, result.bounds),
    )

    tolerance = 1e-12 * scale

    assert points[:, 0].min() >= result.min_x - tolerance
    assert points[:, 0].max() <= result.max_x + tolerance

    assert points[:, 1].min() >= result.min_y - tolerance
    assert points[:, 1].max() <= result.max_y + tolerance

    assert result.width > 0.0
    assert result.height > 0.0


@pytest.mark.parametrize(
    "frame_azimuth, frame_altitude, azimuth, altitude",
    [
        (0.0, 0.0, 13.7, 21.3),
        (0.0, 0.0, 70.0, 15.0),
        (350.0, 20.0, 5.0, 30.0),
        (120.0, 45.0, 135.0, 50.0),
        (180.0, -20.0, 160.0, -30.0),
        (45.0, 80.0, 0.0, 90.0),
        (45.0, -80.0, 0.0, -90.0),
    ],
)
def test_high_resolution_reference(
    frame_azimuth,
    frame_altitude,
    azimuth,
    altitude,
):

    frame = make_frame(
        frame_azimuth,
        frame_altitude,
    )

    disk = CelestialDisk(
        azimuth_deg=azimuth,
        altitude_deg=altitude,
        angular_diameter_deg=0.55,
    )

    result = calculate_celestial_projection_bounds(
        frame,
        disk,
    )

    directions = generate_boundary_directions(
        disk,
        boundary_count=65536,
    )

    points = project_directions(
        frame,
        directions,
    )

    sampled = np.array([
        points[:, 0].min(),
        points[:, 1].min(),
        points[:, 0].max(),
        points[:, 1].max(),
    ])

    np.testing.assert_allclose(
        result.bounds,
        sampled,
        rtol=1e-8,
        atol=1e-9,
    )


@pytest.mark.parametrize(
    "azimuth, altitude, diameter",
    [
        (0.0, 0.0, 0.55),
        (12.3, 24.5, 0.55),
        (-35.0, 10.0, 0.57),
        (70.0, -10.0, 0.50),
        (20.0, 60.0, 10.0),
        (0.0, 0.0, 120.0),
        (89.7, 0.0, 0.55),
    ],
)
def test_tangent_plane_condition(
    azimuth,
    altitude,
    diameter,
):

    frame = make_frame()

    disk = CelestialDisk(
        azimuth_deg=azimuth,
        altitude_deg=altitude,
        angular_diameter_deg=diameter,
    )

    result = calculate_celestial_projection_bounds(
        frame,
        disk,
    )

    center = disk.center_direction

    cx = float(center @ frame.right)
    cy = float(center @ frame.up)
    cz = float(center @ frame.forward)

    expected = math.sin(
        disk.angular_radius_rad
    )

    for x in (result.min_x, result.max_x):

        distance = abs(
            cx - x * cz
        ) / math.hypot(1.0, x)

        assert math.isclose(
            distance,
            expected,
            rel_tol=1e-10,
            abs_tol=1e-13,
        )

    for y in (result.min_y, result.max_y):

        distance = abs(
            cy - y * cz
        ) / math.hypot(1.0, y)

        assert math.isclose(
            distance,
            expected,
            rel_tol=1e-10,
            abs_tol=1e-13,
        )


@pytest.mark.parametrize(
    "azimuth",
    [1.0, 15.0, 45.0, 80.0],
)
def test_horizontal_symmetry(azimuth):

    frame = make_frame()

    first = calculate_celestial_projection_bounds(
        frame,
        CelestialDisk(azimuth, 10.0, 0.55),
    )

    second = calculate_celestial_projection_bounds(
        frame,
        CelestialDisk(-azimuth, 10.0, 0.55),
    )

    np.testing.assert_allclose(
        second.bounds,
        [
            -first.max_x,
            first.min_y,
            -first.min_x,
            first.max_y,
        ],
        rtol=1e-11,
        atol=1e-13,
    )


@pytest.mark.parametrize(
    "altitude",
    [1.0, 15.0, 45.0, 80.0],
)
def test_vertical_symmetry(altitude):

    frame = make_frame()

    first = calculate_celestial_projection_bounds(
        frame,
        CelestialDisk(10.0, altitude, 0.55),
    )

    second = calculate_celestial_projection_bounds(
        frame,
        CelestialDisk(10.0, -altitude, 0.55),
    )

    np.testing.assert_allclose(
        second.bounds,
        [
            first.min_x,
            -first.max_y,
            first.max_x,
            -first.min_y,
        ],
        rtol=1e-11,
        atol=1e-13,
    )


@pytest.mark.parametrize(
    "altitude",
    [-90.0, 90.0],
)
def test_polar_camera(altitude):

    frame = make_frame(0.0, altitude)

    disk = CelestialDisk(
        0.0,
        altitude,
        0.55,
    )

    result = calculate_celestial_projection_bounds(
        frame,
        disk,
    )

    expected = math.tan(
        disk.angular_radius_rad
    )

    np.testing.assert_allclose(
        result.bounds,
        [-expected, -expected, expected, expected],
        rtol=1e-12,
        atol=1e-14,
    )


@pytest.mark.parametrize(
    "azimuth",
    [89.0, 89.5, 89.7, 89.724, 89.724999],
)
def test_near_projection_boundary(azimuth):

    frame = make_frame()

    disk = CelestialDisk(
        azimuth,
        0.0,
        0.55,
    )

    result = calculate_celestial_projection_bounds(
        frame,
        disk,
    )

    expected_min = math.tan(
        math.radians(azimuth - 0.275)
    )

    expected_max = math.tan(
        math.radians(azimuth + 0.275)
    )

    assert math.isclose(
        result.min_x,
        expected_min,
        rel_tol=1e-7,
    )

    assert math.isclose(
        result.max_x,
        expected_max,
        rel_tol=1e-7,
    )

    assert result.minimum_forward_depth == (
        minimum_disk_forward_depth(frame, disk)
    )


@pytest.mark.parametrize(
    "azimuth, altitude, diameter",
    [
        (180.0, 0.0, 0.55),
        (90.0, 0.0, 0.55),
        (89.9, 0.0, 0.55),
        (0.0, 90.0, 0.55),
        (0.0, -90.0, 0.55),
        (60.0, 0.0, 80.0),
    ],
)
def test_outside_projection_domain(
    azimuth,
    altitude,
    diameter,
):

    frame = make_frame()

    disk = CelestialDisk(
        azimuth,
        altitude,
        diameter,
    )

    with pytest.raises(
        ValueError,
        match="forward projection domain",
    ):

        calculate_celestial_projection_bounds(
            frame,
            disk,
        )
