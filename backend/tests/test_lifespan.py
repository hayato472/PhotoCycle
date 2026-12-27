import json

from types import SimpleNamespace

import pytest

from fastapi.testclient import TestClient

import src.main as main


VALID_OBSERVATION = {
    "latitude": 35.455,
    "longitude": 139.635,
    "elevation": 10.0,
    "azimuth": 90.0,
    "altitude": 0.0
}


@pytest.fixture
def configured_app(
    monkeypatch,
    sample_mesh_files,
    tmp_path
):

    mesh_path, report_path = sample_mesh_files

    settings = SimpleNamespace(
        app_name="PhotoCycle API",
        building_mesh_path=mesh_path,
        building_report_path=report_path,
        ephemeris_path=tmp_path / "de440s.bsp",
        astronomy_metadata_path=tmp_path / "astronomy.json",
        geoid_grid_path=tmp_path / "jp_gsi_gsigeo2011.tif",
        geoid_metadata_path=tmp_path / "geoid.json",
        dem_path=tmp_path / "yokohama_dem.tif",
        dem_source_path=tmp_path / "yokohama_dem_source.tif",
        dem_metadata_path=tmp_path / "dem.json",
        candidate_path=(mesh_path).parent / 'shooting_candidates.parquet',
        candidate_metadata_path=(mesh_path).parent / 'candidates.json',
        weather_api_base_url="https://api.open-meteo.com/v1",
    )

    monkeypatch.setattr(
        main,
        "get_settings",
        lambda: settings
    )

    return main.app

def test_successful_startup(configured_app):

    with TestClient(configured_app) as client:

        response = client.get(
            "/api/visibility/status"
        )

        assert response.status_code == 200

        data = response.json()

        assert data["ready"] is True

        assert data["warmed_up"] is True

        assert data["buildings"] == 1

        assert data["vertices"] == 8

        assert data["triangles"] == 12

        assert (
            configured_app.state.visibility_service
            is not None
        )


def test_health_after_startup(configured_app):

    with TestClient(configured_app) as client:

        response = client.get(
            "/api/health"
        )

        assert response.status_code == 200

        assert response.json() == {
            "status": "ok"
        }


def test_visibility_after_startup(configured_app):

    with TestClient(configured_app) as client:

        response = client.post(
            "/api/visibility/check",
            json=VALID_OBSERVATION
        )

        assert response.status_code == 200

        data = response.json()

        assert data["status"] == "blocked"

        assert data["building_id"] == (
            "test-building-001"
        )

        assert data["distance"] == pytest.approx(
            10.0,
            abs=0.001
        )


def test_shutdown(configured_app):

    with TestClient(configured_app):

        assert (
            configured_app.state.visibility_service
            is not None
        )

    assert (
        configured_app.state.visibility_service
        is None
    )


def test_restart(configured_app):

    with TestClient(configured_app):

        first_service = (
            configured_app.state.visibility_service
        )

        assert first_service is not None

    assert (
        configured_app.state.visibility_service
        is None
    )

    with TestClient(configured_app):

        second_service = (
            configured_app.state.visibility_service
        )

        assert second_service is not None

        assert second_service is not first_service

    assert (
        configured_app.state.visibility_service
        is None
    )


@pytest.mark.parametrize(
    "missing_file",
    ["mesh", "report"]
)
def test_startup_without_data(
    configured_app,
    sample_mesh_files,
    missing_file
):

    mesh_path, report_path = sample_mesh_files

    if missing_file == "mesh":

        mesh_path.unlink()

    else:

        report_path.unlink()

    with TestClient(configured_app) as client:

        health = client.get(
            "/api/health"
        )

        assert health.status_code == 200

        status = client.get(
            "/api/visibility/status"
        )

        assert status.status_code == 200

        assert status.json()["ready"] is False

        response = client.post(
            "/api/visibility/check",
            json=VALID_OBSERVATION
        )

        assert response.status_code == 503

        batch = client.post(
            "/api/visibility/batch",
            json={
                "observations": [
                    VALID_OBSERVATION
                ]
            }
        )

        assert batch.status_code == 503

    assert (
        configured_app.state.visibility_service
        is None
    )


def test_startup_with_invalid_report(
    configured_app,
    sample_mesh_files
):

    _, report_path = sample_mesh_files

    report = json.loads(
        report_path.read_text(
            encoding="utf-8"
        )
    )

    report["status"] = "failed"

    report_path.write_text(
        json.dumps(report),
        encoding="utf-8"
    )

    with pytest.raises(ValueError):

        with TestClient(configured_app):

            pass

    assert (
        configured_app.state.visibility_service
        is None
    )


def test_startup_with_corrupted_mesh(
    configured_app,
    sample_mesh_files
):

    mesh_path, _ = sample_mesh_files

    mesh_path.write_bytes(
        b"invalid mesh file"
    )

    with pytest.raises(ValueError):

        with TestClient(configured_app):

            pass

    assert (
        configured_app.state.visibility_service
        is None
    )
def test_astronomy_status_without_data(configured_app):

    with TestClient(configured_app) as client:

        response = client.get(
            "/api/astronomy/status"
        )

        assert response.status_code == 200

        data = response.json()

        assert data["ready"] is False
        assert data["ephemeris"] is None

        assert (
            configured_app.state.astronomy_service
            is None
        )


def test_astronomy_api_without_data(configured_app):

    with TestClient(configured_app) as client:

        response = client.post(
            "/api/astronomy/position",
            json={
                "body": "sun",
                "observer": {
                    "latitude": 35.4549,
                    "longitude": 139.6314,
                    "ellipsoid_height_m": 10.0,
                },
                "datetime_value": (
                    "2027-01-01T12:00:00+09:00"
                ),
            },
        )

        assert response.status_code == 503


def test_visibility_independent_of_astronomy(
    configured_app
):

    with TestClient(configured_app) as client:

        visibility = client.get(
            "/api/visibility/status"
        )

        astronomy = client.get(
            "/api/astronomy/status"
        )

        health = client.get(
            "/api/health"
        )

        assert visibility.status_code == 200
        assert visibility.json()["ready"] is True

        assert astronomy.status_code == 200
        assert astronomy.json()["ready"] is False

        assert health.status_code == 200

        assert health.json() == {
            "status": "ok"
        }


def test_service_state_after_shutdown(
    configured_app
):

    with TestClient(configured_app):

        assert (
            configured_app.state.visibility_service
            is not None
        )

        assert (
            configured_app.state.astronomy_service
            is None
        )

    assert (
        configured_app.state.visibility_service
        is None
    )

    assert (
        configured_app.state.astronomy_service
        is None
    )