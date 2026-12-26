
"""Unit tests for celestial disk direction generation."""

import math

import numpy as np
import pytest

from src.algorithm.visibility.celestial_disk import (
    CelestialDisk,
)


ATOL = 1e-12

DISK_CONFIGURATIONS = [
    (0, 0, 0.53),
    (90, 30, 0.53),
    (135, 45, 0.53),
    (180, -30, 0.53),
    (270, 90, 0.53),
    (45, -90, 0.53),
    (359.999, 89.999, 0.6),
    (184.115221, 31.404772, 0.541946),
    (173.988353, 40.465217, 0.514913),
    (135, 45, 179.999999),
]

DISK_POINTS = [
    (0.0, 0.0),
    (0.25, 0.0),
    (0.5, 0.0),
    (1.0, 0.0),
    (-1.0, 0.0),
    (0.0, 1.0),
    (0.0, -1.0),
    (0.3, 0.4),
    (-0.3, 0.4),
    (0.3, -0.4),
    (-0.3, -0.4),
    (0.6, 0.8),
    (-0.6, -0.8),
]


def angular_separation_rad(first, second):
    """Stable angular separation between unit vectors."""

    cross_norm = np.linalg.norm(
        np.cross(first, second)
    )

    dot = np.dot(first, second)

    return math.atan2(
        float(cross_norm),
        float(dot),
    )


def random_disk_points(count, seed=42):
    """Generate reproducible points inside a unit disk."""

    rng = np.random.default_rng(seed)

    radii = np.sqrt(
        rng.uniform(0.0, 1.0, count)
    )

    angles = rng.uniform(
        0.0,
        2.0 * math.pi,
        count,
    )

    return np.column_stack(
        (
            radii * np.cos(angles),
            radii * np.sin(angles),
        )
    )


# ============================================================
# Center direction
# ============================================================


@pytest.mark.parametrize(
    "azimuth, altitude, diameter",
    DISK_CONFIGURATIONS,
)
def test_center_direction(
    azimuth,
    altitude,
    diameter,
):
    disk = CelestialDisk(
        azimuth,
        altitude,
        diameter,
    )

    single = disk.direction_at(0.0, 0.0)

    batch = disk.directions_at(
        [[0.0, 0.0]]
    )

    np.testing.assert_allclose(
        single,
        disk.center_direction,
        rtol=0.0,
        atol=ATOL,
    )

    np.testing.assert_array_equal(
        single,
        batch[0],
    )


# ============================================================
# Output contracts
# ============================================================


@pytest.mark.parametrize(
    "x, y",
    DISK_POINTS,
)
def test_single_output_contract(x, y):
    disk = CelestialDisk(
        135,
        45,
        0.53,
    )

    direction = disk.direction_at(x, y)

    assert isinstance(direction, np.ndarray)
    assert direction.shape == (3,)
    assert direction.dtype == np.float64
    assert np.isfinite(direction).all()

    assert np.linalg.norm(direction) == pytest.approx(
        1.0,
        rel=0.0,
        abs=ATOL,
    )


@pytest.mark.parametrize(
    "count",
    [1, 19, 61, 127, 253, 1000, 10000],
)
def test_batch_output_contract(count):
    disk = CelestialDisk(
        135,
        45,
        0.53,
    )

    points = random_disk_points(count)

    directions = disk.directions_at(points)

    assert isinstance(directions, np.ndarray)
    assert directions.shape == (count, 3)
    assert directions.dtype == np.float64
    assert np.isfinite(directions).all()

    np.testing.assert_allclose(
        np.linalg.norm(
            directions,
            axis=1,
        ),
        np.ones(count),
        rtol=0.0,
        atol=ATOL,
    )


# ============================================================
# Known directions with independent reference values
# ============================================================


@pytest.mark.parametrize(
    "diameter",
    [
        0.001,
        0.53,
        1.0,
        10.0,
        90.0,
        179.999999,
    ],
)
def test_north_horizon_reference(diameter):
    disk = CelestialDisk(
        0,
        0,
        diameter,
    )

    rho = math.radians(
        diameter / 2.0
    )

    sin_rho = math.sin(rho)
    cos_rho = math.cos(rho)

    points = [
        [0, 0],
        [1, 0],
        [-1, 0],
        [0, 1],
        [0, -1],
    ]

    expected = [
        [0, 1, 0],
        [sin_rho, cos_rho, 0],
        [-sin_rho, cos_rho, 0],
        [0, cos_rho, sin_rho],
        [0, cos_rho, -sin_rho],
    ]

    np.testing.assert_allclose(
        disk.directions_at(points),
        expected,
        rtol=0.0,
        atol=ATOL,
    )


@pytest.mark.parametrize(
    "radius",
    [0.0, 0.1, 0.25, 0.5, 0.75, 1.0],
)
def test_interior_reference(radius):
    disk = CelestialDisk(
        0,
        0,
        0.53,
    )

    theta = math.radians(
        0.53 / 2.0
    ) * radius

    expected = [
        math.sin(theta),
        math.cos(theta),
        0.0,
    ]

    np.testing.assert_allclose(
        disk.direction_at(radius, 0.0),
        expected,
        rtol=0.0,
        atol=ATOL,
    )


# ============================================================
# Angular distance from disk center
# ============================================================


@pytest.mark.parametrize(
    "azimuth, altitude, diameter",
    DISK_CONFIGURATIONS,
)
@pytest.mark.parametrize(
    "x, y",
    DISK_POINTS,
)
def test_angular_distance_from_center(
    azimuth,
    altitude,
    diameter,
    x,
    y,
):
    disk = CelestialDisk(
        azimuth,
        altitude,
        diameter,
    )

    direction = disk.direction_at(x, y)

    radius = math.hypot(x, y)

    expected = (
        disk.angular_radius_rad
        * radius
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


# ============================================================
# Disk coordinate orientation
# ============================================================


@pytest.mark.parametrize(
    "azimuth, altitude, diameter",
    DISK_CONFIGURATIONS,
)
def test_horizontal_orientation(
    azimuth,
    altitude,
    diameter,
):
    disk = CelestialDisk(
        azimuth,
        altitude,
        diameter,
    )

    positive = disk.direction_at(1, 0)
    negative = disk.direction_at(-1, 0)

    u = disk.horizontal_basis
    v = disk.vertical_basis

    assert np.dot(positive, u) > 0.0
    assert np.dot(negative, u) < 0.0

    assert np.dot(positive, v) == pytest.approx(
        0.0,
        abs=ATOL,
    )

    assert np.dot(negative, v) == pytest.approx(
        0.0,
        abs=ATOL,
    )


@pytest.mark.parametrize(
    "azimuth, altitude, diameter",
    DISK_CONFIGURATIONS,
)
def test_vertical_orientation(
    azimuth,
    altitude,
    diameter,
):
    disk = CelestialDisk(
        azimuth,
        altitude,
        diameter,
    )

    positive = disk.direction_at(0, 1)
    negative = disk.direction_at(0, -1)

    u = disk.horizontal_basis
    v = disk.vertical_basis

    assert np.dot(positive, v) > 0.0
    assert np.dot(negative, v) < 0.0

    assert np.dot(positive, u) == pytest.approx(
        0.0,
        abs=ATOL,
    )

    assert np.dot(negative, u) == pytest.approx(
        0.0,
        abs=ATOL,
    )


# ============================================================
# Single and batch consistency
# ============================================================


@pytest.mark.parametrize(
    "azimuth, altitude, diameter",
    DISK_CONFIGURATIONS,
)
def test_single_batch_consistency(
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
        DISK_POINTS,
        dtype=np.float64,
    )

    batch = disk.directions_at(points)

    individual = np.array(
        [
            disk.direction_at(x, y)
            for x, y in points
        ]
    )

    np.testing.assert_allclose(
        batch,
        individual,
        rtol=0.0,
        atol=ATOL,
    )


@pytest.mark.parametrize(
    "count",
    [19, 61, 127, 253, 1000],
)
def test_random_single_batch_consistency(count):
    disk = CelestialDisk(
        184.115221,
        31.404772,
        0.541946,
    )

    points = random_disk_points(count)

    batch = disk.directions_at(points)

    individual = np.array(
        [
            disk.direction_at(x, y)
            for x, y in points
        ]
    )

    np.testing.assert_allclose(
        batch,
        individual,
        rtol=0.0,
        atol=ATOL,
    )


# ============================================================
# Batch ordering and duplicate coordinates
# ============================================================


def test_batch_order_preservation():
    disk = CelestialDisk(
        135,
        45,
        0.53,
    )

    points = random_disk_points(1000)

    rng = np.random.default_rng(42)

    indices = rng.permutation(
        len(points)
    )

    original = disk.directions_at(points)

    shuffled = disk.directions_at(
        points[indices]
    )

    np.testing.assert_allclose(
        shuffled,
        original[indices],
        rtol=0.0,
        atol=ATOL,
    )


def test_duplicate_coordinates():
    disk = CelestialDisk(
        135,
        45,
        0.53,
    )

    points = np.repeat(
        [[0.3, 0.4]],
        repeats=100,
        axis=0,
    )

    directions = disk.directions_at(points)

    expected = np.repeat(
        directions[:1],
        repeats=100,
        axis=0,
    )

    np.testing.assert_array_equal(
        directions,
        expected,
    )


def test_batch_partition_consistency():
    disk = CelestialDisk(
        135,
        45,
        0.53,
    )

    points = random_disk_points(1000)

    whole = disk.directions_at(points)

    chunks = np.array_split(
        points,
        7,
    )

    combined = np.concatenate(
        [
            disk.directions_at(chunk)
            for chunk in chunks
        ],
        axis=0,
    )

    np.testing.assert_allclose(
        whole,
        combined,
        rtol=0.0,
        atol=ATOL,
    )


# ============================================================
# Input preservation
# ============================================================


@pytest.mark.parametrize(
    "count",
    [1, 127, 1000, 10000],
)
def test_input_preservation(count):
    disk = CelestialDisk(
        135,
        45,
        0.53,
    )

    points = random_disk_points(count)

    original = points.copy()

    disk.directions_at(points)

    np.testing.assert_array_equal(
        points,
        original,
    )


def test_readonly_input():
    disk = CelestialDisk(
        135,
        45,
        0.53,
    )

    points = random_disk_points(1000)

    expected = disk.directions_at(points)

    points.setflags(write=False)

    actual = disk.directions_at(points)

    assert not points.flags.writeable

    np.testing.assert_array_equal(
        actual,
        expected,
    )


# ============================================================
# Output isolation
# ============================================================


def test_single_output_isolation():
    disk = CelestialDisk(
        135,
        45,
        0.53,
    )

    expected = disk.direction_at(
        0.3,
        0.4,
    ).copy()

    first = disk.direction_at(0.3, 0.4)
    second = disk.direction_at(0.3, 0.4)

    assert not np.shares_memory(
        first,
        second,
    )

    first[...] = 999.0

    np.testing.assert_array_equal(
        second,
        expected,
    )

    np.testing.assert_array_equal(
        disk.direction_at(0.3, 0.4),
        expected,
    )


def test_batch_output_isolation():
    disk = CelestialDisk(
        135,
        45,
        0.53,
    )

    points = random_disk_points(127)

    expected = disk.directions_at(
        points
    ).copy()

    first = disk.directions_at(points)
    second = disk.directions_at(points)

    assert not np.shares_memory(
        first,
        second,
    )

    assert not np.shares_memory(
        first,
        points,
    )

    first[...] = 999.0

    np.testing.assert_array_equal(
        second,
        expected,
    )

    np.testing.assert_array_equal(
        disk.directions_at(points),
        expected,
    )


# ============================================================
# Repeatability
# ============================================================


@pytest.mark.parametrize(
    "count",
    [19, 127, 1000],
)
def test_repeatability(count):
    disk = CelestialDisk(
        135,
        45,
        0.53,
    )

    points = random_disk_points(count)

    expected = disk.directions_at(points)

    for _ in range(20):
        np.testing.assert_array_equal(
            disk.directions_at(points),
            expected,
        )


# ============================================================
# Realistic celestial disks
# ============================================================


@pytest.mark.parametrize(
    "azimuth, altitude, diameter",
    [
        (
            184.11522101426203,
            31.404772109165524,
            0.5419459981275301,
        ),
        (
            173.98835349872942,
            40.46521663951192,
            0.514912836854813,
        ),
    ],
    ids=["sun", "moon"],
)
def test_realistic_celestial_disk(
    azimuth,
    altitude,
    diameter,
):
    disk = CelestialDisk(
        azimuth,
        altitude,
        diameter,
    )

    points = random_disk_points(10000)

    directions = disk.directions_at(points)

    cross_norms = np.linalg.norm(
        np.cross(
            directions,
            disk.center_direction,
        ),
        axis=1,
    )

    dots = (
        directions
        @ disk.center_direction
    )

    actual_angles = np.arctan2(
        cross_norms,
        dots,
    )

    expected_angles = (
        np.linalg.norm(points, axis=1)
        * disk.angular_radius_rad
    )

    np.testing.assert_allclose(
        actual_angles,
        expected_angles,
        rtol=0.0,
        atol=ATOL,
    )

    assert np.all(
        actual_angles
        <= disk.angular_radius_rad + ATOL
    )

    assert np.all(
        directions[:, 2] > 0.0
    )
