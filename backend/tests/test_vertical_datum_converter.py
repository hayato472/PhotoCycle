"""Unit tests for vertical datum conversion."""

from unittest.mock import Mock

import numpy as np
import pytest

from src.model.vertical_datum import (
    GeoidInfo,
    HeightReference,
    HeightConversionResult,
)

from src.repository.geoid_repository import (
    GeoidRepository,
    GeoidCoverageError,
)

from src.utils.vertical_datum import (
    VerticalDatumConverter,
)


LATITUDE = 35.4549
LONGITUDE = 139.6314
GEOID_HEIGHT = 36.0
TOLERANCE = 1e-10


@pytest.fixture
def geoid_info():

    return GeoidInfo(
        dataset="GSIGEO2011",
        version="2.1",
        provider="pytest",
        filename="test_geoid.tif",
        size_bytes=428043,
        sha256=GeoidRepository.EXPECTED_SHA256,
        geographic_crs="EPSG:6667",
        vertical_crs="EPSG:6695",
        compound_crs="EPSG:6697",
        width=1201,
        height=1800,
        longitude_resolution_deg=0.025,
        latitude_resolution_deg=0.0166666666667,
        west=119.9875,
        south=20.0083331666667,
        east=150.0125,
        north=50.0083331667267,
        nodata=-32768.0,
        valid_cells=162782,
        reported_standard_deviation_m=0.018,
    )


@pytest.fixture
def repository(geoid_info):

    repository = Mock(spec=GeoidRepository)

    repository.is_loaded = True
    repository.info = geoid_info

    repository.get_geoid_height.return_value = (
        GEOID_HEIGHT
    )

    repository.get_geoid_heights.side_effect = (
        lambda latitudes, longitudes: np.full(
            len(latitudes),
            GEOID_HEIGHT,
            dtype=np.float64,
        )
    )

    return repository


@pytest.fixture
def converter(repository):

    return VerticalDatumConverter(repository)


class TestInitialization:

    def test_loaded_repository(self, repository):

        converter = VerticalDatumConverter(repository)

        assert converter.geoid_info is repository.info

    def test_unloaded_repository(self, repository):

        repository.is_loaded = False

        with pytest.raises(
            RuntimeError,
            match="Geoid repository must be loaded",
        ):
            VerticalDatumConverter(repository)

    def test_initialization_does_not_query_grid(
        self,
        converter,
        repository,
    ):

        repository.get_geoid_height.assert_not_called()
        repository.get_geoid_heights.assert_not_called()


class TestSingleConversion:

    @pytest.mark.parametrize(
        "height, geoid_height, expected",
        [
            (10.0, 36.0, 46.0),
            (0.0, 36.0, 36.0),
            (-5.0, 36.0, 31.0),
            (100.0, 36.0, 136.0),
            (10.0, -20.0, -10.0),
            (10.0, 0.0, 10.0),
        ],
    )
    def test_orthometric_to_ellipsoid(
        self,
        converter,
        repository,
        height,
        geoid_height,
        expected,
    ):

        repository.get_geoid_height.return_value = (
            geoid_height
        )

        result = converter.convert(
            LATITUDE,
            LONGITUDE,
            height,
            "orthometric",
        )

        assert isinstance(
            result,
            HeightConversionResult,
        )

        assert result.orthometric_height_m == height

        assert result.ellipsoid_height_m == pytest.approx(
            expected,
            rel=0,
            abs=TOLERANCE,
        )

        assert result.geoid_height_m == geoid_height

        assert (
            result.input_reference
            == HeightReference.ORTHOMETRIC
        )

    @pytest.mark.parametrize(
        "height, geoid_height, expected",
        [
            (46.0, 36.0, 10.0),
            (36.0, 36.0, 0.0),
            (31.0, 36.0, -5.0),
            (136.0, 36.0, 100.0),
            (-10.0, -20.0, 10.0),
            (10.0, 0.0, 10.0),
        ],
    )
    def test_ellipsoid_to_orthometric(
        self,
        converter,
        repository,
        height,
        geoid_height,
        expected,
    ):

        repository.get_geoid_height.return_value = (
            geoid_height
        )

        result = converter.convert(
            LATITUDE,
            LONGITUDE,
            height,
            "ellipsoid",
        )

        assert result.ellipsoid_height_m == height

        assert result.orthometric_height_m == pytest.approx(
            expected,
            rel=0,
            abs=TOLERANCE,
        )

        assert result.geoid_height_m == geoid_height

        assert (
            result.input_reference
            == HeightReference.ELLIPSOID
        )

    @pytest.mark.parametrize(
        "reference, expected_reference",
        [
            (
                "orthometric",
                HeightReference.ORTHOMETRIC,
            ),
            (
                "ellipsoid",
                HeightReference.ELLIPSOID,
            ),
            (
                HeightReference.ORTHOMETRIC,
                HeightReference.ORTHOMETRIC,
            ),
            (
                HeightReference.ELLIPSOID,
                HeightReference.ELLIPSOID,
            ),
        ],
    )
    def test_supported_references(
        self,
        converter,
        reference,
        expected_reference,
    ):

        result = converter.convert(
            LATITUDE,
            LONGITUDE,
            10.0,
            reference,
        )

        assert result.input_reference is expected_reference

    @pytest.mark.parametrize(
        "height",
        [
            10,
            10.0,
            np.int32(10),
            np.int64(10),
            np.float32(10.0),
            np.float64(10.0),
        ],
    )
    def test_numeric_scalar_types(
        self,
        converter,
        height,
    ):

        result = converter.convert(
            LATITUDE,
            LONGITUDE,
            height,
            "orthometric",
        )

        assert result.ellipsoid_height_m == 46.0

        assert type(result.ellipsoid_height_m) is float
        assert type(result.orthometric_height_m) is float
        assert type(result.geoid_height_m) is float

    def test_coordinates_passed_to_repository(
        self,
        converter,
        repository,
    ):

        converter.convert(
            LATITUDE,
            LONGITUDE,
            10.0,
            "orthometric",
        )

        repository.get_geoid_height.assert_called_once_with(
            latitude=LATITUDE,
            longitude=LONGITUDE,
        )

        repository.get_geoid_heights.assert_not_called()

    def test_metadata_retained(
        self,
        converter,
        geoid_info,
    ):

        result = converter.convert(
            LATITUDE,
            LONGITUDE,
            10.0,
            "orthometric",
        )

        assert result.latitude == LATITUDE
        assert result.longitude == LONGITUDE

        assert result.geoid_model == geoid_info.dataset
        assert result.geoid_version == geoid_info.version

        assert (
            result.geographic_crs
            == geoid_info.geographic_crs
        )

        assert (
            result.vertical_crs
            == geoid_info.vertical_crs
        )


class TestConvenienceMethods:

    def test_orthometric_to_ellipsoid(self, converter):

        result = converter.orthometric_to_ellipsoid(
            LATITUDE,
            LONGITUDE,
            10.0,
        )

        assert result == 46.0
        assert type(result) is float

    def test_ellipsoid_to_orthometric(self, converter):

        result = converter.ellipsoid_to_orthometric(
            LATITUDE,
            LONGITUDE,
            46.0,
        )

        assert result == 10.0
        assert type(result) is float

    @pytest.mark.parametrize(
        "height",
        [-100.0, -5.0, 0.0, 1.7, 10.0, 300.0, 1000.0],
    )
    def test_orthometric_roundtrip(
        self,
        converter,
        height,
    ):

        ellipsoid = converter.orthometric_to_ellipsoid(
            LATITUDE,
            LONGITUDE,
            height,
        )

        restored = converter.ellipsoid_to_orthometric(
            LATITUDE,
            LONGITUDE,
            ellipsoid,
        )

        assert restored == pytest.approx(
            height,
            rel=0,
            abs=TOLERANCE,
        )

    @pytest.mark.parametrize(
        "height",
        [-100.0, -5.0, 0.0, 1.7, 10.0, 300.0, 1000.0],
    )
    def test_ellipsoid_roundtrip(
        self,
        converter,
        height,
    ):

        orthometric = converter.ellipsoid_to_orthometric(
            LATITUDE,
            LONGITUDE,
            height,
        )

        restored = converter.orthometric_to_ellipsoid(
            LATITUDE,
            LONGITUDE,
            orthometric,
        )

        assert restored == pytest.approx(
            height,
            rel=0,
            abs=TOLERANCE,
        )


class TestBatchConversion:

    @pytest.mark.parametrize(
        "reference, expected_h, expected_H",
        [
            (
                "orthometric",
                [46.0, 55.0, 70.0],
                [10.0, 20.0, 30.0],
            ),
            (
                "ellipsoid",
                [10.0, 20.0, 30.0],
                [-26.0, -15.0, -10.0],
            ),
        ],
    )
    def test_variable_geoid_heights(
        self,
        converter,
        repository,
        reference,
        expected_h,
        expected_H,
    ):

        repository.get_geoid_heights.side_effect = None

        repository.get_geoid_heights.return_value = (
            np.array([36.0, 35.0, 40.0])
        )

        latitudes = [35.45, 35.46, 35.47]
        longitudes = [139.62, 139.63, 139.64]

        results = converter.convert_many(
            latitudes,
            longitudes,
            [10.0, 20.0, 30.0],
            reference,
        )

        assert len(results) == 3

        np.testing.assert_allclose(
            [r.ellipsoid_height_m for r in results],
            expected_h,
            rtol=0,
            atol=TOLERANCE,
        )

        np.testing.assert_allclose(
            [r.orthometric_height_m for r in results],
            expected_H,
            rtol=0,
            atol=TOLERANCE,
        )

        assert [r.geoid_height_m for r in results] == [
            36.0, 35.0, 40.0
        ]

        assert [r.latitude for r in results] == latitudes

        assert [
            r.longitude for r in results
        ] == longitudes

    @pytest.mark.parametrize(
        "array_type",
        [list, tuple, np.array],
    )
    def test_supported_batch_containers(
        self,
        converter,
        array_type,
    ):

        results = converter.convert_many(
            array_type([LATITUDE, LATITUDE]),
            array_type([LONGITUDE, LONGITUDE]),
            array_type([10.0, 20.0]),
            "orthometric",
        )

        assert [
            r.ellipsoid_height_m for r in results
        ] == [46.0, 56.0]

    def test_single_element_batch(self, converter):

        results = converter.convert_many(
            [LATITUDE],
            [LONGITUDE],
            [10.0],
            "orthometric",
        )

        assert len(results) == 1

        assert results[0] == converter.convert(
            LATITUDE,
            LONGITUDE,
            10.0,
            "orthometric",
        )

    def test_vectorized_repository_call(
        self,
        converter,
        repository,
    ):

        converter.convert_many(
            [LATITUDE] * 3,
            [LONGITUDE] * 3,
            [10.0, 20.0, 30.0],
            "orthometric",
        )

        repository.get_geoid_heights.assert_called_once()

        repository.get_geoid_height.assert_not_called()

        kwargs = (
            repository.get_geoid_heights.call_args.kwargs
        )

        np.testing.assert_array_equal(
            kwargs["latitudes"],
            [LATITUDE] * 3,
        )

        np.testing.assert_array_equal(
            kwargs["longitudes"],
            [LONGITUDE] * 3,
        )

        assert kwargs["latitudes"].dtype == np.float64
        assert kwargs["longitudes"].dtype == np.float64

    @pytest.mark.parametrize(
        "reference",
        ["orthometric", "ellipsoid"],
    )
    def test_batch_matches_single(
        self,
        converter,
        reference,
    ):

        heights = [-5.0, 0.0, 10.0, 100.0]

        batch = converter.convert_many(
            [LATITUDE] * len(heights),
            [LONGITUDE] * len(heights),
            heights,
            reference,
        )

        singles = [
            converter.convert(
                LATITUDE,
                LONGITUDE,
                height,
                reference,
            )
            for height in heights
        ]

        assert batch == singles

    @pytest.mark.parametrize(
        "reference",
        ["orthometric", "ellipsoid"],
    )
    def test_input_arrays_not_modified(
        self,
        converter,
        reference,
    ):

        latitudes = np.array([35.45, 35.46])
        longitudes = np.array([139.62, 139.63])
        heights = np.array([10.0, 20.0])

        original_latitudes = latitudes.copy()
        original_longitudes = longitudes.copy()
        original_heights = heights.copy()

        converter.convert_many(
            latitudes,
            longitudes,
            heights,
            reference,
        )

        np.testing.assert_array_equal(
            latitudes,
            original_latitudes,
        )

        np.testing.assert_array_equal(
            longitudes,
            original_longitudes,
        )

        np.testing.assert_array_equal(
            heights,
            original_heights,
        )

    def test_batch_metadata_retained(
        self,
        converter,
        geoid_info,
    ):

        results = converter.convert_many(
            [LATITUDE] * 3,
            [LONGITUDE] * 3,
            [10.0, 20.0, 30.0],
            HeightReference.ORTHOMETRIC,
        )

        for result in results:

            assert result.geoid_model == geoid_info.dataset
            assert result.geoid_version == geoid_info.version

            assert (
                result.geographic_crs
                == geoid_info.geographic_crs
            )

            assert (
                result.vertical_crs
                == geoid_info.vertical_crs
            )

            assert (
                result.input_reference
                is HeightReference.ORTHOMETRIC
            )


INVALID_SCALARS = [
    True,
    np.bool_(False),
    "10.0",
    None,
    float("nan"),
    float("inf"),
    float("-inf"),
    10 + 2j,
]


class TestInputValidation:

    @pytest.mark.parametrize(
        "field",
        ["latitude", "longitude", "height_m"],
    )
    @pytest.mark.parametrize(
        "invalid_value",
        INVALID_SCALARS,
    )
    def test_invalid_scalar(
        self,
        converter,
        repository,
        field,
        invalid_value,
    ):

        arguments = {
            "latitude": LATITUDE,
            "longitude": LONGITUDE,
            "height_m": 10.0,
            "reference": "orthometric",
        }

        arguments[field] = invalid_value

        with pytest.raises(ValueError, match=field):
            converter.convert(**arguments)

        repository.get_geoid_height.assert_not_called()

    @pytest.mark.parametrize(
        "field",
        ["latitudes", "longitudes", "heights_m"],
    )
    @pytest.mark.parametrize(
        "invalid_value",
        [
            [True],
            np.array([True]),
            ["10.0"],
            [None],
            [float("nan")],
            [float("inf")],
            [float("-inf")],
            [10 + 2j],
            [],
            [[10.0]],
        ],
    )
    def test_invalid_batch(
        self,
        converter,
        repository,
        field,
        invalid_value,
    ):

        arguments = {
            "latitudes": [LATITUDE],
            "longitudes": [LONGITUDE],
            "heights_m": [10.0],
            "reference": "orthometric",
        }

        arguments[field] = invalid_value

        with pytest.raises(ValueError, match=field):
            converter.convert_many(**arguments)

        repository.get_geoid_heights.assert_not_called()

    @pytest.mark.parametrize(
        "latitudes, longitudes, heights",
        [
            ([35.45, 35.46], [139.63], [10.0]),
            ([35.45], [139.63, 139.64], [10.0]),
            ([35.45], [139.63], [10.0, 20.0]),
        ],
    )
    def test_mismatched_batch_shapes(
        self,
        converter,
        repository,
        latitudes,
        longitudes,
        heights,
    ):

        with pytest.raises(
            ValueError,
            match="Input array shapes must match",
        ):
            converter.convert_many(
                latitudes,
                longitudes,
                heights,
                "orthometric",
            )

        repository.get_geoid_heights.assert_not_called()

    @pytest.mark.parametrize(
        "reference",
        ["unknown", "", "ORTHOMETRIC", None, 1, True],
    )
    def test_invalid_single_reference(
        self,
        converter,
        repository,
        reference,
    ):

        with pytest.raises(
            ValueError,
            match="Height reference must be",
        ):
            converter.convert(
                LATITUDE,
                LONGITUDE,
                10.0,
                reference,
            )

        repository.get_geoid_height.assert_not_called()

    @pytest.mark.parametrize(
        "reference",
        ["unknown", "", "ORTHOMETRIC", None, 1, True],
    )
    def test_invalid_batch_reference(
        self,
        converter,
        repository,
        reference,
    ):

        with pytest.raises(
            ValueError,
            match="Height reference must be",
        ):
            converter.convert_many(
                [LATITUDE],
                [LONGITUDE],
                [10.0],
                reference,
            )

        repository.get_geoid_heights.assert_not_called()


class TestRepositoryErrors:

    def test_single_coverage_error(
        self,
        converter,
        repository,
    ):

        repository.get_geoid_height.side_effect = (
            GeoidCoverageError("Outside geoid coverage")
        )

        with pytest.raises(
            GeoidCoverageError,
            match="Outside geoid coverage",
        ):
            converter.convert(
                0.0,
                0.0,
                10.0,
                "orthometric",
            )

    def test_batch_coverage_error(
        self,
        converter,
        repository,
    ):

        repository.get_geoid_heights.side_effect = (
            GeoidCoverageError("Outside geoid coverage")
        )

        with pytest.raises(
            GeoidCoverageError,
            match="Outside geoid coverage",
        ):
            converter.convert_many(
                [LATITUDE, 0.0],
                [LONGITUDE, 0.0],
                [10.0, 20.0],
                "orthometric",
            )

    def test_single_repository_runtime_error(
        self,
        converter,
        repository,
    ):

        repository.get_geoid_height.side_effect = (
            RuntimeError("Repository unavailable")
        )

        with pytest.raises(
            RuntimeError,
            match="Repository unavailable",
        ):
            converter.convert(
                LATITUDE,
                LONGITUDE,
                10.0,
                "orthometric",
            )

    def test_batch_repository_runtime_error(
        self,
        converter,
        repository,
    ):

        repository.get_geoid_heights.side_effect = (
            RuntimeError("Repository unavailable")
        )

        with pytest.raises(
            RuntimeError,
            match="Repository unavailable",
        ):
            converter.convert_many(
                [LATITUDE],
                [LONGITUDE],
                [10.0],
                "orthometric",
            )


class TestNumericalSafety:

    @pytest.mark.parametrize(
        "geoid_height",
        [
            float("nan"),
            float("inf"),
            float("-inf"),
        ],
    )
    @pytest.mark.parametrize(
        "reference",
        ["orthometric", "ellipsoid"],
    )
    def test_nonfinite_single_result(
        self,
        converter,
        repository,
        geoid_height,
        reference,
    ):

        repository.get_geoid_height.return_value = (
            geoid_height
        )

        with pytest.raises(
            ValueError,
            match="Non-finite height conversion result",
        ):
            converter.convert(
                LATITUDE,
                LONGITUDE,
                10.0,
                reference,
            )

    @pytest.mark.parametrize(
        "geoid_height",
        [
            float("nan"),
            float("inf"),
            float("-inf"),
        ],
    )
    @pytest.mark.parametrize(
        "reference",
        ["orthometric", "ellipsoid"],
    )
    def test_nonfinite_batch_result(
        self,
        converter,
        repository,
        geoid_height,
        reference,
    ):

        repository.get_geoid_heights.side_effect = None

        repository.get_geoid_heights.return_value = (
            np.array([36.0, geoid_height])
        )

        with pytest.raises(
            ValueError,
            match="Non-finite height conversion result",
        ):
            converter.convert_many(
                [LATITUDE, LATITUDE],
                [LONGITUDE, LONGITUDE],
                [10.0, 20.0],
                reference,
            )

    @pytest.mark.parametrize(
        "reference, geoid_height",
        [
            ("orthometric", 1e308),
            ("ellipsoid", -1e308),
        ],
    )
    def test_single_overflow(
        self,
        converter,
        repository,
        reference,
        geoid_height,
    ):

        repository.get_geoid_height.return_value = (
            geoid_height
        )

        with pytest.raises(
            ValueError,
            match="Non-finite height conversion result",
        ):
            converter.convert(
                LATITUDE,
                LONGITUDE,
                1e308,
                reference,
            )

    @pytest.mark.parametrize(
        "reference, geoid_height",
        [
            ("orthometric", 1e308),
            ("ellipsoid", -1e308),
        ],
    )
    def test_batch_overflow(
        self,
        converter,
        repository,
        reference,
        geoid_height,
    ):

        repository.get_geoid_heights.side_effect = None

        repository.get_geoid_heights.return_value = (
            np.array([geoid_height])
        )

        with pytest.raises(
            ValueError,
            match="Non-finite height conversion result",
        ):
            converter.convert_many(
                [LATITUDE],
                [LONGITUDE],
                [1e308],
                reference,
            )