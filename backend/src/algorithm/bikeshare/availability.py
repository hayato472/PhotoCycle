"""Evaluate station availability from GBFS data freshness."""

from datetime import datetime, timezone

from src.model.bikeshare import (
    DataFreshness,
    StationAvailability,
    StationSnapshot,
)


FRESH_MAX_AGE_SECONDS = 180
STALE_MAX_AGE_SECONDS = 600


def _normalize_datetime(value: datetime) -> datetime:

    if (
        not isinstance(value, datetime)
        or value.tzinfo is None
        or value.utcoffset() is None
    ):
        raise ValueError(
            "Timezone-aware datetime is required"
        )

    return value.astimezone(timezone.utc)


def calculate_freshness(
    feed_updated_at_utc: datetime | None,
    station_reported_at_utc: datetime | None,
    now: datetime,
) -> tuple[DataFreshness, float | None]:

    now = _normalize_datetime(now)

    if (
        feed_updated_at_utc is None
        or station_reported_at_utc is None
    ):
        return DataFreshness.UNKNOWN, None

    try:
        feed_time = _normalize_datetime(
            feed_updated_at_utc
        )

        station_time = _normalize_datetime(
            station_reported_at_utc
        )

    except ValueError:
        return DataFreshness.UNKNOWN, None

    if feed_time > now or station_time > now:
        return DataFreshness.UNKNOWN, None

    effective_time = min(feed_time, station_time)

    age = (now - effective_time).total_seconds()

    if age <= FRESH_MAX_AGE_SECONDS:
        return DataFreshness.FRESH, age

    if age <= STALE_MAX_AGE_SECONDS:
        return DataFreshness.STALE, age

    return DataFreshness.EXPIRED, age


def _evaluate_operation(
    installed: bool | None,
    enabled: bool | None,
    count: int | None,
) -> bool | None:

    # A definite restriction takes precedence
    # over other unknown fields.
    if installed is False or enabled is False:
        return False

    if type(count) is int and count == 0:
        return False

    if (
        installed is True
        and enabled is True
        and type(count) is int
        and count > 0
    ):
        return True

    return None


def evaluate_availability(
    snapshot: StationSnapshot,
    now: datetime,
) -> StationAvailability:

    now = _normalize_datetime(now)

    status = snapshot.status
    metadata = snapshot.status_metadata

    if status is None or metadata is None:

        return StationAvailability(
            freshness=DataFreshness.UNKNOWN,
            data_age_seconds=None,
            rentable=None,
            returnable=None,
        )

    freshness, age = calculate_freshness(
        feed_updated_at_utc=(
            metadata.feed_updated_at_utc
        ),
        station_reported_at_utc=(
            status.station_reported_at_utc
        ),
        now=now,
    )

    if freshness != DataFreshness.FRESH:

        return StationAvailability(
            freshness=freshness,
            data_age_seconds=age,
            rentable=None,
            returnable=None,
        )

    rentable = _evaluate_operation(
        installed=status.is_installed,
        enabled=status.is_renting,
        count=status.num_bikes_available,
    )

    returnable = _evaluate_operation(
        installed=status.is_installed,
        enabled=status.is_returning,
        count=status.num_docks_available,
    )

    return StationAvailability(
        freshness=freshness,
        data_age_seconds=age,
        rentable=rentable,
        returnable=returnable,
    )
