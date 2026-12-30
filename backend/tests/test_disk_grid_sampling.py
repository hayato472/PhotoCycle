"""Tests for regular celestial disk grid sampling."""

import math

import numpy as np
import pytest

from src.algorithm.visibility.celestial_disk import (
    CelestialDisk,
)

from src.algorithm.visibility.disk_grid_sampling import (
    DEFAULT_RESOLUTION,
    SUPPORTED_RESOLUTIONS,
    DiskGridSamples,
    sample_disk_grid,
)


EXPECTED_COUNTS = {
    16: 208,
    32: 812,
    64: 3228,
    128: 12892,
}


@pytest.fixture
def disk():
    return CelestialDisk(
        azimuth_deg=135.0,
        altitude_deg=20.0,
        angular_diameter_deg=0.53,
    )


def test_default_resolution(disk):

    samples = sample_disk_grid(disk)

    assert DEFAULT_RESOLUTION == 64
    assert samples.resolution == 64


@pytest.mark.parametrize(
    "resolution", SUPPORTED_RESOLUTIONS
)
def test_sample_count(disk, resolution):

    samples = sample_disk_grid(disk, resolution)

    assert samples.sample_count == (
        EXPECTED_COUNTS[resolution]
    )

    assert samples.actual_count == samples.sample_count

    assert np.count_nonzero(
        samples.inside_mask
    ) == samples.sample_count


@pytest.mark.parametrize(
    "resolution", SUPPORTED_RESOLUTIONS
)
def test_array_contract(disk, resolution):

    samples = sample_disk_grid(disk, resolution)
    count = samples.sample_count

    contracts = [
        (
            samples.inside_mask,
            (resolution, resolution),
            np.bool_,
        ),
        (
            samples.row_indices,
            (count,),
            np.int64,
        ),
        (
            samples.column_indices,
            (count,),
            np.int64,
        ),
        (
            samples.coordinates,
            (count, 2),
            np.float64,
        ),
        (
            samples.corrected_coordinates,
            (count, 2),
            np.float64,
        ),
        (
            samples.directions,
            (count, 3),
            np.float64,
        ),
        (
            samples.weights,
            (count,),
            np.float64,
        ),
    ]

    for array, shape, dtype in contracts:

        assert array.shape == shape
        assert array.dtype == dtype
        assert np.isfinite(array).all()
        assert not array.flags.writeable


@pytest.mark.parametrize(
    "resolution", SUPPORTED_RESOLUTIONS
)
def test_grid_orientation(disk, resolution):

    samples = sample_disk_grid(disk, resolution)

    expected_u = (
        2.0
        * (samples.column_indices + 0.5)
        / resolution
        - 1.0
    )

    expected_v = (
        1.0
        - 2.0
        * (samples.row_indices + 0.5)
        / resolution
    )

    np.testing.assert_allclose(
        samples.coordinates[:, 0],
        expected_u,
        rtol=0.0,
        atol=1e-15,
    )

    np.testing.assert_allclose(
        samples.coordinates[:, 1],
        expected_v,
        rtol=0.0,
        atol=1e-15,
    )


@pytest.mark.parametrize(
    "resolution", SUPPORTED_RESOLUTIONS
)
def test_disk_boundary(disk, resolution):

    samples = sample_disk_grid(disk, resolution)

    radii = np.linalg.norm(
        samples.coordinates,
        axis=1,
    )

    assert np.all(radii <= 1.0)

    np.testing.assert_array_equal(
        samples.inside_mask,
        samples.inside_mask[::-1, :],
    )

    np.testing.assert_array_equal(
        samples.inside_mask,
        samples.inside_mask[:, ::-1],
    )


@pytest.mark.parametrize(
    "resolution", SUPPORTED_RESOLUTIONS
)
def test_grid_index_reconstruction(disk, resolution):

    samples = sample_disk_grid(disk, resolution)

    reconstructed = np.zeros(
        samples.grid_shape,
        dtype=bool,
    )

    reconstructed[
        samples.row_indices,
        samples.column_indices,
    ] = True

    np.testing.assert_array_equal(
        reconstructed,
        samples.inside_mask,
    )

    flat_indices = np.ravel_multi_index(
        (
            samples.row_indices,
            samples.column_indices,
        ),
        samples.grid_shape,
    )

    assert np.all(np.diff(flat_indices) > 0)


@pytest.mark.parametrize(
    "resolution", SUPPORTED_RESOLUTIONS
)
def test_weights(disk, resolution):

    samples = sample_disk_grid(disk, resolution)

    np.testing.assert_array_equal(
        samples.weights,
        np.full(
            samples.sample_count,
            1.0 / samples.sample_count,
        ),
    )

    assert math.fsum(samples.weights) == pytest.approx(
        1.0,
        abs=1e-12,
    )


@pytest.mark.parametrize(
    "resolution", SUPPORTED_RESOLUTIONS
)
@pytest.mark.parametrize(
    "diameter",
    [0.0001, 0.49, 0.53, 0.57, 10.0, 90.0, 179.0],
)
@pytest.mark.parametrize(
    "azimuth,altitude",
    [
        (0.0, 0.0),
        (135.0, 30.0),
        (270.0, -0.1),
        (359.999, 45.0),
        (0.0, 90.0),
        (270.0, -90.0),
    ],
)
def test_equal_solid_angle_projection(
    resolution,
    diameter,
    azimuth,
    altitude,
):

    disk = CelestialDisk(
        azimuth,
        altitude,
        diameter,
    )

    samples = sample_disk_grid(
        disk,
        resolution,
    )

    directions = samples.directions

    np.testing.assert_allclose(
        np.linalg.norm(directions, axis=1),
        1.0,
        rtol=0.0,
        atol=1e-12,
    )

    center = disk.center_direction

    actual_theta = np.arctan2(
        np.linalg.norm(
            np.cross(directions, center),
            axis=1,
        ),
        directions @ center,
    )

    radii = np.linalg.norm(
        samples.coordinates,
        axis=1,
    )

    rho = math.radians(diameter / 2.0)

    expected_theta = 2.0 * np.arcsin(
        radii * math.sin(rho / 2.0)
    )

    np.testing.assert_allclose(
        actual_theta,
        expected_theta,
        rtol=0.0,
        atol=1e-12,
    )

    expected_solid_angle = (
        4.0 * math.pi
        * math.sin(rho / 2.0)**2
    )

    assert samples.solid_angle_sr == pytest.approx(
        expected_solid_angle,
        rel=1e-12,
        abs=0.0,
    )


@pytest.mark.parametrize(
    "resolution", SUPPORTED_RESOLUTIONS
)
def test_reproducibility_and_isolation(
    disk,
    resolution,
):

    first = sample_disk_grid(disk, resolution)
    second = sample_disk_grid(disk, resolution)

    for name in (
        "inside_mask",
        "row_indices",
        "column_indices",
        "coordinates",
        "corrected_coordinates",
        "directions",
        "weights",
    ):

        a = getattr(first, name)
        b = getattr(second, name)

        np.testing.assert_array_equal(a, b)

        assert not np.shares_memory(a, b)


@pytest.mark.parametrize(
    "resolution",
    [
        0,
        -1,
        1,
        15,
        17,
        48,
        256,
        True,
        np.bool_(False),
        64.0,
        "64",
        None,
        float("nan"),
        float("inf"),
    ],
)
def test_invalid_resolution(disk, resolution):

    with pytest.raises(ValueError):
        sample_disk_grid(disk, resolution)


@pytest.mark.parametrize(
    "invalid_disk",
    [None, {}, [], 1, "sun"],
)
def test_invalid_disk(invalid_disk):

    with pytest.raises(ValueError):
        DiskGridSamples(invalid_disk)


def test_numpy_integer_resolution(disk):

    samples = sample_disk_grid(
        disk,
        np.int64(32),
    )

    assert samples.resolution == 32


def test_unrepresentable_solid_angle():

    disk = CelestialDisk(
        azimuth_deg=0.0,
        altitude_deg=0.0,
        angular_diameter_deg=1e-200,
    )

    with pytest.raises(ValueError):
        sample_disk_grid(disk)
