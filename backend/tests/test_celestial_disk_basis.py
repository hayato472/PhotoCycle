
"""Unit tests for celestial disk directions and local bases."""

import math

import numpy as np
import pytest

from src.algorithm.visibility.celestial_disk import (
    CelestialDisk,
)


ATOL = 1e-12


# ============================================================
# Known center directions
# ============================================================


@pytest.mark.parametrize(
    "azimuth, altitude, expected",
    [
        (0, 0, [0, 1, 0]),
        (90, 0, [1, 0, 0]),
        (180, 0, [0, -1, 0]),
        (270, 0, [-1, 0, 0]),
        (360, 0, [0, 1, 0]),
        (-90, 0, [-1, 0, 0]),
        (450, 0, [1, 0, 0]),
        (720, 0, [0, 1, 0]),
        (
            45,
            0,
            [math.sqrt(0.5), math.sqrt(0.5), 0],
        ),
        (
            90,
            30,
            [math.sqrt(3) / 2, 0, 0.5],
        ),
        (
            0,
            30,
            [0, math.sqrt(3) / 2, 0.5],
        ),
        (
            90,
            -30,
            [math.sqrt(3) / 2, 0, -0.5],
        ),
    ],
)
def test_known_center_direction(
    azimuth,
    altitude,
    expected,
):
    disk = CelestialDisk(
        azimuth,
        altitude,
        0.53,
    )

    np.testing.assert_allclose(
        disk.center_direction,
        expected,
        rtol=0.0,
        atol=ATOL,
    )


# ============================================================
# Known horizontal and vertical bases
# ============================================================


@pytest.mark.parametrize(
    "azimuth, expected",
    [
        (0, [1, 0, 0]),
        (90, [0, -1, 0]),
        (180, [-1, 0, 0]),
        (270, [0, 1, 0]),
        (
            45,
            [math.sqrt(0.5), -math.sqrt(0.5), 0],
        ),
        (
            135,
            [-math.sqrt(0.5), -math.sqrt(0.5), 0],
        ),
    ],
)
def test_known_horizontal_basis(
    azimuth,
    expected,
):
    disk = CelestialDisk(
        azimuth,
        30,
        0.53,
    )

    np.testing.assert_allclose(
        disk.horizontal_basis,
        expected,
        rtol=0.0,
        atol=ATOL,
    )


@pytest.mark.parametrize(
    "azimuth, altitude, expected",
    [
        (0, 0, [0, 0, 1]),
        (90, 0, [0, 0, 1]),
        (180, 0, [0, 0, 1]),
        (270, 0, [0, 0, 1]),
        (
            0,
            30,
            [0, -0.5, math.sqrt(3) / 2],
        ),
        (
            90,
            30,
            [-0.5, 0, math.sqrt(3) / 2],
        ),
        (
            180,
            30,
            [0, 0.5, math.sqrt(3) / 2],
        ),
        (
            270,
            30,
            [0.5, 0, math.sqrt(3) / 2],
        ),
        (
            90,
            -30,
            [0.5, 0, math.sqrt(3) / 2],
        ),
    ],
)
def test_known_vertical_basis(
    azimuth,
    altitude,
    expected,
):
    disk = CelestialDisk(
        azimuth,
        altitude,
        0.53,
    )

    np.testing.assert_allclose(
        disk.vertical_basis,
        expected,
        rtol=0.0,
        atol=ATOL,
    )


# ============================================================
# Output contracts
# ============================================================


@pytest.mark.parametrize(
    "attribute, expected_shape",
    [
        ("center_direction", (3,)),
        ("horizontal_basis", (3,)),
        ("vertical_basis", (3,)),
        ("basis_matrix", (3, 3)),
    ],
)
def test_output_contract(
    attribute,
    expected_shape,
):
    disk = CelestialDisk(
        135,
        45,
        0.53,
    )

    result = getattr(disk, attribute)

    assert isinstance(result, np.ndarray)
    assert result.shape == expected_shape
    assert result.dtype == np.float64
    assert np.isfinite(result).all()


# ============================================================
# Orthogonality and normalization
# ============================================================


@pytest.mark.parametrize(
    "azimuth",
    [
        0,
        45,
        90,
        135,
        180,
        225,
        270,
        315,
        359.999999,
    ],
)
@pytest.mark.parametrize(
    "altitude",
    [
        -90,
        -89.999999,
        -45,
        -0.265,
        0,
        0.265,
        45,
        89.999999,
        90,
    ],
)
def test_orthonormal_basis(
    azimuth,
    altitude,
):
    disk = CelestialDisk(
        azimuth,
        altitude,
        0.53,
    )

    c = disk.center_direction
    u = disk.horizontal_basis
    v = disk.vertical_basis

    for vector in (c, u, v):
        assert np.linalg.norm(vector) == pytest.approx(
            1.0,
            rel=0.0,
            abs=ATOL,
        )

    assert np.dot(c, u) == pytest.approx(
        0.0,
        abs=ATOL,
    )

    assert np.dot(c, v) == pytest.approx(
        0.0,
        abs=ATOL,
    )

    assert np.dot(u, v) == pytest.approx(
        0.0,
        abs=ATOL,
    )

    np.testing.assert_allclose(
        np.cross(u, v),
        -c,
        rtol=0.0,
        atol=ATOL,
    )


# ============================================================
# Basis matrix
# ============================================================


@pytest.mark.parametrize(
    "azimuth, altitude",
    [
        (0, 0),
        (90, 30),
        (135, 45),
        (180, -45),
        (270, 89.999999),
        (0, 90),
        (135, -90),
        (184.115221, 31.404772),
        (173.988353, 40.465217),
    ],
)
def test_basis_matrix(
    azimuth,
    altitude,
):
    disk = CelestialDisk(
        azimuth,
        altitude,
        0.53,
    )

    matrix = disk.basis_matrix

    np.testing.assert_array_equal(
        matrix[:, 0],
        disk.horizontal_basis,
    )

    np.testing.assert_array_equal(
        matrix[:, 1],
        disk.vertical_basis,
    )

    np.testing.assert_array_equal(
        matrix[:, 2],
        disk.center_direction,
    )

    np.testing.assert_allclose(
        matrix.T @ matrix,
        np.eye(3),
        rtol=0.0,
        atol=ATOL,
    )

    np.testing.assert_allclose(
        matrix @ matrix.T,
        np.eye(3),
        rtol=0.0,
        atol=ATOL,
    )

    assert np.linalg.det(matrix) == pytest.approx(
        -1.0,
        rel=0.0,
        abs=ATOL,
    )

    np.testing.assert_allclose(
        np.linalg.inv(matrix),
        matrix.T,
        rtol=0.0,
        atol=ATOL,
    )


# ============================================================
# Zenith and nadir
# ============================================================


@pytest.mark.parametrize(
    "azimuth",
    [0, 45, 90, 135, 180, 270, 359.999],
)
@pytest.mark.parametrize(
    "altitude, expected",
    [
        (90, [0, 0, 1]),
        (-90, [0, 0, -1]),
    ],
)
def test_exact_polar_center(
    azimuth,
    altitude,
    expected,
):
    disk = CelestialDisk(
        azimuth,
        altitude,
        0.53,
    )

    np.testing.assert_array_equal(
        disk.center_direction,
        expected,
    )

    assert disk.horizontal_basis[2] == 0.0
    assert disk.vertical_basis[2] == 0.0


@pytest.mark.parametrize(
    "azimuth",
    [0, 45, 90, 180, 270],
)
@pytest.mark.parametrize(
    "pole",
    [-90.0, 90.0],
)
def test_polar_continuity(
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

    np.testing.assert_allclose(
        exact.basis_matrix,
        nearby.basis_matrix,
        rtol=0.0,
        atol=ATOL,
    )


def test_polar_basis_orientation():
    north = CelestialDisk(0, 90, 0.53)
    east = CelestialDisk(90, 90, 0.53)

    np.testing.assert_array_equal(
        north.center_direction,
        east.center_direction,
    )

    assert not np.allclose(
        north.horizontal_basis,
        east.horizontal_basis,
    )

    assert not np.allclose(
        north.vertical_basis,
        east.vertical_basis,
    )


# ============================================================
# Azimuth periodicity
# ============================================================


@pytest.mark.parametrize(
    "azimuth",
    [0, 30, 90, 135, 270],
)
@pytest.mark.parametrize(
    "altitude",
    [-90, -30, 0, 30, 90],
)
def test_basis_azimuth_periodicity(
    azimuth,
    altitude,
):
    reference = CelestialDisk(
        azimuth,
        altitude,
        0.53,
    )

    for turns in (-10, -2, -1, 1, 2, 10):
        other = CelestialDisk(
            azimuth + turns * 360,
            altitude,
            0.53,
        )

        np.testing.assert_array_equal(
            reference.basis_matrix,
            other.basis_matrix,
        )


# ============================================================
# Diameter independence
# ============================================================


@pytest.mark.parametrize(
    "diameter",
    [
        1e-300,
        1e-12,
        0.001,
        0.53,
        0.6,
        10.0,
        90.0,
        179.999999,
    ],
)
def test_basis_independent_of_diameter(
    diameter,
):
    reference = CelestialDisk(
        135,
        45,
        0.53,
    )

    other = CelestialDisk(
        135,
        45,
        diameter,
    )

    np.testing.assert_array_equal(
        reference.basis_matrix,
        other.basis_matrix,
    )


# ============================================================
# Independent reference using finite differences
# ============================================================


def reference_center(
    azimuth_rad,
    altitude_rad,
):
    """Independent spherical coordinate reference."""

    return np.array(
        [
            math.cos(altitude_rad)
            * math.sin(azimuth_rad),

            math.cos(altitude_rad)
            * math.cos(azimuth_rad),

            math.sin(altitude_rad),
        ],
        dtype=np.float64,
    )


@pytest.mark.parametrize(
    "azimuth, altitude",
    [
        (0, 0),
        (45, 30),
        (90, -30),
        (135, 45),
        (180, -45),
        (270, 60),
        (359.9, -60),
        (184.115221, 31.404772),
        (173.988353, 40.465217),
    ],
)
def test_basis_matches_direction_derivatives(
    azimuth,
    altitude,
):
    disk = CelestialDisk(
        azimuth,
        altitude,
        0.53,
    )

    a = math.radians(azimuth)
    h = math.radians(altitude)

    step = 1e-5

    horizontal = (
        reference_center(a + step, h)
        - reference_center(a - step, h)
    ) / (2 * step)

    vertical = (
        reference_center(a, h + step)
        - reference_center(a, h - step)
    ) / (2 * step)

    horizontal /= np.linalg.norm(horizontal)
    vertical /= np.linalg.norm(vertical)

    np.testing.assert_allclose(
        disk.horizontal_basis,
        horizontal,
        rtol=0.0,
        atol=1e-9,
    )

    np.testing.assert_allclose(
        disk.vertical_basis,
        vertical,
        rtol=0.0,
        atol=1e-9,
    )


# ============================================================
# Randomized orthogonality verification
# ============================================================


def test_random_orthonormal_bases():
    rng = np.random.default_rng(42)

    count = 1000

    azimuths = rng.uniform(
        -3600,
        3600,
        size=count,
    )

    altitudes = rng.uniform(
        -90,
        90,
        size=count,
    )

    diameters = rng.uniform(
        0.001,
        179.999999,
        size=count,
    )

    for a, h, d in zip(
        azimuths,
        altitudes,
        diameters,
        strict=True,
    ):
        disk = CelestialDisk(a, h, d)

        matrix = disk.basis_matrix

        assert np.isfinite(matrix).all()

        np.testing.assert_allclose(
            matrix.T @ matrix,
            np.eye(3),
            rtol=0.0,
            atol=ATOL,
        )

        assert np.linalg.det(matrix) == pytest.approx(
            -1.0,
            rel=0.0,
            abs=ATOL,
        )


# ============================================================
# Output isolation and repeatability
# ============================================================


@pytest.mark.parametrize(
    "attribute",
    [
        "center_direction",
        "horizontal_basis",
        "vertical_basis",
        "basis_matrix",
    ],
)
def test_output_isolation(attribute):
    disk = CelestialDisk(
        135,
        45,
        0.53,
    )

    expected = getattr(
        disk,
        attribute,
    ).copy()

    first = getattr(disk, attribute)
    second = getattr(disk, attribute)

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
        getattr(disk, attribute),
        expected,
    )


@pytest.mark.parametrize(
    "attribute",
    [
        "center_direction",
        "horizontal_basis",
        "vertical_basis",
        "basis_matrix",
    ],
)
def test_output_repeatability(attribute):
    disk = CelestialDisk(
        135,
        45,
        0.53,
    )

    expected = getattr(
        disk,
        attribute,
    )

    for _ in range(20):
        np.testing.assert_array_equal(
            getattr(disk, attribute),
            expected,
        )


# ============================================================
# Realistic celestial positions
# ============================================================


@pytest.mark.parametrize(
    "azimuth, altitude, diameter, expected",
    [
        (
            184.11522101426203,
            31.404772109165524,
            0.5419459981275301,
            [-0.06124976, -0.85130685, 0.52108072],
        ),
        (
            173.98835349872942,
            40.46521663951192,
            0.514912836854813,
            [0.07967906, -0.75661617, 0.64898630],
        ),
    ],
    ids=["sun", "moon"],
)
def test_realistic_center_direction(
    azimuth,
    altitude,
    diameter,
    expected,
):
    disk = CelestialDisk(
        azimuth,
        altitude,
        diameter,
    )

    np.testing.assert_allclose(
        disk.center_direction,
        expected,
        rtol=0.0,
        atol=1e-8,
    )

    np.testing.assert_allclose(
        disk.basis_matrix.T @ disk.basis_matrix,
        np.eye(3),
        rtol=0.0,
        atol=ATOL,
    )
