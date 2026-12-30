from datetime import datetime, timedelta, timezone
from types import SimpleNamespace
from unittest.mock import Mock

import pytest

from src.model.astronomy import (
    CelestialBody,
    Observer,
)

from src.algorithm.visibility.disk_sampling import (
    SamplingQuality,
)

from src.service.shooting_search_service import (
    ShootingSearchService,
)


START = datetime(
    2026, 12, 29, 7, 0,
    tzinfo=timezone.utc,
)


@pytest.fixture
def service():

    service = Mock(
        spec=ShootingSearchService
    )

    service.is_ready = True

    service.candidates = Mock()
    service.landmarks = Mock()
    service.astronomy = Mock()

    service.candidates.get_candidate.return_value = (
        SimpleNamespace(
            candidate_id="candidate-1",
            latitude=35.45,
            longitude=139.635,
            ellipsoid_height_m=20.0,
        )
    )

    service.landmarks.get_landmark.return_value = (
        SimpleNamespace(
            landmark_id="landmark-1"
        )
    )

    service._get_origin.return_value = object()

    def get_positions(body, observer, datetimes):

        return [
            SimpleNamespace(
                datetime_utc=value,
                body=body,
                observer=observer,
            )
            for value in datetimes
        ]

    service.astronomy.get_positions.side_effect = (
        get_positions
    )

    def evaluate_position(**kwargs):

        return {
            "datetime_utc": (
                kwargs["position"].datetime_utc
            ),
            "body": kwargs["body"],
            "quality": kwargs["quality"],
            "include_weather": (
                kwargs["include_weather"]
            ),
            "terrain_repository": (
                kwargs["terrain_repository"]
            ),
        }

    service._evaluate_at_position.side_effect = (
        evaluate_position
    )

    return service


def times(count):

    return [
        START + timedelta(minutes=index)
        for index in range(count)
    ]


def evaluate(service, **overrides):

    parameters = {
        "candidate_id": "candidate-1",
        "landmark_id": "landmark-1",
        "body": CelestialBody.SUN,
        "datetimes": times(10),
    }

    parameters.update(overrides)

    return ShootingSearchService.evaluate_times(
        service,
        **parameters,
    )


@pytest.mark.parametrize("count", [1, 60, 180, 300])
def test_batch_evaluation(service, count):

    result = evaluate(
        service,
        datetimes=times(count),
    )

    assert len(result) == count

    service.candidates.get_candidate.assert_called_once()
    service.landmarks.get_landmark.assert_called_once()
    service._get_origin.assert_called_once()

    service.astronomy.get_positions.assert_called_once()

    assert (
        service._evaluate_at_position.call_count
        == count
    )

    assert [
        item["datetime_utc"]
        for item in result
    ] == times(count)


def test_observer_parameters(service):

    evaluate(service)

    observer = (
        service.astronomy.get_positions
        .call_args.kwargs["observer"]
    )

    assert observer == Observer(
        latitude=35.45,
        longitude=139.635,
        ellipsoid_height_m=20.0,
    )


def test_origin_reused(service):

    evaluate(service)

    origin = service._get_origin.return_value

    for call in service._evaluate_at_position.call_args_list:

        assert call.kwargs["origin"] is origin


def test_moon(service):

    result = evaluate(
        service,
        body=CelestialBody.MOON,
    )

    assert all(
        item["body"] == CelestialBody.MOON
        for item in result
    )


@pytest.mark.parametrize(
    "quality",
    list(SamplingQuality),
)
def test_quality(service, quality):

    result = evaluate(
        service,
        quality=quality,
    )

    assert all(
        item["quality"] == quality
        for item in result
    )


@pytest.mark.parametrize(
    "include_weather",
    [True, False],
)
def test_weather_parameter(
    service,
    include_weather,
):

    result = evaluate(
        service,
        include_weather=include_weather,
    )

    assert all(
        item["include_weather"] is include_weather
        for item in result
    )


def test_terrain_parameter(service):

    repository = object()

    result = evaluate(
        service,
        terrain_repository=repository,
    )

    assert all(
        item["terrain_repository"] is repository
        for item in result
    )


def test_default_parameters(service):

    result = evaluate(service)

    assert all(
        item["quality"] == SamplingQuality.STANDARD
        and item["include_weather"] is False
        and item["terrain_repository"] is None
        for item in result
    )


def test_preserve_input_order(service):

    datetimes = [
        START + timedelta(minutes=5),
        START,
        START + timedelta(minutes=2),
        START,
    ]

    result = evaluate(
        service,
        datetimes=datetimes,
    )

    assert [
        item["datetime_utc"]
        for item in result
    ] == datetimes


@pytest.mark.parametrize("count", [0, 301])
def test_invalid_count(service, count):

    with pytest.raises(ValueError):

        evaluate(
            service,
            datetimes=times(count),
        )

    service.astronomy.get_positions.assert_not_called()


def test_unknown_candidate(service):

    service.candidates.get_candidate.return_value = None

    with pytest.raises(
        ValueError,
        match="Unknown candidate ID",
    ):

        evaluate(service)

    service.astronomy.get_positions.assert_not_called()


def test_unknown_landmark(service):

    service.landmarks.get_landmark.return_value = None

    with pytest.raises(
        ValueError,
        match="Unknown landmark ID",
    ):

        evaluate(service)

    service.astronomy.get_positions.assert_not_called()


def test_unavailable_service(service):

    service.is_ready = False

    with pytest.raises(RuntimeError):

        evaluate(service)

    service.astronomy.get_positions.assert_not_called()


def test_position_count_mismatch(service):

    service.astronomy.get_positions.side_effect = None
    service.astronomy.get_positions.return_value = []

    with pytest.raises(
        RuntimeError,
        match="position count mismatch",
    ):

        evaluate(service)

    service._evaluate_at_position.assert_not_called()


def test_invalid_body(service):

    with pytest.raises(ValueError):

        evaluate(service, body="invalid")

    service.astronomy.get_positions.assert_not_called()


def test_invalid_quality(service):

    with pytest.raises(ValueError):

        evaluate(service, quality="invalid")

    service.astronomy.get_positions.assert_not_called()


def test_unknown_landmark_repository_key_error(service):

    service.landmarks.get_landmark.side_effect = (
        KeyError("unknown-landmark")
    )

    with pytest.raises(
        ValueError,
        match="Unknown landmark ID",
    ):

        evaluate(
            service,
            landmark_id="unknown-landmark",
        )

    service.astronomy.get_positions.assert_not_called()
    service._evaluate_at_position.assert_not_called()


def test_scalar_unknown_landmark_repository_key_error(
    service,
):
    from datetime import datetime, timezone

    from src.model.astronomy import CelestialBody

    service.landmarks.get_landmark.side_effect = (
        KeyError("unknown-landmark")
    )

    with pytest.raises(
        ValueError,
        match="Unknown landmark ID",
    ):
        ShootingSearchService.evaluate(
            service,
            candidate_id="candidate-1",
            landmark_id="unknown-landmark",
            body=CelestialBody.SUN,
            datetime_value=datetime(
                2026, 12, 29, 5, 0,
                tzinfo=timezone.utc,
            ),
        )

    service._get_origin.assert_not_called()
    service._get_position.assert_not_called()
    service._evaluate_at_position.assert_not_called()
