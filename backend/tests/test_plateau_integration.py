import pytest

from fastapi.testclient import TestClient

from src.config.settings import get_settings
from src.main import app


pytestmark = pytest.mark.integration


LANDMARK_BUILDING_ID = (
    "bldg_69a627f6-25ba-4713-9051-02756aad1fcc"
)


BASE_OBSERVATION = {
    "latitude": 35.4549,
    "longitude": 139.6314,
    "elevation": 10.0,
    "azimuth": 90.0,
    "altitude": 0.0
}


@pytest.fixture(scope="module")
def real_client():

    settings = get_settings()

    required_files = [
        settings.building_mesh_path,
        settings.building_report_path
    ]

    missing_files = [
        str(path)
        for path in required_files
        if not path.is_file()
    ]

    if missing_files:

        pytest.skip(
            "PLATEAU data is unavailable: "
            + ", ".join(missing_files)
        )

    with TestClient(app) as client:

        yield client


def test_real_engine_status(real_client):

    response = real_client.get(
        "/api/visibility/status"
    )

    assert response.status_code == 200

    data = response.json()

    assert data["ready"] is True

    assert data["warmed_up"] is True

    assert data["horizontal_crs"] == "EPSG:6677"

    assert data["terrain_checked"] is False


def test_real_model_statistics(real_client):

    response = real_client.get(
        "/api/visibility/status"
    )

    assert response.status_code == 200

    data = response.json()

    assert data["buildings"] == 32700

    assert data["lod1_buildings"] == 23446

    assert data["lod2_buildings"] == 9254

    assert data["vertices"] == 1693501

    assert data["triangles"] == 960952

    assert len(data["mesh_codes"]) == 19

    assert data["missing_meshes"] == [
        "53391552"
    ]


def test_real_landmark_blocked(real_client):

    response = real_client.post(
        "/api/visibility/check",
        json=BASE_OBSERVATION
    )

    assert response.status_code == 200

    data = response.json()

    assert data["status"] == "blocked"

    assert data["building_blocked"] is True

    assert data["building_id"] == (
        LANDMARK_BUILDING_ID
    )

    assert data["building_lod"] == 2

    assert data["distance"] == pytest.approx(
        23.564659279,
        abs=0.01
    )


def test_real_landmark_hit_coordinates(
    real_client
):

    response = real_client.post(
        "/api/visibility/check",
        json=BASE_OBSERVATION
    )

    assert response.status_code == 200

    data = response.json()

    assert data["hit_latitude"] == pytest.approx(
        35.4548999997,
        abs=1e-7
    )

    assert data["hit_longitude"] == pytest.approx(
        139.6316596045,
        abs=1e-7
    )

    assert data["hit_elevation"] == pytest.approx(
        10.0,
        abs=0.01
    )


def test_real_clear_above_city(real_client):

    observation = {
        **BASE_OBSERVATION,
        "elevation": 400.0,
        "altitude": 90.0
    }

    response = real_client.post(
        "/api/visibility/check",
        json=observation
    )

    assert response.status_code == 200

    data = response.json()

    assert data["status"] == "clear_in_model"

    assert data["building_blocked"] is False

    assert data["building_id"] is None

    assert data["distance"] is None

    assert data["terrain_checked"] is False

    assert data["full_visibility_confirmed"] is False


def test_real_below_horizon(real_client):

    observation = {
        **BASE_OBSERVATION,
        "altitude": -10.0
    }

    response = real_client.post(
        "/api/visibility/check",
        json=observation
    )

    assert response.status_code == 200

    data = response.json()

    assert data["status"] == "below_horizon"

    assert data["building_blocked"] is None


def test_real_outside_coverage(real_client):

    observation = {
        **BASE_OBSERVATION,
        "latitude": 35.6812,
        "longitude": 139.7671,
        "altitude": 30.0
    }

    response = real_client.post(
        "/api/visibility/check",
        json=observation
    )

    assert response.status_code == 200

    data = response.json()

    assert data["status"] == "outside_coverage"

    assert data["inside_coverage"] is False

    assert data["mesh_code"] == "53394611"


def test_real_batch(real_client):

    observations = [
        BASE_OBSERVATION,
        {
            **BASE_OBSERVATION,
            "elevation": 400.0,
            "altitude": 90.0
        },
        {
            **BASE_OBSERVATION,
            "altitude": -10.0
        },
        {
            **BASE_OBSERVATION,
            "latitude": 35.6812,
            "longitude": 139.7671,
            "altitude": 30.0
        }
    ]

    response = real_client.post(
        "/api/visibility/batch",
        json={
            "observations": observations
        }
    )

    assert response.status_code == 200

    data = response.json()

    assert data["count"] == 4

    assert data["elapsed_ms"] >= 0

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

    assert data["results"][0]["building_id"] == (
        LANDMARK_BUILDING_ID
    )


def test_real_batch_matches_single(real_client):

    observations = [
        {
            **BASE_OBSERVATION,
            "azimuth": float(azimuth),
            "altitude": float(altitude)
        }
        for azimuth in range(0, 360, 45)
        for altitude in [0, 15, 30, 60, 90]
    ]

    batch_response = real_client.post(
        "/api/visibility/batch",
        json={
            "observations": observations
        }
    )

    assert batch_response.status_code == 200

    batch_data = batch_response.json()

    assert batch_data["count"] == 40

    for observation, batch_result in zip(
        observations,
        batch_data["results"],
        strict=True
    ):

        single_response = real_client.post(
            "/api/visibility/check",
            json=observation
        )

        assert single_response.status_code == 200

        single_result = single_response.json()

        assert batch_result == single_result