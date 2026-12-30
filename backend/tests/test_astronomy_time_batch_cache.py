from datetime import datetime, timedelta, timezone
from unittest.mock import Mock

import pytest

from src.model.astronomy import (
    CelestialBody,
    Observer,
)

from src.service.astronomy_service import (
    AstronomyService,
)


START = datetime(
    2026, 12, 29, 7, 0,
    tzinfo=timezone.utc,
)

OBSERVER = Observer(
    latitude=35.45,
    longitude=139.635,
    ellipsoid_height_m=20.0,
)


@pytest.fixture
def service():

    repository = Mock()
    repository.is_loaded = True
    repository.ephemeris = object()
    repository.timescale = object()

    service = AstronomyService(repository)

    calculator = service.position_calculator

    def calculate_many(body, observer, datetimes):

        return [
            (body, observer, instant)
            for instant in datetimes
        ]

    calculator.calculate_many = Mock(
        side_effect=calculate_many
    )

    return service


def times(count, offset=0):

    return [
        START + timedelta(minutes=i + offset)
        for i in range(count)
    ]


def get_positions(service, datetimes, **overrides):

    parameters = {
        "body": CelestialBody.SUN,
        "observer": OBSERVER,
        "datetimes": datetimes,
    }

    parameters.update(overrides)

    return service.get_positions(**parameters)


def test_cold_batch(service):

    result = get_positions(service, times(180))

    assert len(result) == 180

    calculator = service.position_calculator

    assert calculator.calculate_many.call_count == 1

    info = service.position_cache_info()

    assert info.misses == 180
    assert info.current_size == 180


def test_repeated_batch(service):

    first = get_positions(service, times(180))
    second = get_positions(service, times(180))

    assert first == second

    assert (
        service.position_calculator
        .calculate_many.call_count == 1
    )

    assert service.position_cache_info().hits == 180


def test_partial_overlap(service):

    get_positions(service, times(180))

    result = get_positions(
        service,
        times(180, offset=60),
    )

    assert len(result) == 180

    calculated_times = (
        service.position_calculator
        .calculate_many.call_args.kwargs["datetimes"]
    )

    assert calculated_times == times(60, offset=180)

    info = service.position_cache_info()

    assert info.hits == 120
    assert info.misses == 240
    assert info.current_size == 240


def test_duplicate_times(service):

    result = get_positions(
        service,
        [START, START, START],
    )

    assert len(result) == 3
    assert result[0] == result[1] == result[2]

    assert (
        service.position_cache_info().current_size
        == 1
    )


def test_preserve_order(service):

    datetimes = [
        START + timedelta(minutes=5),
        START,
        START + timedelta(minutes=2),
        START,
    ]

    result = get_positions(service, datetimes)

    assert [item[2] for item in result] == datetimes


def test_timezone_equivalence(service):

    jst = timezone(timedelta(hours=9))

    first = get_positions(service, [START])

    second = get_positions(
        service,
        [START.astimezone(jst)],
    )

    assert first == second

    assert service.position_cache_info().hits == 1


def test_body_separation(service):

    get_positions(service, [START])

    get_positions(
        service,
        [START],
        body=CelestialBody.MOON,
    )

    assert service.position_cache_info().misses == 2


def test_observer_separation(service):

    get_positions(service, [START])

    get_positions(
        service,
        [START],
        observer=Observer(
            latitude=35.45,
            longitude=139.635,
            ellipsoid_height_m=21.0,
        ),
    )

    assert service.position_cache_info().misses == 2


def test_scalar_cache_separation(service):

    service.position_calculator.calculate = Mock(
        return_value=object()
    )

    scalar = service.get_position(
        body=CelestialBody.SUN,
        observer=OBSERVER,
        datetime_value=START,
    )

    batch = get_positions(service, [START])

    assert scalar is not batch[0]
    assert service.position_cache_info().misses == 2


def test_cache_clear(service):

    get_positions(service, times(10))

    service.clear_position_cache()

    assert service.position_cache_info().current_size == 0

    get_positions(service, times(10))

    assert (
        service.position_calculator
        .calculate_many.call_count == 2
    )


@pytest.mark.parametrize(
    "attribute",
    ["ephemeris", "timescale"],
)
def test_repository_generation_change(
    service,
    attribute,
):

    get_positions(service, times(10))

    setattr(service.repository, attribute, object())

    get_positions(service, times(10))

    assert (
        service.position_calculator
        .calculate_many.call_count == 2
    )

    assert service.position_cache_info().current_size == 10


def test_invalid_observer(service):

    get_positions(service, [START])

    with pytest.raises(ValueError):

        get_positions(
            service,
            [START],
            observer=Observer(
                latitude=91.0,
                longitude=139.635,
            ),
        )


def test_naive_datetime(service):

    with pytest.raises(ValueError):

        get_positions(
            service,
            [START.replace(tzinfo=None)],
        )


def test_batch_limit(service):

    with pytest.raises(ValueError):

        get_positions(service, times(10001))


def test_empty_batch(service):

    assert get_positions(service, []) == []

    assert service.position_cache_info().current_size == 0


def test_result_count_mismatch(service):

    service.position_calculator.calculate_many.side_effect = None

    service.position_calculator.calculate_many.return_value = []

    with pytest.raises(
        RuntimeError,
        match="result count mismatch",
    ):

        get_positions(service, times(5))

    assert service.position_cache_info().current_size == 0


def test_unavailable_repository(service):

    get_positions(service, [START])

    service.repository.is_loaded = False

    with pytest.raises(RuntimeError):

        get_positions(service, [START])
