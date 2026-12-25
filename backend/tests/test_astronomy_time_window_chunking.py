
from datetime import datetime, timedelta, timezone
from unittest.mock import Mock

import pytest

from src.config.settings import get_settings
from src.model.astronomy import (
    Observer,
    TimeWindow,
    TimeWindowType,
)
from src.repository.ephemeris_repository import (
    EphemerisRepository,
)
from src.algorithm.astronomy.time_windows import (
    TimeWindowCalculator,
)


UTC = timezone.utc
JST = timezone(timedelta(hours=9))

BASE = datetime(2027, 1, 1, tzinfo=UTC)

BLUE = TimeWindowType.BLUE_HOUR
GOLDEN = TimeWindowType.GOLDEN_HOUR

YOKOHAMA = Observer(35.4549, 139.6314, 10.0)
TROMSO = Observer(69.6492, 18.9553, 10.0)
EQUATOR = Observer(0.0, 0.0, 10.0)

BOUNDARY_TOLERANCE_SECONDS = 0.1


def make_window(kind, start_minute, end_minute):

    return TimeWindow(
        window_type=kind,
        start_utc=BASE + timedelta(minutes=start_minute),
        end_utc=BASE + timedelta(minutes=end_minute),
    )


# ==========================================
# 1. Window merging unit tests
# ==========================================

def test_merge_empty():

    assert TimeWindowCalculator._merge_windows([]) == []


def test_merge_single():

    window = make_window(GOLDEN, 0, 30)

    assert TimeWindowCalculator._merge_windows(
        [window]
    ) == [window]


def test_merge_adjacent_same_type():

    windows = [
        make_window(GOLDEN, 0, 30),
        make_window(GOLDEN, 30, 60),
    ]

    assert TimeWindowCalculator._merge_windows(
        windows
    ) == [
        make_window(GOLDEN, 0, 60)
    ]


def test_merge_different_types():

    windows = [
        make_window(BLUE, 0, 30),
        make_window(GOLDEN, 30, 60),
    ]

    assert TimeWindowCalculator._merge_windows(
        windows
    ) == windows


def test_merge_with_gap():

    windows = [
        make_window(GOLDEN, 0, 30),
        make_window(GOLDEN, 31, 60),
    ]

    assert TimeWindowCalculator._merge_windows(
        windows
    ) == windows


def test_merge_multiple_adjacent():

    windows = [
        make_window(GOLDEN, 0, 20),
        make_window(GOLDEN, 20, 40),
        make_window(GOLDEN, 40, 60),
    ]

    assert TimeWindowCalculator._merge_windows(
        windows
    ) == [
        make_window(GOLDEN, 0, 60)
    ]


def test_merge_zero_duration():

    windows = [
        make_window(BLUE, 0, 0),
        make_window(GOLDEN, 0, 30),
    ]

    assert TimeWindowCalculator._merge_windows(
        windows
    ) == [
        make_window(GOLDEN, 0, 30)
    ]


# ==========================================
# 2. Chunk scheduling unit tests
# ==========================================


@pytest.fixture
def mock_calculator():

    repository = Mock()
    repository.is_loaded = True

    repository.ephemeris = {
        "sun": Mock(),
    }

    calculator = TimeWindowCalculator(repository)

    position = Mock()

    position._normalize_datetime.side_effect = (
        lambda value: value.astimezone(UTC)
    )

    calculator.position_calculator = position

    calculator._find_chunk_windows = Mock(
        return_value=[]
    )

    return calculator


@pytest.mark.parametrize(
    "duration, expected_count",
    [
        (timedelta(hours=12), 1),
        (timedelta(days=1), 1),
        (timedelta(days=2), 2),
        (timedelta(days=2, hours=5), 3),
        (timedelta(days=31), 31),
    ],
)
def test_chunk_scheduling(
    mock_calculator,
    duration,
    expected_count,
):

    end = BASE + duration

    result = mock_calculator.find_windows(
        YOKOHAMA,
        BASE,
        end,
    )

    assert result == []

    calls = (
        mock_calculator
        ._find_chunk_windows
        .call_args_list
    )

    assert len(calls) == expected_count

    previous_end = BASE

    for call in calls:

        _, chunk_start, chunk_end = call.args

        assert chunk_start == previous_end

        assert chunk_start < chunk_end

        assert (
            chunk_end - chunk_start
            <= timedelta(days=1)
        )

        previous_end = chunk_end

    assert previous_end == end


# ==========================================
# 3. Real ephemeris fixture
# ==========================================

@pytest.fixture(scope="module")
def repository():

    settings = get_settings()

    if not settings.ephemeris_path.is_file():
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


def calculate_reference(
    repository,
    observer,
    start,
    end,
):

    calculator = TimeWindowCalculator(repository)

    # Disable chunking for reference calculation.
    calculator.SEARCH_CHUNK_DURATION = timedelta(
        days=31
    )

    return calculator.find_windows(
        observer,
        start,
        end,
    )


def assert_equivalent(actual, expected):

    assert len(actual) == len(expected)

    for a, e in zip(actual, expected):

        assert a.window_type == e.window_type

        assert abs(
            (a.start_utc - e.start_utc)
            .total_seconds()
        ) <= BOUNDARY_TOLERANCE_SECONDS

        assert abs(
            (a.end_utc - e.end_utc)
            .total_seconds()
        ) <= BOUNDARY_TOLERANCE_SECONDS

        assert a.duration_seconds > 0


# ==========================================
# 4. Chunked vs unchunked integration tests
# ==========================================

@pytest.mark.integration
@pytest.mark.parametrize(
    "observer, start, days",
    [
        (
            YOKOHAMA,
            datetime(2027, 1, 1, tzinfo=JST),
            1,
        ),
        (
            YOKOHAMA,
            datetime(2027, 1, 1, tzinfo=JST),
            7,
        ),
        (
            YOKOHAMA,
            datetime(2027, 1, 1, tzinfo=JST),
            30,
        ),
        (
            YOKOHAMA,
            datetime(2027, 6, 21, tzinfo=JST),
            31,
        ),
        (
            YOKOHAMA,
            datetime(2027, 3, 20, tzinfo=JST),
            3,
        ),
        (
            TROMSO,
            datetime(2027, 6, 21, tzinfo=UTC),
            3,
        ),
        (
            TROMSO,
            datetime(2027, 12, 21, tzinfo=UTC),
            3,
        ),
        (
            EQUATOR,
            datetime(2027, 3, 20, tzinfo=UTC),
            3,
        ),
    ],
)
def test_chunked_matches_unchunked(
    repository,
    observer,
    start,
    days,
):

    end = start + timedelta(days=days)

    calculator = TimeWindowCalculator(repository)

    actual = calculator.find_windows(
        observer,
        start,
        end,
    )

    expected = calculate_reference(
        repository,
        observer,
        start,
        end,
    )

    assert_equivalent(actual, expected)

    for window in actual:

        assert (
            start
            <= window.start_utc
            < window.end_utc
            <= end
        )

    for previous, current in zip(
        actual,
        actual[1:],
    ):

        assert previous.end_utc <= current.start_utc

        assert not (
            previous.window_type == current.window_type
            and previous.end_utc == current.start_utc
        )


# ==========================================
# 5. Real chunk boundary integration tests
# ==========================================

@pytest.mark.integration
@pytest.mark.parametrize(
    "hour, minute",
    [
        (6, 45),
        (6, 27),
        (6, 33),
    ],
)
def test_real_window_crossing_chunk_boundary(
    repository,
    hour,
    minute,
):

    start = datetime(
        2027, 1, 1,
        hour, minute,
        tzinfo=JST,
    )

    end = start + timedelta(days=2, hours=2)

    calculator = TimeWindowCalculator(repository)

    actual = calculator.find_windows(
        YOKOHAMA,
        start,
        end,
    )

    expected = calculate_reference(
        repository,
        YOKOHAMA,
        start,
        end,
    )

    assert_equivalent(actual, expected)

    boundary = start + timedelta(days=1)

    reference_crossing = [
        window
        for window in expected
        if window.start_utc < boundary < window.end_utc
    ]

    actual_crossing = [
        window
        for window in actual
        if window.start_utc < boundary < window.end_utc
    ]

    assert reference_crossing

    assert_equivalent(
        actual_crossing,
        reference_crossing,
    )
