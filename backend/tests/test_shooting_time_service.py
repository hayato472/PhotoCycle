from datetime import datetime, timedelta, timezone
from unittest.mock import Mock

import pytest

from src.algorithm.visibility.disk_sampling import (
    SamplingQuality,
)

from src.model.astronomy import CelestialBody

from src.service.shooting_time_service import (
    ShootingTimeService,
)


START = datetime(
    2026, 12, 31, 6, 0,
    tzinfo=timezone.utc,
)


@pytest.fixture
def shooting():

    service = Mock()
    service.is_ready = True

    def evaluate(**kwargs):

        return {
            "datetime_utc": kwargs["datetime_value"],
            "score": {
                "eligible": True,
                "total_score": 75.0,
                "weather_available": (
                    kwargs["include_weather"]
                ),
            },
        }

    service.evaluate.side_effect = evaluate

    def evaluate_times(**kwargs):

        parameters = dict(kwargs)
        datetimes = parameters.pop("datetimes")

        return [
            service.evaluate(
                **parameters,
                datetime_value=timestamp,
                include_framing=False,
            )
            for timestamp in datetimes
        ]

    service.evaluate_times.side_effect = evaluate_times

    return service


def run_samples(shooting, **overrides):

    parameters = {
        "candidate_id": "candidate-1",
        "landmark_id": "landmark-1",
        "body": CelestialBody.SUN,
        "start_datetime": START,
        "end_datetime": (
            START + timedelta(minutes=5)
        ),
        "step_minutes": 1,
    }

    parameters.update(overrides)

    return ShootingTimeService(
        shooting
    ).evaluate_samples(**parameters)


def test_evaluation_count(shooting):

    result = run_samples(shooting)

    assert result["evaluation_count"] == 5
    assert len(result["samples"]) == 5
    assert shooting.evaluate.call_count == 5
    shooting.evaluate_times.assert_called_once()


def test_chronological_order(shooting):

    result = run_samples(shooting)

    assert [
        sample["datetime_utc"]
        for sample in result["samples"]
    ] == [
        START + timedelta(minutes=i)
        for i in range(5)
    ]


def test_weather_disabled_by_default(shooting):

    result = run_samples(shooting)

    assert result["include_weather"] is False
    assert result["weather_available_count"] == 0

    for call in shooting.evaluate.call_args_list:

        assert call.kwargs["include_weather"] is False


def test_weather_enabled(shooting):

    result = run_samples(
        shooting,
        include_weather=True,
    )

    assert result["weather_available_count"] == 5

    for call in shooting.evaluate.call_args_list:

        assert call.kwargs["include_weather"] is True


def test_partial_weather_availability(shooting):

    def evaluate(**kwargs):

        timestamp = kwargs["datetime_value"]

        return {
            "datetime_utc": timestamp,
            "score": {
                "eligible": True,
                "total_score": 75.0,
                "weather_available": timestamp == START,
            },
        }

    shooting.evaluate.side_effect = evaluate

    result = run_samples(
        shooting,
        include_weather=True,
    )

    assert result["evaluation_count"] == 5
    assert result["weather_available_count"] == 1


def test_framing_disabled(shooting):

    run_samples(shooting)

    for call in shooting.evaluate.call_args_list:

        assert call.kwargs["include_framing"] is False


def test_terrain_forwarding(shooting):

    terrain = object()

    result = run_samples(
        shooting,
        terrain_repository=terrain,
    )

    assert result["terrain_checked"] is True

    for call in shooting.evaluate.call_args_list:

        assert call.kwargs["terrain_repository"] is terrain


def test_terrain_disabled(shooting):

    result = run_samples(shooting)

    assert result["terrain_checked"] is False


@pytest.mark.parametrize("body", ["sun", "moon"])
def test_supported_bodies(shooting, body):

    result = run_samples(
        shooting,
        body=body,
    )

    assert result["body"] == body

    assert shooting.evaluate.call_args.kwargs[
        "body"
    ] == CelestialBody(body)


@pytest.mark.parametrize(
    "quality",
    ["fast", "standard", "high"],
)
def test_sampling_quality(shooting, quality):

    result = run_samples(
        shooting,
        quality=quality,
    )

    assert result["quality"] == quality

    assert shooting.evaluate.call_args.kwargs[
        "quality"
    ] == SamplingQuality(quality)


def test_unavailable_service(shooting):

    shooting.is_ready = False

    with pytest.raises(RuntimeError):
        run_samples(shooting)

    shooting.evaluate.assert_not_called()
    shooting.evaluate_times.assert_not_called()


def test_invalid_period(shooting):

    with pytest.raises(ValueError):

        run_samples(
            shooting,
            end_datetime=START,
        )

    shooting.evaluate.assert_not_called()
    shooting.evaluate_times.assert_not_called()


def test_excessive_evaluations(shooting):

    with pytest.raises(ValueError):

        run_samples(
            shooting,
            end_datetime=(
                START + timedelta(minutes=301)
            ),
        )

    shooting.evaluate.assert_not_called()
    shooting.evaluate_times.assert_not_called()


@pytest.mark.parametrize(
    "value",
    [1, 0, "true", None],
)
def test_invalid_weather_option(shooting, value):

    with pytest.raises(ValueError):

        run_samples(
            shooting,
            include_weather=value,
        )

    shooting.evaluate.assert_not_called()
    shooting.evaluate_times.assert_not_called()


def test_evaluation_error_propagation(shooting):

    shooting.evaluate.side_effect = ValueError(
        "Unknown candidate ID"
    )

    with pytest.raises(
        ValueError,
        match="Unknown candidate ID",
    ):
        run_samples(shooting)


def test_response_metadata(shooting):

    result = run_samples(shooting)

    assert result["candidate_id"] == "candidate-1"
    assert result["landmark_id"] == "landmark-1"
    assert result["start_utc"] == START
    assert result["end_utc"] == (
        START + timedelta(minutes=5)
    )
    assert result["step_minutes"] == 1
    assert result["approximate"] is True
    assert result["elapsed_ms"] >= 0


def run_windows(shooting, **overrides):

    parameters = {
        "candidate_id": "candidate-1",
        "landmark_id": "landmark-1",
        "body": CelestialBody.SUN,
        "start_datetime": START,
        "end_datetime": (
            START + timedelta(minutes=5)
        ),
        "step_minutes": 1,
    }

    parameters.update(overrides)

    return ShootingTimeService(
        shooting
    ).find_windows(**parameters)


def test_find_windows(shooting):

    result = run_windows(shooting)

    assert result["window_count"] == 1
    assert result["matching_sample_count"] == 5
    assert result["best_score"] == 75
    assert result["best_datetime_utc"] == START
    assert result["evaluation_count"] == 5


def test_samples_excluded_by_default(shooting):

    result = run_windows(shooting)

    assert "samples" not in result
    assert result["include_samples"] is False


def test_include_samples(shooting):

    result = run_windows(
        shooting,
        include_samples=True,
    )

    assert len(result["samples"]) == 5
    assert result["include_samples"] is True


def test_no_matching_windows(shooting):

    result = run_windows(
        shooting,
        min_score=80,
    )

    assert result["windows"] == []
    assert result["window_count"] == 0
    assert result["matching_sample_count"] == 0
    assert result["best_score"] is None
    assert result["best_datetime_utc"] is None


def test_global_best_window(shooting):

    scores = [70, 80, 30, 90, 85]

    def evaluate(**kwargs):

        timestamp = kwargs["datetime_value"]

        index = int(
            (timestamp - START).total_seconds() / 60
        )

        return {
            "datetime_utc": timestamp,
            "score": {
                "eligible": True,
                "total_score": scores[index],
                "weather_available": False,
            },
        }

    shooting.evaluate.side_effect = evaluate

    result = run_windows(
        shooting,
        min_score=60,
    )

    assert result["window_count"] == 2
    assert result["matching_sample_count"] == 4
    assert result["best_score"] == 90
    assert result["best_datetime_utc"] == (
        START + timedelta(minutes=3)
    )


def test_global_best_tie(shooting):

    scores = [80, 30, 80, 70, 30]

    def evaluate(**kwargs):

        timestamp = kwargs["datetime_value"]

        index = int(
            (timestamp - START).total_seconds() / 60
        )

        return {
            "datetime_utc": timestamp,
            "score": {
                "eligible": True,
                "total_score": scores[index],
                "weather_available": False,
            },
        }

    shooting.evaluate.side_effect = evaluate

    result = run_windows(
        shooting,
        min_score=60,
    )

    assert result["window_count"] == 2
    assert result["best_datetime_utc"] == START


def test_window_precision_flags(shooting):

    result = run_windows(shooting)

    assert result["approximate"] is True
    assert (
        result["continuous_visibility_confirmed"]
        is False
    )


@pytest.mark.parametrize(
    "value",
    [-1, 101, float("nan"), True, "60"],
)
def test_invalid_window_min_score(shooting, value):

    with pytest.raises(ValueError):
        run_windows(shooting, min_score=value)

    shooting.evaluate.assert_not_called()
    shooting.evaluate_times.assert_not_called()


@pytest.mark.parametrize("value", [1, "true", None])
def test_invalid_include_samples(shooting, value):

    with pytest.raises(ValueError):
        run_windows(
            shooting,
            include_samples=value,
        )

    shooting.evaluate.assert_not_called()
    shooting.evaluate_times.assert_not_called()


def test_batch_called_once(shooting):

    run_samples(shooting)

    shooting.evaluate_times.assert_called_once()

    parameters = (
        shooting.evaluate_times.call_args.kwargs
    )

    assert list(parameters["datetimes"]) == [
        START + timedelta(minutes=i)
        for i in range(5)
    ]

    assert parameters["candidate_id"] == "candidate-1"
    assert parameters["landmark_id"] == "landmark-1"
    assert parameters["body"] == CelestialBody.SUN
    assert parameters["quality"] == SamplingQuality.STANDARD


def test_batch_sample_count_mismatch(shooting):

    shooting.evaluate_times.side_effect = None
    shooting.evaluate_times.return_value = []

    with pytest.raises(
        RuntimeError,
        match="sample count mismatch",
    ):
        run_samples(shooting)


def test_batch_sample_order_mismatch(shooting):

    original = shooting.evaluate_times.side_effect

    def reversed_samples(**kwargs):

        return list(reversed(original(**kwargs)))

    shooting.evaluate_times.side_effect = reversed_samples

    with pytest.raises(
        RuntimeError,
        match="sample order mismatch",
    ):
        run_samples(shooting)


def test_batch_without_scalar_evaluation(shooting):

    shooting.evaluate_times.side_effect = None

    shooting.evaluate_times.return_value = [
        {
            "datetime_utc": START + timedelta(minutes=i),
            "score": {
                "eligible": True,
                "total_score": 75.0,
                "weather_available": False,
            },
        }
        for i in range(5)
    ]

    result = run_samples(shooting)

    assert result["evaluation_count"] == 5

    shooting.evaluate_times.assert_called_once()
    shooting.evaluate.assert_not_called()


def test_maximum_batch_evaluations(shooting):

    result = run_samples(
        shooting,
        end_datetime=START + timedelta(minutes=300),
    )

    assert result["evaluation_count"] == 300

    shooting.evaluate_times.assert_called_once()

    assert len(
        shooting.evaluate_times.call_args.kwargs["datetimes"]
    ) == 300
