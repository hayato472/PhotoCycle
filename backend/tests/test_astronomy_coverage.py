
import math
from types import SimpleNamespace
from datetime import datetime, timezone

import numpy as np
import pytest

from fastapi.testclient import TestClient

from src.config.settings import get_settings
from src.model.astronomy import (
    CelestialBody,
    Observer,
)
from src.repository.ephemeris_repository import (
    EphemerisRepository,
)
from src.algorithm.astronomy.position import (
    CelestialPositionCalculator,
)
from src.algorithm.astronomy.events import (
    CelestialEventCalculator,
)
from src.algorithm.astronomy.time_windows import (
    TimeWindowCalculator,
)

import src.main as main


START_JD = 2396752.5
END_JD = 2506352.5

SAFE_START_JD = 2396753.5
SAFE_END_JD = 2506351.5

SECONDS_PER_DAY = 86400.0

OBSERVER = Observer(
    latitude=35.4549,
    longitude=139.6314,
    ellipsoid_height_m=10.0,
)

ERROR_MESSAGE = (
    "Datetime is outside safe ephemeris coverage."
)


# ==================================================
# Unit tests
# ==================================================


@pytest.fixture
def mock_calculator():

    repository = SimpleNamespace(
        is_loaded=True,
        info=SimpleNamespace(
            start_jd=START_JD,
            end_jd=END_JD,
        ),
    )

    return CelestialPositionCalculator(
        repository
    )


def test_safety_margin(mock_calculator):

    assert (
        mock_calculator.EPHEMERIS_SAFETY_MARGIN_DAYS
        == 1.0
    )


@pytest.mark.parametrize(
    "jd",
    [
        SAFE_START_JD,
        SAFE_START_JD + 1,
        (SAFE_START_JD + SAFE_END_JD) / 2,
        SAFE_END_JD - 1,
        SAFE_END_JD,
    ],
)
def test_valid_coverage(mock_calculator, jd):

    mock_calculator._validate_coverage(
        SimpleNamespace(tdb=jd)
    )


@pytest.mark.parametrize(
    "jd",
    [
        START_JD - 1,
        START_JD,
        START_JD + 0.5,
        np.nextafter(
            SAFE_START_JD,
            -np.inf,
        ),
        np.nextafter(
            SAFE_END_JD,
            np.inf,
        ),
        END_JD - 0.5,
        END_JD,
        END_JD + 1,
    ],
)
def test_invalid_coverage(mock_calculator, jd):

    with pytest.raises(
        ValueError,
        match=ERROR_MESSAGE,
    ):

        mock_calculator._validate_coverage(
            SimpleNamespace(tdb=jd)
        )


@pytest.mark.parametrize(
    "jd",
    [
        float("nan"),
        float("inf"),
        float("-inf"),
    ],
)
def test_nonfinite_time(mock_calculator, jd):

    with pytest.raises(
        ValueError,
        match="Invalid astronomical time",
    ):

        mock_calculator._validate_coverage(
            SimpleNamespace(tdb=jd)
        )


def test_valid_batch(mock_calculator):

    times = SimpleNamespace(
        tdb=np.array([
            SAFE_START_JD,
            SAFE_START_JD + 100,
            SAFE_END_JD,
        ])
    )

    mock_calculator._validate_coverage(times)


def test_invalid_batch(mock_calculator):

    times = SimpleNamespace(
        tdb=np.array([
            SAFE_START_JD,
            START_JD,
            SAFE_END_JD,
        ])
    )

    with pytest.raises(
        ValueError,
        match=ERROR_MESSAGE,
    ):

        mock_calculator._validate_coverage(times)


def test_nonfinite_batch(mock_calculator):

    times = SimpleNamespace(
        tdb=np.array([
            SAFE_START_JD,
            float("nan"),
            SAFE_END_JD,
        ])
    )

    with pytest.raises(
        ValueError,
        match="Invalid astronomical time",
    ):

        mock_calculator._validate_coverage(times)


def test_coverage_too_short():

    repository = SimpleNamespace(
        is_loaded=True,
        info=SimpleNamespace(
            start_jd=START_JD,
            end_jd=START_JD + 1,
        ),
    )

    calculator = CelestialPositionCalculator(
        repository
    )

    with pytest.raises(
        RuntimeError,
        match="Ephemeris coverage is too short",
    ):

        calculator._validate_coverage(
            SimpleNamespace(
                tdb=START_JD + 0.5
            )
        )


# ==================================================
# Real ephemeris integration tests
# ==================================================


@pytest.fixture(scope="module")
def repository():

    settings = get_settings()

    if (
        not settings.ephemeris_path.is_file()
        or not settings.astronomy_metadata_path.is_file()
    ):
        pytest.skip("DE440s data is unavailable.")

    repository = EphemerisRepository(
        settings.ephemeris_path,
        settings.astronomy_metadata_path,
    )

    repository.load()

    try:
        yield repository
    finally:
        repository.close()


def to_datetime(repository, jd):

    return repository.timescale.tdb_jd(
        jd
    ).utc_datetime()


@pytest.mark.integration
@pytest.mark.parametrize(
    "body",
    list(CelestialBody),
)
@pytest.mark.parametrize(
    "jd",
    [
        SAFE_START_JD,
        SAFE_END_JD,
    ],
)
def test_real_safe_boundaries(
    repository,
    body,
    jd,
):

    calculator = CelestialPositionCalculator(
        repository
    )

    result = calculator.calculate(
        body,
        OBSERVER,
        to_datetime(repository, jd),
    )

    assert math.isfinite(result.azimuth_deg)
    assert math.isfinite(result.altitude_deg)
    assert result.distance_km > 0


@pytest.mark.integration
@pytest.mark.parametrize(
    "body",
    list(CelestialBody),
)
@pytest.mark.parametrize(
    "jd",
    [
        START_JD,
        START_JD + 300 / SECONDS_PER_DAY,
        SAFE_START_JD - 1 / SECONDS_PER_DAY,
        SAFE_END_JD + 1 / SECONDS_PER_DAY,
        END_JD,
    ],
)
def test_real_invalid_boundaries(
    repository,
    body,
    jd,
):

    calculator = CelestialPositionCalculator(
        repository
    )

    with pytest.raises(
        ValueError,
        match=ERROR_MESSAGE,
    ):

        calculator.calculate(
            body,
            OBSERVER,
            to_datetime(repository, jd),
        )


@pytest.mark.integration
@pytest.mark.parametrize(
    "body",
    list(CelestialBody),
)
def test_real_invalid_batch(repository, body):

    calculator = CelestialPositionCalculator(
        repository
    )

    datetimes = [
        datetime(
            2027, 1, 1,
            tzinfo=timezone.utc,
        ),
        to_datetime(repository, START_JD),
    ]

    with pytest.raises(
        ValueError,
        match=ERROR_MESSAGE,
    ):

        calculator.calculate_many(
            body,
            OBSERVER,
            datetimes,
        )


@pytest.mark.integration
@pytest.mark.parametrize(
    "body",
    list(CelestialBody),
)
@pytest.mark.parametrize(
    "start_jd,end_jd",
    [
        (
            SAFE_START_JD - 0.5,
            SAFE_START_JD + 0.5,
        ),
        (
            SAFE_END_JD - 0.5,
            SAFE_END_JD + 0.5,
        ),
    ],
)
def test_invalid_event_period(
    repository,
    body,
    start_jd,
    end_jd,
):

    calculator = CelestialEventCalculator(
        repository
    )

    with pytest.raises(
        ValueError,
        match=ERROR_MESSAGE,
    ):

        calculator.find_events(
            body,
            OBSERVER,
            to_datetime(repository, start_jd),
            to_datetime(repository, end_jd),
        )


@pytest.mark.integration
@pytest.mark.parametrize(
    "start_jd,end_jd",
    [
        (
            SAFE_START_JD - 0.5,
            SAFE_START_JD + 0.5,
        ),
        (
            SAFE_END_JD - 0.5,
            SAFE_END_JD + 0.5,
        ),
    ],
)
def test_invalid_window_period(
    repository,
    start_jd,
    end_jd,
):

    calculator = TimeWindowCalculator(
        repository
    )

    with pytest.raises(
        ValueError,
        match=ERROR_MESSAGE,
    ):

        calculator.find_windows(
            OBSERVER,
            to_datetime(repository, start_jd),
            to_datetime(repository, end_jd),
        )


@pytest.mark.integration
@pytest.mark.parametrize(
    "start_jd,end_jd",
    [
        (
            SAFE_START_JD,
            SAFE_START_JD + 1,
        ),
        (
            SAFE_END_JD - 1,
            SAFE_END_JD,
        ),
    ],
)
def test_valid_boundary_searches(
    repository,
    start_jd,
    end_jd,
):

    start = to_datetime(
        repository,
        start_jd,
    )

    end = to_datetime(
        repository,
        end_jd,
    )

    event_calculator = CelestialEventCalculator(
        repository
    )

    window_calculator = TimeWindowCalculator(
        repository
    )

    for body in CelestialBody:

        events = event_calculator.find_events(
            body,
            OBSERVER,
            start,
            end,
        )

        assert len(events) > 0

        assert all(
            start <= event.datetime_utc < end
            for event in events
        )

    windows = window_calculator.find_windows(
        OBSERVER,
        start,
        end,
    )

    assert len(windows) > 0

    assert all(
        start <= window.start_utc
        < window.end_utc <= end
        for window in windows
    )


# ==================================================
# API integration tests
# ==================================================


@pytest.fixture(scope="module")
def api_client(tmp_path_factory):

    settings = get_settings()

    if (
        not settings.ephemeris_path.is_file()
        or not settings.astronomy_metadata_path.is_file()
    ):
        pytest.skip("DE440s data is unavailable.")

    directory = tmp_path_factory.mktemp(
        "coverage_api"
    )

    test_settings = SimpleNamespace(
        app_name=settings.app_name,
        building_mesh_path=directory / "mesh.npz",
        building_report_path=directory / "report.json",
        ephemeris_path=settings.ephemeris_path,
        astronomy_metadata_path=(
            settings.astronomy_metadata_path
        ),
        geoid_grid_path=(directory / 'mesh.npz').parent / 'jp_gsi_gsigeo2011.tif',
        geoid_metadata_path=(directory / 'mesh.npz').parent / 'geoid.json',
        dem_path=(directory / 'mesh.npz').parent / 'yokohama_dem.tif',
        dem_source_path=(directory / 'mesh.npz').parent / 'yokohama_dem_source.tif',
        dem_metadata_path=(directory / 'mesh.npz').parent / 'dem.json',
        candidate_path=(directory / 'mesh.npz').parent / 'shooting_candidates.parquet',
        candidate_metadata_path=(directory / 'mesh.npz').parent / 'candidates.json',
        weather_api_base_url="https://api.open-meteo.com/v1",
    )

    with pytest.MonkeyPatch.context() as patch:

        patch.setattr(
            main,
            "get_settings",
            lambda: test_settings,
        )

        with TestClient(main.app) as client:

            yield client


@pytest.mark.integration
@pytest.mark.parametrize(
    "endpoint,fields",
    [
        (
            "/position",
            {
                "body": "sun",
                "datetime_value":
                    "1849-12-26T12:00:00Z",
            },
        ),
        (
            "/position",
            {
                "body": "moon",
                "datetime_value":
                    "2150-01-21T12:00:00Z",
            },
        ),
        (
            "/positions",
            {
                "body": "sun",
                "datetimes": [
                    "2027-01-01T12:00:00Z",
                    "1849-12-26T12:00:00Z",
                ],
            },
        ),
        (
            "/events",
            {
                "body": "sun",
                "start": "1849-12-26T12:00:00Z",
                "end": "1849-12-27T12:00:00Z",
            },
        ),
        (
            "/events",
            {
                "body": "moon",
                "start": "2150-01-20T12:00:00Z",
                "end": "2150-01-21T12:00:00Z",
            },
        ),
        (
            "/time-windows",
            {
                "start": "1849-12-26T12:00:00Z",
                "end": "1849-12-27T12:00:00Z",
            },
        ),
        (
            "/time-windows",
            {
                "start": "2150-01-20T12:00:00Z",
                "end": "2150-01-21T12:00:00Z",
            },
        ),
        (
            "/daily-summary",
            {
                "local_date": "1849-12-26",
                "timezone_name": "UTC",
            },
        ),
        (
            "/daily-summary",
            {
                "local_date": "2150-01-21",
                "timezone_name": "UTC",
            },
        ),
    ],
)
def test_api_rejects_unsafe_coverage(
    api_client,
    endpoint,
    fields,
):

    payload = {
        "observer": {
            "latitude": OBSERVER.latitude,
            "longitude": OBSERVER.longitude,
            "ellipsoid_height_m": (
                OBSERVER.ellipsoid_height_m
            ),
        },
        **fields,
    }

    response = api_client.post(
        "/api/astronomy" + endpoint,
        json=payload,
    )

    assert response.status_code == 422

    assert ERROR_MESSAGE in response.json()["detail"]
