from datetime import (
    datetime,
    timedelta,
    timezone,
)

import pytest

from src.config.settings import get_settings
from src.model.astronomy import (
    CelestialBody,
    CelestialEventType,
    Observer,
)
from src.repository.ephemeris_repository import (
    EphemerisRepository,
)
from src.algorithm.astronomy.events import (
    CelestialEventCalculator,
)


pytestmark = pytest.mark.integration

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


@pytest.fixture(scope="module")
def calculator():

    settings = get_settings()

    if not settings.ephemeris_path.is_file():
        pytest.skip("DE440s data is unavailable.")

    repository = EphemerisRepository(
        settings.ephemeris_path,
        settings.astronomy_metadata_path,
    )

    repository.load()

    try:
        yield CelestialEventCalculator(repository)
    finally:
        repository.close()


def test_sun_events(calculator):

    events = calculator.find_events(
        CelestialBody.SUN,
        OBSERVER,
        START,
        END,
    )

    assert len(events) == 2

    expected = [
        (
            CelestialEventType.SUNRISE,
            datetime(
                2027, 1, 1, 6, 50, 31,
                tzinfo=JST,
            ),
        ),
        (
            CelestialEventType.SUNSET,
            datetime(
                2027, 1, 1, 16, 39, 2,
                tzinfo=JST,
            ),
        ),
    ]

    for event, (event_type, time) in zip(
        events,
        expected,
    ):

        print(
            event.event_type,
            event.datetime_utc.astimezone(JST),
            event.azimuth_deg,
            event.altitude_deg,
        )

        assert event.event_type == event_type

        assert abs(
            (event.datetime_utc - time).total_seconds()
        ) <= 60


def test_moon_events(calculator):

    events = calculator.find_events(
        CelestialBody.MOON,
        OBSERVER,
        START,
        END,
    )

    assert len(events) == 2

    expected = [
        (
            CelestialEventType.MOONRISE,
            datetime(
                2027, 1, 1, 0, 44, 30,
                tzinfo=JST,
            ),
        ),
        (
            CelestialEventType.MOONSET,
            datetime(
                2027, 1, 1, 11, 46, 15,
                tzinfo=JST,
            ),
        ),
    ]

    for event, (event_type, time) in zip(
        events,
        expected,
    ):

        print(
            event.event_type,
            event.datetime_utc.astimezone(JST),
            event.azimuth_deg,
            event.altitude_deg,
        )

        assert event.event_type == event_type

        assert abs(
            (event.datetime_utc - time).total_seconds()
        ) <= 120


@pytest.mark.parametrize(
    "body",
    [CelestialBody.SUN, CelestialBody.MOON],
)
def test_events_sorted(calculator, body):

    events = calculator.find_events(
        body,
        OBSERVER,
        START,
        START + timedelta(days=7),
    )

    assert events

    times = [
        event.datetime_utc
        for event in events
    ]

    assert times == sorted(times)

    assert len(times) == len(set(times))


def test_invalid_period(calculator):

    with pytest.raises(ValueError):

        calculator.find_events(
            CelestialBody.SUN,
            OBSERVER,
            END,
            START,
        )


def test_zero_length_period(calculator):

    with pytest.raises(ValueError):

        calculator.find_events(
            CelestialBody.SUN,
            OBSERVER,
            START,
            START,
        )


def test_naive_datetime(calculator):

    with pytest.raises(ValueError):

        calculator.find_events(
            CelestialBody.SUN,
            OBSERVER,
            datetime(2027, 1, 1),
            END,
        )


def test_outside_coverage(calculator):

    with pytest.raises(ValueError):

        calculator.find_events(
            CelestialBody.SUN,
            OBSERVER,
            datetime(2200, 1, 1, tzinfo=JST),
            datetime(2200, 1, 2, tzinfo=JST),
        )


def test_invalid_observer(calculator):

    with pytest.raises(ValueError):

        calculator.find_events(
            CelestialBody.SUN,
            Observer(91.0, 139.0),
            START,
            END,
        )


def test_polar_day(calculator):

    observer = Observer(
        latitude=80.0,
        longitude=0.0,
    )

    start = datetime(
        2027, 6, 21,
        tzinfo=timezone.utc,
    )

    events = calculator.find_events(
        CelestialBody.SUN,
        observer,
        start,
        start + timedelta(days=1),
    )

    assert events == []


def test_no_event_in_short_period(calculator):

    start = START + timedelta(hours=12)

    events = calculator.find_events(
        CelestialBody.SUN,
        OBSERVER,
        start,
        start + timedelta(minutes=10),
    )

    assert events == []


def test_timezone_consistency(calculator):

    a = calculator.find_events(
        CelestialBody.SUN,
        OBSERVER,
        START,
        END,
    )

    b = calculator.find_events(
        CelestialBody.SUN,
        OBSERVER,
        START.astimezone(timezone.utc),
        END.astimezone(timezone.utc),
    )

    assert a == b