
"""Mathematical property tests for celestial disks."""

import math

import numpy as np
import pytest

from src.algorithm.visibility.celestial_disk import (
    CelestialDisk,
)


SEED = 42

VECTOR_ATOL = 1e-12
ANGLE_ATOL_DEG = 1e-10
INVERSE_ATOL = 1e-10


DISK_CASES = [
    pytest.param(
        184.115221, 31.404772, 0.541946,
        id="sun",
    ),
    pytest.param(
        173.988353, 40.465217, 0.514913,
        id="moon",
    ),
    pytest.param(
        0.0, 0.0, 0.53,
        id="horizon",
    ),
    pytest.param(
        90.0, 90.0, 0.53,
        id="zenith",
    ),
    pytest.param(
        270.0, -90.0, 0.53,
        id="nadir",
    ),
    pytest.param(
        359.9, -0.1, 0.53,
        id="below_horizon",
    ),
    pytest.param(
        135.0, 45.0, 90.0,
        id="wide_disk",
    ),
    pytest.param(
        225.0, -45.0, 179.999999,
        id="maximum_disk",
    ),
]


# ============================================================
# Independent mathematical helpers
# ============================================================


def random_disk_points(count, seed=SEED):
    rng = np.random.default_rng(seed)

    radii = np.sqrt(rng.random(count))
    angles = rng.uniform(
        0.0,
        2.0 * np.pi,
        count,
    )

    return np.column_stack(
        (
            radii * np.cos(angles),
            radii * np.sin(angles),
        )
    )


def reference_center(azimuth_deg, altitude_deg):
    azimuth = math.radians(azimuth_deg)
    altitude = math.radians(altitude_deg)

    center = np.array(
        [
            math.cos(altitude) * math.sin(azimuth),
            math.cos(altitude) * math.cos(azimuth),
            math.sin(altitude),
        ],
        dtype=np.float64,
    )

    return center / np.linalg.norm(center)


def reference_basis(azimuth_deg, altitude_deg):
    azimuth = math.radians(azimuth_deg)

    center = reference_center(
        azimuth_deg,
        altitude_deg,
    )

    horizontal = np.array(
        [
            math.cos(azimuth),
            -math.sin(azimuth),
            0.0,
        ],
        dtype=np.float64,
    )

    horizontal /= np.linalg.norm(horizontal)

    vertical = np.cross(horizontal, center)
    vertical /= np.linalg.norm(vertical)

    return center, horizontal, vertical


def rodrigues_reference(
    azimuth_deg,
    altitude_deg,
    diameter_deg,
    point,
):
    center, horizontal, vertical = reference_basis(
        azimuth_deg,
        altitude_deg,
    )

    x, y = point
    radius = math.hypot(x, y)

    if radius == 0.0:
        return center

    tangent = (
        x * horizontal + y * vertical
    ) / radius

    axis = np.cross(center, tangent)
    axis /= np.linalg.norm(axis)

    theta = math.radians(
        diameter_deg / 2.0
    ) * radius

    rotated = (
        center * math.cos(theta)
        + np.cross(axis, center) * math.sin(theta)
        + axis
        * np.dot(axis, center)
        * (1.0 - math.cos(theta))
    )

    return rotated / np.linalg.norm(rotated)


def angular_distance_deg(first, second):
    cross = np.cross(first, second)

    cross_norm = np.linalg.norm(
        cross,
        axis=-1,
    )

    dot = np.sum(
        first * second,
        axis=-1,
    )

    return np.degrees(
        np.arctan2(cross_norm, dot)
    )


def rotation_about_up(delta_deg):
    delta = math.radians(delta_deg)

    cosine = math.cos(delta)
    sine = math.sin(delta)

    return np.array(
        [
            [cosine, sine, 0.0],
            [-sine, cosine, 0.0],
            [0.0, 0.0, 1.0],
        ],
        dtype=np.float64,
    )


# ============================================================
# Unit vector and angular distance properties
# ============================================================


@pytest.mark.parametrize(
    "azimuth,altitude,diameter",
    DISK_CASES,
)
def test_unit_vector_property(
    azimuth,
    altitude,
    diameter,
):
    disk = CelestialDisk(
        azimuth,
        altitude,
        diameter,
    )

    points = random_disk_points(1000)
    directions = disk.directions_at(points)

    assert directions.shape == (1000, 3)
    assert directions.dtype == np.float64
    assert np.isfinite(directions).all()

    np.testing.assert_allclose(
        np.linalg.norm(directions, axis=1),
        1.0,
        rtol=0.0,
        atol=VECTOR_ATOL,
    )


@pytest.mark.parametrize(
    "azimuth,altitude,diameter",
    DISK_CASES,
)
def test_radial_angular_distance(
    azimuth,
    altitude,
    diameter,
):
    disk = CelestialDisk(
        azimuth,
        altitude,
        diameter,
    )

    points = random_disk_points(1000)
    directions = disk.directions_at(points)

    expected = (
        np.linalg.norm(points, axis=1)
        * diameter / 2.0
    )

    actual = angular_distance_deg(
        directions,
        disk.center_direction,
    )

    np.testing.assert_allclose(
        actual,
        expected,
        rtol=0.0,
        atol=ANGLE_ATOL_DEG,
    )


# ============================================================
# Independent Rodrigues reference
# ============================================================


@pytest.mark.parametrize(
    "azimuth,altitude,diameter",
    DISK_CASES,
)
def test_rodrigues_reference(
    azimuth,
    altitude,
    diameter,
):
    disk = CelestialDisk(
        azimuth,
        altitude,
        diameter,
    )

    points = np.vstack(
        (
            random_disk_points(100),
            [
                [0.0, 0.0],
                [1.0, 0.0],
                [-1.0, 0.0],
                [0.0, 1.0],
                [0.0, -1.0],
            ],
        )
    )

    actual = disk.directions_at(points)

    expected = np.array(
        [
            rodrigues_reference(
                azimuth,
                altitude,
                diameter,
                point,
            )
            for point in points
        ]
    )

    np.testing.assert_allclose(
        actual,
        expected,
        rtol=0.0,
        atol=VECTOR_ATOL,
    )


# ============================================================
# Inverse mapping
# ============================================================


@pytest.mark.parametrize(
    "azimuth,altitude,diameter",
    DISK_CASES,
)
def test_inverse_disk_mapping(
    azimuth,
    altitude,
    diameter,
):
    disk = CelestialDisk(
        azimuth,
        altitude,
        diameter,
    )

    points = np.vstack(
        (
            random_disk_points(1000),
            [
                [0.0, 0.0],
                [1.0, 0.0],
                [-1.0, 0.0],
                [0.0, 1.0],
                [0.0, -1.0],
            ],
        )
    )

    directions = disk.directions_at(points)

    center, horizontal, vertical = reference_basis(
        azimuth,
        altitude,
    )

    a = directions @ horizontal
    b = directions @ vertical
    q = directions @ center

    tangent_norm = np.hypot(a, b)

    theta = np.arctan2(
        tangent_norm,
        q,
    )

    angular_radius = math.radians(
        diameter / 2.0
    )

    radius = theta / angular_radius

    scale = np.divide(
        radius,
        tangent_norm,
        out=np.zeros_like(radius),
        where=tangent_norm > 1e-15,
    )

    recovered = np.column_stack(
        (
            scale * a,
            scale * b,
        )
    )

    np.testing.assert_allclose(
        recovered,
        points,
        rtol=0.0,
        atol=INVERSE_ATOL,
    )


# ============================================================
# Symmetry properties
# ============================================================


@pytest.mark.parametrize(
    "azimuth,altitude,diameter",
    DISK_CASES,
)
def test_opposite_point_symmetry(
    azimuth,
    altitude,
    diameter,
):
    disk = CelestialDisk(
        azimuth,
        altitude,
        diameter,
    )

    points = random_disk_points(1000)

    positive = disk.directions_at(points)
    negative = disk.directions_at(-points)

    radius = np.linalg.norm(
        points,
        axis=1,
    )

    theta = (
        math.radians(diameter / 2.0)
        * radius
    )

    expected = (
        2.0
        * np.cos(theta)[:, None]
        * disk.center_direction
    )

    np.testing.assert_allclose(
        positive + negative,
        expected,
        rtol=0.0,
        atol=VECTOR_ATOL,
    )


@pytest.mark.parametrize(
    "azimuth,altitude,diameter",
    DISK_CASES,
)
def test_opposite_rim_angular_diameter(
    azimuth,
    altitude,
    diameter,
):
    disk = CelestialDisk(
        azimuth,
        altitude,
        diameter,
    )

    angles = np.linspace(
        0.0,
        2.0 * np.pi,
        360,
        endpoint=False,
    )

    points = np.column_stack(
        (
            np.cos(angles),
            np.sin(angles),
        )
    )

    positive = disk.directions_at(points)
    negative = disk.directions_at(-points)

    actual = angular_distance_deg(
        positive,
        negative,
    )

    np.testing.assert_allclose(
        actual,
        diameter,
        rtol=0.0,
        atol=ANGLE_ATOL_DEG,
    )


# ============================================================
# Azimuth rotation equivariance
# ============================================================


@pytest.mark.parametrize(
    "azimuth",
    [0.0, 90.0, 184.115221, 359.9],
)
@pytest.mark.parametrize(
    "altitude",
    [-90.0, -89.9, 0.0, 31.404772, 89.9, 90.0],
)
@pytest.mark.parametrize(
    "delta",
    [
        -720.0,
        -180.0,
        -90.0,
        -0.117134,
        0.0,
        0.117134,
        45.0,
        90.0,
        180.0,
        360.0,
        720.0,
    ],
)
def test_azimuth_rotation_equivariance(
    azimuth,
    altitude,
    delta,
):
    disk = CelestialDisk(
        azimuth,
        altitude,
        0.53,
    )

    rotated_disk = CelestialDisk(
        azimuth + delta,
        altitude,
        0.53,
    )

    points = random_disk_points(100)

    original = disk.directions_at(points)

    expected = (
        original
        @ rotation_about_up(delta).T
    )

    actual = rotated_disk.directions_at(points)

    np.testing.assert_allclose(
        actual,
        expected,
        rtol=0.0,
        atol=VECTOR_ATOL,
    )

    np.testing.assert_allclose(
        actual[:, 2],
        original[:, 2],
        rtol=0.0,
        atol=VECTOR_ATOL,
    )


# ============================================================
# Pairwise spherical angular distance
# ============================================================


@pytest.mark.parametrize(
    "azimuth,altitude,diameter",
    DISK_CASES,
)
def test_pairwise_spherical_distance(
    azimuth,
    altitude,
    diameter,
):
    disk = CelestialDisk(
        azimuth,
        altitude,
        diameter,
    )

    first_points = random_disk_points(
        1000,
        seed=42,
    )

    second_points = random_disk_points(
        1000,
        seed=43,
    )

    first = disk.directions_at(first_points)
    second = disk.directions_at(second_points)

    actual = angular_distance_deg(
        first,
        second,
    )

    radius = math.radians(diameter / 2.0)

    theta1 = (
        np.linalg.norm(first_points, axis=1)
        * radius
    )

    theta2 = (
        np.linalg.norm(second_points, axis=1)
        * radius
    )

    phi1 = np.arctan2(
        first_points[:, 1],
        first_points[:, 0],
    )

    phi2 = np.arctan2(
        second_points[:, 1],
        second_points[:, 0],
    )

    haversine = (
        np.sin((theta1 - theta2) / 2.0) ** 2
        + np.sin(theta1)
        * np.sin(theta2)
        * np.sin((phi1 - phi2) / 2.0) ** 2
    )

    expected = np.degrees(
        2.0 * np.arcsin(
            np.sqrt(
                np.clip(haversine, 0.0, 1.0)
            )
        )
    )

    tolerance = np.where(
        expected > 179.99,
        1e-5,
        ANGLE_ATOL_DEG,
    )

    assert np.all(
        np.abs(actual - expected) <= tolerance
    )


# ============================================================
# Horizon geometry
# ============================================================


@pytest.mark.parametrize(
    "azimuth",
    [0.0, 90.0, 180.0, 270.0],
)
@pytest.mark.parametrize(
    "altitude",
    [-0.5, -0.265, -0.1, 0.0, 0.1, 0.265, 0.5],
)
def test_horizon_vertical_extent(
    azimuth,
    altitude,
):
    diameter = 0.53

    disk = CelestialDisk(
        azimuth,
        altitude,
        diameter,
    )

    directions = disk.directions_at(
        [
            [0.0, -1.0],
            [0.0, 0.0],
            [0.0, 1.0],
        ]
    )

    actual = np.degrees(
        np.arctan2(
            directions[:, 2],
            np.hypot(
                directions[:, 0],
                directions[:, 1],
            ),
        )
    )

    expected = np.array(
        [
            altitude - diameter / 2.0,
            altitude,
            altitude + diameter / 2.0,
        ]
    )

    np.testing.assert_allclose(
        actual,
        expected,
        rtol=0.0,
        atol=ANGLE_ATOL_DEG,
    )


# ============================================================
# Randomized mathematical stress tests
# ============================================================


@pytest.mark.parametrize(
    "seed",
    [0, 1, 42, 100, 2027],
)
def test_randomized_disk_properties(seed):
    rng = np.random.default_rng(seed)

    for _ in range(50):
        azimuth = rng.uniform(
            -3600.0,
            3600.0,
        )

        altitude = rng.uniform(
            -90.0,
            90.0,
        )

        diameter = math.exp(
            rng.uniform(
                math.log(1e-9),
                math.log(179.999999),
            )
        )

        disk = CelestialDisk(
            azimuth,
            altitude,
            diameter,
        )

        radii = np.sqrt(rng.random(100))

        angles = rng.uniform(
            0.0,
            2.0 * np.pi,
            100,
        )

        points = np.column_stack(
            (
                radii * np.cos(angles),
                radii * np.sin(angles),
            )
        )

        original = points.copy()

        positive = disk.directions_at(points)
        negative = disk.directions_at(-points)

        assert np.isfinite(positive).all()
        assert np.isfinite(negative).all()

        np.testing.assert_allclose(
            np.linalg.norm(positive, axis=1),
            1.0,
            rtol=0.0,
            atol=VECTOR_ATOL,
        )

        np.testing.assert_allclose(
            angular_distance_deg(
                positive,
                disk.center_direction,
            ),
            radii * diameter / 2.0,
            rtol=0.0,
            atol=ANGLE_ATOL_DEG,
        )

        theta = (
            math.radians(diameter / 2.0)
            * radii
        )

        np.testing.assert_allclose(
            positive + negative,
            (
                2.0
                * np.cos(theta)[:, None]
                * disk.center_direction
            ),
            rtol=0.0,
            atol=VECTOR_ATOL,
        )

        np.testing.assert_array_equal(
            points,
            original,
        )
