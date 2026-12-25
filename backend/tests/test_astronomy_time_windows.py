from datetime import (
    datetime,
    timedelta,
    timezone,
)

import numpy as np
import pytest

from src.config.settings import get_settings
from src.model.astronomy import (
    Observer,
    TimeWindowType,
)
from src.repository.ephemeris_repository import (
    EphemerisRepository,
)
from src.algorithm.astronomy.time_windows import (
    TimeWindowCalculator,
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
        yield TimeWindowCalculator(repository)
    finally:
        repository.close()


def test_altitude_classification():

    altitudes = np.array([
        -10.0,
        -6.0,
        -5.0,
        -4.0,
        0.0,
        6.0,
        20.0,
    ])

    states = (
        TimeWindowCalculator
        ._classify_altitudes(altitudes)
    )

    assert states.tolist() == [
        0, 1, 1, 2, 2, 3, 3
    ]


@pytest.mark.integration
def test_daily_windows(calculator):

    windows = calculator.find_windows(
        OBSERVER,
        START,
        END,
    )

    assert len(windows) == 4

    expected = [
        (
            TimeWindowType.BLUE_HOUR,
            (6, 22, 16),
            (6, 33, 5),
        ),
        (
            TimeWindowType.GOLDEN_HOUR,
            (6, 33, 5),
            (7, 29, 40),
        ),
        (
            TimeWindowType.GOLDEN_HOUR,
            (15, 59, 54),
            (16, 56, 28),
        ),
        (
            TimeWindowType.BLUE_HOUR,
            (16, 56, 28),
            (17, 7, 18),
        ),
    ]

    for window, reference in zip(
        windows,
        expected,
    ):

        window_type, start, end = reference

        expected_start = datetime(
            2027, 1, 1, *start,
            tzinfo=JST,
        )

        expected_end = datetime(
            2027, 1, 1, *end,
            tzinfo=JST,
        )

        print(
            window.window_type,
            window.start_utc.astimezone(JST),
            window.end_utc.astimezone(JST),
            f"{window.duration_seconds:.2f}s",
        )

        assert window.window_type == window_type

        assert abs(
            (
                window.start_utc - expected_start
            ).total_seconds()
        ) <= 60

        assert abs(
            (
                window.end_utc - expected_end
            ).total_seconds()
        ) <= 60


@pytest.mark.integration
def test_windows_sorted(calculator):

    windows = calculator.find_windows(
        OBSERVER,
        START,
        START + timedelta(days=7),
    )

    assert len(windows) == 28

    for previous, current in zip(
        windows,
        windows[1:],
    ):

        assert (
            previous.end_utc
            <= current.start_utc
        )


@pytest.mark.integration
def test_partial_window(calculator):

    start = datetime(
        2027, 1, 1, 6, 45,
        tzinfo=JST,
    )

    end = datetime(
        2027, 1, 1, 7, 0,
        tzinfo=JST,
    )

    windows = calculator.find_windows(
        OBSERVER,
        start,
        end,
    )

    assert len(windows) == 1

    window = windows[0]

    assert (
        window.window_type
        == TimeWindowType.GOLDEN_HOUR
    )

    assert window.start_utc == start
    assert window.end_utc == end
    assert window.duration_seconds == 900


@pytest.mark.integration
def test_no_window_at_noon(calculator):

    start = START + timedelta(hours=12)

    windows = calculator.find_windows(
        OBSERVER,
        start,
        start + timedelta(minutes=10),
    )

    assert windows == []


@pytest.mark.integration
def test_no_window_at_midnight(calculator):

    windows = calculator.find_windows(
        OBSERVER,
        START,
        START + timedelta(minutes=10),
    )

    assert windows == []


@pytest.mark.integration
def test_invalid_period(calculator):

    with pytest.raises(ValueError):

        calculator.find_windows(
            OBSERVER,
            END,
            START,
        )


@pytest.mark.integration
def test_zero_length_period(calculator):

    with pytest.raises(ValueError):

        calculator.find_windows(
            OBSERVER,
            START,
            START,
        )


@pytest.mark.integration
def test_naive_datetime(calculator):

    with pytest.raises(ValueError):

        calculator.find_windows(
            OBSERVER,
            datetime(2027, 1, 1),
            END,
        )


@pytest.mark.integration
def test_outside_coverage(calculator):

    with pytest.raises(ValueError):

        calculator.find_windows(
            OBSERVER,
            datetime(2200, 1, 1, tzinfo=JST),
            datetime(2200, 1, 2, tzinfo=JST),
        )


@pytest.mark.integration
def test_invalid_observer(calculator):

    with pytest.raises(ValueError):

        calculator.find_windows(
            Observer(91.0, 139.0),
            START,
            END,
        )


@pytest.mark.integration
def test_search_limit(calculator):

    with pytest.raises(ValueError):

        calculator.find_windows(
            OBSERVER,
            START,
            START + timedelta(days=32),
        )


@pytest.mark.integration
def test_timezone_consistency(calculator):

    a = calculator.find_windows(
        OBSERVER,
        START,
        END,
    )

    b = calculator.find_windows(
        OBSERVER,
        START.astimezone(timezone.utc),
        END.astimezone(timezone.utc),
    )

    assert a == b


@pytest.mark.integration
def test_positive_duration(calculator):

    windows = calculator.find_windows(
        OBSERVER,
        START,
        END,
    )

    assert windows

    for window in windows:

        assert window.duration_seconds > 0

        assert (
            START
            <= window.start_utc
            < window.end_utc
            <= END
        )