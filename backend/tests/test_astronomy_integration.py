
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace

import pytest

from fastapi.testclient import TestClient

import src.main as main

from src.config.settings import get_settings


pytestmark = pytest.mark.integration


JST = timezone(timedelta(hours=9))

OBSERVER = {
    "latitude": 35.4549,
    "longitude": 139.6314,
    "ellipsoid_height_m": 10.0,
}

START = "2027-01-01T00:00:00+09:00"
END = "2027-01-02T00:00:00+09:00"

SUN_DATETIME = "2027-01-01T12:00:00+09:00"
MOON_DATETIME = "2027-01-01T06:00:00+09:00"


# ==========================================
# Fixtures
# ==========================================

@pytest.fixture(scope="module")
def astronomy_client(tmp_path_factory):

    actual_settings = get_settings()

    if not actual_settings.ephemeris_path.is_file():

        pytest.skip("DE440s is unavailable")

    if not actual_settings.astronomy_metadata_path.is_file():

        pytest.skip("Astronomy metadata is unavailable")

    temporary_dir = tmp_path_factory.mktemp(
        "astronomy_integration"
    )

    settings = SimpleNamespace(
        app_name="PhotoCycle API",

        # PLATEAUには依存しない
        building_mesh_path=(
            temporary_dir / "missing_mesh.npz"
        ),

        building_report_path=(
            temporary_dir / "missing_report.json"
        ),

        # Astronomyは実データを使用
        ephemeris_path=(
            actual_settings.ephemeris_path
        ),

        astronomy_metadata_path=(
            actual_settings.astronomy_metadata_path
        ),
        geoid_grid_path=(temporary_dir / 'missing_mesh.npz').parent / 'jp_gsi_gsigeo2011.tif',
        geoid_metadata_path=(temporary_dir / 'missing_mesh.npz').parent / 'geoid.json',
        dem_path=(temporary_dir / 'missing_mesh.npz').parent / 'yokohama_dem.tif',
        dem_source_path=(temporary_dir / 'missing_mesh.npz').parent / 'yokohama_dem_source.tif',
        dem_metadata_path=(temporary_dir / 'missing_mesh.npz').parent / 'dem.json',
        candidate_path=(temporary_dir / 'missing_mesh.npz').parent / 'shooting_candidates.parquet',
        candidate_metadata_path=(temporary_dir / 'missing_mesh.npz').parent / 'candidates.json',
        weather_api_base_url="https://api.open-meteo.com/v1",
    )

    with pytest.MonkeyPatch.context() as monkeypatch:

        monkeypatch.setattr(
            main,
            "get_settings",
            lambda: settings,
        )

        with TestClient(main.app) as client:

            yield client


def parse_datetime(value):

    return datetime.fromisoformat(
        value.replace("Z", "+00:00")
    )


def assert_time_close(
    actual,
    expected,
    tolerance_seconds=1.0,
):

    difference = abs(
        (
            parse_datetime(actual)
            - parse_datetime(expected)
        ).total_seconds()
    )

    assert difference <= tolerance_seconds


# ==========================================
# Status API
# ==========================================

def test_health(astronomy_client):

    response = astronomy_client.get(
        "/api/health"
    )

    assert response.status_code == 200

    assert response.json() == {
        "status": "ok"
    }


def test_astronomy_status(astronomy_client):

    response = astronomy_client.get(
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

    info = data["ephemeris"]

    assert info["dataset"] == "DE440s"
    assert info["segment_count"] == 14
    assert info["size_bytes"] == 32_726_016
    assert info["time_scale"] == "TDB"


def test_astronomy_independent_of_plateau(
    astronomy_client,
):

    visibility = astronomy_client.get(
        "/api/visibility/status"
    )

    astronomy = astronomy_client.get(
        "/api/astronomy/status"
    )

    assert visibility.status_code == 200
    assert visibility.json()["ready"] is False

    assert astronomy.status_code == 200
    assert astronomy.json()["ready"] is True


# ==========================================
# Position API
# ==========================================

def test_sun_position(astronomy_client):

    response = astronomy_client.post(
        "/api/astronomy/position",
        json={
            "body": "sun",
            "observer": OBSERVER,
            "datetime_value": SUN_DATETIME,
        },
    )

    assert response.status_code == 200

    data = response.json()

    assert data["body"] == "sun"

    assert data["azimuth_deg"] == pytest.approx(
        184.115221,
        abs=0.001,
    )

    assert data["altitude_deg"] == pytest.approx(
        31.404772,
        abs=0.001,
    )

    assert data["distance_km"] == pytest.approx(
        147102562.023,
        abs=10.0,
    )

    assert data["angular_diameter_deg"] == pytest.approx(
        0.541946,
        abs=0.0001,
    )

    assert data["phase_angle_deg"] is None
    assert data["illumination_percent"] is None

    assert data["refraction_applied"] is False

    assert data["above_geometric_horizon"] is True

    assert_time_close(
        data["datetime_utc"],
        "2027-01-01T03:00:00Z",
    )


def test_moon_position(astronomy_client):

    response = astronomy_client.post(
        "/api/astronomy/position",
        json={
            "body": "moon",
            "observer": OBSERVER,
            "datetime_value": MOON_DATETIME,
        },
    )

    assert response.status_code == 200

    data = response.json()

    assert data["body"] == "moon"

    assert data["azimuth_deg"] == pytest.approx(
        173.988353,
        abs=0.001,
    )

    assert data["altitude_deg"] == pytest.approx(
        40.465217,
        abs=0.001,
    )

    assert data["distance_km"] == pytest.approx(
        386651.935,
        abs=1.0,
    )

    assert data["angular_diameter_deg"] == pytest.approx(
        0.514913,
        abs=0.0001,
    )

    assert data["phase_angle_deg"] == pytest.approx(
        282.837022,
        abs=0.001,
    )

    assert data["illumination_percent"] == pytest.approx(
        38.792757,
        abs=0.001,
    )

    assert data["above_geometric_horizon"] is True


def test_sun_below_horizon(astronomy_client):

    response = astronomy_client.post(
        "/api/astronomy/position",
        json={
            "body": "sun",
            "observer": OBSERVER,
            "datetime_value": (
                "2027-01-01T00:00:00+09:00"
            ),
        },
    )

    assert response.status_code == 200

    data = response.json()

    assert data["altitude_deg"] < 0

    assert data["above_geometric_horizon"] is False


def test_timezone_equivalence(astronomy_client):

    results = []

    for value in (
        SUN_DATETIME,
        "2027-01-01T03:00:00Z",
    ):

        response = astronomy_client.post(
            "/api/astronomy/position",
            json={
                "body": "sun",
                "observer": OBSERVER,
                "datetime_value": value,
            },
        )

        assert response.status_code == 200

        results.append(response.json())

    assert results[0] == results[1]


# ==========================================
# Batch Position API
# ==========================================

@pytest.mark.parametrize(
    "body",
    ["sun", "moon"],
)
def test_batch_scalar_consistency(
    astronomy_client,
    body,
):

    datetimes = [
        "2027-01-01T06:00:00+09:00",
        "2027-01-01T12:00:00+09:00",
        "2027-01-01T18:00:00+09:00",
    ]

    response = astronomy_client.post(
        "/api/astronomy/positions",
        json={
            "body": body,
            "observer": OBSERVER,
            "datetimes": datetimes,
        },
    )

    assert response.status_code == 200

    data = response.json()

    assert data["count"] == 3

    assert len(data["positions"]) == 3

    for value, batch_position in zip(
        datetimes,
        data["positions"],
    ):

        scalar_response = astronomy_client.post(
            "/api/astronomy/position",
            json={
                "body": body,
                "observer": OBSERVER,
                "datetime_value": value,
            },
        )

        assert scalar_response.status_code == 200

        scalar_position = scalar_response.json()

        for key in (
            "azimuth_deg",
            "altitude_deg",
            "angular_diameter_deg",
        ):

            assert batch_position[key] == pytest.approx(
                scalar_position[key],
                abs=1e-7,
            )

        assert batch_position["distance_km"] == pytest.approx(
            scalar_position["distance_km"],
            abs=1e-5,
        )

        assert (
            batch_position["datetime_utc"]
            == scalar_position["datetime_utc"]
        )


def test_maximum_position_batch(astronomy_client):

    start = parse_datetime(START)

    datetimes = [
        (
            start + timedelta(minutes=index)
        ).isoformat()
        for index in range(1000)
    ]

    response = astronomy_client.post(
        "/api/astronomy/positions",
        json={
            "body": "sun",
            "observer": OBSERVER,
            "datetimes": datetimes,
        },
    )

    assert response.status_code == 200

    data = response.json()

    assert data["count"] == 1000

    assert len(data["positions"]) == 1000

    assert_time_close(
        data["positions"][0]["datetime_utc"],
        datetimes[0],
    )

    assert_time_close(
        data["positions"][-1]["datetime_utc"],
        datetimes[-1],
    )


# ==========================================
# Events API
# ==========================================

@pytest.mark.parametrize(
    "body,expected",
    [
        (
            "sun",
            [
                (
                    "sunrise",
                    "2027-01-01T06:50:31.590768+09:00",
                ),
                (
                    "sunset",
                    "2027-01-01T16:39:02.917514+09:00",
                ),
            ],
        ),
        (
            "moon",
            [
                (
                    "moonrise",
                    "2027-01-01T00:44:30.536857+09:00",
                ),
                (
                    "moonset",
                    "2027-01-01T11:46:15.985233+09:00",
                ),
            ],
        ),
    ],
)
def test_celestial_events(
    astronomy_client,
    body,
    expected,
):

    response = astronomy_client.post(
        "/api/astronomy/events",
        json={
            "body": body,
            "observer": OBSERVER,
            "start": START,
            "end": END,
        },
    )

    assert response.status_code == 200

    data = response.json()

    assert data["count"] == 2

    for event, (event_type, expected_time) in zip(
        data["events"],
        expected,
    ):

        assert event["event_type"] == event_type

        assert_time_close(
            event["datetime_utc"],
            expected_time,
        )


# ==========================================
# Time Windows API
# ==========================================

def test_time_windows(astronomy_client):

    response = astronomy_client.post(
        "/api/astronomy/time-windows",
        json={
            "observer": OBSERVER,
            "start": START,
            "end": END,
        },
    )

    assert response.status_code == 200

    data = response.json()

    assert data["count"] == 4

    expected = [
        (
            "blue_hour",
            "2027-01-01T06:22:16+09:00",
            "2027-01-01T06:33:05+09:00",
        ),
        (
            "golden_hour",
            "2027-01-01T06:33:05+09:00",
            "2027-01-01T07:29:40+09:00",
        ),
        (
            "golden_hour",
            "2027-01-01T15:59:54+09:00",
            "2027-01-01T16:56:28+09:00",
        ),
        (
            "blue_hour",
            "2027-01-01T16:56:28+09:00",
            "2027-01-01T17:07:18+09:00",
        ),
    ]

    for window, (kind, start, end) in zip(
        data["time_windows"],
        expected,
    ):

        assert window["window_type"] == kind

        assert_time_close(
            window["start_utc"],
            start,
            tolerance_seconds=2.0,
        )

        assert_time_close(
            window["end_utc"],
            end,
            tolerance_seconds=2.0,
        )

        duration = (
            parse_datetime(window["end_utc"])
            - parse_datetime(window["start_utc"])
        ).total_seconds()

        assert duration > 0

        assert window["duration_seconds"] == pytest.approx(
            duration,
            abs=1e-6,
        )


# ==========================================
# Daily Summary API
# ==========================================

def test_daily_summary(astronomy_client):

    response = astronomy_client.post(
        "/api/astronomy/daily-summary",
        json={
            "observer": OBSERVER,
            "local_date": "2027-01-01",
            "timezone_name": "Asia/Tokyo",
        },
    )

    assert response.status_code == 200

    data = response.json()

    assert data["local_date"] == "2027-01-01"

    assert data["timezone_name"] == "Asia/Tokyo"

    assert len(data["sun_events"]) == 2

    assert len(data["moon_events"]) == 2

    assert len(data["time_windows"]) == 4

    assert_time_close(
        data["start_utc"],
        "2026-12-31T15:00:00Z",
    )

    assert_time_close(
        data["end_utc"],
        "2027-01-01T15:00:00Z",
    )

    assert data["terrain_checked"] is False
    assert data["buildings_checked"] is False
    assert data["weather_checked"] is False


def test_daily_summary_consistency(
    astronomy_client,
):

    summary_response = astronomy_client.post(
        "/api/astronomy/daily-summary",
        json={
            "observer": OBSERVER,
            "local_date": "2027-01-01",
            "timezone_name": "Asia/Tokyo",
        },
    )

    assert summary_response.status_code == 200

    summary = summary_response.json()

    for body in ("sun", "moon"):

        response = astronomy_client.post(
            "/api/astronomy/events",
            json={
                "body": body,
                "observer": OBSERVER,
                "start": START,
                "end": END,
            },
        )

        assert response.status_code == 200

        assert (
            summary[f"{body}_events"]
            == response.json()["events"]
        )

    windows_response = astronomy_client.post(
        "/api/astronomy/time-windows",
        json={
            "observer": OBSERVER,
            "start": START,
            "end": END,
        },
    )

    assert windows_response.status_code == 200

    assert (
        summary["time_windows"]
        == windows_response.json()["time_windows"]
    )


# ==========================================
# Invalid requests
# ==========================================

@pytest.mark.parametrize(
    "changes",
    [
        {"body": "mars"},
        {
            "observer": {
                "latitude": 91,
                "longitude": 139.635,
            }
        },
        {
            "datetime_value": (
                "2027-01-01T12:00:00"
            )
        },
        {
            "datetime_value": (
                "2200-01-01T12:00:00Z"
            )
        },
    ],
)
def test_invalid_position_request(
    astronomy_client,
    changes,
):

    payload = {
        "body": "sun",
        "observer": OBSERVER,
        "datetime_value": SUN_DATETIME,
    }

    payload.update(changes)

    response = astronomy_client.post(
        "/api/astronomy/position",
        json=payload,
    )

    assert response.status_code == 422


def test_batch_limit_exceeded(astronomy_client):

    response = astronomy_client.post(
        "/api/astronomy/positions",
        json={
            "body": "sun",
            "observer": OBSERVER,
            "datetimes": [SUN_DATETIME] * 1001,
        },
    )

    assert response.status_code == 422


def test_invalid_search_period(astronomy_client):

    response = astronomy_client.post(
        "/api/astronomy/events",
        json={
            "body": "sun",
            "observer": OBSERVER,
            "start": END,
            "end": START,
        },
    )

    assert response.status_code == 422


def test_search_period_limit(astronomy_client):

    response = astronomy_client.post(
        "/api/astronomy/time-windows",
        json={
            "observer": OBSERVER,
            "start": START,
            "end": "2027-03-01T00:00:00+09:00",
        },
    )

    assert response.status_code == 422


def test_invalid_timezone(astronomy_client):

    response = astronomy_client.post(
        "/api/astronomy/daily-summary",
        json={
            "observer": OBSERVER,
            "local_date": "2027-01-01",
            "timezone_name": "Invalid/Timezone",
        },
    )

    assert response.status_code == 422


# ==========================================
# Real resource management
# ==========================================

def test_real_repository_shutdown(
    monkeypatch,
    tmp_path,
):

    actual_settings = get_settings()

    if not actual_settings.ephemeris_path.is_file():

        pytest.skip("DE440s is unavailable")

    if not actual_settings.astronomy_metadata_path.is_file():

        pytest.skip("Astronomy metadata is unavailable")

    settings = SimpleNamespace(
        app_name="PhotoCycle API",
        building_mesh_path=tmp_path / "missing.npz",
        building_report_path=tmp_path / "missing.json",
        ephemeris_path=actual_settings.ephemeris_path,
        astronomy_metadata_path=(
            actual_settings.astronomy_metadata_path
        ),
        geoid_grid_path=(tmp_path / 'missing.npz').parent / 'jp_gsi_gsigeo2011.tif',
        geoid_metadata_path=(tmp_path / 'missing.npz').parent / 'geoid.json',
        dem_path=(tmp_path / 'missing.npz').parent / 'yokohama_dem.tif',
        dem_source_path=(tmp_path / 'missing.npz').parent / 'yokohama_dem_source.tif',
        dem_metadata_path=(tmp_path / 'missing.npz').parent / 'dem.json',
        candidate_path=(tmp_path / 'missing.npz').parent / 'shooting_candidates.parquet',
        candidate_metadata_path=(tmp_path / 'missing.npz').parent / 'candidates.json',
        weather_api_base_url="https://api.open-meteo.com/v1",
    )

    monkeypatch.setattr(
        main,
        "get_settings",
        lambda: settings,
    )

    repository_class = main.EphemerisRepository

    repositories = []

    def repository_factory(**kwargs):

        repository = repository_class(**kwargs)

        repositories.append(repository)

        return repository

    monkeypatch.setattr(
        main,
        "EphemerisRepository",
        repository_factory,
    )

    with TestClient(main.app) as client:

        response = client.get(
            "/api/astronomy/status"
        )

        assert response.status_code == 200

        assert response.json()["ready"] is True

        assert len(repositories) == 1

        repository = repositories[0]

        assert repository.is_loaded is True

    assert repository.is_loaded is False

    assert main.app.state.astronomy_service is None

    assert main.app.state.visibility_service is None

    for property_name in (
        "ephemeris",
        "timescale",
        "info",
    ):

        with pytest.raises(RuntimeError):

            getattr(repository, property_name)
