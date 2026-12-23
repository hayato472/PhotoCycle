import pytest

from fastapi import FastAPI
from fastapi.testclient import TestClient

from src.controller.visibility_controller import router


VALID_OBSERVATION = {
    "latitude": 35.455,
    "longitude": 139.635,
    "elevation": 10.0,
    "azimuth": 90.0,
    "altitude": 0.0
}


@pytest.fixture
def client(visibility_service):

    app = FastAPI()

    app.include_router(router)

    app.state.visibility_service = visibility_service

    with TestClient(app) as test_client:

        yield test_client


@pytest.fixture
def unavailable_client():

    app = FastAPI()

    app.include_router(router)

    app.state.visibility_service = None

    with TestClient(app) as test_client:

        yield test_client


def test_engine_status(client):

    response = client.get(
        "/api/visibility/status"
    )

    assert response.status_code == 200

    data = response.json()

    assert data["ready"] is True

    assert data["warmed_up"] is True

    assert data["buildings"] == 1

    assert data["lod1_buildings"] == 0

    assert data["lod2_buildings"] == 1

    assert data["vertices"] == 8

    assert data["triangles"] == 12

    assert data["horizontal_crs"] == "EPSG:6677"

    assert data["terrain_checked"] is False


def test_blocked_response(client):

    response = client.post(
        "/api/visibility/check",
        json=VALID_OBSERVATION
    )

    assert response.status_code == 200

    data = response.json()

    assert data["status"] == "blocked"

    assert data["building_blocked"] is True

    assert data["building_id"] == "test-building-001"

    assert data["building_lod"] == 2

    assert data["distance"] == pytest.approx(
        10.0,
        abs=0.001
    )

    assert data["observation"] == VALID_OBSERVATION


def test_clear_response(client):

    observation = {
        **VALID_OBSERVATION,
        "elevation": 25.0
    }

    response = client.post(
        "/api/visibility/check",
        json=observation
    )

    assert response.status_code == 200

    data = response.json()

    assert data["status"] == "clear_in_model"

    assert data["building_blocked"] is False

    assert data["building_id"] is None

    assert data["distance"] is None


def test_below_horizon_response(client):

    observation = {
        **VALID_OBSERVATION,
        "altitude": -10.0
    }

    response = client.post(
        "/api/visibility/check",
        json=observation
    )

    assert response.status_code == 200

    data = response.json()

    assert data["status"] == "below_horizon"

    assert data["building_blocked"] is None


def test_outside_coverage_response(client):

    observation = {
        **VALID_OBSERVATION,
        "latitude": 35.6812,
        "longitude": 139.7671
    }

    response = client.post(
        "/api/visibility/check",
        json=observation
    )

    assert response.status_code == 200

    data = response.json()

    assert data["status"] == "outside_coverage"

    assert data["inside_coverage"] is False


@pytest.mark.parametrize(
    "field,value",
    [
        ("latitude", 91.0),
        ("longitude", 181.0),
        ("azimuth", 400.0),
        ("altitude", 91.0)
    ]
)
def test_invalid_request(
    client,
    field,
    value
):

    observation = {
        **VALID_OBSERVATION,
        field: value
    }

    response = client.post(
        "/api/visibility/check",
        json=observation
    )

    assert response.status_code == 422


def test_missing_field(client):

    observation = VALID_OBSERVATION.copy()

    del observation["latitude"]

    response = client.post(
        "/api/visibility/check",
        json=observation
    )

    assert response.status_code == 422


def test_unknown_field(client):

    observation = {
        **VALID_OBSERVATION,
        "unknown_field": 123
    }

    response = client.post(
        "/api/visibility/check",
        json=observation
    )

    assert response.status_code == 422


def test_batch_response(client):

    observations = [
        VALID_OBSERVATION,
        {
            **VALID_OBSERVATION,
            "elevation": 25.0
        },
        {
            **VALID_OBSERVATION,
            "altitude": -10.0
        },
        {
            **VALID_OBSERVATION,
            "latitude": 35.6812,
            "longitude": 139.7671
        }
    ]

    response = client.post(
        "/api/visibility/batch",
        json={
            "observations": observations
        }
    )

    assert response.status_code == 200

    data = response.json()

    assert data["count"] == 4

    assert data["elapsed_ms"] >= 0

    assert len(data["results"]) == 4

    statuses = [
        result["status"]
        for result in data["results"]
    ]

    assert statuses == [
        "blocked",
        "clear_in_model",
        "below_horizon",
        "outside_coverage"
    ]


def test_empty_batch(client):

    response = client.post(
        "/api/visibility/batch",
        json={
            "observations": []
        }
    )

    assert response.status_code == 422


def test_oversized_batch(client):

    response = client.post(
        "/api/visibility/batch",
        json={
            "observations": [
                VALID_OBSERVATION
            ] * 1001
        }
    )

    assert response.status_code == 422


def test_unavailable_status(unavailable_client):

    response = unavailable_client.get(
        "/api/visibility/status"
    )

    assert response.status_code == 200

    data = response.json()

    assert data["ready"] is False

    assert data["warmed_up"] is False


def test_unavailable_check(unavailable_client):

    response = unavailable_client.post(
        "/api/visibility/check",
        json=VALID_OBSERVATION
    )

    assert response.status_code == 503


def test_unavailable_batch(unavailable_client):

    response = unavailable_client.post(
        "/api/visibility/batch",
        json={
            "observations": [
                VALID_OBSERVATION
            ]
        }
    )

    assert response.status_code == 503