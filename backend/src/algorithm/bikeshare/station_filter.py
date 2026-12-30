"""Availability filtering for nearby bikeshare stations."""

from numbers import Integral
from typing import Iterable

from src.model.bikeshare import (
    NearbyStation,
    StationAvailability,
    StationPurpose,
)


MAX_RESULTS = 100
DEFAULT_LIMIT = 20


def validate_limit(limit: int) -> None:

    if (
        isinstance(limit, bool)
        or not isinstance(limit, Integral)
        or not 1 <= limit <= MAX_RESULTS
    ):
        raise ValueError("Invalid result limit")


def matches_purpose(
    availability: StationAvailability,
    purpose: StationPurpose,
) -> bool:

    purpose = StationPurpose(purpose)

    if purpose == StationPurpose.ALL:
        return True

    if purpose == StationPurpose.RENT:
        return availability.rentable is True

    if purpose == StationPurpose.RETURN:
        return availability.returnable is True

    raise ValueError("Unsupported station purpose")


def filter_nearby_stations(
    stations: Iterable[NearbyStation],
    *,
    purpose: StationPurpose = StationPurpose.ALL,
    limit: int = DEFAULT_LIMIT,
) -> tuple[NearbyStation, ...]:

    purpose = StationPurpose(purpose)

    validate_limit(limit)

    results = [
        station
        for station in stations
        if matches_purpose(
            station.availability,
            purpose,
        )
    ]

    results.sort(
        key=lambda station: (
            station.distance_m,
            station.station.station_key,
        )
    )

    return tuple(results[:limit])
