"""Unit tests for loading and validating geoid GeoTIFF grids."""

import hashlib
import json
from unittest.mock import MagicMock

import numpy as np
import pytest
import rasterio

from rasterio.crs import CRS
from rasterio.transform import from_origin, Affine

from src.repository.geoid_repository import (
    GeoidRepository,
)


WIDTH = 1201
HEIGHT = 1800
VALID_CELLS = 162782
NODATA = -32768.0

LONGITUDE_RESOLUTION = 0.025
LATITUDE_RESOLUTION = 0.0166666666667


@pytest.fixture
def synthetic_grid_files(tmp_path, monkeypatch):
    """Create a real synthetic GeoTIFF and matching metadata."""

    grid_path = tmp_path / "synthetic_geoid.tif"
    metadata_path = tmp_path / "synthetic_geoid.json"

    values = np.full(
        (HEIGHT, WIDTH),
        NODATA,
        dtype=np.float32,
    )

    values.ravel()[:VALID_CELLS] = 36.0

    transform = from_origin(
        west=119.9875,
        north=50.0083331667267,
        xsize=LONGITUDE_RESOLUTION,
        ysize=LATITUDE_RESOLUTION,
    )

    with rasterio.open(
        grid_path,
        "w",
        driver="GTiff",
        width=WIDTH,
        height=HEIGHT,
        count=1,
        dtype="float32",
        crs="EPSG:6667",
        transform=transform,
        nodata=NODATA,
        compress="deflate",
    ) as dataset:

        dataset.write(values, 1)

        dataset.update_tags(
            AREA_OR_POINT="Point",
            target_crs_epsg_code="6695",
        )

        dataset.set_band_description(
            1,
            "geoid_undulation",
        )

        dataset.set_band_unit(
            1,
            "metre",
        )

    size_bytes = grid_path.stat().st_size

    sha256 = hashlib.sha256(
        grid_path.read_bytes()
    ).hexdigest()

    metadata = {
        "schema_version": 1,

        "dataset": {
            "name": "GSIGEO2011",
            "version": "2.1",
            "provider": "pytest",
        },

        "validation": {
            "passed": True,
        },

        "coordinate_reference_systems": {
            "ellipsoid": "GRS80",
            "geographic_3d": "EPSG:6667",
            "geographic_2d": "EPSG:6668",
            "vertical": "EPSG:6695",
            "compound": "EPSG:6697",
        },

        "file": {
            "filename": grid_path.name,
            "size_bytes": size_bytes,
            "sha256": sha256,
        },

        "grid": {
            "width": WIDTH,
            "height": HEIGHT,
            "statistics": {
                "valid_cells": VALID_CELLS,
            },
        },

        "model_accuracy": {
            "reported_standard_deviation_m": 0.018,
        },
    }

    metadata_path.write_text(
        json.dumps(metadata, indent=2),
        encoding="utf-8",
    )

    monkeypatch.setattr(
        GeoidRepository,
        "EXPECTED_SIZE_BYTES",
        size_bytes,
    )

    monkeypatch.setattr(
        GeoidRepository,
        "EXPECTED_SHA256",
        sha256,
    )

    repository = GeoidRepository(
        grid_path=grid_path,
        metadata_path=metadata_path,
    )

    return repository, metadata


@pytest.fixture
def loaded_repository(synthetic_grid_files):
    repository, _ = synthetic_grid_files

    repository.load()

    return repository


@pytest.fixture
def mocked_grid_dataset(
    synthetic_grid_files,
    monkeypatch,
):
    """Mock rasterio dataset properties for invalid cases."""

    repository, metadata = synthetic_grid_files

    with rasterio.open(repository.grid_path) as actual:

        dataset = MagicMock()

        dataset.driver = actual.driver
        dataset.crs = actual.crs
        dataset.count = actual.count
        dataset.width = actual.width
        dataset.height = actual.height
        dataset.dtypes = actual.dtypes
        dataset.nodata = actual.nodata
        dataset.descriptions = actual.descriptions
        dataset.units = actual.units
        dataset.transform = actual.transform
        dataset.bounds = actual.bounds

        dataset.tags.return_value = actual.tags()

        dataset.read.return_value = actual.read(
            1,
            masked=True,
        )

    dataset.__enter__.return_value = dataset
    dataset.__exit__.return_value = False

    open_mock = MagicMock(
        return_value=dataset,
    )

    monkeypatch.setattr(
        "src.repository.geoid_repository.rasterio.open",
        open_mock,
    )

    return repository, metadata, dataset, open_mock


def assert_unloaded(repository):
    """Verify that failed loading does not publish state."""

    assert repository.is_loaded is False
    assert repository._values is None
    assert repository._valid_mask is None
    assert repository._inverse_transform is None
    assert repository._info is None


class TestSuccessfulLoading:

    def test_load_success(self, loaded_repository):
        assert loaded_repository.is_loaded

    def test_dataset_information(self, loaded_repository):
        info = loaded_repository.info

        assert info.dataset == "GSIGEO2011"
        assert info.version == "2.1"
        assert info.provider == "pytest"

    def test_grid_dimensions(self, loaded_repository):
        info = loaded_repository.info

        assert info.width == WIDTH
        assert info.height == HEIGHT
        assert info.total_cells == WIDTH * HEIGHT

    def test_coordinate_reference_systems(
        self,
        loaded_repository,
    ):
        info = loaded_repository.info

        assert info.geographic_crs == "EPSG:6667"
        assert info.vertical_crs == "EPSG:6695"
        assert info.compound_crs == "EPSG:6697"

    def test_grid_resolution(self, loaded_repository):
        info = loaded_repository.info

        assert info.longitude_resolution_deg == pytest.approx(
            LONGITUDE_RESOLUTION,
            rel=0,
            abs=1e-12,
        )

        assert info.latitude_resolution_deg == pytest.approx(
            LATITUDE_RESOLUTION,
            rel=0,
            abs=1e-12,
        )

    def test_valid_cell_count(self, loaded_repository):
        info = loaded_repository.info

        assert info.valid_cells == VALID_CELLS

        assert info.invalid_cells == (
            WIDTH * HEIGHT - VALID_CELLS
        )

    def test_array_shapes(self, loaded_repository):
        assert loaded_repository._values.shape == (
            HEIGHT,
            WIDTH,
        )

        assert loaded_repository._valid_mask.shape == (
            HEIGHT,
            WIDTH,
        )

    def test_array_dtypes(self, loaded_repository):
        assert (
            loaded_repository._values.dtype
            == np.float32
        )

        assert (
            loaded_repository._valid_mask.dtype
            == np.bool_
        )

    def test_contiguous_arrays(self, loaded_repository):
        assert (
            loaded_repository._values.flags.c_contiguous
        )

        assert (
            loaded_repository._valid_mask.flags.c_contiguous
        )

    def test_read_only_arrays(self, loaded_repository):
        assert not (
            loaded_repository._values.flags.writeable
        )

        assert not (
            loaded_repository._valid_mask.flags.writeable
        )

    def test_reject_value_mutation(self, loaded_repository):
        with pytest.raises(ValueError):
            loaded_repository._values[0, 0] = 100.0

    def test_reject_mask_mutation(self, loaded_repository):
        with pytest.raises(ValueError):
            loaded_repository._valid_mask[0, 0] = False

    def test_memory_size(self, loaded_repository):
        expected = WIDTH * HEIGHT * (
            np.dtype(np.float32).itemsize
            + np.dtype(np.bool_).itemsize
        )

        assert (
            loaded_repository.array_memory_bytes
            == expected
        )

    def test_valid_grid_values(self, loaded_repository):
        values = loaded_repository._values
        mask = loaded_repository._valid_mask

        assert np.count_nonzero(mask) == VALID_CELLS

        assert np.all(values[mask] == 36.0)

    def test_nodata_mask(self, loaded_repository):
        values = loaded_repository._values
        mask = loaded_repository._valid_mask

        assert np.all(values[~mask] == NODATA)

    def test_interpolation_after_loading(
        self,
        loaded_repository,
    ):
        transform = ~loaded_repository._inverse_transform

        longitude, latitude = transform @ (10.75, 10.75)

        result = loaded_repository.get_geoid_height(
            latitude,
            longitude,
        )

        assert result == pytest.approx(
            36.0,
            rel=0,
            abs=1e-10,
        )


class TestGridStructureValidation:

    @pytest.mark.parametrize(
        "attribute, value, message",
        [
            (
                "driver",
                "PNG",
                "Expected GeoTIFF",
            ),
            (
                "crs",
                None,
                "Missing grid CRS",
            ),
            (
                "crs",
                CRS.from_epsg(4326),
                "Unexpected grid CRS",
            ),
            (
                "count",
                2,
                "Expected a single grid band",
            ),
            (
                "width",
                WIDTH - 1,
                "Unexpected grid dimensions",
            ),
            (
                "height",
                HEIGHT - 1,
                "Unexpected grid dimensions",
            ),
            (
                "dtypes",
                ("float64",),
                "Unexpected grid dtype",
            ),
            (
                "nodata",
                None,
                "Unexpected grid NoData value",
            ),
            (
                "nodata",
                -9999.0,
                "Unexpected grid NoData value",
            ),
            (
                "descriptions",
                ("unknown",),
                "Unexpected grid band description",
            ),
            (
                "units",
                ("feet",),
                "Unexpected grid unit",
            ),
        ],
    )
    def test_invalid_dataset_attribute(
        self,
        mocked_grid_dataset,
        attribute,
        value,
        message,
    ):
        repository, _, dataset, _ = mocked_grid_dataset

        setattr(dataset, attribute, value)

        with pytest.raises(ValueError, match=message):
            repository.load()

        assert_unloaded(repository)

    @pytest.mark.parametrize(
        "key, value, message",
        [
            (
                "AREA_OR_POINT",
                "Area",
                "Expected point-registered grid",
            ),
            (
                "AREA_OR_POINT",
                None,
                "Expected point-registered grid",
            ),
            (
                "target_crs_epsg_code",
                "3855",
                "Unexpected target vertical CRS",
            ),
            (
                "target_crs_epsg_code",
                None,
                "Unexpected target vertical CRS",
            ),
        ],
    )
    def test_invalid_dataset_tag(
        self,
        mocked_grid_dataset,
        key,
        value,
        message,
    ):
        repository, _, dataset, _ = mocked_grid_dataset

        tags = dataset.tags.return_value.copy()

        if value is None:
            tags.pop(key, None)
        else:
            tags[key] = value

        dataset.tags.return_value = tags

        with pytest.raises(ValueError, match=message):
            repository.load()

        assert_unloaded(repository)


class TestGridTransformValidation:

    @pytest.mark.parametrize(
        "a, b, d, e, message",
        [
            (
                -LONGITUDE_RESOLUTION,
                0,
                0,
                -LATITUDE_RESOLUTION,
                "Unsupported grid orientation",
            ),
            (
                LONGITUDE_RESOLUTION,
                0,
                0,
                LATITUDE_RESOLUTION,
                "Unsupported grid orientation",
            ),
            (
                LONGITUDE_RESOLUTION,
                0.001,
                0,
                -LATITUDE_RESOLUTION,
                "Unsupported grid orientation",
            ),
            (
                LONGITUDE_RESOLUTION,
                0,
                0.001,
                -LATITUDE_RESOLUTION,
                "Unsupported grid orientation",
            ),
            (
                0.05,
                0,
                0,
                -LATITUDE_RESOLUTION,
                "Unexpected longitude resolution",
            ),
            (
                LONGITUDE_RESOLUTION,
                0,
                0,
                -0.05,
                "Unexpected latitude resolution",
            ),
        ],
    )
    def test_invalid_transform(
        self,
        mocked_grid_dataset,
        a,
        b,
        d,
        e,
        message,
    ):
        repository, _, dataset, _ = mocked_grid_dataset

        dataset.transform = Affine(
            a,
            b,
            119.9875,
            d,
            e,
            50.0083331667267,
        )

        with pytest.raises(ValueError, match=message):
            repository.load()

        assert_unloaded(repository)


class TestGridValueValidation:

    @pytest.mark.parametrize(
        "invalid_value",
        [
            float("nan"),
            float("inf"),
            float("-inf"),
            NODATA,
        ],
    )
    def test_invalid_value_reduces_valid_count(
        self,
        mocked_grid_dataset,
        invalid_value,
    ):
        repository, _, dataset, _ = mocked_grid_dataset

        masked_values = dataset.read.return_value.copy()

        masked_values.data[0, 0] = invalid_value

        dataset.read.return_value = masked_values

        with pytest.raises(
            ValueError,
            match="Unexpected valid grid cell count",
        ):
            repository.load()

        assert_unloaded(repository)

    def test_masked_valid_cell(
        self,
        mocked_grid_dataset,
    ):
        repository, _, dataset, _ = mocked_grid_dataset

        masked_values = dataset.read.return_value.copy()

        masked_values.mask[0, 0] = True

        dataset.read.return_value = masked_values

        with pytest.raises(
            ValueError,
            match="Unexpected valid grid cell count",
        ):
            repository.load()

        assert_unloaded(repository)

    def test_metadata_valid_count_mismatch(
        self,
        synthetic_grid_files,
    ):
        repository, metadata = synthetic_grid_files

        metadata["grid"]["statistics"]["valid_cells"] -= 1

        repository.metadata_path.write_text(
            json.dumps(metadata),
            encoding="utf-8",
        )

        with pytest.raises(
            ValueError,
            match="Unexpected valid grid cell count",
        ):
            repository.load()

        assert_unloaded(repository)

    @pytest.mark.parametrize(
        "key",
        ["width", "height"],
    )
    def test_metadata_dimension_mismatch(
        self,
        synthetic_grid_files,
        key,
    ):
        repository, metadata = synthetic_grid_files

        metadata["grid"][key] -= 1

        repository.metadata_path.write_text(
            json.dumps(metadata),
            encoding="utf-8",
        )

        with pytest.raises(
            ValueError,
            match="Unexpected grid dimensions",
        ):
            repository.load()

        assert_unloaded(repository)


class TestLoadingLifecycle:

    def test_load_is_idempotent(
        self,
        mocked_grid_dataset,
    ):
        repository, _, _, open_mock = mocked_grid_dataset

        repository.load()

        original_values = repository._values
        original_mask = repository._valid_mask
        original_info = repository.info

        repository.load()

        assert open_mock.call_count == 1

        assert repository._values is original_values
        assert repository._valid_mask is original_mask
        assert repository.info is original_info

    def test_retry_after_failed_loading(
        self,
        mocked_grid_dataset,
    ):
        repository, _, dataset, open_mock = mocked_grid_dataset

        original_driver = dataset.driver

        dataset.driver = "PNG"

        with pytest.raises(
            ValueError,
            match="Expected GeoTIFF",
        ):
            repository.load()

        assert_unloaded(repository)

        dataset.driver = original_driver

        repository.load()

        assert repository.is_loaded
        assert open_mock.call_count == 2

    def test_dataset_context_closed_after_success(
        self,
        mocked_grid_dataset,
    ):
        repository, _, dataset, _ = mocked_grid_dataset

        repository.load()

        dataset.__exit__.assert_called_once_with(
            None,
            None,
            None,
        )

    def test_dataset_context_closed_after_failure(
        self,
        mocked_grid_dataset,
    ):
        repository, _, dataset, _ = mocked_grid_dataset

        dataset.driver = "PNG"

        with pytest.raises(ValueError):
            repository.load()

        dataset.__exit__.assert_called_once()

        assert_unloaded(repository)