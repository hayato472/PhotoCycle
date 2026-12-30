from datetime import datetime, timezone

import pytest

from src.algorithm.bikeshare.station_filter import (
    filter_nearby_stations,
    matches_purpose,
    validate_limit,
)
from src.model.bikeshare import (
    BikeShareProvider,
    DataFreshness,
    FeedMetadata,
    NearbyStation,
    StationAvailability,
    StationInformation,
    StationPurpose,
    StationSnapshot,
)


HELLO = BikeShareProvider.HELLO_CYCLING
DOCOMO = BikeShareProvider.DOCOMO

NOW = datetime(
    2026, 12, 30, 12, 0,
    tzinfo=timezone.utc,
)


def make_availability(
    rentable=True,
    returnable=True,
    freshness=DataFreshness.FRESH,
):

    return StationAvailability(
        freshness=freshness,
        data_age_seconds=30,
        rentable=rentable,
        returnable=returnable,
    )


def make_station(
    station_id,
    distance_m,
    rentable=True,
    returnable=True,
    provider=HELLO,
    freshness=DataFreshness.FRESH,
):

    information = StationInformation(
        provider=provider,
        station_id=str(station_id),
        name=f"Station {station_id}",
        latitude=35.45,
        longitude=139.63,
        capacity=10,
    )

    metadata = FeedMetadata(
        provider=provider,
        version="2.3",
        ttl_seconds=60,
        fetched_at_utc=NOW,
        feed_updated_at_utc=NOW,
    )

    snapshot = StationSnapshot(
        information=information,
        status=None,
        information_metadata=metadata,
        status_metadata=None,
    )

    return NearbyStation(
        station=snapshot,
        availability=make_availability(
            rentable=rentable,
            returnable=returnable,
            freshness=freshness,
        ),
        distance_m=distance_m,
    )


@pytest.mark.parametrize(
    "limit",
    [1, 20, 50, 100],
)
def test_valid_limit(limit):

    validate_limit(limit)


@pytest.mark.parametrize(
    "limit",
    [
        0,
        -1,
        101,
        True,
        False,
        None,
        "20",
        20.0,
        float("nan"),
        float("inf"),
    ],
)
def test_invalid_limit(limit):

    with pytest.raises(ValueError):
        validate_limit(limit)


@pytest.mark.parametrize(
    "rentable",
    [True, False, None],
)
@pytest.mark.parametrize(
    "returnable",
    [True, False, None],
)
def test_purpose_combinations(
    rentable,
    returnable,
):

    availability = make_availability(
        rentable=rentable,
        returnable=returnable,
    )

    assert matches_purpose(
        availability,
        StationPurpose.ALL,
    ) is True

    assert matches_purpose(
        availability,
        StationPurpose.RENT,
    ) is (rentable is True)

    assert matches_purpose(
        availability,
        StationPurpose.RETURN,
    ) is (returnable is True)


@pytest.mark.parametrize(
    "freshness",
    [
        DataFreshness.STALE,
        DataFreshness.EXPIRED,
        DataFreshness.UNKNOWN,
    ],
)
def test_unknown_availability(freshness):

    availability = make_availability(
        rentable=None,
        returnable=None,
        freshness=freshness,
    )

    assert matches_purpose(
        availability,
        StationPurpose.ALL,
    )

    assert not matches_purpose(
        availability,
        StationPurpose.RENT,
    )

    assert not matches_purpose(
        availability,
        StationPurpose.RETURN,
    )


def test_empty_results():

    assert filter_nearby_stations([]) == ()


def test_distance_sorting():

    stations = [
        make_station("3", 300),
        make_station("1", 100),
        make_station("2", 200),
    ]

    results = filter_nearby_stations(stations)

    assert [
        result.station.information.station_id
        for result in results
    ] == ["1", "2", "3"]


def test_equal_distance_sorting():

    stations = [
        make_station("c", 100),
        make_station("a", 100),
        make_station("b", 100),
    ]

    results = filter_nearby_stations(stations)

    assert [
        result.station.information.station_id
        for result in results
    ] == ["a", "b", "c"]


def test_filter_before_limit():

    stations = [
        make_station(
            index,
            index * 10,
            rentable=False,
        )
        for index in range(1, 11)
    ]

    stations.append(
        make_station(
            "available",
            110,
            rentable=True,
        )
    )

    results = filter_nearby_stations(
        stations,
        purpose=StationPurpose.RENT,
        limit=1,
    )

    assert len(results) == 1

    assert (
        results[0].station.information.station_id
        == "available"
    )


def test_return_filter():

    stations = [
        make_station(
            "unavailable",
            10,
            returnable=False,
        ),
        make_station(
            "unknown",
            20,
            returnable=None,
        ),
        make_station(
            "available",
            30,
            returnable=True,
        ),
    ]

    results = filter_nearby_stations(
        stations,
        purpose=StationPurpose.RETURN,
    )

    assert len(results) == 1

    assert (
        results[0].station.information.station_id
        == "available"
    )


def test_all_includes_unknown():

    stations = [
        make_station(
            "unknown",
            100,
            rentable=None,
            returnable=None,
            freshness=DataFreshness.UNKNOWN,
        )
    ]

    results = filter_nearby_stations(
        stations,
        purpose=StationPurpose.ALL,
    )

    assert len(results) == 1


def test_multiple_providers():

    stations = [
        make_station(
            "1",
            100,
            provider=HELLO,
        ),
        make_station(
            "1",
            100,
            provider=DOCOMO,
        ),
    ]

    results = filter_nearby_stations(stations)

    assert len(results) == 2

    assert [
        result.station.station_key
        for result in results
    ] == [
        "docomo-cycle:1",
        "hellocycling:1",
    ]


def test_default_limit():

    stations = [
        make_station(index, index)
        for index in range(50)
    ]

    results = filter_nearby_stations(stations)

    assert len(results) == 20


def test_maximum_limit():

    stations = [
        make_station(index, index)
        for index in range(150)
    ]

    results = filter_nearby_stations(
        stations,
        limit=100,
    )

    assert len(results) == 100


def test_invalid_purpose():

    with pytest.raises(ValueError):

        filter_nearby_stations(
            [],
            purpose="invalid",
        )


def test_invalid_limit_with_empty_input():

    with pytest.raises(ValueError):

        filter_nearby_stations(
            [],
            limit=0,
        )


def test_input_is_not_modified():

    stations = [
        make_station("2", 200),
        make_station("1", 100),
    ]

    original = stations.copy()

    filter_nearby_stations(stations)

    assert stations == original
