"""Integration tests using the verified GSIGEO2011 grid."""

import json

import numpy as np
import pytest

from pyproj import Transformer, network
from pyproj.enums import TransformDirection

from src.config.settings import get_settings

from src.model.vertical_datum import (
    HeightReference,
    HeightConversionResult,
)

from src.repository.geoid_repository import (
    GeoidRepository,
)

from src.utils.vertical_datum import (
    VerticalDatumConverter,
)


pytestmark = pytest.mark.integration


REFERENCE_TOLERANCE_M = 0.001
INTERPOLATION_TOLERANCE_M = 0.001
ROUNDTRIP_TOLERANCE_M = 1e-6

TARGET_SOUTH = 35.440
TARGET_NORTH = 35.470
TARGET_WEST = 139.620
TARGET_EAST = 139.660

TARGET_SAMPLE_COUNT = 41


REFERENCE_POINTS = (
    (34.290, 135.630, 39.8601),
    (36.103, 140.087, 40.1817),
    (43.217, 143.129, 30.6389),
    (38.675, 139.886, 40.1281),
    (36.344, 137.654, 42.8956),
    (33.179, 130.063, 32.3036),
    (39.801, 141.322, 41.8862),
)


YOKOHAMA_POINTS = (
    (35.4549, 139.6314, 36.353184987086166),
    (35.4550, 139.6350, 36.33322279731531),
    (35.4400, 139.6200, 36.404275806690535),
    (35.4700, 139.6600, 36.21997193117821),
)


HEIGHTS = (
    -10.0,
    0.0,
    1.7,
    10.0,
    50.0,
    100.0,
    300.0,
    1000.0,
)


@pytest.fixture(scope="module")
def geoid_settings():

    return get_settings()


@pytest.fixture(scope="module")
def geoid_metadata(geoid_settings):

    with geoid_settings.geoid_metadata_path.open(
        "r",
        encoding="utf-8",
    ) as file:

        return json.load(file)


@pytest.fixture(scope="module")
def geoid_repository(geoid_settings):

    repository = GeoidRepository(
        grid_path=geoid_settings.geoid_grid_path,
        metadata_path=geoid_settings.geoid_metadata_path,
    )

    repository.load()

    return repository


@pytest.fixture(scope="module")
def vertical_converter(geoid_repository):

    return VerticalDatumConverter(
        geoid_repository
    )


@pytest.fixture(scope="module")
def proj_transformer(geoid_settings):

    previous_network_state = (
        network.is_network_enabled()
    )

    network.set_network_enabled(False)

    try:

        grid_path = (
            geoid_settings.geoid_grid_path.resolve()
        )

        pipeline = (
            "+proj=pipeline "
            "+step +proj=unitconvert "
            "+xy_in=deg +xy_out=rad "
            "+step +proj=vgridshift "
            f'+grids="{grid_path}" '
            "+multiplier=-1 "
            "+step +proj=unitconvert "
            "+xy_in=rad +xy_out=deg"
        )

        transformer = Transformer.from_pipeline(
            pipeline
        )

        yield transformer

    finally:

        network.set_network_enabled(
            previous_network_state
        )


@pytest.fixture(scope="module")
def target_coordinates():

    latitudes = np.linspace(
        TARGET_SOUTH,
        TARGET_NORTH,
        TARGET_SAMPLE_COUNT,
    )

    longitudes = np.linspace(
        TARGET_WEST,
        TARGET_EAST,
        TARGET_SAMPLE_COUNT,
    )

    latitude_grid, longitude_grid = np.meshgrid(
        latitudes,
        longitudes,
        indexing="ij",
    )

    return (
        latitude_grid.ravel(),
        longitude_grid.ravel(),
    )


@pytest.fixture(scope="module")
def target_geoid_heights(
    geoid_repository,
    target_coordinates,
):

    latitudes, longitudes = target_coordinates

    return geoid_repository.get_geoid_heights(
        latitudes,
        longitudes,
    )


@pytest.fixture(scope="module")
def target_proj_heights(
    proj_transformer,
    target_coordinates,
):

    latitudes, longitudes = target_coordinates

    _, _, orthometric_heights = (
        proj_transformer.transform(
            longitudes,
            latitudes,
            np.zeros_like(latitudes),
            errcheck=True,
        )
    )

    return -np.asarray(
        orthometric_heights,
        dtype=np.float64,
    )


class TestRealDataset:

    def test_grid_file_exists(
        self,
        geoid_settings,
    ):

        assert geoid_settings.geoid_grid_path.is_file()

    def test_metadata_file_exists(
        self,
        geoid_settings,
    ):

        assert (
            geoid_settings.geoid_metadata_path.is_file()
        )

    def test_expected_file_size(
        self,
        geoid_settings,
    ):

        assert (
            geoid_settings.geoid_grid_path.stat().st_size
            == 428043
        )

    def test_expected_sha256(
        self,
        geoid_settings,
    ):

        actual = GeoidRepository._calculate_sha256(
            geoid_settings.geoid_grid_path
        )

        expected = (
            "1b17b754224e1a7ffc8e281591bb33840"
            "832b2a04876c51ce50959181b4102e5"
        )

        assert actual == expected

    def test_metadata_validation(
        self,
        geoid_metadata,
    ):

        assert geoid_metadata["schema_version"] == 1

        assert (
            geoid_metadata["dataset"]["name"]
            == "GSIGEO2011"
        )

        assert (
            geoid_metadata["dataset"]["version"]
            == "2.1"
        )

        assert (
            geoid_metadata["validation"]["passed"]
            is True
        )

    def test_repository_loaded(
        self,
        geoid_repository,
    ):

        assert geoid_repository.is_loaded

    def test_repository_information(
        self,
        geoid_repository,
    ):

        info = geoid_repository.info

        assert info.dataset == "GSIGEO2011"
        assert info.version == "2.1"

        assert info.width == 1201
        assert info.height == 1800

        assert info.total_cells == 2161800
        assert info.valid_cells == 162782
        assert info.invalid_cells == 1999018

        assert info.nodata == -32768.0

        assert info.geographic_crs == "EPSG:6667"
        assert info.vertical_crs == "EPSG:6695"
        assert info.compound_crs == "EPSG:6697"

    def test_array_memory(
        self,
        geoid_repository,
    ):

        expected_bytes = (
            1201 * 1800 * (4 + 1)
        )

        assert (
            geoid_repository.array_memory_bytes
            == expected_bytes
        )

    def test_real_arrays_are_readonly(
        self,
        geoid_repository,
    ):

        assert not (
            geoid_repository._values.flags.writeable
        )

        assert not (
            geoid_repository._valid_mask.flags.writeable
        )

    def test_repeated_load_is_idempotent(
        self,
        geoid_repository,
    ):

        original_values = geoid_repository._values
        original_info = geoid_repository.info

        geoid_repository.load()

        assert (
            geoid_repository._values
            is original_values
        )

        assert (
            geoid_repository.info
            is original_info
        )


class TestPublishedReferencePoints:

    @pytest.mark.parametrize(
        "latitude, longitude, expected",
        REFERENCE_POINTS,
    )
    def test_reference_geoid_height(
        self,
        geoid_repository,
        latitude,
        longitude,
        expected,
    ):

        actual = geoid_repository.get_geoid_height(
            latitude,
            longitude,
        )

        assert actual == pytest.approx(
            expected,
            rel=0,
            abs=REFERENCE_TOLERANCE_M,
        )

    def test_reference_batch(
        self,
        geoid_repository,
    ):

        points = np.asarray(
            REFERENCE_POINTS,
            dtype=np.float64,
        )

        actual = geoid_repository.get_geoid_heights(
            points[:, 0],
            points[:, 1],
        )

        np.testing.assert_allclose(
            actual,
            points[:, 2],
            rtol=0,
            atol=REFERENCE_TOLERANCE_M,
        )

    def test_reference_error_statistics(
        self,
        geoid_repository,
    ):

        points = np.asarray(
            REFERENCE_POINTS,
            dtype=np.float64,
        )

        actual = geoid_repository.get_geoid_heights(
            points[:, 0],
            points[:, 1],
        )

        errors = actual - points[:, 2]

        max_error = np.max(np.abs(errors))

        mae = np.mean(np.abs(errors))

        rmse = np.sqrt(
            np.mean(errors ** 2)
        )

        print(
            "\nPublished reference comparison:"
            f"\n  Samples: {len(errors)}"
            f"\n  Max error: {max_error * 1000:.9f} mm"
            f"\n  MAE: {mae * 1000:.9f} mm"
            f"\n  RMSE: {rmse * 1000:.9f} mm"
        )

        assert max_error <= REFERENCE_TOLERANCE_M


class TestYokohamaCoverage:

    @pytest.mark.parametrize(
        "latitude, longitude, expected",
        YOKOHAMA_POINTS,
    )
    def test_known_yokohama_points(
        self,
        geoid_repository,
        latitude,
        longitude,
        expected,
    ):

        actual = geoid_repository.get_geoid_height(
            latitude,
            longitude,
        )

        assert actual == pytest.approx(
            expected,
            rel=0,
            abs=INTERPOLATION_TOLERANCE_M,
        )

    def test_target_sample_count(
        self,
        target_coordinates,
    ):

        latitudes, longitudes = target_coordinates

        assert latitudes.shape == (1681,)
        assert longitudes.shape == (1681,)

    def test_all_target_points_are_valid(
        self,
        target_geoid_heights,
    ):

        assert target_geoid_heights.shape == (1681,)

        assert np.isfinite(
            target_geoid_heights
        ).all()

    def test_target_height_statistics(
        self,
        target_geoid_heights,
        geoid_metadata,
    ):

        expected = geoid_metadata[
            "validation"
        ][
            "target_area_validation"
        ][
            "geoid_statistics"
        ]

        minimum = float(
            np.min(target_geoid_heights)
        )

        maximum = float(
            np.max(target_geoid_heights)
        )

        mean = float(
            np.mean(target_geoid_heights)
        )

        height_range = maximum - minimum

        print(
            "\nYokohama geoid statistics:"
            f"\n  Samples: {len(target_geoid_heights)}"
            f"\n  Minimum: {minimum:.12f} m"
            f"\n  Maximum: {maximum:.12f} m"
            f"\n  Mean: {mean:.12f} m"
            f"\n  Range: {height_range:.12f} m"
        )

        actual = {
            "minimum_m": minimum,
            "maximum_m": maximum,
            "mean_m": mean,
            "range_m": height_range,
        }

        for key, value in actual.items():

            assert value == pytest.approx(
                expected[key],
                rel=0,
                abs=INTERPOLATION_TOLERANCE_M,
            )

    def test_single_and_batch_agree(
        self,
        geoid_repository,
        target_coordinates,
        target_geoid_heights,
    ):

        latitudes, longitudes = target_coordinates

        single_values = np.asarray([
            geoid_repository.get_geoid_height(
                latitude,
                longitude,
            )
            for latitude, longitude in zip(
                latitudes,
                longitudes,
                strict=True,
            )
        ])

        np.testing.assert_allclose(
            single_values,
            target_geoid_heights,
            rtol=0,
            atol=ROUNDTRIP_TOLERANCE_M,
        )


class TestPROJComparison:

    def test_network_disabled(
        self,
        proj_transformer,
    ):

        assert not network.is_network_enabled()

    @pytest.mark.parametrize(
        "latitude, longitude, expected",
        REFERENCE_POINTS,
    )
    def test_proj_reference_points(
        self,
        proj_transformer,
        latitude,
        longitude,
        expected,
    ):

        _, _, height = proj_transformer.transform(
            longitude,
            latitude,
            0.0,
            errcheck=True,
        )

        assert -height == pytest.approx(
            expected,
            rel=0,
            abs=REFERENCE_TOLERANCE_M,
        )

    def test_all_proj_results_are_finite(
        self,
        target_proj_heights,
    ):

        assert target_proj_heights.shape == (1681,)

        assert np.isfinite(
            target_proj_heights
        ).all()

    def test_repository_matches_proj(
        self,
        target_geoid_heights,
        target_proj_heights,
    ):

        np.testing.assert_allclose(
            target_geoid_heights,
            target_proj_heights,
            rtol=0,
            atol=INTERPOLATION_TOLERANCE_M,
        )

    def test_proj_error_statistics(
        self,
        target_geoid_heights,
        target_proj_heights,
    ):

        errors = (
            target_geoid_heights
            - target_proj_heights
        )

        max_error = np.max(
            np.abs(errors)
        )

        mae = np.mean(
            np.abs(errors)
        )

        rmse = np.sqrt(
            np.mean(errors ** 2)
        )

        print(
            "\nRepository vs PROJ:"
            f"\n  Samples: {len(errors)}"
            f"\n  Max error: {max_error:.12e} m"
            f"\n  MAE: {mae:.12e} m"
            f"\n  RMSE: {rmse:.12e} m"
        )

        assert max_error <= INTERPOLATION_TOLERANCE_M


class TestRealHeightConversion:

    @pytest.mark.parametrize(
        "latitude, longitude, geoid_height",
        YOKOHAMA_POINTS,
    )
    @pytest.mark.parametrize(
        "height",
        HEIGHTS,
    )
    def test_orthometric_roundtrip(
        self,
        vertical_converter,
        latitude,
        longitude,
        geoid_height,
        height,
    ):

        ellipsoid = (
            vertical_converter.orthometric_to_ellipsoid(
                latitude,
                longitude,
                height,
            )
        )

        assert ellipsoid == pytest.approx(
            height + geoid_height,
            rel=0,
            abs=INTERPOLATION_TOLERANCE_M,
        )

        restored = (
            vertical_converter.ellipsoid_to_orthometric(
                latitude,
                longitude,
                ellipsoid,
            )
        )

        assert restored == pytest.approx(
            height,
            rel=0,
            abs=ROUNDTRIP_TOLERANCE_M,
        )

    @pytest.mark.parametrize(
        "latitude, longitude, geoid_height",
        YOKOHAMA_POINTS,
    )
    @pytest.mark.parametrize(
        "height",
        HEIGHTS,
    )
    def test_ellipsoid_roundtrip(
        self,
        vertical_converter,
        latitude,
        longitude,
        geoid_height,
        height,
    ):

        orthometric = (
            vertical_converter.ellipsoid_to_orthometric(
                latitude,
                longitude,
                height,
            )
        )

        assert orthometric == pytest.approx(
            height - geoid_height,
            rel=0,
            abs=INTERPOLATION_TOLERANCE_M,
        )

        restored = (
            vertical_converter.orthometric_to_ellipsoid(
                latitude,
                longitude,
                orthometric,
            )
        )

        assert restored == pytest.approx(
            height,
            rel=0,
            abs=ROUNDTRIP_TOLERANCE_M,
        )

    @pytest.mark.parametrize(
        "reference",
        [
            HeightReference.ORTHOMETRIC,
            HeightReference.ELLIPSOID,
        ],
    )
    def test_batch_conversion_matches_proj(
        self,
        vertical_converter,
        proj_transformer,
        target_coordinates,
        reference,
    ):

        latitudes, longitudes = target_coordinates

        heights = np.linspace(
            -10.0,
            1000.0,
            len(latitudes),
        )

        results = vertical_converter.convert_many(
            latitudes,
            longitudes,
            heights,
            reference,
        )

        if reference is HeightReference.ORTHOMETRIC:

            _, _, expected = (
                proj_transformer.transform(
                    longitudes,
                    latitudes,
                    heights,
                    direction=TransformDirection.INVERSE,
                    errcheck=True,
                )
            )

            actual = np.asarray([
                result.ellipsoid_height_m
                for result in results
            ])

        else:

            _, _, expected = (
                proj_transformer.transform(
                    longitudes,
                    latitudes,
                    heights,
                    errcheck=True,
                )
            )

            actual = np.asarray([
                result.orthometric_height_m
                for result in results
            ])

        np.testing.assert_allclose(
            actual,
            expected,
            rtol=0,
            atol=INTERPOLATION_TOLERANCE_M,
        )

    @pytest.mark.parametrize(
        "reference",
        [
            HeightReference.ORTHOMETRIC,
            HeightReference.ELLIPSOID,
        ],
    )
    def test_batch_roundtrip(
        self,
        vertical_converter,
        target_coordinates,
        reference,
    ):

        latitudes, longitudes = target_coordinates

        original = np.linspace(
            -10.0,
            1000.0,
            len(latitudes),
        )

        first = vertical_converter.convert_many(
            latitudes,
            longitudes,
            original,
            reference,
        )

        if reference is HeightReference.ORTHOMETRIC:

            intermediate = [
                result.ellipsoid_height_m
                for result in first
            ]

            inverse_reference = (
                HeightReference.ELLIPSOID
            )

        else:

            intermediate = [
                result.orthometric_height_m
                for result in first
            ]

            inverse_reference = (
                HeightReference.ORTHOMETRIC
            )

        second = vertical_converter.convert_many(
            latitudes,
            longitudes,
            intermediate,
            inverse_reference,
        )

        if reference is HeightReference.ORTHOMETRIC:

            restored = np.asarray([
                result.orthometric_height_m
                for result in second
            ])

        else:

            restored = np.asarray([
                result.ellipsoid_height_m
                for result in second
            ])

        errors = restored - original

        max_error = np.max(
            np.abs(errors)
        )

        print(
            f"\nBatch roundtrip ({reference.value}):"
            f"\n  Samples: {len(errors)}"
            f"\n  Max error: {max_error:.12e} m"
        )

        assert max_error <= ROUNDTRIP_TOLERANCE_M

    def test_real_result_metadata(
        self,
        vertical_converter,
    ):

        result = vertical_converter.convert(
            35.4549,
            139.6314,
            10.0,
            HeightReference.ORTHOMETRIC,
        )

        assert isinstance(
            result,
            HeightConversionResult,
        )

        assert result.latitude == 35.4549
        assert result.longitude == 139.6314

        assert result.orthometric_height_m == 10.0

        assert result.geoid_model == "GSIGEO2011"
        assert result.geoid_version == "2.1"

        assert result.geographic_crs == "EPSG:6667"
        assert result.vertical_crs == "EPSG:6695"

        assert (
            result.input_reference
            is HeightReference.ORTHOMETRIC
        )

        assert result.ellipsoid_height_m == pytest.approx(
            46.353184987086166,
            rel=0,
            abs=INTERPOLATION_TOLERANCE_M,
        )