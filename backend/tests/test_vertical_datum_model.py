"""Unit tests for vertical datum data models."""

from dataclasses import FrozenInstanceError

import pytest

from src.model.vertical_datum import (
    GeoidInfo,
    HeightConversionResult,
    HeightReference,
)


@pytest.fixture
def geoid_info():
    """Create representative geoid metadata."""

    return GeoidInfo(
        dataset="GSIGEO2011",
        version="2.1",
        provider="Geospatial Information Authority of Japan",
        filename="jp_gsi_gsigeo2011.tif",
        size_bytes=428043,
        sha256=(
            "1b17b754224e1a7ffc8e281591bb33840"
            "832b2a04876c51ce50959181b4102e5"
        ),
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
def conversion_result():
    """Create a representative conversion result."""

    return HeightConversionResult(
        latitude=35.4549,
        longitude=139.6314,
        ellipsoid_height_m=46.3531849870862,
        orthometric_height_m=10.0,
        geoid_height_m=36.3531849870862,
        input_reference=HeightReference.ORTHOMETRIC,
        geoid_model="GSIGEO2011",
        geoid_version="2.1",
        geographic_crs="EPSG:6667",
        vertical_crs="EPSG:6695",
    )


class TestHeightReference:

    def test_ellipsoid_value(self):
        assert HeightReference.ELLIPSOID.value == "ellipsoid"

    def test_orthometric_value(self):
        assert HeightReference.ORTHOMETRIC.value == "orthometric"

    def test_ellipsoid_from_string(self):
        assert HeightReference("ellipsoid") is HeightReference.ELLIPSOID

    def test_orthometric_from_string(self):
        assert HeightReference("orthometric") is HeightReference.ORTHOMETRIC

    @pytest.mark.parametrize(
        "value",
        [
            "unknown",
            "",
            "ELLIPSOID",
            "ORTHOMETRIC",
            None,
            1,
            True,
        ],
    )
    def test_invalid_reference(self, value):
        with pytest.raises(ValueError):
            HeightReference(value)


class TestGeoidInfo:

    def test_dataset_identity(self, geoid_info):
        assert geoid_info.dataset == "GSIGEO2011"
        assert geoid_info.version == "2.1"

    def test_coordinate_reference_systems(self, geoid_info):
        assert geoid_info.geographic_crs == "EPSG:6667"
        assert geoid_info.vertical_crs == "EPSG:6695"
        assert geoid_info.compound_crs == "EPSG:6697"

    def test_total_cells(self, geoid_info):
        assert geoid_info.total_cells == 2161800

    def test_valid_cells(self, geoid_info):
        assert geoid_info.valid_cells == 162782

    def test_invalid_cells(self, geoid_info):
        assert geoid_info.invalid_cells == 1999018

    def test_valid_ratio(self, geoid_info):
        assert geoid_info.valid_ratio == pytest.approx(
            0.07529928763067814,
            rel=0,
            abs=1e-12,
        )

    def test_cell_count_consistency(self, geoid_info):
        assert (
            geoid_info.valid_cells
            + geoid_info.invalid_cells
            == geoid_info.total_cells
        )

    def test_reported_standard_deviation(self, geoid_info):
        assert geoid_info.reported_standard_deviation_m == 0.018

    def test_immutable(self, geoid_info):
        with pytest.raises(FrozenInstanceError):
            geoid_info.width = 100

    def test_slots(self, geoid_info):
        assert not hasattr(geoid_info, "__dict__")


class TestHeightConversionResult:

    def test_coordinates(self, conversion_result):
        assert conversion_result.latitude == 35.4549
        assert conversion_result.longitude == 139.6314

    def test_ellipsoid_height(self, conversion_result):
        assert conversion_result.ellipsoid_height_m == pytest.approx(
            46.3531849870862,
            rel=0,
            abs=1e-12,
        )

    def test_orthometric_height(self, conversion_result):
        assert conversion_result.orthometric_height_m == 10.0

    def test_geoid_height(self, conversion_result):
        assert conversion_result.geoid_height_m == pytest.approx(
            36.3531849870862,
            rel=0,
            abs=1e-12,
        )

    def test_height_relationship(self, conversion_result):
        assert conversion_result.ellipsoid_height_m == pytest.approx(
            conversion_result.orthometric_height_m
            + conversion_result.geoid_height_m,
            rel=0,
            abs=1e-12,
        )

    def test_input_reference(self, conversion_result):
        assert (
            conversion_result.input_reference
            is HeightReference.ORTHOMETRIC
        )

    def test_geoid_metadata(self, conversion_result):
        assert conversion_result.geoid_model == "GSIGEO2011"
        assert conversion_result.geoid_version == "2.1"

    def test_coordinate_reference_systems(self, conversion_result):
        assert conversion_result.geographic_crs == "EPSG:6667"
        assert conversion_result.vertical_crs == "EPSG:6695"

    def test_immutable(self, conversion_result):
        with pytest.raises(FrozenInstanceError):
            conversion_result.ellipsoid_height_m = 100.0

    def test_slots(self, conversion_result):
        assert not hasattr(conversion_result, "__dict__")