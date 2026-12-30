"""Provider-specific spatial index cache."""

from dataclasses import dataclass
from threading import Lock
from typing import Mapping

from src.algorithm.bikeshare.nearby_stations import (
    StationSpatialIndex,
)
from src.model.bikeshare import (
    BikeShareProvider,
    StationInformation,
)


@dataclass(frozen=True, slots=True)
class SpatialCacheStats:
    requests: int
    cache_hits: int
    index_builds: int


@dataclass(frozen=True, slots=True)
class _CacheEntry:
    information_by_id: Mapping[str, StationInformation]
    index: StationSpatialIndex


class _ProviderSpatialCache:

    def __init__(self, provider: BikeShareProvider):

        self._provider = provider
        self._lock = Lock()
        self._entry: _CacheEntry | None = None

        self._requests = 0
        self._cache_hits = 0
        self._index_builds = 0

    def get_index(
        self,
        information_by_id: Mapping[str, StationInformation],
    ) -> StationSpatialIndex:

        with self._lock:

            self._requests += 1

            entry = self._entry

            if (
                entry is not None
                and entry.information_by_id is information_by_id
            ):
                self._cache_hits += 1
                return entry.index

            stations = tuple(
                information_by_id.values()
            )

            if any(
                station.provider != self._provider
                for station in stations
            ):
                raise ValueError("Station provider mismatch")

            index = StationSpatialIndex(stations)

            self._entry = _CacheEntry(
                information_by_id=information_by_id,
                index=index,
            )

            self._index_builds += 1

            return index

    def stats(self) -> SpatialCacheStats:

        with self._lock:

            return SpatialCacheStats(
                requests=self._requests,
                cache_hits=self._cache_hits,
                index_builds=self._index_builds,
            )

    def clear(self) -> None:

        with self._lock:

            self._entry = None


class BikeShareSpatialCache:
    """Reuse spatial indices while station information is unchanged."""

    def __init__(self):

        self._providers = {
            provider: _ProviderSpatialCache(provider)
            for provider in BikeShareProvider
        }

    def get_index(
        self,
        provider: BikeShareProvider,
        information_by_id: Mapping[str, StationInformation],
    ) -> StationSpatialIndex:

        provider = BikeShareProvider(provider)

        return self._providers[provider].get_index(
            information_by_id,
        )

    def stats(
        self,
        provider: BikeShareProvider,
    ) -> SpatialCacheStats:

        provider = BikeShareProvider(provider)

        return self._providers[provider].stats()

    def clear(
        self,
        provider: BikeShareProvider | None = None,
    ) -> None:

        if provider is None:

            for cache in self._providers.values():
                cache.clear()

            return

        provider = BikeShareProvider(provider)

        self._providers[provider].clear()
