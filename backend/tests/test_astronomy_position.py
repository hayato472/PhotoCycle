from datetime import (
    datetime,
    timedelta,
    timezone,
)

import pytest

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


JST = timezone(timedelta(hours=9))

OBSERVER = Observer(
    latitude=35.4549,
    longitude=139.6314,
    ellipsoid_height_m=10.0,
)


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
        yield CelestialPositionCalculator(
            repository
        )
    finally:
        repository.close()


@pytest.mark.integration
def test_sun_position(calculator):

    result = calculator.calculate(
        CelestialBody.SUN,
        OBSERVER,
        datetime(2027, 1, 1, 12, 0, tzinfo=JST),
    )

    print(result)

    assert result.azimuth_deg == pytest.approx(
        184.115,
        abs=0.05,
    )

    assert result.altitude_deg == pytest.approx(
        31.405,
        abs=0.05,
    )

    assert result.phase_angle_deg is None
    assert result.illumination_percent is None
    assert result.above_geometric_horizon is True


@pytest.mark.integration
def test_moon_position(calculator):

    result = calculator.calculate(
        CelestialBody.MOON,
        OBSERVER,
        datetime(2027, 1, 1, 6, 0, tzinfo=JST),
    )

    print(result)

    assert result.azimuth_deg == pytest.approx(
        173.98835350,
        abs=0.05,
    )

    assert result.altitude_deg == pytest.approx(
        40.46521664,
        abs=0.05,
    )

    assert result.distance_km == pytest.approx(
        386651.935,
        abs=1.0,
    )

    assert result.angular_diameter_deg == pytest.approx(
        0.51491284,
        abs=0.0001,
    )

    assert result.phase_angle_deg == pytest.approx(
        282.83702208,
        abs=0.05,
    )

    assert result.illumination_percent == pytest.approx(
        38.792757,
        abs=0.2,
    )


@pytest.mark.integration
@pytest.mark.parametrize(
    "body",
    [CelestialBody.SUN, CelestialBody.MOON],
)
def test_batch_consistency(calculator, body):

    start = datetime(
        2027, 1, 1, tzinfo=JST
    )

    datetimes = [
        start + timedelta(hours=i)
        for i in range(24)
    ]

    batch = calculator.calculate_many(
        body,
        OBSERVER,
        datetimes,
    )

    assert len(batch) == 24

    for datetime_value, actual in zip(
        datetimes,
        batch,
    ):

        expected = calculator.calculate(
            body,
            OBSERVER,
            datetime_value,
        )

        assert actual.azimuth_deg == pytest.approx(
            expected.azimuth_deg,
            abs=1e-8,
        )

        assert actual.altitude_deg == pytest.approx(
            expected.altitude_deg,
            abs=1e-8,
        )

        assert actual.distance_km == pytest.approx(
            expected.distance_km,
            abs=1e-5,
        )


@pytest.mark.integration
def test_timezone_conversion(calculator):

    jst_datetime = datetime(
        2027, 1, 1, 12, tzinfo=JST
    )

    utc_datetime = jst_datetime.astimezone(
        timezone.utc
    )

    a = calculator.calculate(
        CelestialBody.SUN,
        OBSERVER,
        jst_datetime,
    )

    b = calculator.calculate(
        CelestialBody.SUN,
        OBSERVER,
        utc_datetime,
    )

    assert a == b
    assert a.datetime_utc == utc_datetime


@pytest.mark.integration
def test_naive_datetime_rejected(calculator):

    with pytest.raises(ValueError):

        calculator.calculate(
            CelestialBody.SUN,
            OBSERVER,
            datetime(2027, 1, 1, 12),
        )


@pytest.mark.integration
@pytest.mark.parametrize(
    "observer",
    [
        Observer(91.0, 139.0),
        Observer(35.0, 181.0),
        Observer(float("nan"), 139.0),
        Observer(35.0, 139.0, float("inf")),
    ],
)
def test_invalid_observer(calculator, observer):

    with pytest.raises(ValueError):

        calculator.calculate(
            CelestialBody.SUN,
            observer,
            datetime(
                2027, 1, 1,
                tzinfo=timezone.utc,
            ),
        )


@pytest.mark.integration
def test_outside_coverage(calculator):

    with pytest.raises(ValueError):

        calculator.calculate(
            CelestialBody.SUN,
            OBSERVER,
            datetime(
                2200, 1, 1,
                tzinfo=timezone.utc,
            ),
        )


@pytest.mark.integration
def test_empty_batch(calculator):

    assert calculator.calculate_many(
        CelestialBody.SUN,
        OBSERVER,
        [],
    ) == []

@pytest.mark.parametrize("body", [CelestialBody.SUN, CelestialBody.MOON])
def test_same_instant_different_observers(calculator, body):
    instant = datetime(2026, 12, 24, 17, tzinfo=JST)
    other = Observer(latitude=35.46, longitude=139.65, ellipsoid_height_m=50.0)
    fresh = CelestialPositionCalculator(calculator.repository)
    expected = fresh.calculate(body, other, instant)
    calculator.calculate(body, OBSERVER, instant)
    assert calculator.calculate(body, other, instant.astimezone(timezone.utc)) == expected


def test_time_reuse_is_bounded_and_thread_local(calculator):
    from concurrent.futures import ThreadPoolExecutor

    scale = calculator.repository.timescale
    instant = datetime(2026, 12, 24, 8, tzinfo=timezone.utc)
    later = instant + timedelta(microseconds=1)
    times = calculator._skyfield_times
    first = times(scale, [instant])
    assert times(scale, [instant]) is first
    with ThreadPoolExecutor(max_workers=1) as pool:
        assert pool.submit(times, scale, [instant]).result() is not first
    assert len(times(scale, [instant, later])) == 2
    assert times(scale, [instant]) is first
    assert times(scale, [later]) is not first
    assert times(scale, [instant]) is not first
