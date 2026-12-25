from datetime import (
    date,
    datetime,
    timedelta,
    timezone,
)

from unittest.mock import Mock

import pytest

from src.config.settings import get_settings

from src.model.astronomy import (
    CelestialBody,
    Observer,
    DailyAstronomySummary,
)

from src.repository.ephemeris_repository import (
    EphemerisRepository,
)

from src.service.astronomy_service import (
    AstronomyService,
)


JST = timezone(timedelta(hours=9))

OBSERVER = Observer(
    latitude=35.4549,
    longitude=139.6314,
    ellipsoid_height_m=10.0,
)

START = datetime(
    2027, 1, 1, tzinfo=JST
)

END = START + timedelta(days=1)


@pytest.fixture
def mock_repository():

    repository = Mock(
        spec=EphemerisRepository
    )

    repository.is_loaded = True

    return repository


@pytest.fixture
def mock_service(mock_repository):

    return AstronomyService(mock_repository)


@pytest.fixture(scope="module")
def real_service():

    settings = get_settings()

    if not settings.ephemeris_path.is_file():
        pytest.skip("DE440s data is unavailable.")

    repository = EphemerisRepository(
        settings.ephemeris_path,
        settings.astronomy_metadata_path,
    )

    repository.load()

    try:
        yield AstronomyService(repository)
    finally:
        repository.close()


def test_unloaded_repository_rejected(
    mock_repository,
):

    mock_repository.is_loaded = False

    with pytest.raises(RuntimeError):
        AstronomyService(mock_repository)


def test_service_ready(mock_service):

    assert mock_service.is_ready is True


def test_service_unavailable(mock_service):

    mock_service.repository.is_loaded = False

    assert mock_service.is_ready is False

    with pytest.raises(RuntimeError):
        mock_service.get_ephemeris_info()


def test_repository_shared(mock_service):

    repository = mock_service.repository

    assert (
        mock_service.position_calculator.repository
        is repository
    )

    assert (
        mock_service.event_calculator.repository
        is repository
    )

    assert (
        mock_service.time_window_calculator.repository
        is repository
    )


def test_batch_limit(mock_service):

    datetimes = [START] * 10_001

    with pytest.raises(ValueError):

        mock_service.get_positions(
            CelestialBody.SUN,
            OBSERVER,
            datetimes,
        )


@pytest.mark.parametrize(
    "method_name",
    ["get_events", "get_time_windows"],
)
def test_search_limit(
    mock_service,
    method_name,
):

    method = getattr(
        mock_service,
        method_name,
    )

    kwargs = {
        "observer": OBSERVER,
        "start": START,
        "end": START + timedelta(days=32),
    }

    if method_name == "get_events":
        kwargs["body"] = CelestialBody.SUN

    with pytest.raises(ValueError):
        method(**kwargs)


def test_invalid_period(mock_service):

    with pytest.raises(ValueError):

        mock_service.get_time_windows(
            OBSERVER,
            END,
            START,
        )


def test_naive_datetime(mock_service):

    with pytest.raises(ValueError):

        mock_service.get_time_windows(
            OBSERVER,
            datetime(2027, 1, 1),
            END,
        )


def test_invalid_timezone(mock_service):

    with pytest.raises(ValueError):

        mock_service.get_daily_summary(
            OBSERVER,
            date(2027, 1, 1),
            "Invalid/Timezone",
        )


@pytest.mark.integration
def test_ephemeris_info(real_service):

    info = real_service.get_ephemeris_info()

    assert info.dataset == "DE440s"
    assert info.segment_count == 14


@pytest.mark.integration
def test_get_position(real_service):

    result = real_service.get_position(
        CelestialBody.SUN,
        OBSERVER,
        START + timedelta(hours=12),
    )

    assert result.body == CelestialBody.SUN

    assert result.altitude_deg == pytest.approx(
        31.405,
        abs=0.05,
    )


@pytest.mark.integration
def test_get_positions(real_service):

    datetimes = [
        START + timedelta(hours=i)
        for i in range(24)
    ]

    results = real_service.get_positions(
        CelestialBody.MOON,
        OBSERVER,
        datetimes,
    )

    assert len(results) == 24


@pytest.mark.integration
def test_get_events(real_service):

    events = real_service.get_events(
        CelestialBody.SUN,
        OBSERVER,
        START,
        END,
    )

    assert len(events) == 2


@pytest.mark.integration
def test_get_time_windows(real_service):

    windows = real_service.get_time_windows(
        OBSERVER,
        START,
        END,
    )

    assert len(windows) == 4


@pytest.mark.integration
def test_daily_summary(real_service):

    summary = real_service.get_daily_summary(
        OBSERVER,
        date(2027, 1, 1),
    )

    print(summary)

    assert isinstance(
        summary,
        DailyAstronomySummary,
    )

    assert summary.local_date == date(2027, 1, 1)

    assert summary.timezone_name == "Asia/Tokyo"

    assert summary.start_utc == START
    assert summary.end_utc == END

    assert len(summary.sun_events) == 2
    assert len(summary.moon_events) == 2
    assert len(summary.time_windows) == 4

    assert summary.terrain_checked is False
    assert summary.buildings_checked is False
    assert summary.weather_checked is False


@pytest.mark.integration
def test_daily_summary_consistency(real_service):

    summary = real_service.get_daily_summary(
        OBSERVER,
        date(2027, 1, 1),
    )

    expected_sun = real_service.get_events(
        CelestialBody.SUN,
        OBSERVER,
        START,
        END,
    )

    expected_moon = real_service.get_events(
        CelestialBody.MOON,
        OBSERVER,
        START,
        END,
    )

    expected_windows = real_service.get_time_windows(
        OBSERVER,
        START,
        END,
    )

    assert summary.sun_events == tuple(expected_sun)

    assert summary.moon_events == tuple(expected_moon)

    assert summary.time_windows == tuple(expected_windows)


@pytest.mark.integration
def test_daylight_saving_time(real_service):

    observer = Observer(
        latitude=40.7128,
        longitude=-74.0060,
    )

    summary = real_service.get_daily_summary(
        observer,
        date(2027, 3, 14),
        "America/New_York",
    )

    duration = (
        summary.end_utc - summary.start_utc
    ).total_seconds()

    assert duration == 23 * 3600