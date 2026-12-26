
"""Unit tests for the celestial disk data model."""

import math

from dataclasses import FrozenInstanceError, is_dataclass
from fractions import Fraction

import numpy as np
import pytest

from src.algorithm.visibility.celestial_disk import (
    CelestialDisk,
)


# ============================================================
# Basic construction
# ============================================================


def test_basic_construction():
    disk = CelestialDisk(
        azimuth_deg=90.0,
        altitude_deg=30.0,
        angular_diameter_deg=0.53,
    )

    assert disk.azimuth_deg == 90.0
    assert disk.altitude_deg == 30.0
    assert disk.angular_diameter_deg == 0.53


def test_positional_and_keyword_construction():
    positional = CelestialDisk(90, 30, 0.53)

    keyword = CelestialDisk(
        azimuth_deg=90,
        altitude_deg=30,
        angular_diameter_deg=0.53,
    )

    assert positional == keyword


def test_dataclass_model():
    disk = CelestialDisk(90, 30, 0.53)

    assert is_dataclass(disk)


def test_slots_enabled():
    disk = CelestialDisk(90, 30, 0.53)

    assert not hasattr(disk, "__dict__")


# ============================================================
# Numeric type normalization
# ============================================================


@pytest.mark.parametrize(
    "azimuth, altitude, diameter",
    [
        (90, 30, 1),
        (90.0, 30.0, 0.53),
        (
            np.int32(90),
            np.int64(30),
            np.float64(0.53),
        ),
        (
            np.float16(90),
            np.float32(30),
            np.float32(0.53),
        ),
        (
            np.longdouble(90),
            np.longdouble(30),
            np.longdouble(0.53),
        ),
        (
            Fraction(90, 1),
            Fraction(30, 1),
            Fraction(53, 100),
        ),
    ],
)
def test_numeric_type_normalization(
    azimuth,
    altitude,
    diameter,
):
    disk = CelestialDisk(
        azimuth,
        altitude,
        diameter,
    )

    assert type(disk.azimuth_deg) is float
    assert type(disk.altitude_deg) is float
    assert type(disk.angular_diameter_deg) is float

    assert disk.azimuth_deg == float(azimuth) % 360.0
    assert disk.altitude_deg == float(altitude)
    assert disk.angular_diameter_deg == float(diameter)


# ============================================================
# Azimuth normalization
# ============================================================


@pytest.mark.parametrize(
    "azimuth, expected",
    [
        (0.0, 0.0),
        (90.0, 90.0),
        (180.0, 180.0),
        (270.0, 270.0),
        (359.999, 359.999),
        (360.0, 0.0),
        (450.0, 90.0),
        (720.0, 0.0),
        (1080.0, 0.0),
        (-90.0, 270.0),
        (-180.0, 180.0),
        (-270.0, 90.0),
        (-360.0, 0.0),
        (-450.0, 270.0),
        (-720.0, 0.0),
        (-0.001, 359.999),
        (360.001, 0.001),
        (360000090.0, 90.0),
        (-360000090.0, 270.0),
    ],
)
def test_azimuth_normalization(
    azimuth,
    expected,
):
    disk = CelestialDisk(
        azimuth,
        30,
        0.53,
    )

    assert disk.azimuth_deg == pytest.approx(
        expected,
        rel=0.0,
        abs=1e-12,
    )

    assert 0.0 <= disk.azimuth_deg < 360.0


@pytest.mark.parametrize(
    "azimuth",
    [
        1e100,
        -1e100,
        1e300,
        -1e300,
        np.finfo(np.float64).max,
        -np.finfo(np.float64).max,
    ],
)
def test_extreme_finite_azimuth(azimuth):
    disk = CelestialDisk(
        azimuth,
        30,
        0.53,
    )

    assert math.isfinite(disk.azimuth_deg)
    assert 0.0 <= disk.azimuth_deg < 360.0


def test_tiny_negative_azimuth():
    disk = CelestialDisk(
        -1e-300,
        30,
        0.53,
    )

    assert disk.azimuth_deg == 0.0
    assert disk.azimuth_deg < 360.0


# ============================================================
# Altitude validation
# ============================================================


@pytest.mark.parametrize(
    "altitude",
    [
        -90.0,
        -89.999999,
        -45.0,
        -0.265,
        -0.000001,
        0.0,
        0.000001,
        0.265,
        45.0,
        89.999999,
        90.0,
    ],
)
def test_valid_altitude(altitude):
    disk = CelestialDisk(
        90,
        altitude,
        0.53,
    )

    assert disk.altitude_deg == altitude


@pytest.mark.parametrize(
    "altitude",
    [
        -91.0,
        91.0,
        -90.000001,
        90.000001,
        np.nextafter(-90.0, -np.inf),
        np.nextafter(90.0, np.inf),
        -1e300,
        1e300,
    ],
)
def test_altitude_outside_range(altitude):
    with pytest.raises(
        ValueError,
        match="altitude_deg",
    ):
        CelestialDisk(
            90,
            altitude,
            0.53,
        )


# ============================================================
# Angular diameter validation
# ============================================================


@pytest.mark.parametrize(
    "diameter",
    [
        1e-300,
        1e-12,
        1e-9,
        1e-6,
        0.001,
        0.45,
        0.53,
        0.6,
        1.0,
        10.0,
        90.0,
        179.999999,
        np.nextafter(180.0, 0.0),
    ],
)
def test_valid_angular_diameter(diameter):
    disk = CelestialDisk(
        90,
        30,
        diameter,
    )

    assert disk.angular_diameter_deg == diameter
    assert disk.angular_radius_deg > 0.0
    assert disk.angular_radius_rad > 0.0


@pytest.mark.parametrize(
    "diameter",
    [
        0.0,
        -0.0,
        -1e-300,
        -0.53,
        -180.0,
        180.0,
        180.000001,
        np.nextafter(180.0, np.inf),
        360.0,
        1e300,
    ],
)
def test_invalid_angular_diameter(diameter):
    with pytest.raises(
        ValueError,
        match="angular_diameter_deg",
    ):
        CelestialDisk(
            90,
            30,
            diameter,
        )


@pytest.mark.parametrize(
    "diameter",
    [
        np.nextafter(0.0, 1.0),
        1e-323,
    ],
)
def test_angular_radius_underflow(diameter):
    assert diameter > 0.0

    assert math.radians(
        float(diameter) / 2.0
    ) == 0.0

    with pytest.raises(
        ValueError,
        match="Angular radius is too small",
    ):
        CelestialDisk(
            90,
            30,
            diameter,
        )


# ============================================================
# Angular radius properties
# ============================================================


@pytest.mark.parametrize(
    "diameter",
    [
        1e-300,
        1e-12,
        0.001,
        0.53,
        1.0,
        10.0,
        90.0,
        179.999999,
    ],
)
def test_angular_radius_deg(diameter):
    disk = CelestialDisk(
        90,
        30,
        diameter,
    )

    assert disk.angular_radius_deg == diameter / 2.0


@pytest.mark.parametrize(
    "diameter",
    [
        1e-300,
        1e-12,
        0.001,
        0.53,
        1.0,
        10.0,
        90.0,
        179.999999,
    ],
)
def test_angular_radius_rad(diameter):
    disk = CelestialDisk(
        90,
        30,
        diameter,
    )

    expected = math.radians(
        diameter / 2.0
    )

    assert disk.angular_radius_rad == expected


def test_known_angular_radius():
    disk = CelestialDisk(
        90,
        30,
        0.53,
    )

    assert disk.angular_radius_deg == 0.265

    assert disk.angular_radius_rad == pytest.approx(
        0.0046251225177849735,
        rel=0.0,
        abs=1e-16,
    )


# ============================================================
# Invalid scalar inputs
# ============================================================


@pytest.mark.parametrize(
    "field",
    [
        "azimuth_deg",
        "altitude_deg",
        "angular_diameter_deg",
    ],
)
@pytest.mark.parametrize(
    "value",
    [
        float("nan"),
        float("inf"),
        float("-inf"),
        True,
        False,
        np.bool_(True),
        "90",
        b"90",
        1 + 2j,
        None,
        [],
        {},
        np.array(1.0),
        np.array([1.0]),
        np.ma.masked,
        np.ma.array(1.0, mask=False),
        10**1000,
    ],
)
def test_invalid_scalar_input(
    field,
    value,
):
    parameters = {
        "azimuth_deg": 90.0,
        "altitude_deg": 30.0,
        "angular_diameter_deg": 0.53,
    }

    parameters[field] = value

    with pytest.raises(
        ValueError,
        match=field,
    ):
        CelestialDisk(**parameters)


# ============================================================
# Immutability
# ============================================================


@pytest.mark.parametrize(
    "field, value",
    [
        ("azimuth_deg", 180.0),
        ("altitude_deg", 60.0),
        ("angular_diameter_deg", 1.0),
    ],
)
def test_frozen_parameters(
    field,
    value,
):
    disk = CelestialDisk(
        90,
        30,
        0.53,
    )

    with pytest.raises(FrozenInstanceError):
        setattr(disk, field, value)

    assert disk.azimuth_deg == 90.0
    assert disk.altitude_deg == 30.0
    assert disk.angular_diameter_deg == 0.53


# ============================================================
# Equality and hashing
# ============================================================


def test_equal_instances():
    first = CelestialDisk(90, 30, 0.53)
    second = CelestialDisk(90, 30, 0.53)

    assert first == second
    assert hash(first) == hash(second)


def test_normalized_instances_are_equal():
    first = CelestialDisk(90, 30, 0.53)
    second = CelestialDisk(450, 30, 0.53)
    third = CelestialDisk(-270, 30, 0.53)

    assert first == second == third

    assert hash(first) == hash(second) == hash(third)


@pytest.mark.parametrize(
    "parameters",
    [
        (91, 30, 0.53),
        (90, 31, 0.53),
        (90, 30, 0.54),
    ],
)
def test_different_instances(parameters):
    reference = CelestialDisk(90, 30, 0.53)
    other = CelestialDisk(*parameters)

    assert reference != other


def test_dictionary_key():
    first = CelestialDisk(90, 30, 0.53)
    second = CelestialDisk(450, 30, 0.53)

    mapping = {
        first: "celestial_disk",
    }

    assert mapping[second] == "celestial_disk"


# ============================================================
# Realistic Sun and Moon parameters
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
def test_realistic_celestial_parameters(
    azimuth,
    altitude,
    diameter,
):
    disk = CelestialDisk(
        azimuth,
        altitude,
        diameter,
    )

    assert disk.azimuth_deg == azimuth
    assert disk.altitude_deg == altitude
    assert disk.angular_diameter_deg == diameter

    assert 0.2 < disk.angular_radius_deg < 0.3

    assert math.isfinite(
        disk.angular_radius_rad
    )
