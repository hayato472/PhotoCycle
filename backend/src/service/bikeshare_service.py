"""Bikeshare station search and availability service."""

from dataclasses import dataclass
from datetime import datetime, timezone
from threading import Lock
from typing import Callable
from heapq import merge
from src.algorithm.bikeshare.availability import (
    evaluate_availability,
)
from src.algorithm.bikeshare.coordinates import (
    validate_coordinates,
)
from src.algorithm.bikeshare.nearby_stations import (
    StationSpatialIndex,
    validate_radius,
)
from src.algorithm.bikeshare.station_filter import (
    DEFAULT_LIMIT,
    matches_purpose,
    validate_limit,
)
from src.model.bikeshare import (
    BikeShareProvider,
    NearbyStation,
    StationAvailability,
    StationPurpose,
    StationSnapshot,
)
from src.repository.bikeshare_feed_cache import (
    FeedCacheState,
)
from src.repository.bikeshare_repository import (
    BikeShareRepository,
    ProviderSnapshot,
)
from src.repository.bikeshare_spatial_cache import (
    BikeShareSpatialCache,
)
from src.service.candidate_service import (
    CandidateService,
)


class BikeShareUnavailableError(RuntimeError):
    """No usable station information is available."""

class BikeShareCandidateUnavailableError(RuntimeError):
    """Shooting candidate service is unavailable."""


class BikeShareCandidateNotFoundError(LookupError):
    """The requested shooting candidate does not exist."""
@dataclass(frozen=True, slots=True)
class ProviderDataState:

    provider: BikeShareProvider

    information_state: FeedCacheState
    status_state: FeedCacheState

    has_information: bool
    has_status: bool

    station_count: int
    matched_count: int
    information_only_count: int
    status_only_count: int

    information_updated_at_utc: datetime | None
    status_updated_at_utc: datetime | None

    information_cache_age_seconds: float | None
    status_cache_age_seconds: float | None

    information_refresh_failed: bool
    status_refresh_failed: bool

    @property
    def degraded(self) -> bool:

        return (
            not self.has_information
            or not self.has_status
            or self.information_state != FeedCacheState.READY
            or self.status_state != FeedCacheState.READY
            or self.information_only_count > 0
            or self.status_only_count > 0
        )


@dataclass(frozen=True, slots=True)
class NearbySearchResult:

    latitude: float
    longitude: float
    radius_m: float

    purpose: StationPurpose
    limit: int

    evaluated_at_utc: datetime

    stations: tuple[NearbyStation, ...]
    providers: tuple[ProviderDataState, ...]

    @property
    def count(self) -> int:
        return len(self.stations)

    @property
    def partial(self) -> bool:
        return any(
            provider.degraded
            for provider in self.providers
        )

    @property
    def availability_guaranteed(self) -> bool:
        return False


@dataclass(frozen=True, slots=True)
class StationDetailResult:

    station: StationSnapshot
    availability: StationAvailability
    provider: ProviderDataState
    evaluated_at_utc: datetime

@dataclass(frozen=True, slots=True)
class CandidateNearbySearchResult:

    candidate_id: str
    nearby: NearbySearchResult

    @property
    def count(self) -> int:
        return self.nearby.count

    @property
    def partial(self) -> bool:
        return self.nearby.partial

    @property
    def availability_guaranteed(self) -> bool:
        return False
class BikeShareService:

    def __init__(
        self,
        repository: BikeShareRepository,
        spatial_cache: BikeShareSpatialCache | None = None,
        now: Callable[[], datetime] | None = None,
        candidate_service: CandidateService | None = None,
    ):

        self.repository = repository
        self.candidate_service = candidate_service

        self.spatial_cache = (
            spatial_cache
            if spatial_cache is not None
            else BikeShareSpatialCache()
        )

        self._now = (
            now
            if now is not None
            else lambda: datetime.now(timezone.utc)
        )

        self._provider_locks = {
            provider: Lock()
            for provider in BikeShareProvider
        }

    def _current_time(self) -> datetime:

        now = self._now()

        if (
            not isinstance(now, datetime)
            or now.tzinfo is None
            or now.utcoffset() is None
        ):
            raise ValueError(
                "Current time must be timezone-aware"
            )

        return now.astimezone(timezone.utc)

    @staticmethod
    def _provider_state(
        snapshot: ProviderSnapshot,
    ) -> ProviderDataState:

        information = snapshot.information_result
        status = snapshot.status_result

        return ProviderDataState(
            provider=snapshot.provider,
            information_state=information.state,
            status_state=status.state,
            has_information=snapshot.has_information,
            has_status=snapshot.has_status,
            station_count=snapshot.station_count,
            matched_count=(
                snapshot.diagnostics.matched_count
            ),
            information_only_count=(
                snapshot.diagnostics.information_only_count
            ),
            status_only_count=(
                snapshot.diagnostics.status_only_count
            ),
            information_updated_at_utc=(
                information.feed.metadata.feed_updated_at_utc
                if information.feed is not None
                else None
            ),
            status_updated_at_utc=(
                status.feed.metadata.feed_updated_at_utc
                if status.feed is not None
                else None
            ),
            information_cache_age_seconds=(
                information.cache_age_seconds
            ),
            status_cache_age_seconds=(
                status.cache_age_seconds
            ),
            information_refresh_failed=(
                information.refresh_failed
            ),
            status_refresh_failed=(
                status.refresh_failed
            ),
        )

    def get_providers(
        self,
    ) -> tuple[BikeShareProvider, ...]:

        return self.repository.providers

    def get_status(
        self,
    ) -> tuple[ProviderDataState, ...]:

        snapshots = (
            self.repository.get_provider_snapshots(
                refresh=False,
            )
        )

        return tuple(
            self._provider_state(snapshot)
            for snapshot in snapshots
        )

    def _get_indexed_snapshot(
        self,
        provider: BikeShareProvider,
    ) -> tuple[
        ProviderSnapshot,
        StationSpatialIndex | None,
    ]:

        with self._provider_locks[provider]:

            snapshot = (
                self.repository.get_provider_snapshot(
                    provider,
                    refresh=True,
                )
            )

            if not snapshot.has_information:
                return snapshot, None

            index = self.spatial_cache.get_index(
                provider,
                snapshot.information_by_id,
            )

            return snapshot, index

    def get_station(
        self,
        provider: BikeShareProvider,
        station_id: str,
    ) -> StationDetailResult | None:

        provider = BikeShareProvider(provider)

        if (
            not isinstance(station_id, str)
            or not station_id.strip()
            or len(station_id) > 128
        ):
            raise ValueError("Invalid station ID")

        snapshot = (
            self.repository.get_provider_snapshot(
                provider,
                refresh=True,
            )
        )

        if not snapshot.has_information:
            raise BikeShareUnavailableError(
                "Station information is unavailable"
            )

        station = snapshot.get_station(station_id)

        if station is None:
            return None

        now = self._current_time()

        return StationDetailResult(
            station=station,
            availability=evaluate_availability(
                station,
                now,
            ),
            provider=self._provider_state(snapshot),
            evaluated_at_utc=now,
        )


    def search_nearby(
        self,
        latitude: float,
        longitude: float,
        radius_m: float = 500.0,
        purpose: StationPurpose = StationPurpose.ALL,
        provider: BikeShareProvider | None = None,
        limit: int = DEFAULT_LIMIT,
    ) -> NearbySearchResult:

        # Validate before accessing external data.
        validate_coordinates(latitude, longitude)
        validate_radius(radius_m)
        validate_limit(limit)

        purpose = StationPurpose(purpose)

        providers = (
            (BikeShareProvider(provider),)
            if provider is not None
            else self.get_providers()
        )

        indexed_snapshots = tuple(
            self._get_indexed_snapshot(item)
            for item in providers
        )

        provider_states = tuple(
            self._provider_state(snapshot)
            for snapshot, _ in indexed_snapshots
        )

        if not any(
            snapshot.has_information
            for snapshot, _ in indexed_snapshots
        ):
            raise BikeShareUnavailableError(
                "No station information is available"
            )

        # Evaluate freshness after external data acquisition.
        now = self._current_time()

        return self._search_indexed_snapshots(
            latitude,
            longitude,
            radius_m,
            purpose,
            limit,
            indexed_snapshots,
            provider_states,
            now,
        )

    def _search_indexed_snapshots(
        self,
        latitude,
        longitude,
        radius_m,
        purpose,
        limit,
        indexed_snapshots,
        provider_states,
        now,
    ) -> NearbySearchResult:

        snapshots_by_provider = {}
        distance_sequences = []

        # Each spatial index returns results sorted by
        # (distance_m, station_key).
        for snapshot, index in indexed_snapshots:

            if index is None:
                continue

            snapshots_by_provider[
                snapshot.provider
            ] = snapshot

            distances = index.search_nearby(
                latitude=latitude,
                longitude=longitude,
                radius_m=radius_m,
            )

            if distances:
                distance_sequences.append(distances)

        # Lazily merge provider-specific sorted results.
        ordered_distances = merge(
            *distance_sequences,
            key=lambda distance: (
                distance.distance_m,
                distance.station_key,
            ),
        )

        nearby = []

        for distance in ordered_distances:

            information = distance.information

            snapshot = snapshots_by_provider[
                information.provider
            ]

            station = snapshot.get_station(
                information.station_id,
            )

            if station is None:
                raise RuntimeError(
                    "Spatial index and snapshot mismatch"
                )

            availability = evaluate_availability(
                station,
                now,
            )

            # Filter before applying the result limit.
            if not matches_purpose(
                availability,
                purpose,
            ):
                continue

            nearby.append(
                NearbyStation(
                    station=station,
                    availability=availability,
                    distance_m=distance.distance_m,
                )
            )

            # All remaining candidates are ordered after
            # the accepted results.
            if len(nearby) >= limit:
                break

        return NearbySearchResult(
            latitude=float(latitude),
            longitude=float(longitude),
            radius_m=float(radius_m),
            purpose=purpose,
            limit=int(limit),
            evaluated_at_utc=now,
            stations=tuple(nearby),
            providers=provider_states,
        )

    def search_route_stations(
        self,
        origin_latitude: float,
        origin_longitude: float,
        destination_latitude: float,
        destination_longitude: float,
        provider: BikeShareProvider,
        radius_m: float = 500.0,
        limit: int = DEFAULT_LIMIT,
    ) -> tuple[NearbySearchResult, NearbySearchResult]:

        validate_coordinates(
            origin_latitude,
            origin_longitude,
        )

        validate_coordinates(
            destination_latitude,
            destination_longitude,
        )

        validate_radius(radius_m)
        validate_limit(limit)

        provider = BikeShareProvider(provider)

        snapshot, index = self._get_indexed_snapshot(
            provider,
        )

        if not snapshot.has_information:
            raise BikeShareUnavailableError(
                "No station information is available"
            )

        indexed_snapshots = ((snapshot, index),)
        provider_states = (
            self._provider_state(snapshot),
        )

        now = self._current_time()

        rentals = self._search_indexed_snapshots(
            origin_latitude,
            origin_longitude,
            radius_m,
            StationPurpose.RENT,
            limit,
            indexed_snapshots,
            provider_states,
            now,
        )

        returns = self._search_indexed_snapshots(
            destination_latitude,
            destination_longitude,
            radius_m,
            StationPurpose.RETURN,
            limit,
            indexed_snapshots,
            provider_states,
            now,
        )

        return rentals, returns

    def search_nearby_candidate(
        self,
        candidate_id: str,
        radius_m: float = 500.0,
        purpose: StationPurpose = StationPurpose.ALL,
        provider: BikeShareProvider | None = None,
        limit: int = DEFAULT_LIMIT,
    ) -> CandidateNearbySearchResult:

        if (
            not isinstance(candidate_id, str)
            or not candidate_id.strip()
            or len(candidate_id) > 128
        ):
            raise ValueError("Invalid candidate ID")

        validate_radius(radius_m)
        validate_limit(limit)

        purpose = StationPurpose(purpose)

        if provider is not None:
            provider = BikeShareProvider(provider)

        if (
            self.candidate_service is None
            or not self.candidate_service.is_ready
        ):
            raise BikeShareCandidateUnavailableError(
                "Shooting candidate service is unavailable"
            )

        candidate = self.candidate_service.get_candidate(
            candidate_id,
        )

        if candidate is None:
            raise BikeShareCandidateNotFoundError(
                f"Candidate not found: {candidate_id}"
            )

        nearby = self.search_nearby(
            latitude=candidate.latitude,
            longitude=candidate.longitude,
            radius_m=radius_m,
            purpose=purpose,
            provider=provider,
            limit=limit,
        )

        return CandidateNearbySearchResult(
            candidate_id=candidate_id,
            nearby=nearby,
        )
