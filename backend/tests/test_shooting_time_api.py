from datetime import datetime
from unittest.mock import Mock, patch

import pytest

from fastapi import FastAPI
from fastapi.testclient import TestClient

from src.controller.shooting_controller import router

from src.model.astronomy import CelestialBody

from src.algorithm.visibility.disk_sampling import (
    SamplingQuality,
)


URL = "/api/shooting/windows"

BASE_PAYLOAD = {
    "candidate_id": "candidate-1",
    "landmark_id": "landmark-1",
    "body": "sun",
    "start_datetime": "2026-12-29T14:00:00+09:00",
    "end_datetime": "2026-12-29T17:00:00+09:00",
}


@pytest.fixture
def api():

    app = FastAPI()
    app.include_router(router)

    shooting = Mock()
    shooting.is_ready = True

    terrain = Mock()
    terrain.is_loaded = True

    app.state.shooting_service = shooting
    app.state.dem_repository = terrain

    with patch(
        "src.controller.shooting_controller."
        "ShootingTimeService"
    ) as service_class:

        time_service = service_class.return_value

        time_service.find_windows.return_value = {
            "window_count": 0,
            "matching_sample_count": 0,
            "windows": [],
            "best_datetime_utc": None,
            "best_score": None,
            "approximate": True,
            "continuous_visibility_confirmed": False,
        }

        with TestClient(app) as client:

            yield (
                client,
                app,
                shooting,
                terrain,
                service_class,
                time_service,
            )


def post(api, **overrides):

    payload = dict(BASE_PAYLOAD)
    payload.update(overrides)

    return api[0].post(
        URL,
        json=payload,
    )


def test_success(api):

    response = post(api)

    assert response.status_code == 200
    assert response.json()["windows"] == []

    api[4].assert_called_once_with(api[2])
    api[5].find_windows.assert_called_once()


def test_default_parameters(api):

    response = post(api)

    assert response.status_code == 200

    parameters = (
        api[5].find_windows.call_args.kwargs
    )

    assert parameters["step_minutes"] == 1
    assert parameters["min_score"] == 0.0

    assert (
        parameters["quality"]
        == SamplingQuality.STANDARD
    )

    assert parameters["include_weather"] is False
    assert parameters["include_samples"] is False

    assert "include_terrain" not in parameters
    assert "terrain_repository" not in parameters
    assert "include_framing" not in parameters


def test_datetime_forwarding(api):

    assert post(api).status_code == 200

    parameters = (
        api[5].find_windows.call_args.kwargs
    )

    assert parameters["start_datetime"] == (
        datetime.fromisoformat(
            BASE_PAYLOAD["start_datetime"]
        )
    )

    assert parameters["end_datetime"] == (
        datetime.fromisoformat(
            BASE_PAYLOAD["end_datetime"]
        )
    )


def test_custom_parameters(api):

    response = post(
        api,
        body="moon",
        step_minutes=5,
        min_score=60.0,
        quality="high",
        include_weather=True,
        include_samples=True,
    )

    assert response.status_code == 200

    parameters = (
        api[5].find_windows.call_args.kwargs
    )

    assert parameters["body"] == CelestialBody.MOON
    assert parameters["step_minutes"] == 5
    assert parameters["min_score"] == 60.0
    assert parameters["quality"] == SamplingQuality.HIGH
    assert parameters["include_weather"] is True
    assert parameters["include_samples"] is True


def test_terrain_forwarding(api):

    response = post(
        api,
        include_terrain=True,
    )

    assert response.status_code == 200

    parameters = (
        api[5].find_windows.call_args.kwargs
    )

    assert parameters["terrain_repository"] is api[3]


def test_terrain_unavailable(api):

    api[3].is_loaded = False

    response = post(
        api,
        include_terrain=True,
    )

    assert response.status_code == 503

    api[5].find_windows.assert_not_called()


def test_missing_terrain_repository(api):

    del api[1].state.dem_repository

    response = post(
        api,
        include_terrain=True,
    )

    assert response.status_code == 503

    api[5].find_windows.assert_not_called()


def test_terrain_not_required(api):

    api[3].is_loaded = False

    assert post(api).status_code == 200


def test_service_unavailable(api):

    api[2].is_ready = False

    response = post(api)

    assert response.status_code == 503

    api[4].assert_not_called()


def test_missing_service(api):

    del api[1].state.shooting_service

    assert post(api).status_code == 503

    api[4].assert_not_called()


@pytest.mark.parametrize(
    "field",
    list(BASE_PAYLOAD),
)
def test_missing_required_field(api, field):

    payload = dict(BASE_PAYLOAD)
    payload.pop(field)

    response = api[0].post(
        URL,
        json=payload,
    )

    assert response.status_code == 422

    api[5].find_windows.assert_not_called()


@pytest.mark.parametrize(
    "field,value",
    [
        ("candidate_id", ""),
        ("candidate_id", "x" * 129),
        ("landmark_id", ""),
        ("landmark_id", "x" * 129),
        ("body", "mars"),
        ("quality", "invalid"),
        ("step_minutes", 0),
        ("step_minutes", 61),
        ("step_minutes", 1.5),
        ("step_minutes", "1"),
        ("step_minutes", True),
        ("min_score", -1),
        ("min_score", 101),
        ("min_score", "60"),
        ("min_score", True),
        ("include_terrain", 1),
        ("include_weather", "true"),
        ("include_samples", 0),
        ("start_datetime", "2026-12-29T14:00:00"),
        ("end_datetime", "2026-12-29T17:00:00"),
        ("start_datetime", "invalid"),
        ("include_framing", True),
        ("datetime_value", "2026-12-29T14:00:00Z"),
        ("unknown_field", 123),
    ],
)
def test_invalid_input(api, field, value):

    response = post(
        api,
        **{field: value},
    )

    assert response.status_code == 422

    api[5].find_windows.assert_not_called()


@pytest.mark.parametrize(
    "message",
    [
        "Unknown candidate ID",
        "Unknown landmark ID",
        "Invalid evaluation period",
        "Too many evaluation timestamps",
    ],
)
def test_service_validation_error(api, message):

    api[5].find_windows.side_effect = (
        ValueError(message)
    )

    response = post(api)

    assert response.status_code == 422
    assert response.json()["detail"] == message


def test_nonempty_windows(api):

    expected = {
        "window_count": 1,
        "matching_sample_count": 5,
        "best_score": 84.25,
        "best_datetime_utc": "2026-12-29T05:00:00Z",
        "windows": [
            {
                "sample_count": 5,
                "best_score": 84.25,
            }
        ],
    }

    api[5].find_windows.return_value = expected

    response = post(api)

    assert response.status_code == 200
    assert response.json() == expected


def test_openapi_schema(api):

    response = api[0].get("/openapi.json")

    assert response.status_code == 200

    schema = response.json()

    assert "post" in schema["paths"][URL]

    assert (
        "ShootingWindowsRequest"
        in schema["components"]["schemas"]
    )
