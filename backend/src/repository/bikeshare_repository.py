"""Provider-specific GBFS station repository."""

from dataclasses import dataclass
from threading import Lock
from time import monotonic
from types import MappingProxyType
from typing import Callable, Mapping

from src.client.gbfs_client import GBFSClient
from src.model.bikeshare import (
    BikeShareProvider,
    GBFSFeed,
    StationInformation,
    StationSnapshot,
    StationStatus,
)
from src.repository.bikeshare_feed_cache import (
    BikeShareFeedCache,
    FeedCacheResult,
    FeedCacheStats,
)


@dataclass(frozen=True, slots=True)
class ProviderDiagnostics:

    information_count: int
    status_count: int
    matched_count: int
    information_only_count: int
    status_only_count: int


@dataclass(frozen=True, slots=True)
class ProviderSnapshot:

    provider: BikeShareProvider

    information_result: FeedCacheResult[StationInformation]
    status_result: FeedCacheResult[StationStatus]

    information_by_id: Mapping[str, StationInformation]
    status_by_id: Mapping[str, StationStatus]

    diagnostics: ProviderDiagnostics

    @property
    def has_information(self) -> bool:

        return self.information_result.feed is not None

    @property
    def has_status(self) -> bool:

        return self.status_result.feed is not None

    @property
    def station_count(self) -> int:

        return len(self.information_by_id)

    @property
    def information_records(
        self,
    ) -> tuple[StationInformation, ...]:

        feed = self.information_result.feed

        if feed is None:
            return ()

        return feed.stations

    def get_station(
        self,
        station_id: str,
    ) -> StationSnapshot | None:

        information = self.information_by_id.get(
            station_id
        )

        information_feed = self.information_result.feed

        if information is None or information_feed is None:
            return None

        status = self.status_by_id.get(station_id)

        status_feed = self.status_result.feed

        return StationSnapshot(
            information=information,
            status=status,
            information_metadata=(
                information_feed.metadata
            ),
            status_metadata=(
                status_feed.metadata
                if status_feed is not None
                else None
            ),
        )


@dataclass(frozen=True, slots=True)
class ProviderRepositoryStats:

    information_cache: FeedCacheStats
    status_cache: FeedCacheStats

    information_index_builds: int
    status_index_builds: int
    diagnostics_builds: int


class _ProviderRepository:

    def __init__(
        self,
        provider: BikeShareProvider,
        client: GBFSClient,
        retry_cooldown_seconds: float,
        zero_ttl_seconds: float,
        clock: Callable[[], float],
    ):

        self.provider = provider

        self._lock = Lock()

        self._information_cache = BikeShareFeedCache(
            loader=lambda: (
                client.fetch_station_information(provider)
            ),
            retry_cooldown_seconds=retry_cooldown_seconds,
            zero_ttl_seconds=zero_ttl_seconds,
            clock=clock,
        )

        self._status_cache = BikeShareFeedCache(
            loader=lambda: (
                client.fetch_station_status(provider)
            ),
            retry_cooldown_seconds=retry_cooldown_seconds,
            zero_ttl_seconds=zero_ttl_seconds,
            clock=clock,
        )

        self._information_feed: (
            GBFSFeed[StationInformation] | None
        ) = None

        self._status_feed: (
            GBFSFeed[StationStatus] | None
        ) = None

        self._information_by_id: (
            Mapping[str, StationInformation]
        ) = MappingProxyType({})

        self._status_by_id: (
            Mapping[str, StationStatus]
        ) = MappingProxyType({})

        self._diagnostics = ProviderDiagnostics(
            information_count=0,
            status_count=0,
            matched_count=0,
            information_only_count=0,
            status_only_count=0,
        )

        self._information_index_builds = 0
        self._status_index_builds = 0
        self._diagnostics_builds = 0

    def _update_indexes(
        self,
        information_result: FeedCacheResult[
            StationInformation
        ],
        status_result: FeedCacheResult[StationStatus],
    ) -> None:

        information_feed = information_result.feed
        status_feed = status_result.feed

        information_changed = (
            information_feed is not self._information_feed
        )

        status_changed = (
            status_feed is not self._status_feed
        )

        if information_changed:

            records = (
                information_feed.stations
                if information_feed is not None
                else ()
            )

            self._information_by_id = MappingProxyType({
                record.station_id: record
                for record in records
            })

            self._information_feed = information_feed

            self._information_index_builds += 1

        if status_changed:

            records = (
                status_feed.stations
                if status_feed is not None
                else ()
            )

            self._status_by_id = MappingProxyType({
                record.station_id: record
                for record in records
            })

            self._status_feed = status_feed

            self._status_index_builds += 1

        if information_changed or status_changed:

            information_count = len(
                self._information_by_id
            )

            status_count = len(
                self._status_by_id
            )

            matched_count = sum(
                station_id in self._status_by_id
                for station_id in self._information_by_id
            )

            self._diagnostics = ProviderDiagnostics(
                information_count=information_count,
                status_count=status_count,
                matched_count=matched_count,
                information_only_count=(
                    information_count - matched_count
                ),
                status_only_count=(
                    status_count - matched_count
                ),
            )

            self._diagnostics_builds += 1

    def get_snapshot(
        self,
        refresh: bool,
    ) -> ProviderSnapshot:

        # Serialize updates for this provider.
        # Other providers have independent locks.
        with self._lock:

            if refresh:

                information_result = (
                    self._information_cache.get()
                )

                status_result = (
                    self._status_cache.get()
                )

            else:

                information_result = (
                    self._information_cache.peek()
                )

                status_result = (
                    self._status_cache.peek()
                )

            self._update_indexes(
                information_result,
                status_result,
            )

            return ProviderSnapshot(
                provider=self.provider,
                information_result=information_result,
                status_result=status_result,
                information_by_id=self._information_by_id,
                status_by_id=self._status_by_id,
                diagnostics=self._diagnostics,
            )

    def stats(self) -> ProviderRepositoryStats:

        with self._lock:

            return ProviderRepositoryStats(
                information_cache=(
                    self._information_cache.stats()
                ),
                status_cache=self._status_cache.stats(),
                information_index_builds=(
                    self._information_index_builds
                ),
                status_index_builds=(
                    self._status_index_builds
                ),
                diagnostics_builds=(
                    self._diagnostics_builds
                ),
            )


class BikeShareRepository:

    def __init__(
        self,
        client: GBFSClient,
        retry_cooldown_seconds: float = 60.0,
        zero_ttl_seconds: float = 60.0,
        clock: Callable[[], float] = monotonic,
    ):

        self._providers = {
            provider: _ProviderRepository(
                provider=provider,
                client=client,
                retry_cooldown_seconds=(
                    retry_cooldown_seconds
                ),
                zero_ttl_seconds=zero_ttl_seconds,
                clock=clock,
            )
            for provider in BikeShareProvider
        }

    @property
    def providers(self) -> tuple[BikeShareProvider, ...]:

        return tuple(self._providers)

    def get_provider_snapshot(
        self,
        provider: BikeShareProvider,
        *,
        refresh: bool = True,
    ) -> ProviderSnapshot:

        provider = BikeShareProvider(provider)

        return self._providers[provider].get_snapshot(
            refresh=refresh,
        )

    def get_provider_snapshots(
        self,
        *,
        refresh: bool = True,
    ) -> tuple[ProviderSnapshot, ...]:

        return tuple(
            self.get_provider_snapshot(
                provider,
                refresh=refresh,
            )
            for provider in self.providers
        )

    def get_station(
        self,
        provider: BikeShareProvider,
        station_id: str,
        *,
        refresh: bool = True,
    ) -> StationSnapshot | None:

        snapshot = self.get_provider_snapshot(
            provider,
            refresh=refresh,
        )

        return snapshot.get_station(station_id)

    def stats(
        self,
        provider: BikeShareProvider,
    ) -> ProviderRepositoryStats:

        provider = BikeShareProvider(provider)

        return self._providers[provider].stats()
