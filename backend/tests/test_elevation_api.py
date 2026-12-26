import pytest

from fastapi.testclient import TestClient

from src.main import app

from src.config.settings import get_settings

from src.dto.elevation_dto import (
    GroundElevationRequest,
    ObserverElevationRequest,
    ElevationBatchRequest,
    AutoVisibilityRequest,
)

from pydantic import ValidationError


LANDMARK = {
    "latitude": 35.4549,
    "longitude": 139.6314,
}

OSANBASHI = {
    "latitude": 35.4515,
    "longitude": 139.6485,
}

OUTSIDE = {
    "latitude": 35.0,
    "longitude": 139.0,
}

ASTRONOMY = {
    "body": "sun",
    "datetime_value": "2027-01-01T12:00:00+09:00",
    "quality": "standard",
}


# ==========================================
# DTO validation
# ==========================================

@pytest.mark.parametrize(
    "changes",
    [
        {"latitude": 90},
        {"latitude": -90},
        {"longitude": 181},
        {"latitude": True},
        {"longitude": "139.6314"},
        {"latitude": float("nan")},
        {"longitude": float("inf")},
        {"interpolation": "invalid"},
        {"unexpected": 1},
    ],
)
def test_invalid_ground_request(changes):

    with pytest.raises(ValidationError):

        GroundElevationRequest(
            **{**LANDMARK, **changes}
        )


@pytest.mark.parametrize(
    "eye_height",
    [-1, 10.1, True, "1.5", float("inf")],
)
def test_invalid_eye_height(eye_height):

    with pytest.raises(ValidationError):

        ObserverElevationRequest(
            **LANDMARK,
            eye_height_m=eye_height,
        )


@pytest.mark.parametrize("count", [0, 1001])
def test_invalid_batch_size(count):

    with pytest.raises(ValidationError):

        ElevationBatchRequest(
            points=[LANDMARK] * count
        )


@pytest.mark.parametrize(
    "changes",
    [
        {"body": "mars"},
        {"quality": "invalid"},
        {"datetime_value": "2027-01-01T12:00:00"},
    ],
)
def test_invalid_auto_request(changes):

    with pytest.raises(ValidationError):

        AutoVisibilityRequest(
            **{**LANDMARK, **ASTRONOMY, **changes}
        )


# ==========================================
# Unavailable services
# ==========================================

def test_unavailable_services(monkeypatch):

    monkeypatch.setattr(
        app.state,
        "dem_repository",
        None,
        raising=False,
    )

    monkeypatch.setattr(
        app.state,
        "elevation_service",
        None,
        raising=False,
    )

    monkeypatch.setattr(
        app.state,
        "celestial_visibility_service",
        None,
        raising=False,
    )

    # No lifespan startup.
    client = TestClient(app)

    status = client.get("/api/elevation/status")

    assert status.status_code == 200
    assert status.json()["ready"] is False
    assert status.json()["ground_ready"] is False

    for endpoint, payload in [
        ("/api/elevation/ground", LANDMARK),
        ("/api/elevation/observer", LANDMARK),
        (
            "/api/elevation/batch",
            {"points": [LANDMARK]},
        ),
        (
            "/api/celestial-visibility/check-auto",
            {**LANDMARK, **ASTRONOMY},
        ),
    ]:

        response = client.post(
            endpoint,
            json=payload,
        )

        assert response.status_code == 503

    client.close()


# ==========================================
# Real-data integration
# ==========================================

@pytest.fixture(scope="module")
def real_client():

    settings = get_settings()

    required_files = [
        settings.building_mesh_path,
        settings.building_report_path,
        settings.ephemeris_path,
        settings.astronomy_metadata_path,
        settings.geoid_grid_path,
        settings.geoid_metadata_path,
        settings.dem_path,
        settings.dem_source_path,
        settings.dem_metadata_path,
    ]

    if not all(
        path.is_file()
        for path in required_files
    ):

        pytest.skip("Real datasets are unavailable")

    with TestClient(app) as client:

        yield client


@pytest.mark.integration
def test_status_ready(real_client):

    response = real_client.get(
        "/api/elevation/status"
    )

    assert response.status_code == 200

    data = response.json()

    assert data["ready"] is True
    assert data["ground_ready"] is True
    assert data["observer_ready"] is True


@pytest.mark.integration
def test_ground_nearest(real_client):

    response = real_client.post(
        "/api/elevation/ground",
        json={
            **LANDMARK,
            "interpolation": "nearest",
        },
    )

    assert response.status_code == 200

    data = response.json()

    assert data["available"] is True
    assert data["source"] == "dem5a"

    assert data["ground_elevation_m"] == pytest.approx(
        4.68,
        abs=0.001,
    )


@pytest.mark.integration
def test_observer_height(real_client):

    response = real_client.post(
        "/api/elevation/observer",
        json=LANDMARK,
    )

    assert response.status_code == 200

    data = response.json()

    assert data["available"] is True

    assert data["orthometric_height_m"] == pytest.approx(
        data["ground"]["ground_elevation_m"] + 1.5
    )

    assert data["ellipsoid_height_m"] == pytest.approx(
        data["orthometric_height_m"]
        + data["geoid_height_m"]
    )


@pytest.mark.integration
@pytest.mark.parametrize(
    "point, expected",
    [
        (OSANBASHI, "no_data"),
        (OUTSIDE, "outside_coverage"),
    ],
)
def test_missing_elevation(
    real_client,
    point,
    expected,
):

    response = real_client.post(
        "/api/elevation/observer",
        json=point,
    )

    assert response.status_code == 200

    data = response.json()

    assert data["available"] is False
    assert data["ground"]["status"] == expected

    assert data["orthometric_height_m"] is None
    assert data["ellipsoid_height_m"] is None


@pytest.mark.integration
def test_batch(real_client):

    response = real_client.post(
        "/api/elevation/batch",
        json={
            "points": [
                LANDMARK,
                OSANBASHI,
                OUTSIDE,
            ],
        },
    )

    assert response.status_code == 200

    data = response.json()

    assert data["count"] == 3
    assert data["available_count"] == 1

    assert [
        item["status"]
        for item in data["results"]
    ] == [
        "available",
        "no_data",
        "outside_coverage",
    ]


@pytest.mark.integration
def test_auto_visibility(real_client):

    response = real_client.post(
        "/api/celestial-visibility/check-auto",
        json={
            **LANDMARK,
            **ASTRONOMY,
        },
    )

    assert response.status_code == 200

    data = response.json()

    assert data["available"] is True

    visibility = data["visibility"]

    assert visibility["sample_count"] == 256

    assert sum([
        visibility["visible_fraction"],
        visibility["blocked_fraction"],
        visibility["below_horizon_fraction"],
        visibility["unknown_fraction"],
    ]) == pytest.approx(1.0)

    # Compare with explicit observer height.
    manual = real_client.post(
        "/api/celestial-visibility/check",
        json={
            **LANDMARK,
            **ASTRONOMY,
            "height_m": data["elevation"][
                "orthometric_height_m"
            ],
            "height_reference": "orthometric",
        },
    )

    assert manual.status_code == 200

    assert manual.json() == visibility


@pytest.mark.integration
@pytest.mark.parametrize(
    "point",
    [OSANBASHI, OUTSIDE],
)
def test_auto_visibility_missing(
    real_client,
    point,
):

    response = real_client.post(
        "/api/celestial-visibility/check-auto",
        json={
            **point,
            **ASTRONOMY,
        },
    )

    assert response.status_code == 200

    data = response.json()

    assert data["available"] is False
    assert data["visibility"] is None


@pytest.mark.integration
def test_invalid_http_request(real_client):

    response = real_client.post(
        "/api/elevation/observer",
        json={
            **LANDMARK,
            "eye_height_m": -1,
        },
    )

    assert response.status_code == 422
