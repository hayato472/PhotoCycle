"""HTTP contracts for integrated routing."""
from pydantic import AwareDatetime, BaseModel, ConfigDict, Field

from src.algorithm.bikeshare.nearby_stations import MAX_RADIUS_M
from src.algorithm.bikeshare.station_filter import MAX_RESULTS
from src.dto.bikeshare_dto import NearbyItem
from src.model.integrated_route import IntegratedTravelMode
from src.model.routing import GeoPoint, TravelMode
from src.service.bikeshare_service import ProviderDataState
from src.service.routing_service import (
    DEFAULT_ROUTE_LIMIT, DEFAULT_STATION_LIMIT, DEFAULT_STATION_RADIUS_M,
    MAX_STATION_LIMIT,
)


class PointInput(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True, allow_inf_nan=False)
    latitude: float = Field(ge=-90, le=90)
    longitude: float = Field(ge=-180, le=180)


class RoutingQuery(BaseModel):
    model_config = ConfigDict(extra="forbid", allow_inf_nan=False)
    origin: PointInput
    destination: PointInput
    departure_at_utc: AwareDatetime
    station_radius_m: float = Field(DEFAULT_STATION_RADIUS_M, strict=True, gt=0, le=MAX_RADIUS_M)
    station_limit: int = Field(DEFAULT_STATION_LIMIT, strict=True, ge=1, le=MAX_STATION_LIMIT)
    route_limit: int = Field(DEFAULT_ROUTE_LIMIT, strict=True, ge=1, le=MAX_RESULTS)


class RoutingStatus(BaseModel):
    ready: bool
    files_present: bool
    bikeshare_configured: bool
    max_station_limit: int = MAX_STATION_LIMIT
    max_route_limit: int = MAX_RESULTS
    max_station_radius_m: float = MAX_RADIUS_M


class SegmentView(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    mode: TravelMode
    origin: GeoPoint
    destination: GeoPoint
    network_path: tuple[GeoPoint, ...]
    network_distance_m: float
    origin_snap_distance_m: float
    destination_snap_distance_m: float
    estimated_distance_m: float
    estimated_duration_seconds: float
    snap_strategy: str
    approximate: bool
    access_verified: bool


class RouteView(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    mode: IntegratedTravelMode
    segments: tuple[SegmentView, ...]
    rental_station: NearbyItem | None
    return_station: NearbyItem | None
    rental_overhead_seconds: float
    return_overhead_seconds: float
    estimated_distance_m: float
    estimated_duration_seconds: float
    estimated_arrival_at_utc: AwareDatetime
    availability_guaranteed: bool


class RoutingResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    origin: GeoPoint
    destination: GeoPoint
    departure_at_utc: AwareDatetime
    walking_route: RouteView | None
    bikeshare_routes: tuple[RouteView, ...]
    providers: tuple[ProviderDataState, ...]
    bikeshare_available: bool
    partial: bool
    evaluated_combinations: int
    unavailable_combinations: int
    approximate: bool
    optimality_guaranteed: bool
    availability_guaranteed: bool
