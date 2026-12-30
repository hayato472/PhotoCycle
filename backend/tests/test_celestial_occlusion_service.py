"""Integration tests for detailed celestial occlusion."""

import math
from datetime import datetime

import numpy as np
import pytest

from fastapi.testclient import TestClient

from src.main import app
from src.config.settings import get_settings

from src.model.astronomy import CelestialBody

from src.model.vertical_datum import HeightReference

from src.algorithm.visibility.disk_sampling import (
    SamplingQuality,
)

from src.algorithm.visibility.disk_grid_sampling import (
    SUPPORTED_RESOLUTIONS,
)

from src.algorithm.visibility.celestial_occlusion_mask import (
    OcclusionMaskStatus,
)


BASE = {
    "latitude": 35.4549,
    "longitude": 139.6314,
    "height_m": 400.0,
    "height_reference": HeightReference.ORTHOMETRIC,
    "body": CelestialBody.SUN,
    "datetime_value": datetime.fromisoformat(
        "2027-01-01T12:00:00+09:00"
    ),
}


@pytest.fixture(scope="module")
def services():

    settings = get_settings()

    required_files = [
        settings.building_mesh_path,
        settings.building_report_path,
        settings.ephemeris_path,
        settings.astronomy_metadata_path,
        settings.geoid_grid_path,
        settings.geoid_metadata_path,
    ]

    missing = [
        str(path)
        for path in required_files
        if not path.is_file()
    ]

    if missing:
        pytest.skip(
            "Required integration data missing: "
            + ", ".join(missing)
        )

    with TestClient(app):

        celestial = (
            app.state.celestial_visibility_service
        )

        assert celestial is not None
        assert celestial.is_ready

        shooting = getattr(
            app.state,
            "shooting_service",
            None,
        )

        yield celestial, shooting


def assert_mask_contract(result, resolution):

    mask = result.occlusion

    assert mask.resolution == resolution

    assert mask.mask.shape == (
        resolution,
        resolution,
    )

    assert mask.mask.dtype == np.uint8
    assert not mask.mask.flags.writeable

    counts = [
        mask.visible_count,
        mask.blocked_count,
        mask.below_horizon_count,
        mask.unknown_count,
    ]

    fractions = [
        mask.visible_fraction,
        mask.blocked_fraction,
        mask.below_horizon_fraction,
        mask.unknown_fraction,
    ]

    assert sum(counts) == mask.sample_count

    assert (
        mask.sample_count + mask.outside_count
        == resolution**2
    )

    assert math.fsum(fractions) == pytest.approx(
        1.0,
        abs=1e-12,
    )

    for count, fraction in zip(
        counts,
        fractions,
        strict=True,
    ):

        assert fraction == pytest.approx(
            count / mask.sample_count
        )

    assert result.approximate is True
    assert result.terrain_checked is False
    assert result.weather_checked is False
    assert result.full_visibility_confirmed is False

    assert math.isfinite(result.elapsed_ms)
    assert result.elapsed_ms >= 0.0


@pytest.mark.integration
@pytest.mark.parametrize(
    "resolution",
    SUPPORTED_RESOLUTIONS,
)
def test_fully_visible(services, resolution):

    celestial, _ = services

    result = celestial.check_mask(
        **BASE,
        resolution=resolution,
    )

    assert_mask_contract(result, resolution)

    assert result.occlusion.visible_fraction == 1.0
    assert result.inside_coverage is True
    assert result.mesh_code == "53391540"
    assert result.building_model == "plateau"


@pytest.mark.integration
@pytest.mark.parametrize(
    "resolution",
    SUPPORTED_RESOLUTIONS,
)
def test_fully_blocked(services, resolution):

    celestial, _ = services

    result = celestial.check_mask(
        **{
            **BASE,
            "height_m": 10.0,
        },
        resolution=resolution,
    )

    assert_mask_contract(result, resolution)

    assert result.occlusion.blocked_fraction == 1.0


@pytest.mark.integration
@pytest.mark.parametrize(
    "resolution",
    SUPPORTED_RESOLUTIONS,
)
def test_below_horizon(services, resolution):

    celestial, _ = services

    result = celestial.check_mask(
        **{
            **BASE,
            "datetime_value": datetime.fromisoformat(
                "2027-01-01T23:00:00+09:00"
            ),
        },
        resolution=resolution,
    )

    assert_mask_contract(result, resolution)

    assert (
        result.occlusion.below_horizon_fraction
        == 1.0
    )


@pytest.mark.integration
def test_moon(services):

    celestial, _ = services

    result = celestial.check_mask(
        **{
            **BASE,
            "body": CelestialBody.MOON,
            "datetime_value": datetime.fromisoformat(
                "2027-01-01T06:00:00+09:00"
            ),
        },
    )

    assert_mask_contract(result, 64)

    assert result.position.body == CelestialBody.MOON
    assert result.occlusion.visible_fraction == 1.0


@pytest.mark.integration
def test_legacy_observation_consistency(services):

    celestial, _ = services

    legacy = celestial.check(
        **BASE,
        quality=SamplingQuality.HIGH,
    )

    detailed = celestial.check_mask(
        **BASE,
        resolution=64,
    )

    assert detailed.position.azimuth_deg == (
        legacy.position.azimuth_deg
    )

    assert detailed.position.altitude_deg == (
        legacy.position.altitude_deg
    )

    assert detailed.position.angular_diameter_deg == (
        legacy.position.angular_diameter_deg
    )

    assert detailed.local_origin == legacy.local_origin

    assert detailed.grid_azimuth_deg == (
        legacy.grid_azimuth_deg
    )

    assert detailed.mesh_code == legacy.mesh_code

    assert detailed.inside_coverage == (
        legacy.inside_coverage
    )

    assert detailed.occlusion.visible_fraction == (
        legacy.visibility.clear_fraction
    )


@pytest.mark.integration
def test_height_reference_consistency(services):

    celestial, _ = services

    first = celestial.check_mask(
        **BASE,
        resolution=32,
    )

    second = celestial.check_mask(
        **{
            **BASE,
            "height_m": (
                first.height_conversion.ellipsoid_height_m
            ),
            "height_reference": HeightReference.ELLIPSOID,
        },
        resolution=32,
    )

    np.testing.assert_allclose(
        first.local_origin,
        second.local_origin,
        rtol=0.0,
        atol=1e-8,
    )

    np.testing.assert_array_equal(
        first.occlusion.mask,
        second.occlusion.mask,
    )


@pytest.mark.integration
def test_reproducibility(services):

    celestial, _ = services

    first = celestial.check_mask(**BASE)
    second = celestial.check_mask(**BASE)

    np.testing.assert_array_equal(
        first.occlusion.mask,
        second.occlusion.mask,
    )

    assert not np.shares_memory(
        first.occlusion.mask,
        second.occlusion.mask,
    )


@pytest.mark.integration
@pytest.mark.parametrize(
    "resolution",
    [
        0,
        -1,
        8,
        17,
        256,
        True,
        64.0,
        "64",
        None,
    ],
)
def test_invalid_resolution(services, resolution):

    celestial, _ = services

    with pytest.raises(ValueError):

        celestial.check_mask(
            **BASE,
            resolution=resolution,
        )


@pytest.mark.integration
def test_composite_building_model(services):

    celestial, shooting = services

    if shooting is None or not shooting.is_ready:
        pytest.skip(
            "Shooting service unavailable."
        )

    result = shooting.check_occlusion_mask(
        **BASE,
        resolution=64,
    )

    assert_mask_contract(result, 64)

    assert result.building_model == (
        "plateau_with_synthetic_landmarks"
    )

    city = celestial.check_mask(
        **BASE,
        resolution=64,
    )

    assert result.local_origin == city.local_origin

    assert result.grid_azimuth_deg == (
        city.grid_azimuth_deg
    )

    assert (
        result.occlusion.visible_count
        <= city.occlusion.visible_count
    )

    assert (
        result.occlusion.blocked_count
        >= city.occlusion.blocked_count
    )


@pytest.mark.integration
@pytest.mark.parametrize("resolution", SUPPORTED_RESOLUTIONS)
def test_partial_real_building_occlusion(services, resolution):
    """Characterize a PLATEAU mesh edge, not observational ground truth."""
    celestial, _ = services
    result = celestial.check_mask(**{**BASE, "height_m": 287.0}, resolution=resolution)
    assert_mask_contract(result, resolution)
    assert result.inside_coverage is True
    assert result.mesh_code == "53391540"
    assert result.building_model == "plateau"
    assert 0.4 < result.occlusion.visible_fraction < 0.6
    assert 0.4 < result.occlusion.blocked_fraction < 0.6
    assert result.occlusion.unknown_count == 0
    assert result.occlusion.below_horizon_count == 0
