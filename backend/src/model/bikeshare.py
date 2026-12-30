from dataclasses import dataclass
from datetime import datetime
from enum import Enum
from typing import Generic, TypeVar


class BikeShareProvider(str, Enum):
    HELLO_CYCLING = "hellocycling"
    DOCOMO = "docomo-cycle"


class StationPurpose(str, Enum):
    ALL = "all"
    RENT = "rent"
    RETURN = "return"


class DataFreshness(str, Enum):
    FRESH = "fresh"
    STALE = "stale"
    EXPIRED = "expired"
    UNKNOWN = "unknown"


@dataclass(frozen=True, slots=True)
class FeedMetadata:
    provider: BikeShareProvider
    version: str
    ttl_seconds: int
    fetched_at_utc: datetime
    feed_updated_at_utc: datetime


@dataclass(frozen=True, slots=True)
class StationInformation:
    provider: BikeShareProvider
    station_id: str
    name: str
    latitude: float
    longitude: float
    capacity: int | None = None

    @property
    def station_key(self) -> str:
        return f"{self.provider.value}:{self.station_id}"


@dataclass(frozen=True, slots=True)
class StationStatus:
    provider: BikeShareProvider
    station_id: str

    num_bikes_available: int | None
    num_docks_available: int | None

    is_installed: bool | None
    is_renting: bool | None
    is_returning: bool | None

    station_reported_at_utc: datetime | None

    @property
    def station_key(self) -> str:
        return f"{self.provider.value}:{self.station_id}"


T = TypeVar("T")


@dataclass(frozen=True, slots=True)
class GBFSFeed(Generic[T]):
    metadata: FeedMetadata
    stations: tuple[T, ...]


@dataclass(frozen=True, slots=True)
class StationSnapshot:
    information: StationInformation
    status: StationStatus | None
    information_metadata: FeedMetadata
    status_metadata: FeedMetadata | None

    @property
    def station_key(self) -> str:
        return self.information.station_key


@dataclass(frozen=True, slots=True)
class StationAvailability:
    freshness: DataFreshness
    data_age_seconds: float | None
    rentable: bool | None
    returnable: bool | None
    availability_guaranteed: bool = False


@dataclass(frozen=True, slots=True)
class NearbyStation:
    station: StationSnapshot
    availability: StationAvailability
    distance_m: float
