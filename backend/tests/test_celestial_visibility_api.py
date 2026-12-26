"""Integration tests for celestial visibility API."""

import math

import pytest

from fastapi.testclient import TestClient

from src.main import app
from src.config.settings import get_settings


PREFIX = "/api/celestial-visibility"

BASE = {
    "latitude": 35.4549,
    "longitude": 139.6314,
    "height_m": 400.0,
    "height_reference": "orthometric",
    "body": "sun",
    "quality": "standard",
}

PAYLOAD = {
    **BASE,
    "datetime_value": "2027-01-01T12:00:00+09:00",
}

WINDOW_PAYLOAD = {
    **BASE,
    "start": "2027-01-01T10:00:00+09:00",
    "end": "2027-01-01T14:00:00+09:00",
    "step_minutes": 5,
    "min_visible_fraction": 0.9,
}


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

        response = test_client.get(
            PREFIX + "/status"
        )

        assert response.status_code == 200
        assert response.json()["ready"] is True

        yield test_client


def assert_visibility_result(result):

    fractions = [
        result["visible_fraction"],
        result["blocked_fraction"],
        result["below_horizon_fraction"],
        result["unknown_fraction"],
    ]

    assert all(
        0.0 <= value <= 1.0
        for value in fractions
    )

    assert math.isclose(
        math.fsum(fractions),
        1.0,
        abs_tol=1e-12,
    )

    counts = [
        result["clear_count"],
        result["blocked_count"],
        result["below_horizon_count"],
        result["unknown_count"],
    ]

    assert sum(counts) == result["sample_count"]

    for count, fraction in zip(counts, fractions):

        assert math.isclose(
            count / result["sample_count"],
            fraction,
            abs_tol=1e-12,
        )

    assert result["terrain_checked"] is False
    assert result["weather_checked"] is False
    assert result["full_visibility_confirmed"] is False


# ==========================================
# Production data integration
# ==========================================

@pytest.mark.integration
def test_status(client):

    response = client.get(PREFIX + "/status")

    assert response.status_code == 200

    result = response.json()

    assert result["ready"] is True

    assert result["supported_bodies"] == [
        "sun",
        "moon",
    ]

    assert result["supported_qualities"] == [
        "fast",
        "standard",
        "high",
    ]

    assert result["default_quality"] == "standard"


@pytest.mark.integration
@pytest.mark.parametrize(
    "quality,expected_count",
    [
        ("fast", 64),
        ("standard", 256),
        ("high", 1024),
    ],
)
def test_single_visibility(
    client,
    quality,
    expected_count,
):

    response = client.post(
        PREFIX + "/check",
        json={
            **PAYLOAD,
            "quality": quality,
        },
    )

    assert response.status_code == 200, response.text

    result = response.json()

    assert_visibility_result(result)

    assert result["sample_count"] == expected_count
    assert result["visible_fraction"] == 1.0
    assert result["inside_coverage"] is True
    assert result["mesh_code"] == "53391540"


@pytest.mark.integration
def test_blocked_visibility(client):

    response = client.post(
        PREFIX + "/check",
        json={
            **PAYLOAD,
            "height_m": 10.0,
        },
    )

    assert response.status_code == 200, response.text

    result = response.json()

    assert_visibility_result(result)

    assert result["blocked_fraction"] == 1.0


@pytest.mark.integration
def test_below_horizon(client):

    response = client.post(
        PREFIX + "/check",
        json={
            **PAYLOAD,
            "datetime_value": (
                "2027-01-01T23:00:00+09:00"
            ),
        },
    )

    assert response.status_code == 200, response.text

    result = response.json()

    assert_visibility_result(result)

    assert result["below_horizon_fraction"] == 1.0


@pytest.mark.integration
def test_moon_visibility(client):

    response = client.post(
        PREFIX + "/check",
        json={
            **PAYLOAD,
            "body": "moon",
            "datetime_value": (
                "2027-01-01T06:00:00+09:00"
            ),
        },
    )

    assert response.status_code == 200, response.text

    result = response.json()

    assert_visibility_result(result)

    assert result["position"]["body"] == "moon"
    assert result["visible_fraction"] == 1.0


@pytest.mark.integration
def test_height_conversion(client):

    response = client.post(
        PREFIX + "/check",
        json=PAYLOAD,
    )

    assert response.status_code == 200, response.text

    height = response.json()["height_conversion"]

    assert math.isclose(
        height["orthometric_height_m"],
        400.0,
        abs_tol=1e-10,
    )

    assert math.isclose(
        height["ellipsoid_height_m"],
        height["orthometric_height_m"]
        + height["geoid_height_m"],
        abs_tol=1e-10,
    )


@pytest.mark.integration
def test_batch(client):

    observations = [
        PAYLOAD,
        {
            **PAYLOAD,
            "height_m": 10.0,
        },
        {
            **PAYLOAD,
            "datetime_value": (
                "2027-01-01T23:00:00+09:00"
            ),
        },
    ]

    response = client.post(
        PREFIX + "/batch",
        json={
            "observations": observations
        },
    )

    assert response.status_code == 200, response.text

    result = response.json()

    assert result["count"] == 3

    for item in result["results"]:
        assert_visibility_result(item)

    assert result["results"][0]["visible_fraction"] == 1.0
    assert result["results"][1]["blocked_fraction"] == 1.0
    assert result["results"][2]["below_horizon_fraction"] == 1.0


@pytest.mark.integration
def test_windows(client):

    response = client.post(
        PREFIX + "/windows",
        json=WINDOW_PAYLOAD,
    )

    assert response.status_code == 200, response.text

    result = response.json()

    assert result["evaluation_count"] == 48
    assert len(result["samples"]) == 48
    assert len(result["windows"]) == 1

    assert result["windows"][0]["sample_count"] == 48
    assert result["approximate"] is True

    for sample in result["samples"]:
        assert_visibility_result(sample)


@pytest.mark.integration
def test_no_matching_windows(client):

    response = client.post(
        PREFIX + "/windows",
        json={
            **WINDOW_PAYLOAD,
            "start": "2027-01-01T22:00:00+09:00",
            "end": "2027-01-01T23:00:00+09:00",
        },
    )

    assert response.status_code == 200, response.text

    result = response.json()

    assert result["evaluation_count"] == 12
    assert result["windows"] == []


# ==========================================
# Input validation
# ==========================================

@pytest.mark.integration
@pytest.mark.parametrize(
    "path,payload",
    [
        (
            "/check",
            {**PAYLOAD, "latitude": 100},
        ),
        (
            "/check",
            {**PAYLOAD, "latitude": True},
        ),
        (
            "/check",
            {**PAYLOAD, "longitude": 200},
        ),
        (
            "/check",
            {**PAYLOAD, "quality": "invalid"},
        ),
        (
            "/check",
            {**PAYLOAD, "body": "mars"},
        ),
        (
            "/check",
            {**PAYLOAD, "height_reference": "invalid"},
        ),
        (
            "/check",
            {
                **PAYLOAD,
                "datetime_value": "2027-01-01T12:00:00",
            },
        ),
        (
            "/check",
            {**PAYLOAD, "unexpected_field": 123},
        ),
        (
            "/batch",
            {"observations": []},
        ),
        (
            "/batch",
            {"observations": [PAYLOAD] * 101},
        ),
        (
            "/windows",
            {**WINDOW_PAYLOAD, "step_minutes": 0},
        ),
        (
            "/windows",
            {**WINDOW_PAYLOAD, "min_visible_fraction": 1.1},
        ),
        (
            "/windows",
            {**WINDOW_PAYLOAD, "max_unknown_fraction": -0.1},
        ),
        (
            "/windows",
            {
                **WINDOW_PAYLOAD,
                "end": "2027-01-03T10:00:00+09:00",
            },
        ),
        (
            "/windows",
            {
                **WINDOW_PAYLOAD,
                "end": "2027-01-02T10:00:00+09:00",
                "step_minutes": 1,
            },
        ),
        (
            "/windows",
            {
                **WINDOW_PAYLOAD,
                "end": WINDOW_PAYLOAD["start"],
            },
        ),
    ],
)
def test_invalid_requests(
    client,
    path,
    payload,
):

    response = client.post(
        PREFIX + path,
        json=payload,
    )

    assert response.status_code == 422, response.text


# ==========================================
# Service unavailable
# ==========================================

def test_unavailable_service(monkeypatch):

    monkeypatch.setattr(
        app.state,
        "celestial_visibility_service",
        None,
        raising=False,
    )

    client = TestClient(app)

    try:

        response = client.get(PREFIX + "/status")

        assert response.status_code == 200
        assert response.json()["ready"] is False

        for path, payload in [
            ("/check", PAYLOAD),
            ("/batch", {"observations": [PAYLOAD]}),
            ("/windows", WINDOW_PAYLOAD),
        ]:

            response = client.post(
                PREFIX + path,
                json=payload,
            )

            assert response.status_code == 503

    finally:
        client.close()