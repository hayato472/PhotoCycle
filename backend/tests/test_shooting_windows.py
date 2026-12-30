from datetime import datetime, timedelta, timezone

import pytest

from src.algorithm.scoring.shooting_windows import (
    build_evaluation_times,
    normalize_datetime,
)


START = datetime(
    2026, 12, 31, 6, 0,
    tzinfo=timezone.utc,
)


def test_regular_interval():

    result = build_evaluation_times(
        START,
        START + timedelta(minutes=25),
        5,
    )

    assert result == [
        START + timedelta(minutes=i)
        for i in (0, 5, 10, 15, 20)
    ]


def test_non_divisible_interval():

    result = build_evaluation_times(
        START,
        START + timedelta(minutes=12),
        5,
    )

    assert result == [
        START,
        START + timedelta(minutes=5),
        START + timedelta(minutes=10),
    ]


def test_single_sample():

    result = build_evaluation_times(
        START,
        START + timedelta(seconds=30),
        1,
    )

    assert result == [START]


def test_microsecond_boundary():

    result = build_evaluation_times(
        START,
        START + timedelta(
            minutes=1,
            microseconds=1,
        ),
        1,
    )

    assert result == [
        START,
        START + timedelta(minutes=1),
    ]


def test_timezone_normalization():

    jst = timezone(timedelta(hours=9))

    local = START.astimezone(jst)

    assert normalize_datetime(local) == START
    assert normalize_datetime(local).tzinfo == timezone.utc

    assert build_evaluation_times(
        local,
        START + timedelta(minutes=10),
        5,
    ) == [
        START,
        START + timedelta(minutes=5),
    ]


@pytest.mark.parametrize(
    "value",
    [
        datetime(2026, 12, 31, 15, 0),
        "2026-12-31T15:00:00",
        None,
    ],
)
def test_invalid_datetime(value):

    with pytest.raises(ValueError):
        normalize_datetime(value)


@pytest.mark.parametrize(
    "step",
    [-1, 0, 61, 1.5, 1.0, True, False, "5", None],
)
def test_invalid_step(step):

    with pytest.raises(ValueError):
        build_evaluation_times(
            START,
            START + timedelta(hours=1),
            step,
        )


@pytest.mark.parametrize(
    "duration",
    [
        timedelta(0),
        timedelta(seconds=-1),
        timedelta(hours=24, microseconds=1),
    ],
)
def test_invalid_duration(duration):

    with pytest.raises(ValueError):
        build_evaluation_times(
            START,
            START + duration,
            5,
        )


def test_max_duration():

    result = build_evaluation_times(
        START,
        START + timedelta(hours=24),
        60,
    )

    assert len(result) == 24

    assert result[-1] == (
        START + timedelta(hours=23)
    )


def test_max_evaluations():

    result = build_evaluation_times(
        START,
        START + timedelta(minutes=300),
        1,
    )

    assert len(result) == 300

    assert result[-1] == (
        START + timedelta(minutes=299)
    )


def test_excessive_evaluations():

    with pytest.raises(
        ValueError,
        match="300 evaluations",
    ):
        build_evaluation_times(
            START,
            START + timedelta(minutes=301),
            1,
        )


def test_default_step():

    result = build_evaluation_times(
        START,
        START + timedelta(minutes=3),
    )

    assert len(result) == 3


def test_cross_midnight():

    start = datetime(
        2026, 12, 31, 23, 55,
        tzinfo=timezone.utc,
    )

    result = build_evaluation_times(
        start,
        start + timedelta(minutes=15),
        5,
    )

    assert result[1] == datetime(
        2027, 1, 1, 0, 0,
        tzinfo=timezone.utc,
    )

    assert len(result) == 3


from src.algorithm.scoring.shooting_windows import (
    extract_shooting_windows,
    validate_min_score,
)


def make_samples(scores, eligibility=None):

    if eligibility is None:
        eligibility = [True] * len(scores)

    return [
        {
            "datetime_utc": (
                START + timedelta(minutes=i)
            ),
            "score": {
                "total_score": score,
                "eligible": eligible,
            },
        }
        for i, (score, eligible) in enumerate(
            zip(scores, eligibility)
        )
    ]


def test_empty_windows():

    assert extract_shooting_windows([]) == []


def test_all_matching():

    windows = extract_shooting_windows(
        make_samples([60, 80, 70]),
        min_score=60,
    )

    assert len(windows) == 1

    window = windows[0]

    assert window["sample_count"] == 3
    assert window["start_utc"] == START
    assert window["end_utc"] == (
        START + timedelta(minutes=2)
    )
    assert window["duration_seconds"] == 120
    assert window["best_score"] == 80
    assert window["min_score"] == 60
    assert window["mean_score"] == 70
    assert window["best_datetime_utc"] == (
        START + timedelta(minutes=1)
    )


def test_no_matching():

    assert extract_shooting_windows(
        make_samples([20, 30, 40]),
        min_score=60,
    ) == []


def test_split_by_score():

    windows = extract_shooting_windows(
        make_samples([70, 80, 20, 75, 85]),
        min_score=60,
    )

    assert len(windows) == 2
    assert windows[0]["best_score"] == 80
    assert windows[1]["best_score"] == 85


def test_split_by_eligibility():

    windows = extract_shooting_windows(
        make_samples(
            [70, 90, 80],
            [True, False, True],
        ),
        min_score=60,
    )

    assert len(windows) == 2
    assert windows[0]["sample_count"] == 1
    assert windows[1]["sample_count"] == 1


def test_single_matching_sample():

    windows = extract_shooting_windows(
        make_samples([80]),
    )

    assert len(windows) == 1
    assert windows[0]["duration_seconds"] == 0
    assert windows[0]["sample_count"] == 1


def test_equal_best_scores():

    windows = extract_shooting_windows(
        make_samples([80, 80, 70]),
    )

    assert windows[0]["best_datetime_utc"] == START


def test_threshold_equality():

    windows = extract_shooting_windows(
        make_samples([60]),
        min_score=60,
    )

    assert len(windows) == 1


def test_ineligible_zero_score():

    assert extract_shooting_windows(
        make_samples([0], [False]),
        min_score=0,
    ) == []


def test_missing_sample():

    samples = make_samples([70, 80, 90])

    del samples[1]

    windows = extract_shooting_windows(samples)

    assert len(windows) == 2


def test_five_minute_step():

    samples = make_samples([70, 80, 90])

    for i, sample in enumerate(samples):
        sample["datetime_utc"] = (
            START + timedelta(minutes=5 * i)
        )

    windows = extract_shooting_windows(
        samples,
        step_minutes=5,
    )

    assert len(windows) == 1
    assert windows[0]["duration_seconds"] == 600


def test_duplicate_timestamp():

    samples = make_samples([70, 80])

    samples[1]["datetime_utc"] = START

    with pytest.raises(ValueError):
        extract_shooting_windows(samples)


def test_reverse_order():

    samples = make_samples([70, 80])

    with pytest.raises(ValueError):
        extract_shooting_windows(
            list(reversed(samples))
        )


@pytest.mark.parametrize(
    "value",
    [
        -1,
        101,
        float("nan"),
        float("inf"),
        float("-inf"),
        True,
        "60",
        None,
    ],
)
def test_invalid_min_score(value):

    with pytest.raises(ValueError):
        validate_min_score(value)


@pytest.mark.parametrize("value", [0, 60, 100])
def test_valid_min_score(value):

    assert validate_min_score(value) == float(value)


def test_invalid_sample_score():

    with pytest.raises(ValueError):
        extract_shooting_windows(
            make_samples([float("nan")])
        )


def test_invalid_eligibility():

    with pytest.raises(ValueError):
        extract_shooting_windows(
            make_samples([80], ["true"])
        )


@pytest.mark.parametrize("step", [0, 61, True, 1.5])
def test_invalid_window_step(step):

    with pytest.raises(ValueError):
        extract_shooting_windows(
            make_samples([80]),
            step_minutes=step,
        )
