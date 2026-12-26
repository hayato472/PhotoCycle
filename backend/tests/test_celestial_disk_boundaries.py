
"""Boundary tests for celestial disk direction generation."""

import math

import numpy as np
import pytest

from src.algorithm.visibility.celestial_disk import (
    CelestialDisk,
)


ATOL = 1e-12
BOUNDARY_TOLERANCE = 1e-12


def angular_separation_rad(first, second):
    return math.atan2(
        float(np.linalg.norm(np.cross(first, second))),
        float(np.dot(first, second)),
    )


def direction_altitude_deg(direction):
    return math.degrees(
        math.atan2(
            float(direction[2]),
            math.hypot(
                float(direction[0]),
                float(direction[1]),
            ),
        )
    )


# ============================================================
# Exact disk boundary
# ============================================================


@pytest.mark.parametrize(
    "angle_deg",
    np.arange(0, 360, 15),
)
def test_exact_disk_boundary(angle_deg):
    disk = CelestialDisk(135, 45, 0.53)

    angle = math.radians(float(angle_deg))

    x = math.cos(angle)
    y = math.sin(angle)

    direction = disk.direction_at(x, y)

    actual = angular_separation_rad(
        disk.center_direction,
        direction,
    )

    assert actual == pytest.approx(
        disk.angular_radius_rad,
        rel=0.0,
        abs=ATOL,
    )

    assert np.linalg.norm(direction) == pytest.approx(
        1.0,
        rel=0.0,
        abs=ATOL,
    )


@pytest.mark.parametrize(
    "radius",
    [
        0.0,
        1e-15,
        0.25,
        0.5,
        0.999999,
        np.nextafter(1.0, 0.0),
        1.0,
    ],
)
def test_valid_disk_radius(radius):
    disk = CelestialDisk(135, 45, 0.53)

    direction = disk.direction_at(radius, 0.0)

    actual = angular_separation_rad(
        disk.center_direction,
        direction,
    )

    assert actual == pytest.approx(
        disk.angular_radius_rad * radius,
        rel=0.0,
        abs=ATOL,
    )


# ============================================================
# Boundary tolerance and correction
# ============================================================


@pytest.mark.parametrize(
    "angle_deg",
    np.arange(0, 360, 15),
)
def test_boundary_tolerance_correction(angle_deg):
    disk = CelestialDisk(135, 45, 0.53)

    angle = math.radians(float(angle_deg))

    rim = np.array(
        [
            math.cos(angle),
            math.sin(angle),
        ]
    )

    outside = rim * (
        1.0 + BOUNDARY_TOLERANCE / 2.0
    )

    expected = disk.direction_at(*rim)
    actual = disk.direction_at(*outside)

    np.testing.assert_allclose(
        actual,
        expected,
        rtol=0.0,
        atol=ATOL,
    )


@pytest.mark.parametrize(
    "angle_deg",
    np.arange(0, 360, 15),
)
def test_outside_boundary_tolerance(angle_deg):
    disk = CelestialDisk(135, 45, 0.53)

    angle = math.radians(float(angle_deg))

    radius = (
        1.0 + 2.0 * BOUNDARY_TOLERANCE
    )

    x = radius * math.cos(angle)
    y = radius * math.sin(angle)

    with pytest.raises(ValueError):
        disk.direction_at(x, y)

    with pytest.raises(ValueError):
        disk.directions_at([[x, y]])


def test_nextafter_outside_boundary():
    disk = CelestialDisk(135, 45, 0.53)

    radius = np.nextafter(1.0, np.inf)

    actual = disk.direction_at(radius, 0.0)
    expected = disk.direction_at(1.0, 0.0)

    np.testing.assert_allclose(
        actual,
        expected,
        rtol=0.0,
        atol=ATOL,
    )


def test_boundary_tolerance_batch():
    disk = CelestialDisk(135, 45, 0.53)

    angles = np.linspace(
        0.0,
        2.0 * math.pi,
        3600,
        endpoint=False,
    )

    rim = np.column_stack(
        (
            np.cos(angles),
            np.sin(angles),
        )
    )

    outside = rim * (
        1.0 + BOUNDARY_TOLERANCE / 2.0
    )

    original = outside.copy()

    expected = disk.directions_at(rim)
    actual = disk.directions_at(outside)

    np.testing.assert_allclose(
        actual,
        expected,
        rtol=0.0,
        atol=ATOL,
    )

    np.testing.assert_array_equal(
        outside,
        original,
    )


def test_batch_rejects_single_outside_point():
    disk = CelestialDisk(135, 45, 0.53)

    points = np.array(
        [
            [0.0, 0.0],
            [0.3, 0.4],
            [1.0 + 2e-12, 0.0],
            [0.0, 1.0],
        ]
    )

    original = points.copy()

    with pytest.raises(ValueError):
        disk.directions_at(points)

    np.testing.assert_array_equal(
        points,
        original,
    )


# ============================================================
# Zenith and nadir
# ============================================================


@pytest.mark.parametrize(
    "azimuth",
    [0, 45, 90, 135, 180, 270, 359.999],
)
@pytest.mark.parametrize(
    "altitude",
    [-90.0, 90.0],
)
@pytest.mark.parametrize(
    "diameter",
    [0.53, 10.0, 179.999999],
)
def test_polar_disk_directions(
    azimuth,
    altitude,
    diameter,
):
    disk = CelestialDisk(
        azimuth,
        altitude,
        diameter,
    )

    points = np.array(
        [
            [0.0, 0.0],
            [1.0, 0.0],
            [-1.0, 0.0],
            [0.0, 1.0],
            [0.0, -1.0],
            [0.3, 0.4],
        ]
    )

    directions = disk.directions_at(points)

    assert np.isfinite(directions).all()

    np.testing.assert_allclose(
        np.linalg.norm(directions, axis=1),
        np.ones(len(points)),
        rtol=0.0,
        atol=ATOL,
    )

    expected_z = (
        np.sign(altitude)
        * np.cos(
            np.linalg.norm(points, axis=1)
            * disk.angular_radius_rad
        )
    )

    np.testing.assert_allclose(
        directions[:, 2],
        expected_z,
        rtol=0.0,
        atol=ATOL,
    )


@pytest.mark.parametrize(
    "azimuth",
    [0, 90, 180, 270],
)
@pytest.mark.parametrize(
    "pole",
    [-90.0, 90.0],
)
def test_direction_continuity_near_poles(
    azimuth,
    pole,
):
    exact = CelestialDisk(
        azimuth,
        pole,
        0.53,
    )

    nearby = CelestialDisk(
        azimuth,
        np.nextafter(pole, 0.0),
        0.53,
    )

    points = [
        [0.0, 0.0],
        [1.0, 0.0],
        [0.0, 1.0],
        [0.0, -1.0],
        [0.3, 0.4],
    ]

    np.testing.assert_allclose(
        exact.directions_at(points),
        nearby.directions_at(points),
        rtol=0.0,
        atol=ATOL,
    )


@pytest.mark.parametrize(
    "azimuth",
    [0, 90, 180, 270],
)
@pytest.mark.parametrize(
    "pole",
    [-90.0, 90.0],
)
def test_disk_crosses_pole(azimuth, pole):
    altitude = math.copysign(89.9, pole)

    disk = CelestialDisk(
        azimuth,
        altitude,
        0.53,
    )

    y = math.copysign(1.0, pole)

    direction = disk.direction_at(0.0, y)

    expected_altitude = math.copysign(
        180.0 - (89.9 + 0.265),
        pole,
    )

    actual_altitude = direction_altitude_deg(
        direction
    )

    assert actual_altitude == pytest.approx(
        expected_altitude,
        rel=0.0,
        abs=1e-10,
    )

    actual_azimuth = math.degrees(
        math.atan2(
            direction[0],
            direction[1],
        )
    ) % 360.0

    expected_azimuth = (
        azimuth + 180.0
    ) % 360.0

    error = (
        actual_azimuth
        - expected_azimuth
        + 180.0
    ) % 360.0 - 180.0

    assert abs(error) <= 1e-10


# ============================================================
# Geometric horizon
# ============================================================


@pytest.mark.parametrize(
    "altitude",
    [
        -1.0,
        -0.5,
        -0.265,
        -0.2,
        -0.1,
        -1e-9,
        0.0,
        1e-9,
        0.1,
        0.2,
        0.265,
        0.5,
        1.0,
    ],
)
@pytest.mark.parametrize(
    "azimuth",
    [0, 90, 184.115221],
)
def test_horizon_vertical_extremes(
    altitude,
    azimuth,
):
    disk = CelestialDisk(
        azimuth,
        altitude,
        0.53,
    )

    top = disk.direction_at(0.0, 1.0)
    center = disk.direction_at(0.0, 0.0)
    bottom = disk.direction_at(0.0, -1.0)

    assert direction_altitude_deg(top) == pytest.approx(
        altitude + 0.265,
        rel=0.0,
        abs=1e-10,
    )

    assert direction_altitude_deg(center) == pytest.approx(
        altitude,
        rel=0.0,
        abs=1e-10,
    )

    assert direction_altitude_deg(bottom) == pytest.approx(
        altitude - 0.265,
        rel=0.0,
        abs=1e-10,
    )


@pytest.mark.parametrize(
    "altitude",
    [-1.0, -0.5, -0.3],
)
def test_entire_disk_below_horizon(altitude):
    disk = CelestialDisk(
        135,
        altitude,
        0.53,
    )

    angles = np.linspace(
        0.0,
        2.0 * math.pi,
        360,
        endpoint=False,
    )

    points = np.column_stack(
        (np.cos(angles), np.sin(angles))
    )

    directions = disk.directions_at(points)

    assert np.all(directions[:, 2] < 0.0)


@pytest.mark.parametrize(
    "altitude",
    [0.3, 0.5, 1.0],
)
def test_entire_disk_above_horizon(altitude):
    disk = CelestialDisk(
        135,
        altitude,
        0.53,
    )

    angles = np.linspace(
        0.0,
        2.0 * math.pi,
        360,
        endpoint=False,
    )

    points = np.column_stack(
        (np.cos(angles), np.sin(angles))
    )

    directions = disk.directions_at(points)

    assert np.all(directions[:, 2] > 0.0)


@pytest.mark.parametrize(
    "altitude",
    [-0.2, -0.1, 0.0, 0.1, 0.2],
)
def test_disk_crosses_horizon(altitude):
    disk = CelestialDisk(
        135,
        altitude,
        0.53,
    )

    top = disk.direction_at(0.0, 1.0)
    bottom = disk.direction_at(0.0, -1.0)

    assert top[2] > 0.0
    assert bottom[2] < 0.0


def test_horizon_mirror_symmetry():
    rng = np.random.default_rng(42)

    count = 5000

    radii = np.sqrt(rng.random(count))
    angles = rng.uniform(
        0.0,
        math.pi,
        count,
    )

    upper = np.column_stack(
        (
            radii * np.cos(angles),
            radii * np.sin(angles),
        )
    )

    lower = upper.copy()
    lower[:, 1] *= -1.0

    disk = CelestialDisk(135, 0.0, 0.53)

    upper_directions = disk.directions_at(upper)
    lower_directions = disk.directions_at(lower)

    np.testing.assert_allclose(
        upper_directions[:, :2],
        lower_directions[:, :2],
        rtol=0.0,
        atol=ATOL,
    )

    np.testing.assert_allclose(
        upper_directions[:, 2],
        -lower_directions[:, 2],
        rtol=0.0,
        atol=ATOL,
    )

    assert np.all(upper_directions[:, 2] > 0.0)
    assert np.all(lower_directions[:, 2] < 0.0)


def test_horizon_fraction_monotonicity():
    rng = np.random.default_rng(42)

    count = 10000

    radii = np.sqrt(rng.random(count))
    angles = rng.uniform(
        0.0,
        2.0 * math.pi,
        count,
    )

    points = np.column_stack(
        (
            radii * np.cos(angles),
            radii * np.sin(angles),
        )
    )

    altitudes = [
        -0.5,
        -0.3,
        -0.265,
        -0.2,
        -0.1,
        0.0,
        0.1,
        0.2,
        0.265,
        0.3,
        0.5,
    ]

    fractions = []

    for altitude in altitudes:
        disk = CelestialDisk(
            135,
            altitude,
            0.53,
        )

        directions = disk.directions_at(points)

        fractions.append(
            np.mean(directions[:, 2] > 0.0)
        )

    fractions = np.asarray(fractions)

    assert fractions[0] == 0.0
    assert fractions[-1] == 1.0
    assert np.all(np.diff(fractions) >= 0.0)


# ============================================================
# Extreme angular diameters
# ============================================================


@pytest.mark.parametrize(
    "diameter",
    [
        1e-300,
        1e-12,
        1e-9,
        1e-6,
        0.001,
        0.5,
        0.6,
        1.0,
        10.0,
        90.0,
        179.999999,
        np.nextafter(180.0, 0.0),
    ],
)
def test_extreme_angular_diameter(diameter):
    disk = CelestialDisk(
        135,
        45,
        diameter,
    )

    points = np.array(
        [
            [0.0, 0.0],
            [0.25, 0.0],
            [0.5, 0.0],
            [1.0, 0.0],
            [-1.0, 0.0],
            [0.0, 1.0],
            [0.0, -1.0],
            [0.3, 0.4],
            [0.6, 0.8],
        ]
    )

    directions = disk.directions_at(points)

    assert np.isfinite(directions).all()

    np.testing.assert_allclose(
        np.linalg.norm(directions, axis=1),
        np.ones(len(points)),
        rtol=0.0,
        atol=ATOL,
    )

    for point, direction in zip(
        points,
        directions,
        strict=True,
    ):
        expected = (
            math.hypot(*point)
            * disk.angular_radius_rad
        )

        actual = angular_separation_rad(
            disk.center_direction,
            direction,
        )

        assert actual == pytest.approx(
            expected,
            rel=0.0,
            abs=ATOL,
        )
