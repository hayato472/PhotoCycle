"""Tests for production celestial disk sampling."""

import math

import numpy as np
import pytest

from src.algorithm.visibility.celestial_disk import CelestialDisk

from src.algorithm.visibility.disk_sampling import (
    DEFAULT_QUALITY,
    MAX_SAMPLE_COUNT,
    DiskSamples,
    SamplingQuality,
    sample_disk,
    sample_disk_with_count,
)


COUNTS = [1, 16, 64, 256, 1024, 4096]

DIAMETERS = [
    0.0001,
    0.49,
    0.53,
    0.57,
    10.0,
    90.0,
    179.0,
]

ORIENTATIONS = [
    (0.0, 0.0),
    (90.0, 0.0),
    (180.0, 30.0),
    (270.0, -0.1),
    (359.999, 45.0),
    (0.0, 90.0),
    (270.0, -90.0),
]


@pytest.fixture
def disk():
    return CelestialDisk(
        azimuth_deg=135.0,
        altitude_deg=20.0,
        angular_diameter_deg=0.53,
    )


@pytest.mark.parametrize(
    "quality,count",
    [
        (SamplingQuality.FAST, 64),
        (SamplingQuality.STANDARD, 256),
        (SamplingQuality.HIGH, 1024),
    ],
)
def test_quality_modes(disk, quality, count):

    samples = sample_disk(disk, quality)

    assert samples.sample_count == count
    assert samples.actual_count == count


def test_default_quality(disk):

    assert DEFAULT_QUALITY == SamplingQuality.STANDARD
    assert sample_disk(disk).sample_count == 256


@pytest.mark.parametrize("count", COUNTS)
def test_array_contract(disk, count):

    samples = sample_disk_with_count(disk, count)

    arrays = [
        (samples.coordinates, (count, 2)),
        (samples.corrected_coordinates, (count, 2)),
        (samples.directions, (count, 3)),
        (samples.weights, (count,)),
    ]

    for array, shape in arrays:

        assert array.shape == shape
        assert array.dtype == np.float64
        assert np.isfinite(array).all()
        assert not array.flags.writeable


@pytest.mark.parametrize("count", COUNTS)
def test_weights(disk, count):

    samples = sample_disk_with_count(disk, count)

    np.testing.assert_array_equal(
        samples.weights,
        np.full(count, 1.0 / count),
    )

    assert math.fsum(samples.weights) == pytest.approx(
        1.0, abs=1e-12
    )


@pytest.mark.parametrize("count", COUNTS)
def test_equal_area_radial_positions(disk, count):

    samples = sample_disk_with_count(disk, count)

    radii_squared = np.sum(
        samples.coordinates**2,
        axis=1,
    )

    expected = (
        np.arange(count, dtype=np.float64) + 0.5
    ) / count

    np.testing.assert_allclose(
        radii_squared,
        expected,
        rtol=0.0,
        atol=1e-12,
    )

    assert np.all(radii_squared < 1.0)


@pytest.mark.parametrize("count", COUNTS)
@pytest.mark.parametrize("diameter", DIAMETERS)
@pytest.mark.parametrize("orientation", ORIENTATIONS)
def test_equal_solid_angle_projection(
    count,
    diameter,
    orientation,
):

    disk = CelestialDisk(
        azimuth_deg=orientation[0],
        altitude_deg=orientation[1],
        angular_diameter_deg=diameter,
    )

    samples = sample_disk_with_count(disk, count)

    directions = samples.directions

    np.testing.assert_allclose(
        np.linalg.norm(directions, axis=1),
        1.0,
        rtol=0.0,
        atol=1e-12,
    )

    center = disk.center_direction

    # Independently recover angular distances.
    cross = np.cross(directions, center)

    dot = directions @ center

    actual_theta = np.arctan2(
        np.linalg.norm(cross, axis=1),
        dot,
    )

    rho = math.radians(diameter / 2.0)

    expected_area_ratio = (
        np.arange(count, dtype=np.float64) + 0.5
    ) / count

    expected_theta = 2.0 * np.arcsin(
        np.sqrt(expected_area_ratio)
        * math.sin(rho / 2.0)
    )

    np.testing.assert_allclose(
        actual_theta,
        expected_theta,
        rtol=0.0,
        atol=1e-12,
    )

    actual_area_ratio = (
        np.sin(actual_theta / 2.0)**2
        / math.sin(rho / 2.0)**2
    )

    np.testing.assert_allclose(
        actual_area_ratio,
        expected_area_ratio,
        rtol=0.0,
        atol=1e-8,
    )

    expected_solid_angle = (
        4.0 * math.pi * math.sin(rho / 2.0)**2
    )

    assert samples.solid_angle_sr == pytest.approx(
        expected_solid_angle,
        rel=1e-12,
        abs=0.0,
    )


@pytest.mark.parametrize("count", COUNTS)
def test_reproducibility_and_isolation(disk, count):

    first = sample_disk_with_count(disk, count)
    second = sample_disk_with_count(disk, count)

    for name in (
        "coordinates",
        "corrected_coordinates",
        "directions",
        "weights",
    ):

        first_array = getattr(first, name)
        second_array = getattr(second, name)

        np.testing.assert_array_equal(
            first_array,
            second_array,
        )

        assert not np.shares_memory(
            first_array,
            second_array,
        )


@pytest.mark.parametrize(
    "count",
    [
        0,
        -1,
        MAX_SAMPLE_COUNT + 1,
        True,
        np.bool_(False),
        64.0,
        1.5,
        "64",
        None,
        float("nan"),
        float("inf"),
    ],
)
def test_invalid_counts(disk, count):

    with pytest.raises(ValueError):
        sample_disk_with_count(disk, count)


@pytest.mark.parametrize(
    "quality",
    ["fast", "invalid", 64, None, True],
)
def test_invalid_quality(disk, quality):

    with pytest.raises(ValueError):
        sample_disk(disk, quality)


@pytest.mark.parametrize(
    "invalid_disk",
    [None, {}, [], 1, "sun"],
)
def test_invalid_disk(invalid_disk):

    with pytest.raises(ValueError):
        DiskSamples(invalid_disk, 64)


def test_maximum_sample_count(disk):

    samples = sample_disk_with_count(
        disk,
        MAX_SAMPLE_COUNT,
    )

    assert samples.actual_count == MAX_SAMPLE_COUNT

    assert samples.directions.shape == (
        MAX_SAMPLE_COUNT,
        3,
    )


def test_unrepresentable_solid_angle():

    disk = CelestialDisk(
        azimuth_deg=0.0,
        altitude_deg=0.0,
        angular_diameter_deg=1e-200,
    )

    with pytest.raises(ValueError):
        sample_disk(disk)
