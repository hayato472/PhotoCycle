"""撮影可能時間帯の探索に使用する共通アルゴリズム。"""

from datetime import datetime, timedelta, timezone
from numbers import Integral


MAX_SEARCH_DURATION = timedelta(hours=24)
MAX_EVALUATIONS = 300
MIN_STEP_MINUTES = 1
MAX_STEP_MINUTES = 60
DEFAULT_STEP_MINUTES = 1


def normalize_datetime(value: datetime) -> datetime:
    """タイムゾーン付き日時をUTCへ変換する。"""

    if (
        not isinstance(value, datetime)
        or value.tzinfo is None
        or value.utcoffset() is None
    ):
        raise ValueError(
            "Datetime must include timezone."
        )

    return value.astimezone(timezone.utc)


def build_evaluation_times(
    start_datetime: datetime,
    end_datetime: datetime,
    step_minutes: int = DEFAULT_STEP_MINUTES,
) -> list[datetime]:
    """半開区間内の評価時刻を生成する。"""

    start = normalize_datetime(start_datetime)
    end = normalize_datetime(end_datetime)

    duration = end - start

    if not timedelta(0) < duration <= MAX_SEARCH_DURATION:
        raise ValueError(
            "Search period must be positive "
            "and must not exceed 24 hours."
        )

    if (
        isinstance(step_minutes, bool)
        or not isinstance(step_minutes, Integral)
        or not MIN_STEP_MINUTES
        <= step_minutes
        <= MAX_STEP_MINUTES
    ):
        raise ValueError(
            "Step must be between 1 and 60 minutes."
        )

    step = timedelta(minutes=int(step_minutes))

    evaluation_count = (
        duration + step - timedelta(microseconds=1)
    ) // step

    if evaluation_count > MAX_EVALUATIONS:
        raise ValueError(
            "Search must not exceed 300 evaluations."
        )

    return [
        start + index * step
        for index in range(evaluation_count)
    ]


def validate_min_score(value) -> float:
    """最低撮影スコアを検証する。"""

    from math import isfinite
    from numbers import Real

    if (
        isinstance(value, bool)
        or not isinstance(value, Real)
    ):
        raise ValueError("Invalid minimum score.")

    value = float(value)

    if not isfinite(value) or not 0 <= value <= 100:
        raise ValueError(
            "Minimum score must be between 0 and 100."
        )

    return value


def extract_shooting_windows(
    samples,
    min_score: float = 0.0,
    step_minutes: int = DEFAULT_STEP_MINUTES,
) -> list[dict]:
    """連続する撮影適格サンプルを区間として抽出する。"""

    min_score = validate_min_score(min_score)

    if (
        isinstance(step_minutes, bool)
        or not isinstance(step_minutes, Integral)
        or not MIN_STEP_MINUTES
        <= step_minutes
        <= MAX_STEP_MINUTES
    ):
        raise ValueError(
            "Step must be between 1 and 60 minutes."
        )

    step = timedelta(minutes=int(step_minutes))

    windows = []
    current = []
    previous_time = None

    def flush_window():

        if not current:
            return

        scores = [
            item[1] for item in current
        ]

        best_time, best_score = max(
            current,
            key=lambda item: item[1],
        )

        first_time = current[0][0]
        last_time = current[-1][0]

        windows.append({
            "start_utc": first_time,
            "end_utc": last_time,
            "best_datetime_utc": best_time,
            "best_score": best_score,
            "min_score": min(scores),
            "mean_score": sum(scores) / len(scores),
            "sample_count": len(current),
            "duration_seconds": (
                last_time - first_time
            ).total_seconds(),
        })

        current.clear()

    for sample in samples:

        timestamp = normalize_datetime(
            sample["datetime_utc"]
        )

        score = validate_min_score(
            sample["score"]["total_score"]
        )

        eligible = sample["score"]["eligible"]

        if not isinstance(eligible, bool):
            raise ValueError(
                "Eligibility must be a boolean."
            )

        if previous_time is not None:

            if timestamp <= previous_time:
                raise ValueError(
                    "Samples must be in chronological order."
                )

            if timestamp - previous_time != step:
                flush_window()

        matches = eligible and score >= min_score

        if matches:
            current.append((timestamp, score))
        else:
            flush_window()

        previous_time = timestamp

    flush_window()

    return windows
