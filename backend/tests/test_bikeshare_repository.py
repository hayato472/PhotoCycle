from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace
from datetime import datetime, timedelta, timezone
from threading import Barrier, Event
from unittest.mock import Mock

import pytest

from src.algorithm.bikeshare.availability import (
    evaluate_availability,
)
from src.client.gbfs_client import (
    GBFSClient,
    GBFSProviderError,
    GBFSValidationError,
)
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


HELLO = BikeShareProvider.HELLO_CYCLING
DOCOMO = BikeShareProvider.DOCOMO

NOW = datetime(
    2026, 12, 30, 12, 0,
    tzinfo=timezone.utc,
)


class FakeClock:

    def __init__(self):
        self.value = 0.0

    def __call__(self):
        return self.value

    def advance(self, seconds):
        self.value += seconds


def make_metadata(provider, ttl=60):

    return FeedMetadata(
        provider=provider,
        version="2.3",
        ttl_seconds=ttl,
        fetched_at_utc=NOW,
        feed_updated_at_utc=NOW,
    )


def make_information(
    provider,
    ids=("1", "2"),
    ttl=60,
):

    return GBFSFeed(
        metadata=make_metadata(provider, ttl),
        stations=tuple(
            StationInformation(
                provider=provider,
                station_id=station_id,
                name=f"{provider.value}-{station_id}",
                latitude=35.45,
                longitude=139.63,
                capacity=10,
            )
            for station_id in ids
        ),
    )


def make_status(
    provider,
    ids=("1", "2"),
    ttl=60,
    bikes=3,
):

    return GBFSFeed(
        metadata=make_metadata(provider, ttl),
        stations=tuple(
            StationStatus(
                provider=provider,
                station_id=station_id,
                num_bikes_available=bikes,
                num_docks_available=7,
                is_installed=True,
                is_renting=True,
                is_returning=True,
                station_reported_at_utc=NOW,
            )
            for station_id in ids
        ),
    )


@pytest.fixture
def setup_repository():

    clock = FakeClock()

    information = {
        provider: make_information(provider)
        for provider in BikeShareProvider
    }

    status = {
        provider: make_status(provider)
        for provider in BikeShareProvider
    }

    client = Mock(spec=GBFSClient)

    client.fetch_station_information.side_effect = (
        information.__getitem__
    )

    client.fetch_station_status.side_effect = (
        status.__getitem__
    )

    repository = BikeShareRepository(
        client=client,
        clock=clock,
    )

    return (
        repository,
        clock,
        client,
        information,
        status,
    )


def test_initialization_is_lazy(setup_repository):

    repository, _, client, _, _ = setup_repository

    assert repository.providers == (HELLO, DOCOMO)

    snapshots = repository.get_provider_snapshots(
        refresh=False,
    )

    assert len(snapshots) == 2

    for snapshot in snapshots:

        assert snapshot.has_information is False
        assert snapshot.has_status is False
        assert snapshot.station_count == 0

        assert (
            snapshot.information_result.state
            == FeedCacheState.EMPTY
        )

    client.fetch_station_information.assert_not_called()
    client.fetch_station_status.assert_not_called()


@pytest.mark.parametrize("provider", [HELLO, DOCOMO])
def test_provider_snapshot(setup_repository, provider):

    repository, _, client, _, _ = setup_repository

    snapshot = repository.get_provider_snapshot(provider)

    assert snapshot.provider == provider
    assert snapshot.has_information is True
    assert snapshot.has_status is True
    assert snapshot.station_count == 2

    assert snapshot.diagnostics.information_count == 2
    assert snapshot.diagnostics.status_count == 2
    assert snapshot.diagnostics.matched_count == 2
    assert snapshot.diagnostics.information_only_count == 0
    assert snapshot.diagnostics.status_only_count == 0

    client.fetch_station_information.assert_called_once_with(
        provider
    )

    client.fetch_station_status.assert_called_once_with(
        provider
    )


def test_station_lookup(setup_repository):

    repository, _, _, _, _ = setup_repository

    station = repository.get_station(HELLO, "1")

    assert station is not None
    assert station.station_key == "hellocycling:1"
    assert station.information.station_id == "1"
    assert station.status.station_id == "1"

    assert station.information_metadata.provider == HELLO
    assert station.status_metadata.provider == HELLO


def test_unknown_station(setup_repository):

    repository, _, _, _, _ = setup_repository

    assert repository.get_station(
        HELLO,
        "missing",
    ) is None


def test_provider_ids_are_not_mixed(setup_repository):

    repository, _, _, _, _ = setup_repository

    hello = repository.get_station(HELLO, "1")
    docomo = repository.get_station(DOCOMO, "1")

    assert hello.station_key == "hellocycling:1"
    assert docomo.station_key == "docomo-cycle:1"

    assert hello.information.provider == HELLO
    assert docomo.information.provider == DOCOMO

    assert hello.status.provider == HELLO
    assert docomo.status.provider == DOCOMO


def test_get_all_providers(setup_repository):

    repository, _, client, _, _ = setup_repository

    snapshots = repository.get_provider_snapshots()

    assert len(snapshots) == 2

    assert sum(
        snapshot.station_count
        for snapshot in snapshots
    ) == 4

    assert client.fetch_station_information.call_count == 2
    assert client.fetch_station_status.call_count == 2


def test_invalid_provider_is_rejected(setup_repository):

    repository, _, client, _, _ = setup_repository

    with pytest.raises(ValueError):

        repository.get_provider_snapshot("invalid")

    client.fetch_station_information.assert_not_called()
    client.fetch_station_status.assert_not_called()


def test_cache_hit_reuses_indexes(setup_repository):

    repository, clock, client, _, _ = setup_repository

    first = repository.get_provider_snapshot(HELLO)

    clock.advance(30)

    second = repository.get_provider_snapshot(HELLO)

    assert (
        first.information_by_id
        is second.information_by_id
    )

    assert first.status_by_id is second.status_by_id
    assert first.diagnostics is second.diagnostics

    assert (
        first.information_records
        is second.information_records
    )

    client.fetch_station_information.assert_called_once()
    client.fetch_station_status.assert_called_once()

    stats = repository.stats(HELLO)

    assert stats.information_index_builds == 1
    assert stats.status_index_builds == 1
    assert stats.diagnostics_builds == 1


def test_indexes_are_read_only(setup_repository):

    repository, _, _, _, _ = setup_repository

    snapshot = repository.get_provider_snapshot(HELLO)

    with pytest.raises(TypeError):

        snapshot.information_by_id["3"] = (
            snapshot.information_by_id["1"]
        )

    with pytest.raises(TypeError):

        snapshot.status_by_id["3"] = (
            snapshot.status_by_id["1"]
        )


def test_status_only_refresh(setup_repository):

    repository, clock, client, information, status = (
        setup_repository
    )

    information[HELLO] = make_information(
        HELLO,
        ttl=1800,
    )

    first = repository.get_provider_snapshot(HELLO)

    status[HELLO] = make_status(
        HELLO,
        bikes=8,
    )

    clock.advance(60)

    second = repository.get_provider_snapshot(HELLO)

    assert (
        first.information_by_id
        is second.information_by_id
    )

    assert first.status_by_id is not second.status_by_id

    assert first.get_station("1").status.num_bikes_available == 3
    assert second.get_station("1").status.num_bikes_available == 8

    stats = repository.stats(HELLO)

    assert stats.information_index_builds == 1
    assert stats.status_index_builds == 2
    assert stats.diagnostics_builds == 2

    assert client.fetch_station_information.call_count == 1
    assert client.fetch_station_status.call_count == 2


def test_information_only_refresh(setup_repository):

    repository, clock, client, information, status = (
        setup_repository
    )

    status[HELLO] = make_status(
        HELLO,
        ttl=1800,
    )

    first = repository.get_provider_snapshot(HELLO)

    information[HELLO] = make_information(
        HELLO,
        ids=("1", "3"),
    )

    clock.advance(60)

    second = repository.get_provider_snapshot(HELLO)

    assert (
        first.information_by_id
        is not second.information_by_id
    )

    assert first.status_by_id is second.status_by_id

    assert second.get_station("2") is None
    assert second.get_station("3").status is None

    stats = repository.stats(HELLO)

    assert stats.information_index_builds == 2
    assert stats.status_index_builds == 1
    assert stats.diagnostics_builds == 2

    assert client.fetch_station_information.call_count == 2
    assert client.fetch_station_status.call_count == 1


def test_mismatched_ids(setup_repository):

    repository, _, _, information, status = setup_repository

    information[HELLO] = make_information(
        HELLO,
        ids=("1", "2", "3"),
    )

    status[HELLO] = make_status(
        HELLO,
        ids=("1", "2", "4"),
    )

    snapshot = repository.get_provider_snapshot(HELLO)

    assert snapshot.diagnostics.information_count == 3
    assert snapshot.diagnostics.status_count == 3
    assert snapshot.diagnostics.matched_count == 2
    assert snapshot.diagnostics.information_only_count == 1
    assert snapshot.diagnostics.status_only_count == 1

    assert snapshot.get_station("3").status is None
    assert snapshot.get_station("4") is None


def test_missing_status_has_unknown_availability(
    setup_repository,
):

    repository, _, _, _, status = setup_repository

    status[HELLO] = make_status(
        HELLO,
        ids=("2",),
    )

    station = repository.get_station(HELLO, "1")

    result = evaluate_availability(station, NOW)

    assert result.freshness == DataFreshness.UNKNOWN
    assert result.rentable is None
    assert result.returnable is None


def test_empty_information_feed(setup_repository):

    repository, _, _, information, _ = setup_repository

    information[HELLO] = make_information(
        HELLO,
        ids=(),
    )

    snapshot = repository.get_provider_snapshot(HELLO)

    assert snapshot.has_information is True
    assert snapshot.station_count == 0
    assert snapshot.diagnostics.status_only_count == 2


def test_empty_status_feed(setup_repository):

    repository, _, _, _, status = setup_repository

    status[HELLO] = make_status(
        HELLO,
        ids=(),
    )

    snapshot = repository.get_provider_snapshot(HELLO)

    assert snapshot.has_status is True
    assert snapshot.diagnostics.information_only_count == 2
    assert snapshot.get_station("1").status is None


def test_initial_status_failure(setup_repository):

    repository, _, client, _, _ = setup_repository

    client.fetch_station_status.side_effect = (
        GBFSProviderError("status unavailable")
    )

    snapshot = repository.get_provider_snapshot(HELLO)

    assert snapshot.has_information is True
    assert snapshot.has_status is False
    assert snapshot.station_count == 2

    assert (
        snapshot.status_result.state
        == FeedCacheState.UNAVAILABLE
    )

    station = snapshot.get_station("1")

    assert station.status is None
    assert station.status_metadata is None


def test_initial_information_failure(setup_repository):

    repository, _, client, _, _ = setup_repository

    client.fetch_station_information.side_effect = (
        GBFSProviderError("information unavailable")
    )

    snapshot = repository.get_provider_snapshot(HELLO)

    assert snapshot.has_information is False
    assert snapshot.has_status is True
    assert snapshot.station_count == 0

    assert snapshot.get_station("1") is None


def test_provider_failure_is_isolated(setup_repository):

    repository, _, client, information, status = (
        setup_repository
    )

    def information_loader(provider):

        if provider == HELLO:
            raise GBFSProviderError("provider unavailable")

        return information[provider]

    def status_loader(provider):

        if provider == HELLO:
            raise GBFSProviderError("provider unavailable")

        return status[provider]

    client.fetch_station_information.side_effect = (
        information_loader
    )

    client.fetch_station_status.side_effect = (
        status_loader
    )

    hello, docomo = repository.get_provider_snapshots()

    assert hello.has_information is False
    assert hello.has_status is False

    assert docomo.has_information is True
    assert docomo.has_status is True
    assert docomo.station_count == 2


@pytest.mark.parametrize(
    "error_type",
    [GBFSProviderError, GBFSValidationError],
)
def test_failed_refresh_reuses_previous_indexes(
    setup_repository,
    error_type,
):

    repository, clock, client, _, _ = setup_repository

    first = repository.get_provider_snapshot(HELLO)

    clock.advance(60)

    client.fetch_station_information.side_effect = (
        error_type("information failure")
    )

    client.fetch_station_status.side_effect = (
        error_type("status failure")
    )

    second = repository.get_provider_snapshot(HELLO)

    assert (
        second.information_result.state
        == FeedCacheState.DEGRADED
    )

    assert (
        second.status_result.state
        == FeedCacheState.DEGRADED
    )

    assert (
        first.information_by_id
        is second.information_by_id
    )

    assert first.status_by_id is second.status_by_id
    assert first.diagnostics is second.diagnostics

    stats = repository.stats(HELLO)

    assert stats.information_index_builds == 1
    assert stats.status_index_builds == 1


def test_expired_status_is_not_available(setup_repository):

    repository, clock, client, _, _ = setup_repository

    repository.get_provider_snapshot(HELLO)

    clock.advance(601)

    client.fetch_station_status.side_effect = (
        GBFSProviderError("status failure")
    )

    station = repository.get_station(HELLO, "1")

    result = evaluate_availability(
        station,
        NOW + timedelta(seconds=601),
    )

    assert result.freshness == DataFreshness.EXPIRED
    assert result.rentable is None
    assert result.returnable is None


def test_freshness_changes_without_index_rebuild(
    setup_repository,
):

    repository, _, _, _, _ = setup_repository

    station = repository.get_station(HELLO, "1")

    fresh = evaluate_availability(
        station,
        NOW + timedelta(seconds=180),
    )

    stale = evaluate_availability(
        station,
        NOW + timedelta(seconds=181),
    )

    assert fresh.rentable is True
    assert stale.rentable is None

    stats = repository.stats(HELLO)

    assert stats.information_index_builds == 1
    assert stats.status_index_builds == 1


def test_peek_does_not_refresh(setup_repository):

    repository, clock, client, _, _ = setup_repository

    repository.get_provider_snapshot(HELLO)

    clock.advance(120)

    snapshot = repository.get_provider_snapshot(
        HELLO,
        refresh=False,
    )

    assert (
        snapshot.information_result.state
        == FeedCacheState.DEGRADED
    )

    assert (
        snapshot.status_result.state
        == FeedCacheState.DEGRADED
    )

    client.fetch_station_information.assert_called_once()
    client.fetch_station_status.assert_called_once()


def test_concurrent_requests_reuse_indexes(
    setup_repository,
):

    repository, _, client, _, _ = setup_repository

    workers = 8

    barrier = Barrier(workers)

    def worker():

        barrier.wait(timeout=5)

        return repository.get_provider_snapshot(HELLO)

    with ThreadPoolExecutor(
        max_workers=workers
    ) as executor:

        futures = [
            executor.submit(worker)
            for _ in range(workers)
        ]

        snapshots = [
            future.result(timeout=5)
            for future in futures
        ]

    first = snapshots[0]

    assert all(
        snapshot.information_by_id
        is first.information_by_id
        for snapshot in snapshots
    )

    assert all(
        snapshot.status_by_id
        is first.status_by_id
        for snapshot in snapshots
    )

    client.fetch_station_information.assert_called_once()
    client.fetch_station_status.assert_called_once()

    stats = repository.stats(HELLO)

    assert stats.information_index_builds == 1
    assert stats.status_index_builds == 1
    assert stats.diagnostics_builds == 1


def test_provider_locks_are_independent(setup_repository):

    repository, _, client, information, _ = (
        setup_repository
    )

    entered = Event()
    release = Event()

    def loader(provider):

        if provider == HELLO:

            entered.set()

            if not release.wait(timeout=5):
                raise RuntimeError("Test timeout")

        return information[provider]

    client.fetch_station_information.side_effect = loader

    with ThreadPoolExecutor(max_workers=2) as executor:

        hello_future = executor.submit(
            repository.get_provider_snapshot,
            HELLO,
        )

        try:

            assert entered.wait(timeout=5)

            docomo_future = executor.submit(
                repository.get_provider_snapshot,
                DOCOMO,
            )

            docomo = docomo_future.result(timeout=3)

            assert docomo.has_information is True
            assert docomo.has_status is True

        finally:

            release.set()

        hello = hello_future.result(timeout=5)

    assert hello.has_information is True


def test_old_snapshot_remains_consistent(setup_repository):

    repository, clock, _, information, status = (
        setup_repository
    )

    first = repository.get_provider_snapshot(HELLO)

    information[HELLO] = make_information(
        HELLO,
        ids=("3",),
    )

    status[HELLO] = make_status(
        HELLO,
        ids=("3",),
    )

    clock.advance(60)

    second = repository.get_provider_snapshot(HELLO)

    assert first.station_count == 2
    assert first.get_station("1") is not None
    assert first.get_station("3") is None

    assert second.station_count == 1
    assert second.get_station("1") is None
    assert second.get_station("3") is not None


def test_unexpected_programming_error_is_not_hidden(
    setup_repository,
):

    repository, _, client, _, _ = setup_repository

    client.fetch_station_information.side_effect = (
        RuntimeError("unexpected error")
    )

    with pytest.raises(RuntimeError):

        repository.get_provider_snapshot(HELLO)
