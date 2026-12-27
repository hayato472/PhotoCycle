
from types import SimpleNamespace
from unittest.mock import MagicMock

import pytest

from fastapi.testclient import TestClient

import src.main as main

from src.model.astronomy import EphemerisInfo


# ==========================================
# Fixtures
# ==========================================

@pytest.fixture
def astronomy_app(
    monkeypatch,
    sample_mesh_files,
    tmp_path,
):

    mesh_path, report_path = sample_mesh_files

    settings = SimpleNamespace(
        app_name="PhotoCycle API",
        building_mesh_path=mesh_path,
        building_report_path=report_path,
        ephemeris_path=tmp_path / "de440s.bsp",
        astronomy_metadata_path=(
            tmp_path / "astronomy.json"
        ),
        geoid_grid_path=(
            tmp_path / "jp_gsi_gsigeo2011.tif"
        ),
        geoid_metadata_path=(
            tmp_path / "geoid.json"
        ),
        dem_path=tmp_path / "yokohama_dem.tif",
        dem_source_path=tmp_path / "yokohama_dem_source.tif",
        dem_metadata_path=tmp_path / "dem.json",
        candidate_path=(mesh_path).parent / 'shooting_candidates.parquet',
        candidate_metadata_path=(mesh_path).parent / 'candidates.json',
        weather_api_base_url="https://api.open-meteo.com/v1",
    )

    info = EphemerisInfo(
        dataset="DE440s",
        provider="NASA JPL / NAIF",
        size_bytes=32_726_016,
        md5="3917ee56769db332790c751e2168843d",
        sha256=(
            "c1c7feeab882263fc493a9d5a5b2ddd71"
            "b54826cdf65d8d17a76126b260a49f2"
        ),
        start_jd=2396752.5,
        end_jd=2506352.5,
        time_scale="TDB",
        segment_count=14,
    )

    repository = MagicMock()

    repository.load.return_value = info
    repository.info = info
    repository.is_loaded = True

    repository_factory = MagicMock(
        return_value=repository
    )

    service = MagicMock()

    service.is_ready = True
    service.get_ephemeris_info.return_value = info

    service_factory = MagicMock(
        return_value=service
    )

    monkeypatch.setattr(
        main,
        "get_settings",
        lambda: settings,
    )

    monkeypatch.setattr(
        main,
        "EphemerisRepository",
        repository_factory,
    )

    monkeypatch.setattr(
        main,
        "AstronomyService",
        service_factory,
    )

    return SimpleNamespace(
        app=main.app,
        settings=settings,
        repository=repository,
        repository_factory=repository_factory,
        service=service,
        service_factory=service_factory,
        info=info,
    )


# ==========================================
# Successful startup
# ==========================================

def test_both_engines_startup(astronomy_app):

    fixture = astronomy_app

    with TestClient(fixture.app) as client:

        visibility = client.get(
            "/api/visibility/status"
        )

        astronomy = client.get(
            "/api/astronomy/status"
        )

        assert visibility.status_code == 200
        assert visibility.json()["ready"] is True

        assert astronomy.status_code == 200
        assert astronomy.json()["ready"] is True

        assert (
            astronomy.json()["ephemeris"]["dataset"]
            == "DE440s"
        )

        assert (
            fixture.app.state.visibility_service
            is not None
        )

        assert (
            fixture.app.state.astronomy_service
            is fixture.service
        )


def test_repository_initialization(astronomy_app):

    fixture = astronomy_app

    with TestClient(fixture.app):

        fixture.repository_factory.assert_called_once_with(
            ephemeris_path=(
                fixture.settings.ephemeris_path
            ),
            metadata_path=(
                fixture.settings.astronomy_metadata_path
            ),
        )

        fixture.repository.load.assert_called_once()

        fixture.service_factory.assert_called_once_with(
            fixture.repository
        )

        fixture.repository.close.assert_not_called()


def test_astronomy_status_ready(astronomy_app):

    fixture = astronomy_app

    with TestClient(fixture.app) as client:

        response = client.get(
            "/api/astronomy/status"
        )

        assert response.status_code == 200

        data = response.json()

        assert data["ready"] is True

        assert data["supported_bodies"] == [
            "sun",
            "moon",
        ]

        assert data["max_position_batch_size"] == 1000
        assert data["max_search_days"] == 31

        assert data["ephemeris"]["dataset"] == "DE440s"

        assert (
            data["ephemeris"]["segment_count"]
            == 14
        )


# ==========================================
# Independent engine operation
# ==========================================

@pytest.mark.parametrize(
    "missing_file",
    ["mesh", "report"],
)
def test_astronomy_without_plateau(
    astronomy_app,
    missing_file,
):

    fixture = astronomy_app

    if missing_file == "mesh":

        fixture.settings.building_mesh_path.unlink()

    else:

        fixture.settings.building_report_path.unlink()

    with TestClient(fixture.app) as client:

        health = client.get(
            "/api/health"
        )

        visibility = client.get(
            "/api/visibility/status"
        )

        astronomy = client.get(
            "/api/astronomy/status"
        )

        assert health.status_code == 200

        assert visibility.status_code == 200
        assert visibility.json()["ready"] is False

        assert astronomy.status_code == 200
        assert astronomy.json()["ready"] is True

        assert (
            fixture.app.state.visibility_service
            is None
        )

        assert (
            fixture.app.state.astronomy_service
            is fixture.service
        )


def test_visibility_without_astronomy(
    astronomy_app,
):

    fixture = astronomy_app

    fixture.repository.load.side_effect = (
        FileNotFoundError("DE440s not found")
    )

    with TestClient(fixture.app) as client:

        visibility = client.get(
            "/api/visibility/status"
        )

        astronomy = client.get(
            "/api/astronomy/status"
        )

        assert visibility.json()["ready"] is True
        assert astronomy.json()["ready"] is False

        fixture.service_factory.assert_not_called()

        fixture.repository.close.assert_called_once()

    fixture.repository.close.assert_called_once()


def test_both_engines_without_data(
    astronomy_app,
):

    fixture = astronomy_app

    fixture.settings.building_mesh_path.unlink()

    fixture.repository.load.side_effect = (
        FileNotFoundError("DE440s not found")
    )

    with TestClient(fixture.app) as client:

        health = client.get(
            "/api/health"
        )

        visibility = client.get(
            "/api/visibility/status"
        )

        astronomy = client.get(
            "/api/astronomy/status"
        )

        assert health.status_code == 200

        assert health.json() == {
            "status": "ok"
        }

        assert visibility.json()["ready"] is False
        assert astronomy.json()["ready"] is False

        assert (
            fixture.app.state.visibility_service
            is None
        )

        assert (
            fixture.app.state.astronomy_service
            is None
        )

    fixture.repository.close.assert_called_once()


# ==========================================
# Startup failure
# ==========================================

def test_corrupted_ephemeris(astronomy_app):

    fixture = astronomy_app

    fixture.repository.load.side_effect = (
        ValueError("Invalid ephemeris checksum")
    )

    with pytest.raises(
        ValueError,
        match="Invalid ephemeris checksum",
    ):

        with TestClient(fixture.app):

            pass

    fixture.repository.close.assert_called_once()

    fixture.service_factory.assert_not_called()

    assert (
        fixture.app.state.visibility_service
        is None
    )

    assert (
        fixture.app.state.astronomy_service
        is None
    )


def test_astronomy_service_initialization_failure(
    astronomy_app,
):

    fixture = astronomy_app

    fixture.service_factory.side_effect = (
        RuntimeError("Astronomy service failed")
    )

    with pytest.raises(
        RuntimeError,
        match="Astronomy service failed",
    ):

        with TestClient(fixture.app):

            pass

    fixture.repository.load.assert_called_once()

    fixture.repository.close.assert_called_once()

    assert (
        fixture.app.state.visibility_service
        is None
    )

    assert (
        fixture.app.state.astronomy_service
        is None
    )


def test_plateau_failure_before_astronomy(
    astronomy_app,
):

    fixture = astronomy_app

    fixture.settings.building_mesh_path.write_bytes(
        b"invalid mesh file"
    )

    with pytest.raises(ValueError):

        with TestClient(fixture.app):

            pass

    fixture.repository_factory.assert_not_called()

    fixture.service_factory.assert_not_called()

    assert (
        fixture.app.state.visibility_service
        is None
    )

    assert (
        fixture.app.state.astronomy_service
        is None
    )


# ==========================================
# Shutdown
# ==========================================

def test_astronomy_shutdown(astronomy_app):

    fixture = astronomy_app

    with TestClient(fixture.app):

        assert (
            fixture.app.state.astronomy_service
            is fixture.service
        )

        fixture.repository.close.assert_not_called()

    fixture.repository.close.assert_called_once()

    assert (
        fixture.app.state.astronomy_service
        is None
    )

    assert (
        fixture.app.state.visibility_service
        is None
    )


def test_astronomy_restart(astronomy_app):

    fixture = astronomy_app

    first_repository = fixture.repository
    first_service = fixture.service

    second_repository = MagicMock()

    second_repository.load.return_value = (
        fixture.info
    )

    second_service = MagicMock()
    second_service.is_ready = True

    fixture.repository_factory.side_effect = [
        first_repository,
        second_repository,
    ]

    fixture.service_factory.side_effect = [
        first_service,
        second_service,
    ]

    with TestClient(fixture.app):

        assert (
            fixture.app.state.astronomy_service
            is first_service
        )

    first_repository.close.assert_called_once()

    assert (
        fixture.app.state.astronomy_service
        is None
    )

    with TestClient(fixture.app):

        assert (
            fixture.app.state.astronomy_service
            is second_service
        )

        assert (
            fixture.app.state.astronomy_service
            is not first_service
        )

    second_repository.close.assert_called_once()

    first_repository.close.assert_called_once()

    assert (
        fixture.app.state.astronomy_service
        is None
    )

    assert (
        fixture.repository_factory.call_count
        == 2
    )


def test_shutdown_close_failure(astronomy_app):

    fixture = astronomy_app

    fixture.repository.close.side_effect = (
        RuntimeError("Repository close failed")
    )

    with pytest.raises(
        RuntimeError,
        match="Repository close failed",
    ):

        with TestClient(fixture.app):

            assert (
                fixture.app.state.astronomy_service
                is not None
            )

    fixture.repository.close.assert_called_once()

    assert (
        fixture.app.state.astronomy_service
        is None
    )

    assert (
        fixture.app.state.visibility_service
        is None
    )
