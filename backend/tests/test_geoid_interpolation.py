"""Unit tests for geoid bilinear interpolation."""

from dataclasses import replace

import numpy as np
import pytest

from rasterio.transform import from_origin

from src.model.vertical_datum import GeoidInfo

from src.repository.geoid_repository import (
    GeoidRepository,
    GeoidCoverageError,
)


@pytest.fixture
def synthetic_geoid_repository(tmp_path):
    """Create a repository with a synthetic 2x2 grid."""

    repository = GeoidRepository(
        grid_path=tmp_path / "synthetic.tif",
        metadata_path=tmp_path / "synthetic.json",
    )

    values = np.array(
        [
            [10.0, 20.0],
            [30.0, 60.0],
        ],
        dtype=np.float32,
    )

    valid_mask = np.ones(
        (2, 2),
        dtype=np.bool_,
    )

    transform = from_origin(
        west=138.5,
        north=36.5,
        xsize=1.0,
        ysize=1.0,
    )

    info = GeoidInfo(
        dataset="synthetic",
        version="1.0",
        provider="pytest",
        filename="synthetic.tif",
        size_bytes=0,
        sha256="0" * 64,
        geographic_crs="EPSG:6667",
        vertical_crs="EPSG:6695",
        compound_crs="EPSG:6697",
        width=2,
        height=2,
        longitude_resolution_deg=1.0,
        latitude_resolution_deg=1.0,
        west=138.5,
        south=34.5,
        east=140.5,
        north=36.5,
        nodata=-32768.0,
        valid_cells=4,
        reported_standard_deviation_m=0.0,
    )

    values.setflags(write=False)
    valid_mask.setflags(write=False)

    # Inject synthetic data only inside the test.
    repository._values = values
    repository._valid_mask = valid_mask
    repository._inverse_transform = ~transform
    repository._info = info

    return repository


class TestRepositoryState:

    def test_initial_state(self, tmp_path):
        repository = GeoidRepository(
            tmp_path / "missing.tif",
            tmp_path / "missing.json",
        )

        assert repository.is_loaded is False

    def test_unloaded_info(self, tmp_path):
        repository = GeoidRepository(
            tmp_path / "missing.tif",
            tmp_path / "missing.json",
        )

        with pytest.raises(RuntimeError):
            _ = repository.info

    def test_unloaded_memory_size(self, tmp_path):
        repository = GeoidRepository(
            tmp_path / "missing.tif",
            tmp_path / "missing.json",
        )

        with pytest.raises(RuntimeError):
            _ = repository.array_memory_bytes

    def test_unloaded_single_query(self, tmp_path):
        repository = GeoidRepository(
            tmp_path / "missing.tif",
            tmp_path / "missing.json",
        )

        with pytest.raises(RuntimeError):
            repository.get_geoid_height(
                35.5, 139.5
            )

    def test_unloaded_batch_query(self, tmp_path):
        repository = GeoidRepository(
            tmp_path / "missing.tif",
            tmp_path / "missing.json",
        )

        with pytest.raises(RuntimeError):
            repository.get_geoid_heights(
                [35.5],
                [139.5],
            )

    def test_loaded_state(
        self,
        synthetic_geoid_repository,
    ):
        assert synthetic_geoid_repository.is_loaded

    def test_array_memory_bytes(
        self,
        synthetic_geoid_repository,
    ):
        # Four float32 values and four boolean values.
        assert (
            synthetic_geoid_repository.array_memory_bytes
            == 20
        )


class TestBilinearInterpolation:

    @pytest.mark.parametrize(
        "latitude, longitude, expected",
        [
            (36.0, 139.0, 10.0),
            (36.0, 140.0, 20.0),
            (35.0, 139.0, 30.0),
            (35.0, 140.0, 60.0),
            (35.5, 139.5, 30.0),
            (36.0, 139.5, 15.0),
            (35.0, 139.5, 45.0),
            (35.5, 139.0, 20.0),
            (35.5, 140.0, 40.0),
            (35.25, 139.25, 31.25),
            (35.75, 139.75, 26.25),
        ],
    )
    def test_known_interpolation_values(
        self,
        synthetic_geoid_repository,
        latitude,
        longitude,
        expected,
    ):
        result = (
            synthetic_geoid_repository.get_geoid_height(
                latitude,
                longitude,
            )
        )

        assert result == pytest.approx(
            expected,
            rel=0,
            abs=1e-12,
        )

    def test_single_result_type(
        self,
        synthetic_geoid_repository,
    ):
        result = (
            synthetic_geoid_repository.get_geoid_height(
                35.5,
                139.5,
            )
        )

        assert isinstance(result, float)

    def test_constant_grid(
        self,
        synthetic_geoid_repository,
    ):
        repository = synthetic_geoid_repository

        values = np.full(
            (2, 2),
            42.0,
            dtype=np.float32,
        )

        values.setflags(write=False)
        repository._values = values

        result = repository.get_geoid_heights(
            [35.1, 35.5, 35.9],
            [139.1, 139.5, 139.9],
        )

        np.testing.assert_allclose(
            result,
            [42.0, 42.0, 42.0],
            rtol=0,
            atol=1e-12,
        )

    def test_planar_grid(
        self,
        synthetic_geoid_repository,
    ):
        repository = synthetic_geoid_repository

        values = np.array(
            [
                [10.0, 20.0],
                [30.0, 40.0],
            ],
            dtype=np.float32,
        )

        values.setflags(write=False)
        repository._values = values

        result = repository.get_geoid_height(
            35.25,
            139.25,
        )

        assert result == pytest.approx(
            27.5,
            rel=0,
            abs=1e-12,
        )

    def test_random_points_against_formula(
        self,
        synthetic_geoid_repository,
    ):
        rng = np.random.default_rng(42)

        u = rng.uniform(0, 1, 1000)
        v = rng.uniform(0, 1, 1000)

        latitudes = 36.0 - v
        longitudes = 139.0 + u

        expected = (
            10.0
            + 10.0 * u
            + 20.0 * v
            + 20.0 * u * v
        )

        actual = (
            synthetic_geoid_repository.get_geoid_heights(
                latitudes,
                longitudes,
            )
        )

        np.testing.assert_allclose(
            actual,
            expected,
            rtol=0,
            atol=1e-10,
        )


class TestBatchInterpolation:

    def test_batch_matches_single_queries(
        self,
        synthetic_geoid_repository,
    ):
        repository = synthetic_geoid_repository

        latitudes = [36.0, 35.5, 35.0, 35.25]
        longitudes = [139.0, 139.5, 140.0, 139.25]

        expected = [
            repository.get_geoid_height(lat, lon)
            for lat, lon in zip(
                latitudes,
                longitudes,
                strict=True,
            )
        ]

        actual = repository.get_geoid_heights(
            latitudes,
            longitudes,
        )

        np.testing.assert_allclose(
            actual,
            expected,
            rtol=0,
            atol=1e-12,
        )

    def test_input_order_preserved(
        self,
        synthetic_geoid_repository,
    ):
        result = (
            synthetic_geoid_repository.get_geoid_heights(
                [35.0, 36.0, 35.5, 36.0],
                [140.0, 139.0, 139.5, 140.0],
            )
        )

        np.testing.assert_array_equal(
            result,
            [60.0, 10.0, 30.0, 20.0],
        )

    def test_duplicate_points(
        self,
        synthetic_geoid_repository,
    ):
        result = (
            synthetic_geoid_repository.get_geoid_heights(
                [35.5] * 10,
                [139.5] * 10,
            )
        )

        np.testing.assert_array_equal(
            result,
            np.full(10, 30.0),
        )

    def test_result_shape_and_dtype(
        self,
        synthetic_geoid_repository,
    ):
        result = (
            synthetic_geoid_repository.get_geoid_heights(
                [35.5, 35.25],
                [139.5, 139.25],
            )
        )

        assert result.shape == (2,)
        assert result.dtype == np.float64

    def test_inputs_not_modified(
        self,
        synthetic_geoid_repository,
    ):
        latitudes = np.array([35.5, 35.25])
        longitudes = np.array([139.5, 139.25])

        original_latitudes = latitudes.copy()
        original_longitudes = longitudes.copy()

        synthetic_geoid_repository.get_geoid_heights(
            latitudes,
            longitudes,
        )

        np.testing.assert_array_equal(
            latitudes,
            original_latitudes,
        )

        np.testing.assert_array_equal(
            longitudes,
            original_longitudes,
        )


class TestGridCoverage:

    @pytest.mark.parametrize(
        "latitude, longitude",
        [
            (36.01, 139.5),
            (34.99, 139.5),
            (35.5, 138.99),
            (35.5, 140.01),
            (36.5, 139.5),
            (34.5, 139.5),
            (35.5, 138.5),
            (35.5, 140.5),
        ],
    )
    def test_outside_grid(
        self,
        synthetic_geoid_repository,
        latitude,
        longitude,
    ):
        with pytest.raises(
            GeoidCoverageError,
            match="outside geoid grid",
        ):
            synthetic_geoid_repository.get_geoid_height(
                latitude,
                longitude,
            )

    def test_outside_grid_batch_index(
        self,
        synthetic_geoid_repository,
    ):
        with pytest.raises(
            GeoidCoverageError,
            match="index 1",
        ):
            synthetic_geoid_repository.get_geoid_heights(
                [35.5, 34.0, 35.5],
                [139.5, 139.5, 139.5],
            )


class TestMissingGridValues:

    @pytest.mark.parametrize(
        "row, column",
        [
            (0, 0),
            (0, 1),
            (1, 0),
            (1, 1),
        ],
    )
    def test_missing_neighbor(
        self,
        synthetic_geoid_repository,
        row,
        column,
    ):
        repository = synthetic_geoid_repository

        valid_mask = np.ones(
            (2, 2),
            dtype=np.bool_,
        )

        valid_mask[row, column] = False
        valid_mask.setflags(write=False)

        repository._valid_mask = valid_mask

        repository._info = replace(
            repository.info,
            valid_cells=3,
        )

        with pytest.raises(
            GeoidCoverageError,
            match="Missing neighboring grid values",
        ):
            repository.get_geoid_height(
                35.5,
                139.5,
            )

    def test_missing_zero_weight_neighbor(
        self,
        synthetic_geoid_repository,
    ):
        repository = synthetic_geoid_repository

        valid_mask = np.array(
            [
                [True, True],
                [True, False],
            ],
            dtype=np.bool_,
        )

        valid_mask.setflags(write=False)

        repository._valid_mask = valid_mask

        repository._info = replace(
            repository.info,
            valid_cells=3,
        )

        # The current policy requires all four neighbors,
        # even when one neighbor has zero weight.
        with pytest.raises(GeoidCoverageError):
            repository.get_geoid_height(
                36.0,
                139.0,
            )


class TestReadOnlyArrays:

    def test_values_are_read_only(
        self,
        synthetic_geoid_repository,
    ):
        assert not (
            synthetic_geoid_repository._values.flags.writeable
        )

    def test_valid_mask_is_read_only(
        self,
        synthetic_geoid_repository,
    ):
        assert not (
            synthetic_geoid_repository._valid_mask.flags.writeable
        )

    def test_reject_values_mutation(
        self,
        synthetic_geoid_repository,
    ):
        with pytest.raises(ValueError):
            synthetic_geoid_repository._values[0, 0] = 100.0

    def test_reject_mask_mutation(
        self,
        synthetic_geoid_repository,
    ):
        with pytest.raises(ValueError):
            synthetic_geoid_repository._valid_mask[0, 0] = False