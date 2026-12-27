from datetime import datetime, timezone
from time import monotonic

import httpx
import pytest

from fastapi import FastAPI
from fastapi.testclient import TestClient

from src.client.open_meteo_client import (
    OpenMeteoClient,
    WeatherProviderError,
    WEATHER_UNITS,
)

from src.controller.weather_controller import router
from src.service.weather_service import WeatherService


TARGET = "2027-01-01T09:20:00+09:00"


def create_payload():

    hourly = {
        "time": [
            "2027-01-01T00:00",
            "2027-01-01T01:00",
            "2027-01-01T02:00",
        ]
    }

    for variable in WEATHER_UNITS:
        hourly[variable] = [0, 10, 20]

    hourly["temperature_2m"] = [5, 6, 7]
    hourly["visibility"] = [40000, 30000, 20000]
    hourly["weather_code"] = [0, 1, 2]

    return {
        "latitude": 35.45,
        "longitude": 139.625,
        "elevation": 6.0,
        "utc_offset_seconds": 0,
        "hourly_units": WEATHER_UNITS.copy(),
        "hourly": hourly,
    }


@pytest.fixture
def environment():

    state = {
        "calls": 0,
        "fail": False,
        "payload": create_payload(),
    }

    def handler(request):

        state["calls"] += 1

        if state["fail"]:
            return httpx.Response(503)

        return httpx.Response(
            200,
            json=state["payload"],
        )

    client = OpenMeteoClient(
        base_url="https://example.test/v1",
        transport=httpx.MockTransport(handler),
    )

    service = WeatherService(client)

    app = FastAPI()
    app.include_router(router)
    app.state.weather_service = service

    try:

        with TestClient(app) as api:
            yield api, service, state

    finally:

        service.close()


def test_status_without_external_request(environment):

    api, service, state = environment

    response = api.get("/api/weather/status")

    assert response.status_code == 200
    assert response.json()["configured"] is True
    assert response.json()["has_cache"] is False
    assert state["calls"] == 0


def test_forecast(environment):

    api, service, state = environment

    response = api.get("/api/weather/forecast")

    assert response.status_code == 200

    data = response.json()

    assert len(data["hourly"]) == 3
    assert data["stale"] is False
    assert data["model_latitude"] == 35.45
    assert state["calls"] == 1


def test_cache_reuse(environment):

    api, service, state = environment

    for _ in range(5):
        response = api.get("/api/weather/forecast")
        assert response.status_code == 200

    assert state["calls"] == 1


@pytest.mark.parametrize(
    "target,expected_hour",
    [
        ("2027-01-01T09:00:00+09:00", 0),
        ("2027-01-01T09:20:00+09:00", 0),
        ("2027-01-01T09:30:00+09:00", 0),
        ("2027-01-01T09:40:00+09:00", 1),
        ("2027-01-01T11:00:00+09:00", 2),
    ],
)
def test_nearest_hour(
    environment,
    target,
    expected_hour,
):

    api, service, state = environment

    response = api.post(
        "/api/weather/at",
        json={"datetime_value": target},
    )

    assert response.status_code == 200

    data = response.json()

    timestamp = datetime.fromisoformat(
        data["weather"]["datetime_utc"]
    )

    assert timestamp.hour == expected_hour
    assert data["visibility_confirmed"] is False
    assert data["spatially_approximated"] is True


def test_batch(environment):

    api, service, state = environment

    response = api.post(
        "/api/weather/batch",
        json={"datetimes": [TARGET] * 100},
    )

    assert response.status_code == 200
    assert response.json()["count"] == 100
    assert state["calls"] == 1


@pytest.mark.parametrize(
    "target",
    [
        "2027-01-01T09:00:00",
        "2026-12-01T09:00:00+09:00",
        "2027-02-01T09:00:00+09:00",
        "invalid",
    ],
)
def test_invalid_datetime(environment, target):

    api, service, state = environment

    response = api.post(
        "/api/weather/at",
        json={"datetime_value": target},
    )

    assert response.status_code == 422


@pytest.mark.parametrize("count", [0, 1001])
def test_invalid_batch_size(environment, count):

    api, service, state = environment

    response = api.post(
        "/api/weather/batch",
        json={"datetimes": [TARGET] * count},
    )

    assert response.status_code == 422


def test_missing_weather_value(environment):

    api, service, state = environment

    state["payload"]["hourly"]["cloud_cover"][0] = None

    response = api.post(
        "/api/weather/at",
        json={"datetime_value": TARGET},
    )

    assert response.status_code == 200
    assert response.json()["weather"]["cloud_cover"] is None


def test_provider_failure(environment):

    api, service, state = environment

    state["fail"] = True

    response = api.get("/api/weather/forecast")

    assert response.status_code == 503


def test_retry_cooldown(environment):

    api, service, state = environment

    state["fail"] = True

    for _ in range(5):
        response = api.get("/api/weather/forecast")
        assert response.status_code == 503

    assert state["calls"] == 1


def test_cache_refresh(environment):

    api, service, state = environment

    service.get_forecast()

    service._cached_at = monotonic() - 1900

    response = api.get("/api/weather/forecast")

    assert response.status_code == 200
    assert response.json()["stale"] is False
    assert state["calls"] == 2


def test_stale_cache_fallback(environment):

    api, service, state = environment

    service.get_forecast()

    service._cached_at = monotonic() - 1900
    state["fail"] = True

    response = api.get("/api/weather/forecast")

    assert response.status_code == 200
    assert response.json()["stale"] is True


def test_expired_stale_cache(environment):

    api, service, state = environment

    service.get_forecast()

    service._cached_at = monotonic() - 7300
    state["fail"] = True

    response = api.get("/api/weather/forecast")

    assert response.status_code == 503


@pytest.mark.parametrize(
    "variable,value",
    [
        ("cloud_cover", 101),
        ("visibility", -1),
        ("weather_code", 1.5),
        ("temperature_2m", True),
    ],
)
def test_invalid_provider_value(
    environment,
    variable,
    value,
):

    api, service, state = environment

    state["payload"]["hourly"][variable][0] = value

    response = api.get("/api/weather/forecast")

    assert response.status_code == 503


def test_invalid_provider_unit(environment):

    api, service, state = environment

    state["payload"]["hourly_units"]["visibility"] = "km"

    response = api.get("/api/weather/forecast")

    assert response.status_code == 503


def test_invalid_provider_array_length(environment):

    api, service, state = environment

    state["payload"]["hourly"]["cloud_cover"] = [0]

    response = api.get("/api/weather/forecast")

    assert response.status_code == 503


def test_service_unavailable(environment):

    api, service, state = environment

    api.app.state.weather_service = None

    response = api.get("/api/weather/status")

    assert response.status_code == 503