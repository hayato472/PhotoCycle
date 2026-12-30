"""Integration tests for celestial occlusion mask API."""

import math

import numpy as np
import pytest

from fastapi import FastAPI
from fastapi.testclient import TestClient

from src.main import app
from src.config.settings import get_settings

from src.controller.celestial_visibility_controller import (
    router,
)


PATH = "/api/celestial-visibility/mask"

PAYLOAD = {
    "latitude": 35.4549,
    "longitude": 139.6314,
    "height_m": 400.0,
    "height_reference": "orthometric",
    "body": "sun",
    "datetime_value": "2027-01-01T12:00:00+09:00",
}

COUNTS = [
    (16, 208),
    (32, 812),
    (64, 3228),
    (128, 12892),
]


@pytest.fixture(scope="module")
def client():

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

    with TestClient(app) as test_client:

        yield test_client


def assert_mask_contract(result, resolution):

    assert result["resolution"] == resolution

    mask = np.asarray(result["mask"])

    assert mask.shape == (
        resolution,
        resolution,
    )

    assert np.issubdtype(
        mask.dtype,
        np.integer,
    )

    assert np.isin(
        mask,
        [0, 1, 2, 3, 4],
    ).all()

    counts = [
        result["outside_count"],
        result["visible_count"],
        result["blocked_count"],
        result["below_horizon_count"],
        result["unknown_count"],
    ]

    for code, count in enumerate(counts):

        assert np.count_nonzero(
            mask == code
        ) == count

    assert sum(counts) == resolution**2

    assert sum(counts[1:]) == (
        result["sample_count"]
    )

    fractions = [
        result["visible_fraction"],
        result["blocked_fraction"],
        result["below_horizon_fraction"],
        result["unknown_fraction"],
    ]

    assert math.fsum(fractions) == pytest.approx(
        1.0,
        abs=1e-12,
    )

    for count, fraction in zip(
        counts[1:],
        fractions,
        strict=True,
    ):

        assert fraction == pytest.approx(
            count / result["sample_count"]
        )

    assert result["coordinate_system"] == (
        "equal_solid_angle_disk_top_left"
    )

    assert result["mask_legend"] == {
        "outside_disk": 0,
        "visible": 1,
        "blocked": 2,
        "below_horizon": 3,
        "unknown": 4,
    }

    assert result["approximate"] is True
    assert result["terrain_checked"] is False
    assert result["weather_checked"] is False

    assert (
        result["full_visibility_confirmed"]
        is False
    )

    assert math.isfinite(result["elapsed_ms"])
    assert result["elapsed_ms"] >= 0.0


@pytest.mark.integration
@pytest.mark.parametrize(
    "resolution,expected_count",
    COUNTS,
)
def test_supported_resolutions(
    client,
    resolution,
    expected_count,
):

    response = client.post(
        PATH,
        json={
            **PAYLOAD,
            "resolution": resolution,
        },
    )

    assert response.status_code == 200, response.text

    result = response.json()

    assert_mask_contract(result, resolution)

    assert result["sample_count"] == expected_count
    assert result["visible_fraction"] == 1.0

    assert result["building_model"] == "plateau"


@pytest.mark.integration
def test_default_resolution(client):

    response = client.post(
        PATH,
        json=PAYLOAD,
    )

    assert response.status_code == 200

    assert_mask_contract(
        response.json(),
        64,
    )


@pytest.mark.integration
def test_fully_blocked(client):

    response = client.post(
        PATH,
        json={
            **PAYLOAD,
            "height_m": 10.0,
        },
    )

    assert response.status_code == 200

    result = response.json()

    assert_mask_contract(result, 64)

    assert result["blocked_fraction"] == 1.0


@pytest.mark.integration
def test_below_horizon(client):

    response = client.post(
        PATH,
        json={
            **PAYLOAD,
            "datetime_value": (
                "2027-01-01T23:00:00+09:00"
            ),
        },
    )

    assert response.status_code == 200

    result = response.json()

    assert_mask_contract(result, 64)

    assert result["below_horizon_fraction"] == 1.0


@pytest.mark.integration
def test_moon(client):

    response = client.post(
        PATH,
        json={
            **PAYLOAD,
            "body": "moon",
            "datetime_value": (
                "2027-01-01T06:00:00+09:00"
            ),
        },
    )

    assert response.status_code == 200

    result = response.json()

    assert_mask_contract(result, 64)

    assert result["position"]["body"] == "moon"


@pytest.mark.integration
def test_composite_building_model(client):

    shooting = getattr(
        app.state,
        "shooting_service",
        None,
    )

    if shooting is None or not shooting.is_ready:

        pytest.skip(
            "Shooting service unavailable."
        )

    response = client.post(
        PATH,
        json={
            **PAYLOAD,
            "building_model": (
                "plateau_with_synthetic_landmarks"
            ),
        },
    )

    assert response.status_code == 200, response.text

    result = response.json()

    assert_mask_contract(result, 64)

    assert result["building_model"] == (
        "plateau_with_synthetic_landmarks"
    )


@pytest.mark.integration
def test_legacy_api_consistency(client):

    legacy = client.post(
        "/api/celestial-visibility/check",
        json={
            **PAYLOAD,
            "quality": "high",
        },
    )

    detailed = client.post(
        PATH,
        json=PAYLOAD,
    )

    assert legacy.status_code == 200
    assert detailed.status_code == 200

    first = legacy.json()
    second = detailed.json()

    for key in (
        "position",
        "height_conversion",
        "local_origin",
        "grid_azimuth_deg",
        "mesh_code",
        "inside_coverage",
        "visible_fraction",
    ):

        assert first[key] == second[key]


@pytest.mark.integration
@pytest.mark.parametrize(
    "field,value",
    [
        ("resolution", 0),
        ("resolution", -1),
        ("resolution", 8),
        ("resolution", 17),
        ("resolution", 256),
        ("resolution", True),
        ("resolution", 64.0),
        ("resolution", "64"),
        ("resolution", None),
        ("latitude", 100),
        ("latitude", True),
        ("longitude", 200),
        ("height_m", -501),
        ("height_m", 10001),
        ("height_reference", "invalid"),
        ("body", "mars"),
        ("building_model", "invalid"),
        ("datetime_value", "2027-01-01T12:00:00"),
        ("quality", "high"),
        ("unexpected_field", 123),
    ],
)
def test_invalid_requests(
    client,
    field,
    value,
):

    response = client.post(
        PATH,
        json={
            **PAYLOAD,
            field: value,
        },
    )

    assert response.status_code == 422, response.text


def test_unavailable_celestial_service():

    test_app = FastAPI()

    test_app.include_router(router)

    test_app.state.celestial_visibility_service = None

    with TestClient(test_app) as test_client:

        response = test_client.post(
            PATH,
            json=PAYLOAD,
        )

    assert response.status_code == 503


@pytest.mark.integration
def test_unavailable_composite_service(client):
    # Starlette State stores dynamic attributes outside __dict__.
    original = app.state.shooting_service
    try:
        app.state.shooting_service = None
        response = client.post(
            PATH,
            json={
                **PAYLOAD,
                "building_model": (
                    "plateau_with_synthetic_landmarks"
                ),
            },
        )

        assert response.status_code == 503

        normal = client.post(
            PATH,
            json=PAYLOAD,
        )

        assert normal.status_code == 200
    finally:
        app.state.shooting_service = original


@pytest.mark.integration
@pytest.mark.parametrize('value', [1, 'true', None])
def test_strict_terrain_flag(client, value):
    response = client.post(PATH, json=dict(PAYLOAD, include_terrain=value))
    assert response.status_code == 422


@pytest.mark.integration
def test_missing_dem_only_affects_opt_in(client):
    # Starlette State stores dynamic attributes outside __dict__.
    original = app.state.dem_repository
    try:
        app.state.dem_repository = None
        assert client.post(PATH, json=dict(PAYLOAD, include_terrain=True)).status_code == 503
        assert client.post(PATH, json=PAYLOAD).json()['terrain_checked'] is False
    finally:
        app.state.dem_repository = original


@pytest.mark.integration
@pytest.mark.parametrize('resolution', [16, 32, 64, 128])
def test_wheel_partial_occlusion(client, resolution):
    # A model comparison, not a physical visibility measurement.
    if not getattr(client.app.state, 'shooting_service', None):
        pytest.skip('Shooting data unavailable')
    payload = dict(PAYLOAD, latitude=35.456093319, longitude=139.637783535,
                   height_m=5.726009, datetime_value='2027-01-01T15:00:00+09:00',
                   resolution=resolution)
    city = client.post(PATH, json=payload).json()
    payload['building_model'] = 'plateau_with_synthetic_landmarks'
    wheel = client.post(PATH, json=payload).json()
    assert city['visible_fraction'] == 1
    assert 0.4 < wheel['visible_fraction'] < 0.55
    if getattr(client.app.state, 'dem_repository', None) is not None:
        combined = client.post(PATH, json=dict(payload, include_terrain=True)).json()
        assert combined['terrain_checked'] is True
        assert combined['unknown_count'] == 0
        assert combined['blocked_count'] >= wheel['blocked_count']
        assert combined['visible_count'] <= wheel['visible_count']


@pytest.mark.integration
def test_real_local_terrain_hit(client):
    if getattr(client.app.state, 'dem_repository', None) is None:
        pytest.skip('Yokohama DEM unavailable')
    payload = dict(PAYLOAD, latitude=35.44227231743549, longitude=139.6203021132113,
                   height_m=16.35596015732341, datetime_value='2027-01-01T16:28:00+09:00',
                   resolution=16)
    city = client.post(PATH, json=payload).json()
    combined = client.post(PATH, json=dict(payload, include_terrain=True)).json()
    assert combined['terrain_checked'] is True
    assert combined['blocked_count'] > city['blocked_count']
    assert combined['blocked_count'] == combined['sample_count']
    assert combined['full_visibility_confirmed'] is False
