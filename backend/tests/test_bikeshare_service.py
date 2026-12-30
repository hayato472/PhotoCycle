from datetime import datetime, timedelta, timezone

import pytest

from src.client.gbfs_client import GBFSProviderError
from src.model.bikeshare import (
    BikeShareProvider,
    DataFreshness,
    FeedMetadata,
    GBFSFeed,
    StationInformation,
    StationStatus,
)
from src.repository.bikeshare_feed_cache import (
    FeedCacheState,
)
from src.repository.bikeshare_repository import (
    BikeShareRepository,
)
from src.service.bikeshare_service import (
    BikeShareService,
    BikeShareUnavailableError,
)


HELLO = BikeShareProvider.HELLO_CYCLING
DOCOMO = BikeShareProvider.DOCOMO

NOW = datetime(
    2026, 12, 30, 12, 0,
    tzinfo=timezone.utc,
)

LAT = 35.45
LON = 139.63


class FakeClock:

    def __init__(self):
        self.seconds = 0.0

    def __call__(self):
        return self.seconds

    def advance(self, seconds):
        self.seconds += seconds

    def now(self):
        return NOW + timedelta(
            seconds=self.seconds,
        )


class FakeClient:

    def __init__(self, clock):

        self.clock = clock
        self.information = {}
        self.status = {}

        self.fail_information = set()
        self.fail_status = set()

        self.information_calls = {
            provider: 0
            for provider in BikeShareProvider
        }

        self.status_calls = {
            provider: 0
            for provider in BikeShareProvider
        }

    def fetch_station_information(self, provider):

        self.information_calls[provider] += 1

        if provider in self.fail_information:
            raise GBFSProviderError(
                "Information fetch failed"
            )

        return GBFSFeed(
            metadata=FeedMetadata(
                provider=provider,
                version="2.3",
                ttl_seconds=1800,
                fetched_at_utc=self.clock.now(),
                feed_updated_at_utc=self.clock.now(),
            ),
            stations=tuple(
                self.information.get(provider, ())
            ),
        )

    def fetch_station_status(self, provider):

        self.status_calls[provider] += 1

        if provider in self.fail_status:
            raise GBFSProviderError(
                "Status fetch failed"
            )

        return GBFSFeed(
            metadata=FeedMetadata(
                provider=provider,
                version="2.3",
                ttl_seconds=60,
                fetched_at_utc=self.clock.now(),
                feed_updated_at_utc=self.clock.now(),
            ),
            stations=tuple(
                self.status.get(provider, ())
            ),
        )


def add_station(
    client,
    provider,
    station_id,
    latitude=LAT,
    longitude=LON,
    bikes=3,
    docks=5,
    installed=True,
    renting=True,
    returning=True,
    age_seconds=0,
    include_status=True,
):

    information = StationInformation(
        provider=provider,
        station_id=station_id,
        name=f"Station {station_id}",
        latitude=latitude,
        longitude=longitude,
        capacity=10,
    )

    client.information.setdefault(
        provider, [],
    ).append(information)

    if not include_status:
        return

    status = StationStatus(
        provider=provider,
        station_id=station_id,
        num_bikes_available=bikes,
        num_docks_available=docks,
        is_installed=installed,
        is_renting=renting,
        is_returning=returning,
        station_reported_at_utc=(
            client.clock.now()
            - timedelta(seconds=age_seconds)
        ),
    )

    client.status.setdefault(
        provider, [],
    ).append(status)


@pytest.fixture
def environment():

    clock = FakeClock()
    client = FakeClient(clock)

    repository = BikeShareRepository(
        client=client,
        clock=clock,
    )

    service = BikeShareService(
        repository=repository,
        now=clock.now,
    )

    return clock, client, service


def test_get_providers(environment):

    _, _, service = environment

    assert set(service.get_providers()) == {
        HELLO, DOCOMO,
    }


def test_status_does_not_fetch(environment):

    _, client, service = environment

    states = service.get_status()

    assert len(states) == 2

    assert all(
        state.information_state == FeedCacheState.EMPTY
        for state in states
    )

    assert sum(
        client.information_calls.values()
    ) == 0

    assert sum(
        client.status_calls.values()
    ) == 0


def test_search_both_providers(environment):

    _, client, service = environment

    add_station(client, HELLO, "1")
    add_station(client, DOCOMO, "1")

    result = service.search_nearby(LAT, LON)

    assert result.count == 2
    assert not result.partial
    assert not result.availability_guaranteed

    assert [
        item.station.station_key
        for item in result.stations
    ] == [
        "docomo-cycle:1",
        "hellocycling:1",
    ]


def test_provider_filter(environment):

    _, client, service = environment

    add_station(client, HELLO, "1")
    add_station(client, DOCOMO, "1")

    result = service.search_nearby(
        LAT, LON,
        provider=HELLO,
    )

    assert result.count == 1
    assert len(result.providers) == 1
    assert client.information_calls[DOCOMO] == 0
    assert client.status_calls[DOCOMO] == 0


def test_radius_filter(environment):

    _, client, service = environment

    add_station(client, HELLO, "near")

    add_station(
        client, HELLO, "far",
        latitude=LAT + 0.1,
    )

    result = service.search_nearby(
        LAT, LON,
        radius_m=500,
    )

    assert result.count == 1

    assert (
        result.stations[0].station.information.station_id
        == "near"
    )


def test_rent_filter_before_limit(environment):

    _, client, service = environment

    add_station(
        client, HELLO, "empty",
        bikes=0,
    )

    add_station(
        client, DOCOMO, "available",
        latitude=LAT + 0.001,
        bikes=2,
    )

    result = service.search_nearby(
        LAT, LON,
        purpose="rent",
        limit=1,
    )

    assert result.count == 1

    assert (
        result.stations[0].station.information.station_id
        == "available"
    )


def test_return_filter(environment):

    _, client, service = environment

    add_station(
        client, HELLO, "full",
        docks=0,
    )

    add_station(
        client, DOCOMO, "available",
        docks=2,
    )

    result = service.search_nearby(
        LAT, LON,
        purpose="return",
    )

    assert result.count == 1

    assert (
        result.stations[0].station.information.station_id
        == "available"
    )


def test_missing_station_status(environment):

    _, client, service = environment

    add_station(
        client, HELLO, "unknown",
        include_status=False,
    )

    result = service.search_nearby(LAT, LON)

    assert result.count == 1
    assert result.partial

    availability = result.stations[0].availability

    assert availability.freshness == DataFreshness.UNKNOWN
    assert availability.rentable is None

    rent_result = service.search_nearby(
        LAT, LON,
        purpose="rent",
    )

    assert rent_result.count == 0


@pytest.mark.parametrize(
    "age,expected",
    [
        (180, DataFreshness.FRESH),
        (181, DataFreshness.STALE),
        (601, DataFreshness.EXPIRED),
    ],
)
def test_freshness(environment, age, expected):

    _, client, service = environment

    add_station(
        client, HELLO, "1",
        age_seconds=age,
    )

    result = service.search_nearby(LAT, LON)

    assert (
        result.stations[0].availability.freshness
        == expected
    )


def test_partial_provider_failure(environment):

    _, client, service = environment

    add_station(client, HELLO, "1")

    client.fail_information.add(DOCOMO)
    client.fail_status.add(DOCOMO)

    result = service.search_nearby(LAT, LON)

    assert result.count == 1
    assert result.partial

    states = {
        state.provider: state
        for state in result.providers
    }

    assert not states[DOCOMO].has_information

    assert (
        states[DOCOMO].information_state
        == FeedCacheState.UNAVAILABLE
    )


def test_status_feed_failure(environment):

    _, client, service = environment

    add_station(client, HELLO, "1")

    client.fail_status.add(HELLO)

    result = service.search_nearby(
        LAT, LON,
        provider=HELLO,
    )

    assert result.count == 1
    assert result.partial

    assert (
        result.stations[0].availability.rentable
        is None
    )


def test_all_providers_unavailable(environment):

    _, client, service = environment

    client.fail_information.update(
        BikeShareProvider,
    )

    with pytest.raises(BikeShareUnavailableError):

        service.search_nearby(LAT, LON)


def test_selected_provider_unavailable(environment):

    _, client, service = environment

    client.fail_information.add(HELLO)

    with pytest.raises(BikeShareUnavailableError):

        service.search_nearby(
            LAT, LON,
            provider=HELLO,
        )


def test_empty_search_is_successful(environment):

    _, _, service = environment

    result = service.search_nearby(LAT, LON)

    assert result.count == 0
    assert not result.partial


def test_cached_search_reuses_index(environment):

    _, client, service = environment

    add_station(client, HELLO, "1")

    for _ in range(5):

        result = service.search_nearby(
            LAT, LON,
            provider=HELLO,
        )

        assert result.count == 1

    stats = service.spatial_cache.stats(HELLO)

    assert stats.index_builds == 1
    assert stats.cache_hits == 4

    assert client.information_calls[HELLO] == 1
    assert client.status_calls[HELLO] == 1


def test_status_refresh_reuses_index(environment):

    clock, client, service = environment

    add_station(client, HELLO, "1")

    service.search_nearby(
        LAT, LON,
        provider=HELLO,
    )

    clock.advance(61)

    result = service.search_nearby(
        LAT, LON,
        provider=HELLO,
    )

    assert result.count == 1

    assert client.information_calls[HELLO] == 1
    assert client.status_calls[HELLO] == 2

    assert (
        service.spatial_cache.stats(HELLO).index_builds
        == 1
    )


def test_information_refresh_rebuilds_index(environment):

    clock, client, service = environment

    add_station(client, HELLO, "1")

    service.search_nearby(
        LAT, LON,
        provider=HELLO,
    )

    clock.advance(1801)

    add_station(client, HELLO, "2")

    result = service.search_nearby(
        LAT, LON,
        provider=HELLO,
    )

    assert result.count == 2

    assert (
        service.spatial_cache.stats(HELLO).index_builds
        == 2
    )


def test_outage_with_expired_status(environment):

    clock, client, service = environment

    add_station(client, HELLO, "1")

    service.search_nearby(
        LAT, LON,
        provider=HELLO,
    )

    clock.advance(601)

    client.fail_status.add(HELLO)

    result = service.search_nearby(
        LAT, LON,
        provider=HELLO,
    )

    assert result.count == 1
    assert result.partial

    availability = result.stations[0].availability

    assert availability.freshness == DataFreshness.EXPIRED
    assert availability.rentable is None

    rent_result = service.search_nearby(
        LAT, LON,
        provider=HELLO,
        purpose="rent",
    )

    assert rent_result.count == 0


def test_get_station(environment):

    _, client, service = environment

    add_station(client, HELLO, "1")

    result = service.get_station(HELLO, "1")

    assert result is not None
    assert result.station.station_key == "hellocycling:1"
    assert result.availability.rentable is True


def test_get_station_not_found(environment):

    _, _, service = environment

    assert service.get_station(
        HELLO, "missing",
    ) is None


def test_get_station_unavailable(environment):

    _, client, service = environment

    client.fail_information.add(HELLO)

    with pytest.raises(BikeShareUnavailableError):

        service.get_station(HELLO, "1")


@pytest.mark.parametrize(
    "station_id",
    ["", " ", None, 1, "a" * 129],
)
def test_invalid_station_id(environment, station_id):

    _, client, service = environment

    with pytest.raises(ValueError):

        service.get_station(
            HELLO,
            station_id,
        )

    assert sum(
        client.information_calls.values()
    ) == 0


@pytest.mark.parametrize(
    "overrides",
    [
        {"latitude": 91},
        {"longitude": 181},
        {"radius_m": 0},
        {"radius_m": 10001},
        {"limit": 0},
        {"limit": 101},
        {"purpose": "invalid"},
        {"provider": "invalid"},
    ],
)
def test_invalid_search_without_fetch(
    environment,
    overrides,
):

    _, client, service = environment

    parameters = {
        "latitude": LAT,
        "longitude": LON,
    }

    parameters.update(overrides)

    with pytest.raises(ValueError):

        service.search_nearby(**parameters)

    assert sum(
        client.information_calls.values()
    ) == 0

    assert sum(
        client.status_calls.values()
    ) == 0


def test_status_after_search(environment):

    _, client, service = environment

    add_station(client, HELLO, "1")

    service.search_nearby(
        LAT, LON,
        provider=HELLO,
    )

    states = {
        state.provider: state
        for state in service.get_status()
    }

    assert (
        states[HELLO].information_state
        == FeedCacheState.READY
    )

    assert states[HELLO].matched_count == 1

    assert (
        states[DOCOMO].information_state
        == FeedCacheState.EMPTY
    )

    assert client.information_calls[HELLO] == 1
    assert client.information_calls[DOCOMO] == 0
