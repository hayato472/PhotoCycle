"""Tests for multi-cell geoid interpolation."""

from pathlib import Path

import numpy as np
import pytest

from rasterio.transform import from_origin
from scipy.interpolate import RegularGridInterpolator

from src.model.vertical_datum import GeoidInfo
from src.repository.geoid_repository import GeoidRepository


VALUES = np.array(
    [
        [12, 19, 15, 31, 24],
        [28, 10, 35, 18, 42],
        [21, 40, 17, 33, 26],
        [37, 23, 48, 29, 14],
        [16, 32, 25, 45, 38],
    ],
    dtype=np.float32,
)

HEIGHT, WIDTH = VALUES.shape

TRANSFORM = from_origin(
    139.5875,
    35.50833333333335,
    0.025,
    0.0166666666667,
)

ATOL = 1e-9


def to_coordinates(u, v):

    longitude, latitude = TRANSFORM @ (
        np.asarray(u, dtype=np.float64) + 0.5,
        np.asarray(v, dtype=np.float64) + 0.5,
    )

    return latitude, longitude


@pytest.fixture(scope="module")
def repository():

    repo = GeoidRepository(
        grid_path=Path("synthetic.tif"),
        metadata_path=Path("synthetic.json"),
    )

    values = VALUES.copy()

    valid_mask = np.ones(
        values.shape,
        dtype=bool,
    )

    values.setflags(write=False)
    valid_mask.setflags(write=False)

    repo._values = values
    repo._valid_mask = valid_mask
    repo._inverse_transform = ~TRANSFORM

    repo._info = GeoidInfo(
        dataset="Synthetic multi-cell grid",
        version="1.0",
        provider="pytest",
        filename="synthetic.tif",
        size_bytes=0,
        sha256="",
        geographic_crs="EPSG:6667",
        vertical_crs="EPSG:6695",
        compound_crs="EPSG:6697",
        width=WIDTH,
        height=HEIGHT,
        longitude_resolution_deg=TRANSFORM.a,
        latitude_resolution_deg=abs(TRANSFORM.e),
        west=TRANSFORM.c,
        south=TRANSFORM.f + HEIGHT * TRANSFORM.e,
        east=TRANSFORM.c + WIDTH * TRANSFORM.a,
        north=TRANSFORM.f,
        nodata=-32768.0,
        valid_cells=WIDTH * HEIGHT,
        reported_standard_deviation_m=0.0,
    )

    return repo


@pytest.fixture(scope="module")
def reference_interpolator():

    return RegularGridInterpolator(
        (
            np.arange(HEIGHT, dtype=np.float64),
            np.arange(WIDTH, dtype=np.float64),
        ),
        VALUES.astype(np.float64),
        method="linear",
        bounds_error=True,
    )


def interpolate(repository, u, v):

    latitude, longitude = to_coordinates(u, v)

    return repository.get_geoid_height(
        latitude=float(latitude),
        longitude=float(longitude),
    )


def interpolate_many(repository, u, v):

    latitudes, longitudes = to_coordinates(u, v)

    return repository.get_geoid_heights(
        latitudes=latitudes,
        longitudes=longitudes,
    )


def reference_values(interpolator, u, v):

    points = np.column_stack((v, u))

    return interpolator(points)


class TestGridCenters:

    @pytest.mark.parametrize("row", range(HEIGHT))
    @pytest.mark.parametrize("column", range(WIDTH))
    def test_exact_grid_center(
        self,
        repository,
        row,
        column,
    ):

        actual = interpolate(
            repository,
            column,
            row,
        )

        assert actual == pytest.approx(
            float(VALUES[row, column]),
            rel=0,
            abs=ATOL,
        )


class TestAllInterpolationCells:

    @pytest.mark.parametrize("row", range(HEIGHT - 1))
    @pytest.mark.parametrize("column", range(WIDTH - 1))
    def test_cell_midpoint(
        self,
        repository,
        row,
        column,
    ):

        expected = float(
            VALUES[
                row:row + 2,
                column:column + 2,
            ].mean(dtype=np.float64)
        )

        actual = interpolate(
            repository,
            column + 0.5,
            row + 0.5,
        )

        assert actual == pytest.approx(
            expected,
            rel=0,
            abs=ATOL,
        )

    @pytest.mark.parametrize("row", range(HEIGHT - 1))
    @pytest.mark.parametrize("column", range(WIDTH - 1))
    def test_asymmetric_position(
        self,
        repository,
        reference_interpolator,
        row,
        column,
    ):

        u = column + 0.23
        v = row + 0.71

        expected = float(
            reference_interpolator([[v, u]])[0]
        )

        actual = interpolate(repository, u, v)

        assert actual == pytest.approx(
            expected,
            rel=0,
            abs=ATOL,
        )


class TestInternalBoundaries:

    @pytest.mark.parametrize("column", [1, 2, 3])
    @pytest.mark.parametrize("row", range(HEIGHT - 1))
    def test_vertical_boundary(
        self,
        repository,
        row,
        column,
    ):

        v = row + 0.37

        expected = (
            0.63 * float(VALUES[row, column])
            + 0.37 * float(VALUES[row + 1, column])
        )

        actual = interpolate(
            repository,
            column,
            v,
        )

        assert actual == pytest.approx(
            expected,
            rel=0,
            abs=ATOL,
        )

    @pytest.mark.parametrize("row", [1, 2, 3])
    @pytest.mark.parametrize("column", range(WIDTH - 1))
    def test_horizontal_boundary(
        self,
        repository,
        row,
        column,
    ):

        u = column + 0.63

        expected = (
            0.37 * float(VALUES[row, column])
            + 0.63 * float(VALUES[row, column + 1])
        )

        actual = interpolate(
            repository,
            u,
            row,
        )

        assert actual == pytest.approx(
            expected,
            rel=0,
            abs=ATOL,
        )


class TestBoundaryContinuity:

    @pytest.mark.parametrize("column", [1, 2, 3])
    @pytest.mark.parametrize("row", range(HEIGHT - 1))
    def test_vertical_continuity(
        self,
        repository,
        reference_interpolator,
        row,
        column,
    ):

        epsilon = 1e-7

        u = np.array([
            column - epsilon,
            column,
            column + epsilon,
        ])

        v = np.full(3, row + 0.37)

        actual = interpolate_many(
            repository,
            u,
            v,
        )

        expected = reference_values(
            reference_interpolator,
            u,
            v,
        )

        np.testing.assert_allclose(
            actual,
            expected,
            rtol=0,
            atol=ATOL,
        )

        assert abs(actual[0] - actual[1]) < 1e-5
        assert abs(actual[2] - actual[1]) < 1e-5

    @pytest.mark.parametrize("row", [1, 2, 3])
    @pytest.mark.parametrize("column", range(WIDTH - 1))
    def test_horizontal_continuity(
        self,
        repository,
        reference_interpolator,
        row,
        column,
    ):

        epsilon = 1e-7

        u = np.full(3, column + 0.63)

        v = np.array([
            row - epsilon,
            row,
            row + epsilon,
        ])

        actual = interpolate_many(
            repository,
            u,
            v,
        )

        expected = reference_values(
            reference_interpolator,
            u,
            v,
        )

        np.testing.assert_allclose(
            actual,
            expected,
            rtol=0,
            atol=ATOL,
        )

        assert abs(actual[0] - actual[1]) < 1e-5
        assert abs(actual[2] - actual[1]) < 1e-5


class TestRandomCoordinates:

    @pytest.mark.parametrize(
        "count",
        [100, 1000, 10000],
    )
    def test_against_scipy(
        self,
        repository,
        reference_interpolator,
        count,
    ):

        rng = np.random.default_rng(42)

        u = rng.uniform(0, WIDTH - 1, count)
        v = rng.uniform(0, HEIGHT - 1, count)

        actual = interpolate_many(
            repository,
            u,
            v,
        )

        expected = reference_values(
            reference_interpolator,
            u,
            v,
        )

        errors = actual - expected

        max_error = float(
            np.max(np.abs(errors))
        )

        rmse = float(
            np.sqrt(np.mean(errors**2))
        )

        print(
            f"\nSamples: {count:,}"
            f" | Max error: {max_error:.12e} m"
            f" | RMSE: {rmse:.12e} m"
        )

        np.testing.assert_allclose(
            actual,
            expected,
            rtol=0,
            atol=ATOL,
        )

    def test_no_overshoot(
        self,
        repository,
    ):

        rng = np.random.default_rng(123)

        u = rng.uniform(0, WIDTH - 1, 10000)
        v = rng.uniform(0, HEIGHT - 1, 10000)

        actual = interpolate_many(
            repository,
            u,
            v,
        )

        columns = np.minimum(
            np.floor(u).astype(np.int64),
            WIDTH - 2,
        )

        rows = np.minimum(
            np.floor(v).astype(np.int64),
            HEIGHT - 2,
        )

        neighbors = np.stack([
            VALUES[rows, columns],
            VALUES[rows, columns + 1],
            VALUES[rows + 1, columns],
            VALUES[rows + 1, columns + 1],
        ])

        assert np.all(
            actual >= neighbors.min(axis=0) - ATOL
        )

        assert np.all(
            actual <= neighbors.max(axis=0) + ATOL
        )


class TestBatchConsistency:

    def test_single_and_batch(
        self,
        repository,
    ):

        rng = np.random.default_rng(42)

        u = rng.uniform(0, WIDTH - 1, 100)
        v = rng.uniform(0, HEIGHT - 1, 100)

        batch = interpolate_many(
            repository,
            u,
            v,
        )

        single = np.array([
            interpolate(repository, x, y)
            for x, y in zip(u, v, strict=True)
        ])

        np.testing.assert_allclose(
            batch,
            single,
            rtol=0,
            atol=ATOL,
        )

    def test_input_order_preserved(
        self,
        repository,
    ):

        rng = np.random.default_rng(42)

        u = rng.uniform(0, WIDTH - 1, 1000)
        v = rng.uniform(0, HEIGHT - 1, 1000)

        original = interpolate_many(
            repository,
            u,
            v,
        )

        order = rng.permutation(u.size)

        shuffled = interpolate_many(
            repository,
            u[order],
            v[order],
        )

        np.testing.assert_allclose(
            shuffled,
            original[order],
            rtol=0,
            atol=ATOL,
        )

    def test_duplicate_coordinates(
        self,
        repository,
    ):

        u = np.array([0.3, 2.7, 0.3, 3.2, 2.7])
        v = np.array([1.2, 3.4, 1.2, 0.8, 3.4])

        actual = interpolate_many(
            repository,
            u,
            v,
        )

        assert actual[0] == actual[2]
        assert actual[1] == actual[4]

    def test_input_arrays_not_modified(
        self,
        repository,
    ):

        u = np.array([0.3, 2.7, 3.2])
        v = np.array([1.2, 3.4, 0.8])

        latitudes, longitudes = to_coordinates(u, v)

        original_latitudes = latitudes.copy()
        original_longitudes = longitudes.copy()

        repository.get_geoid_heights(
            latitudes=latitudes,
            longitudes=longitudes,
        )

        np.testing.assert_array_equal(
            latitudes,
            original_latitudes,
        )

        np.testing.assert_array_equal(
            longitudes,
            original_longitudes,
        )