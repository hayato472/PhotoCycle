from dataclasses import dataclass
from enum import Enum


class CandidateCategory(str, Enum):
    FOOTWAY = "footway"
    PEDESTRIAN_AREA = "pedestrian_area"
    PARK = "park"
    GARDEN = "garden"
    SQUARE = "square"
    RECREATION_GROUND = "recreation_ground"
    VIEWPOINT = "viewpoint"
    PUBLIC_SPACE = "public_space"


@dataclass(frozen=True, slots=True)
class ShootingCandidate:
    candidate_id: str
    osm_id: str
    category: CandidateCategory
    name: str | None
    priority: int

    latitude: float
    longitude: float

    projected_east_m: float
    projected_north_m: float

    ground_elevation_m: float
    eye_height_m: float
    orthometric_height_m: float
    ellipsoid_height_m: float
    geoid_height_m: float

    dem_source: str

    access_verified: bool = False
    elevation_verified: bool = False


@dataclass(frozen=True, slots=True)
class NearbyCandidate:
    candidate: ShootingCandidate
    distance_m: float
