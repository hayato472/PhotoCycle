
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone

import pytest

from src.config.settings import get_settings
from src.model.astronomy import CelestialBody, Observer
from src.repository.ephemeris_repository import EphemerisRepository
from src.service.astronomy_service import AstronomyService


pytestmark = pytest.mark.integration

JST = timezone(timedelta(hours=9))

INSTANT = datetime(
    2026, 12, 29, 16, 0,
    tzinfo=JST,
)

BODIES = [
    CelestialBody.SUN,
    CelestialBody.MOON,
]


@pytest.fixture(scope="module")
def service():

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
        yield AstronomyService(repository)
    finally:
        repository.close()


def create_observers(count):

    return [
        Observer(
            latitude=35.440 + i * 0.00001,
            longitude=139.620 + (i % 120) * 0.0003,
            ellipsoid_height_m=1.5 + i % 50,
        )
        for i in range(count)
    ]


def assert_angle_equal(actual, expected):

    difference = (
        (actual - expected + 180.0) % 360.0
    ) - 180.0

    assert abs(difference) <= 1e-8


def assert_position_equal(actual, expected):

    assert actual.body == expected.body
    assert actual.observer == expected.observer
    assert actual.datetime_utc == expected.datetime_utc

    assert_angle_equal(
        actual.azimuth_deg,
        expected.azimuth_deg,
    )

    assert actual.altitude_deg == pytest.approx(
        expected.altitude_deg,
        abs=1e-8,
        rel=0,
    )

    assert actual.distance_km == pytest.approx(
        expected.distance_km,
        abs=1e-5,
        rel=0,
    )

    assert actual.angular_diameter_deg == pytest.approx(
        expected.angular_diameter_deg,
        abs=1e-8,
        rel=0,
    )

    if expected.phase_angle_deg is None:
        assert actual.phase_angle_deg is None
    else:
        assert_angle_equal(
            actual.phase_angle_deg,
            expected.phase_angle_deg,
        )

    if expected.illumination_percent is None:
        assert actual.illumination_percent is None
    else:
        assert actual.illumination_percent == pytest.approx(
            expected.illumination_percent,
            abs=1e-8,
            rel=0,
        )

    assert (
        actual.above_geometric_horizon
        == expected.above_geometric_horizon
    )

    assert (
        actual.refraction_applied
        == expected.refraction_applied
    )


@pytest.mark.parametrize("body", BODIES)
@pytest.mark.parametrize("count", [1, 2, 32, 656])
def test_batch_matches_scalar(service, body, count):

    observers = create_observers(count)

    actual = service.get_observer_positions(
        body,
        observers,
        INSTANT,
    )

    assert len(actual) == count

    for observer, result in zip(observers, actual):

        expected = service.position_calculator.calculate(
            body,
            observer,
            INSTANT,
        )

        assert_position_equal(result, expected)


@pytest.mark.parametrize("body", BODIES)
def test_chunk_boundary(service, body):

    service.clear_position_cache()
    observers = create_observers(1025)

    actual = service.get_observer_positions(
        body,
        observers,
        INSTANT,
    )

    assert len(actual) == len(observers)

    for observer, result in zip(observers, actual):

        expected = service.position_calculator.calculate(
            body,
            observer,
            INSTANT,
        )

        assert_position_equal(result, expected)


@pytest.mark.parametrize("body", BODIES)
@pytest.mark.parametrize("hour", [0, 6, 12, 18])
def test_different_times(service, body, hour):

    instant = datetime(
        2027, 1, 1, hour,
        tzinfo=JST,
    )

    observers = create_observers(16)

    actual = service.get_observer_positions(
        body,
        observers,
        instant,
    )

    for observer, result in zip(observers, actual):

        expected = service.position_calculator.calculate(
            body,
            observer,
            instant,
        )

        assert_position_equal(result, expected)


@pytest.mark.parametrize("body", BODIES)
def test_duplicate_observers(service, body):

    a, b = create_observers(2)

    observers = [a, b, a, b]

    results = service.get_observer_positions(
        body,
        observers,
        INSTANT,
    )

    assert len(results) == 4

    assert results[0] == results[2]
    assert results[1] == results[3]

    assert [r.observer for r in results] == observers


@pytest.mark.parametrize("body", BODIES)
def test_timezone_conversion(service, body):

    observers = create_observers(8)

    local = service.get_observer_positions(
        body,
        observers,
        INSTANT,
    )

    utc = service.get_observer_positions(
        body,
        observers,
        INSTANT.astimezone(timezone.utc),
    )

    assert local == utc


def test_empty_batch(service):

    assert service.get_observer_positions(
        CelestialBody.SUN,
        [],
        INSTANT,
    ) == []


@pytest.mark.parametrize(
    "observer",
    [
        Observer(91.0, 139.0),
        Observer(35.0, 181.0),
        Observer(float("nan"), 139.0),
        Observer(35.0, 139.0, float("inf")),
    ],
)
def test_invalid_observer(service, observer):

    with pytest.raises(ValueError):

        service.get_observer_positions(
            CelestialBody.SUN,
            [create_observers(1)[0], observer],
            INSTANT,
        )


def test_naive_datetime(service):

    with pytest.raises(ValueError):

        service.get_observer_positions(
            CelestialBody.SUN,
            create_observers(2),
            datetime(2027, 1, 1),
        )


def test_outside_coverage(service):

    with pytest.raises(
        ValueError,
        match="outside safe ephemeris coverage",
    ):

        service.get_observer_positions(
            CelestialBody.SUN,
            create_observers(2),
            datetime(
                2200, 1, 1,
                tzinfo=timezone.utc,
            ),
        )


def test_batch_limit(service):

    with pytest.raises(
        ValueError,
        match="10000 observers",
    ):

        service.get_observer_positions(
            CelestialBody.SUN,
            create_observers(10001),
            INSTANT,
        )


@pytest.mark.parametrize("body", BODIES)
def test_concurrent_batches(service, body):

    tasks = [
        (
            create_observers(16 + index),
            INSTANT + timedelta(minutes=index * 10),
        )
        for index in range(8)
    ]

    def calculate(task):

        observers, instant = task

        return service.get_observer_positions(
            body,
            observers,
            instant,
        )

    expected = [
        [service.position_calculator.calculate(body, obs, dt) for obs in group]
        for group, dt in tasks
    ]

    with ThreadPoolExecutor(max_workers=4) as pool:

        actual = list(
            pool.map(calculate, tasks)
        )

    for actual_batch, expected_batch in zip(
        actual, expected
    ):

        assert len(actual_batch) == len(expected_batch)

        for a, b in zip(actual_batch, expected_batch):

            assert_position_equal(a, b)


def test_partial_cache_and_key_precision(service):
    service.clear_position_cache()
    sun, moon = BODIES
    a, b = create_observers(2)
    batch = service.get_observer_positions
    first = batch(sun, [a], INSTANT)[0]
    second = batch(sun, [b, a, b], INSTANT.astimezone(timezone.utc))
    assert second[0] == second[2]
    assert second[1] == first
    assert service.position_cache_info().hits == 1
    assert service.position_cache_info().misses == 2
    batch(moon, [a], INSTANT)
    batch(sun, [a], INSTANT + timedelta(microseconds=1))
    batch(sun, [Observer(a.latitude, a.longitude, a.ellipsoid_height_m + 1e-9)], INSTANT)
    service.get_position(sun, a, INSTANT)
    assert service.position_cache_info().misses == 6
