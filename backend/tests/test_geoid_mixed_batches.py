"""Tests for mixed valid and invalid geoid batches."""

from pathlib import Path

import numpy as np
import pytest
from rasterio.transform import from_origin

from src.model.vertical_datum import (
    GeoidInfo,
    HeightReference,
)

from src.repository.geoid_repository import (
    GeoidCoverageError,
    GeoidRepository,
)

from src.utils.vertical_datum import (
    VerticalDatumConverter,
)


VALUES = np.array(
    [
        [10, 20, 30, 40],
        [20, 30, 40, 50],
        [30, 40, 50, 60],
        [40, 50, 60, -32768],
    ],
    dtype=np.float32,
)

TRANSFORM = from_origin(
    138.5,
    36.5,
    1.0,
    1.0,
)

VALID_POINT = (35.5, 139.5)
SECOND_VALID_POINT = (34.5, 140.5)

NODATA_POINT = (33.5, 141.5)
OUTSIDE_POINT = (37.0, 139.5)

ATOL = 1e-9


@pytest.fixture
def repository():

    repo = GeoidRepository(
        grid_path=Path("synthetic.tif"),
        metadata_path=Path("synthetic.json"),
    )

    values = VALUES.copy()

    valid_mask = values != -32768

    values.setflags(write=False)
    valid_mask.setflags(write=False)

    repo._values = values
    repo._valid_mask = valid_mask
    repo._inverse_transform = ~TRANSFORM

    repo._info = GeoidInfo(
        dataset="Synthetic mixed batch grid",
        version="1.0",
        provider="pytest",
        filename="synthetic.tif",
        size_bytes=0,
        sha256="",
        geographic_crs="EPSG:6667",
        vertical_crs="EPSG:6695",
        compound_crs="EPSG:6697",
        width=4,
        height=4,
        longitude_resolution_deg=1.0,
        latitude_resolution_deg=1.0,
        west=138.5,
        south=32.5,
        east=142.5,
        north=36.5,
        nodata=-32768.0,
        valid_cells=15,
        reported_standard_deviation_m=0.0,
    )

    return repo


@pytest.fixture
def converter(repository):

    return VerticalDatumConverter(repository)


def build_batch(invalid_point, position):

    points = [
        VALID_POINT,
        SECOND_VALID_POINT,
        VALID_POINT,
    ]

    points[position] = invalid_point

    latitudes = [
        point[0] for point in points
    ]

    longitudes = [
        point[1] for point in points
    ]

    return latitudes, longitudes


class TestValidBatch:

    def test_all_valid_points(
        self,
        repository,
    ):

        result = repository.get_geoid_heights(
            latitudes=[35.5, 34.5, 35.5],
            longitudes=[139.5, 140.5, 139.5],
        )

        np.testing.assert_allclose(
            result,
            [20.0, 40.0, 20.0],
            rtol=0,
            atol=ATOL,
        )

    def test_valid_single_and_batch(
        self,
        repository,
    ):

        single = repository.get_geoid_height(
            latitude=35.5,
            longitude=139.5,
        )

        batch = repository.get_geoid_heights(
            latitudes=[35.5],
            longitudes=[139.5],
        )

        assert batch.shape == (1,)
        assert batch[0] == single


class TestMixedCoverage:

    @pytest.mark.parametrize(
        "position",
        [0, 1, 2],
    )
    @pytest.mark.parametrize(
        "invalid_point",
        [
            OUTSIDE_POINT,
            NODATA_POINT,
        ],
        ids=["outside", "nodata"],
    )
    def test_mixed_batch_rejected(
        self,
        repository,
        position,
        invalid_point,
    ):

        latitudes, longitudes = build_batch(
            invalid_point,
            position,
        )

        with pytest.raises(GeoidCoverageError):

            repository.get_geoid_heights(
                latitudes=latitudes,
                longitudes=longitudes,
            )

    def test_multiple_invalid_points(
        self,
        repository,
    ):

        with pytest.raises(GeoidCoverageError):

            repository.get_geoid_heights(
                latitudes=[
                    VALID_POINT[0],
                    NODATA_POINT[0],
                    OUTSIDE_POINT[0],
                ],
                longitudes=[
                    VALID_POINT[1],
                    NODATA_POINT[1],
                    OUTSIDE_POINT[1],
                ],
            )


class TestMixedNumericInputs:

    @pytest.mark.parametrize(
        "invalid_value",
        [
            float("nan"),
            float("inf"),
            float("-inf"),
            True,
            None,
            "35.5",
            1 + 2j,
        ],
        ids=[
            "nan",
            "positive-inf",
            "negative-inf",
            "boolean",
            "none",
            "string",
            "complex",
        ],
    )
    @pytest.mark.parametrize(
        "coordinate",
        ["latitude", "longitude"],
    )
    def test_invalid_numeric_element(
        self,
        repository,
        invalid_value,
        coordinate,
    ):

        latitudes = [35.5, 35.5, 35.5]
        longitudes = [139.5, 139.5, 139.5]

        if coordinate == "latitude":

            latitudes[1] = invalid_value

        else:

            longitudes[1] = invalid_value

        with pytest.raises(ValueError):

            repository.get_geoid_heights(
                latitudes=latitudes,
                longitudes=longitudes,
            )

    @pytest.mark.parametrize(
        "invalid_point",
        [
            (91.0, 139.5),
            (-91.0, 139.5),
            (35.5, 181.0),
            (35.5, -181.0),
        ],
    )
    def test_invalid_geographic_range(
        self,
        repository,
        invalid_point,
    ):

        latitudes, longitudes = build_batch(
            invalid_point,
            1,
        )

        with pytest.raises(ValueError):

            repository.get_geoid_heights(
                latitudes=latitudes,
                longitudes=longitudes,
            )


class TestMaskedBatchInputs:

    @pytest.mark.parametrize(
        "coordinate",
        ["latitude", "longitude"],
    )
    @pytest.mark.parametrize(
        "mask",
        [
            [False, True, False],
            [False, False, False],
            [True, True, True],
        ],
    )
    def test_masked_coordinate_array(
        self,
        repository,
        coordinate,
        mask,
    ):

        latitudes = np.array(
            [35.5, 35.5, 35.5]
        )

        longitudes = np.array(
            [139.5, 139.5, 139.5]
        )

        if coordinate == "latitude":

            latitudes = np.ma.array(
                latitudes,
                mask=mask,
            )

        else:

            longitudes = np.ma.array(
                longitudes,
                mask=mask,
            )

        with pytest.raises(
            ValueError,
            match="masked array",
        ):

            repository.get_geoid_heights(
                latitudes=latitudes,
                longitudes=longitudes,
            )


class TestConverterPropagation:

    @pytest.mark.parametrize(
        "position",
        [0, 1, 2],
    )
    @pytest.mark.parametrize(
        "invalid_point",
        [
            OUTSIDE_POINT,
            NODATA_POINT,
        ],
        ids=["outside", "nodata"],
    )
    @pytest.mark.parametrize(
        "reference",
        [
            HeightReference.ELLIPSOID,
            HeightReference.ORTHOMETRIC,
        ],
    )
    def test_coverage_error_propagation(
        self,
        converter,
        position,
        invalid_point,
        reference,
    ):

        latitudes, longitudes = build_batch(
            invalid_point,
            position,
        )

        with pytest.raises(GeoidCoverageError):

            converter.convert_many(
                latitudes=latitudes,
                longitudes=longitudes,
                heights_m=[10.0, 20.0, 30.0],
                reference=reference,
            )

    @pytest.mark.parametrize(
        "invalid_height",
        [
            float("nan"),
            float("inf"),
            float("-inf"),
            True,
            None,
            "10.0",
            1 + 2j,
        ],
    )
    def test_invalid_height_in_batch(
        self,
        converter,
        invalid_height,
    ):

        with pytest.raises(ValueError):

            converter.convert_many(
                latitudes=[35.5, 35.5, 35.5],
                longitudes=[139.5, 139.5, 139.5],
                heights_m=[
                    10.0,
                    invalid_height,
                    30.0,
                ],
                reference=HeightReference.ELLIPSOID,
            )

    @pytest.mark.parametrize(
        "field",
        [
            "latitudes",
            "longitudes",
            "heights_m",
        ],
    )
    def test_masked_converter_input(
        self,
        converter,
        field,
    ):

        arguments = {
            "latitudes": np.array(
                [35.5, 35.5, 35.5]
            ),
            "longitudes": np.array(
                [139.5, 139.5, 139.5]
            ),
            "heights_m": np.array(
                [10.0, 20.0, 30.0]
            ),
        }

        arguments[field] = np.ma.array(
            arguments[field],
            mask=[False, True, False],
        )

        with pytest.raises(
            ValueError,
            match="masked array",
        ):

            converter.convert_many(
                **arguments,
                reference=HeightReference.ELLIPSOID,
            )


class TestRecoveryAfterFailure:

    @pytest.mark.parametrize(
        "invalid_point",
        [
            OUTSIDE_POINT,
            NODATA_POINT,
            (float("nan"), 139.5),
        ],
    )
    def test_repository_recovery(
        self,
        repository,
        invalid_point,
    ):

        latitudes, longitudes = build_batch(
            invalid_point,
            1,
        )

        with pytest.raises(ValueError):

            repository.get_geoid_heights(
                latitudes=latitudes,
                longitudes=longitudes,
            )

        assert repository.is_loaded

        result = repository.get_geoid_heights(
            latitudes=[35.5, 34.5],
            longitudes=[139.5, 140.5],
        )

        np.testing.assert_allclose(
            result,
            [20.0, 40.0],
            rtol=0,
            atol=ATOL,
        )

    def test_converter_recovery(
        self,
        converter,
    ):

        with pytest.raises(GeoidCoverageError):

            converter.convert_many(
                latitudes=[
                    VALID_POINT[0],
                    NODATA_POINT[0],
                ],
                longitudes=[
                    VALID_POINT[1],
                    NODATA_POINT[1],
                ],
                heights_m=[10.0, 20.0],
                reference=HeightReference.ORTHOMETRIC,
            )

        results = converter.convert_many(
            latitudes=[35.5, 34.5],
            longitudes=[139.5, 140.5],
            heights_m=[10.0, 20.0],
            reference=HeightReference.ORTHOMETRIC,
        )

        assert len(results) == 2

        np.testing.assert_allclose(
            [
                result.ellipsoid_height_m
                for result in results
            ],
            [30.0, 60.0],
            rtol=0,
            atol=ATOL,
        )


class TestStatePreservation:

    @pytest.mark.parametrize(
        "invalid_point",
        [
            OUTSIDE_POINT,
            NODATA_POINT,
            (float("nan"), 139.5),
        ],
    )
    def test_input_arrays_unchanged(
        self,
        repository,
        invalid_point,
    ):

        latitudes, longitudes = build_batch(
            invalid_point,
            1,
        )

        latitudes = np.asarray(
            latitudes,
            dtype=np.float64,
        )

        longitudes = np.asarray(
            longitudes,
            dtype=np.float64,
        )

        original_latitudes = latitudes.copy()
        original_longitudes = longitudes.copy()

        with pytest.raises(ValueError):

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

    @pytest.mark.parametrize(
        "invalid_point",
        [
            OUTSIDE_POINT,
            NODATA_POINT,
            (float("nan"), 139.5),
        ],
    )
    def test_repository_state_unchanged(
        self,
        repository,
        invalid_point,
    ):

        original_values = repository._values.copy()

        original_mask = repository._valid_mask.copy()

        original_info = repository.info

        original_memory = (
            repository.array_memory_bytes
        )

        latitudes, longitudes = build_batch(
            invalid_point,
            1,
        )

        with pytest.raises(ValueError):

            repository.get_geoid_heights(
                latitudes=latitudes,
                longitudes=longitudes,
            )

        np.testing.assert_array_equal(
            repository._values,
            original_values,
        )

        np.testing.assert_array_equal(
            repository._valid_mask,
            original_mask,
        )

        assert repository.info is original_info

        assert (
            repository.array_memory_bytes
            == original_memory
        )

        assert repository.is_loaded

        assert not repository._values.flags.writeable

        assert not repository._valid_mask.flags.writeable