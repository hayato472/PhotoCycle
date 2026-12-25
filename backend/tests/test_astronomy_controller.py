from datetime import datetime, timezone

from unittest.mock import Mock

import pytest

from fastapi import FastAPI
from fastapi.testclient import TestClient

from src.controller.astronomy_controller import router

from src.service.astronomy_service import (
    AstronomyService,
)

from src.model.astronomy import (
    CelestialBody,
    CelestialPosition,
    Observer,
)


OBSERVER = {
    "latitude": 35.4549,
    "longitude": 139.6314,
    "ellipsoid_height_m": 10.0,
}

POSITION_PAYLOAD = {
    "body": "sun",
    "observer": OBSERVER,
    "datetime_value": "2027-01-01T12:00:00+09:00",
}

PERIOD_PAYLOAD = {
    "observer": OBSERVER,
    "start": "2027-01-01T00:00:00+09:00",
    "end": "2027-01-02T00:00:00+09:00",
}


@pytest.fixture
def service():

    service = Mock(spec=AstronomyService)

    service.is_ready = True

    position = CelestialPosition(
        body=CelestialBody.SUN,
        observer=Observer(
            35.4549,
            139.6314,
            10.0,
        ),
        datetime_utc=datetime(
            2027, 1, 1, 3,
            tzinfo=timezone.utc,
        ),
        azimuth_deg=184.115,
        altitude_deg=31.405,
        distance_km=147102562.0,
        angular_diameter_deg=0.541946,
    )

    service.get_position.return_value = position
    service.get_positions.return_value = [position]

    service.get_events.return_value = []
    service.get_time_windows.return_value = []

    return service


@pytest.fixture
def app(service):

    app = FastAPI()

    app.include_router(router)

    app.state.astronomy_service = service

    return app


@pytest.fixture
def client(app):

    with TestClient(app) as client:
        yield client


def test_position(client):

    response = client.post(
        "/api/astronomy/position",
        json=POSITION_PAYLOAD,
    )

    assert response.status_code == 200

    data = response.json()

    assert data["body"] == "sun"
    assert data["azimuth_deg"] == 184.115
    assert data["above_geometric_horizon"] is True


def test_position_batch(client):

    response = client.post(
        "/api/astronomy/positions",
        json={
            "body": "sun",
            "observer": OBSERVER,
            "datetimes": [
                "2027-01-01T12:00:00+09:00"
            ],
        },
    )

    assert response.status_code == 200

    assert response.json()["count"] == 1


def test_events(client):

    response = client.post(
        "/api/astronomy/events",
        json={
            **PERIOD_PAYLOAD,
            "body": "sun",
        },
    )

    assert response.status_code == 200

    assert response.json() == {
        "count": 0,
        "events": [],
    }


def test_time_windows(client):

    response = client.post(
        "/api/astronomy/time-windows",
        json=PERIOD_PAYLOAD,
    )

    assert response.status_code == 200

    assert response.json() == {
        "count": 0,
        "time_windows": [],
    }


def test_invalid_request(client):

    payload = {
        **POSITION_PAYLOAD,
        "body": "mars",
    }

    response = client.post(
        "/api/astronomy/position",
        json=payload,
    )

    assert response.status_code == 422


def test_service_value_error(client, service):

    service.get_position.side_effect = ValueError(
        "Datetime is outside ephemeris coverage."
    )

    response = client.post(
        "/api/astronomy/position",
        json=POSITION_PAYLOAD,
    )

    assert response.status_code == 422


def test_service_unavailable(client, app):

    app.state.astronomy_service = None

    response = client.post(
        "/api/astronomy/position",
        json=POSITION_PAYLOAD,
    )

    assert response.status_code == 503


def test_service_not_ready(client, service):

    service.is_ready = False

    response = client.post(
        "/api/astronomy/position",
        json=POSITION_PAYLOAD,
    )

    assert response.status_code == 503


def test_status_unavailable(client, app):

    app.state.astronomy_service = None

    response = client.get(
        "/api/astronomy/status"
    )

    assert response.status_code == 200

    data = response.json()

    assert data["ready"] is False
    assert data["ephemeris"] is None


def test_invalid_timezone(client, service):

    service.get_daily_summary.side_effect = ValueError(
        "Invalid timezone."
    )

    response = client.post(
        "/api/astronomy/daily-summary",
        json={
            "observer": OBSERVER,
            "local_date": "2027-01-01",
            "timezone_name": "Invalid/Timezone",
        },
    )

    assert response.status_code == 422