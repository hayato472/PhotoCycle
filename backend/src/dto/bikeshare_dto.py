"""HTTP contract for station discovery and availability."""

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from src.algorithm.bikeshare.nearby_stations import MAX_RADIUS_M
from src.algorithm.bikeshare.station_filter import DEFAULT_LIMIT, MAX_RESULTS
from src.model.bikeshare import (
    BikeShareProvider, StationAvailability, StationInformation, StationPurpose,
    StationStatus,
)
from src.service.bikeshare_service import ProviderDataState


class SearchOptions(BaseModel):
    model_config = ConfigDict(extra="forbid", allow_inf_nan=False)

    radius_m: float = Field(default=500, gt=0, le=MAX_RADIUS_M)
    purpose: StationPurpose = StationPurpose.ALL
    provider: BikeShareProvider | None = None
    limit: int = Field(default=DEFAULT_LIMIT, ge=1, le=MAX_RESULTS)


class NearbyQuery(SearchOptions):
    latitude: float = Field(ge=-90, le=90)
    longitude: float = Field(ge=-180, le=180)


class BikeShareStatus(BaseModel):
    ready: bool = Field(description="Service initialized, independent of feed availability")
    providers: tuple[ProviderDataState, ...]


class ProviderList(BaseModel):
    providers: tuple[BikeShareProvider, ...]


class StationView(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    station_key: str
    information: StationInformation
    status: StationStatus | None


class NearbyItem(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    station: StationView
    distance_m: float
    availability: StationAvailability


class NearbyResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    latitude: float
    longitude: float
    radius_m: float
    purpose: StationPurpose
    limit: int
    count: int
    partial: bool
    availability_guaranteed: Literal[False]
    evaluated_at_utc: datetime
    providers: tuple[ProviderDataState, ...]
    stations: tuple[NearbyItem, ...]


class CandidateResponse(NearbyResponse):
    candidate_id: str


class StationResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    station: StationView
    availability: StationAvailability
    provider: ProviderDataState
    evaluated_at_utc: datetime
