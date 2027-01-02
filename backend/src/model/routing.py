"""Immutable coordinates and estimated road route results."""
from dataclasses import dataclass
from enum import Enum
from src.algorithm.bikeshare.coordinates import validate_coordinates


class TravelMode(str, Enum):
    WALK = "walk"
    BIKE = "bike"


@dataclass(frozen=True, slots=True)
class GeoPoint:
    latitude: float
    longitude: float

    def __post_init__(self):
        validate_coordinates(self.latitude, self.longitude)


@dataclass(frozen=True, slots=True)
class RoadRoute:
    mode: TravelMode
    origin: GeoPoint
    destination: GeoPoint
    network_path: tuple[GeoPoint, ...]
    network_distance_m: float
    origin_snap_distance_m: float
    destination_snap_distance_m: float
    estimated_duration_seconds: float
    snap_strategy: str = "nearest"

    @property
    def estimated_distance_m(self) -> float:
        return (self.network_distance_m + self.origin_snap_distance_m
                + self.destination_snap_distance_m)

    @property
    def approximate(self) -> bool:
        return True

    @property
    def access_verified(self) -> bool:
        return False
