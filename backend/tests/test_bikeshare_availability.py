from dataclasses import replace
from datetime import datetime, timedelta, timezone

import pytest

from src.algorithm.bikeshare.availability import (
    calculate_freshness,
    evaluate_availability,
)
from src.model.bikeshare import (
    BikeShareProvider,
    DataFreshness,
    FeedMetadata,
    StationInformation,
    StationSnapshot,
    StationStatus,
)


NOW = datetime(
    2026, 12, 30, 12, 0,
    tzinfo=timezone.utc,
)

PROVIDER = BikeShareProvider.HELLO_CYCLING


def make_snapshot(age=60, **overrides):

    reported_at = NOW - timedelta(seconds=age)

    metadata = FeedMetadata(
        provider=PROVIDER,
        version="2.3",
        ttl_seconds=60,
        fetched_at_utc=NOW,
        feed_updated_at_utc=reported_at,
    )

    information = StationInformation(
        provider=PROVIDER,
        station_id="123",
        name="Test Station",
        latitude=35.45,
        longitude=139.63,
        capacity=10,
    )

    status = StationStatus(
        provider=PROVIDER,
        station_id="123",
        num_bikes_available=3,
        num_docks_available=7,
        is_installed=True,
        is_renting=True,
        is_returning=True,
        station_reported_at_utc=reported_at,
    )

    status = replace(status, **overrides)

    return StationSnapshot(
        information=information,
        status=status,
        information_metadata=metadata,
        status_metadata=metadata,
    )


@pytest.mark.parametrize(
    "age,expected",
    [
        (0, DataFreshness.FRESH),
        (1, DataFreshness.FRESH),
        (179.999, DataFreshness.FRESH),
        (180, DataFreshness.FRESH),
        (180.001, DataFreshness.STALE),
        (300, DataFreshness.STALE),
        (600, DataFreshness.STALE),
        (600.001, DataFreshness.EXPIRED),
        (3600, DataFreshness.EXPIRED),
    ],
)
def test_freshness_boundaries(age, expected):

    timestamp = NOW - timedelta(seconds=age)

    freshness, actual_age = calculate_freshness(
        timestamp,
        timestamp,
        NOW,
    )

    assert freshness == expected
    assert actual_age == pytest.approx(age)


@pytest.mark.parametrize(
    "feed_age,station_age,expected_age",
    [
        (60, 120, 120),
        (120, 60, 120),
        (0, 180, 180),
        (600, 10, 600),
    ],
)
def test_older_timestamp_is_used(
    feed_age,
    station_age,
    expected_age,
):

    _, age = calculate_freshness(
        NOW - timedelta(seconds=feed_age),
        NOW - timedelta(seconds=station_age),
        NOW,
    )

    assert age == expected_age


@pytest.mark.parametrize(
    "feed_time,station_time",
    [
        (None, NOW),
        (NOW, None),
        (None, None),
        (NOW + timedelta(seconds=1), NOW),
        (NOW, NOW + timedelta(seconds=1)),
        (NOW.replace(tzinfo=None), NOW),
        (NOW, NOW.replace(tzinfo=None)),
    ],
)
def test_unknown_freshness(feed_time, station_time):

    assert calculate_freshness(
        feed_time,
        station_time,
        NOW,
    ) == (DataFreshness.UNKNOWN, None)


def test_timezone_conversion():

    jst = timezone(timedelta(hours=9))

    timestamp = (
        NOW - timedelta(seconds=60)
    ).astimezone(jst)

    freshness, age = calculate_freshness(
        timestamp,
        timestamp,
        NOW,
    )

    assert freshness == DataFreshness.FRESH
    assert age == 60


def test_naive_now_is_rejected():

    with pytest.raises(ValueError):
        calculate_freshness(
            NOW,
            NOW,
            NOW.replace(tzinfo=None),
        )


def test_fresh_station_is_available():

    result = evaluate_availability(
        make_snapshot(),
        NOW,
    )

    assert result.freshness == DataFreshness.FRESH
    assert result.rentable is True
    assert result.returnable is True
    assert result.availability_guaranteed is False


@pytest.mark.parametrize(
    "age",
    [181, 600, 601, 3600],
)
def test_old_data_is_not_current_availability(age):

    result = evaluate_availability(
        make_snapshot(age=age),
        NOW,
    )

    assert result.rentable is None
    assert result.returnable is None


@pytest.mark.parametrize(
    "field,value,rentable,returnable",
    [
        ("is_installed", False, False, False),
        ("is_installed", None, None, None),
        ("is_renting", False, False, True),
        ("is_renting", None, None, True),
        ("is_returning", False, True, False),
        ("is_returning", None, True, None),
        ("num_bikes_available", 0, False, True),
        ("num_bikes_available", None, None, True),
        ("num_bikes_available", -1, None, True),
        ("num_docks_available", 0, True, False),
        ("num_docks_available", None, True, None),
        ("num_docks_available", -1, True, None),
        ("num_docks_available", True, True, None),
    ],
)
def test_availability_fields(
    field,
    value,
    rentable,
    returnable,
):

    snapshot = make_snapshot(**{field: value})

    result = evaluate_availability(snapshot, NOW)

    assert result.rentable is rentable
    assert result.returnable is returnable


def test_known_restriction_takes_priority():

    snapshot = make_snapshot(
        is_installed=False,
        num_bikes_available=None,
        num_docks_available=None,
    )

    result = evaluate_availability(snapshot, NOW)

    assert result.rentable is False
    assert result.returnable is False


def test_zero_count_with_unknown_flag():

    snapshot = make_snapshot(
        is_renting=None,
        num_bikes_available=0,
    )

    result = evaluate_availability(snapshot, NOW)

    assert result.rentable is False


def test_stale_restriction_is_not_current():

    snapshot = make_snapshot(
        age=300,
        is_installed=False,
    )

    result = evaluate_availability(snapshot, NOW)

    assert result.rentable is None
    assert result.returnable is None


@pytest.mark.parametrize(
    "field",
    ["status", "status_metadata"],
)
def test_missing_status_data(field):

    snapshot = replace(
        make_snapshot(),
        **{field: None},
    )

    result = evaluate_availability(snapshot, NOW)

    assert result.freshness == DataFreshness.UNKNOWN
    assert result.data_age_seconds is None
    assert result.rentable is None
    assert result.returnable is None


def test_missing_reported_time():

    snapshot = make_snapshot(
        station_reported_at_utc=None,
    )

    result = evaluate_availability(snapshot, NOW)

    assert result.freshness == DataFreshness.UNKNOWN
    assert result.rentable is None
    assert result.returnable is None


def test_future_reported_time():

    snapshot = make_snapshot(
        station_reported_at_utc=(
            NOW + timedelta(seconds=1)
        ),
    )

    result = evaluate_availability(snapshot, NOW)

    assert result.freshness == DataFreshness.UNKNOWN
    assert result.rentable is None
    assert result.returnable is None


def test_fetched_at_does_not_make_old_data_fresh():

    snapshot = make_snapshot(age=900)

    assert snapshot.status_metadata.fetched_at_utc == NOW

    result = evaluate_availability(snapshot, NOW)

    assert result.freshness == DataFreshness.EXPIRED
    assert result.data_age_seconds == 900
    assert result.rentable is None
