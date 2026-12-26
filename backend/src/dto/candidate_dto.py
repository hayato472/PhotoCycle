from pydantic import Field

from src.dto.astronomy_dto import (
    RequestDTO,
    ResponseDTO,
)

from src.model.shooting_candidate import (
    CandidateCategory,
)


DEFAULT_RADIUS_M = 1000.0
DEFAULT_LIMIT = 100
MAX_RADIUS_M = 10000.0
MAX_LIMIT = 10000


class NearbyCandidatesRequest(RequestDTO):

    latitude: float = Field(
        ge=-90.0,
        le=90.0,
        strict=True,
    )

    longitude: float = Field(
        ge=-180.0,
        le=180.0,
        strict=True,
    )

    radius_m: float = Field(
        default=DEFAULT_RADIUS_M,
        gt=0.0,
        le=MAX_RADIUS_M,
        strict=True,
    )

    limit: int = Field(
        default=DEFAULT_LIMIT,
        ge=1,
        le=MAX_LIMIT,
        strict=True,
    )

    categories: set[CandidateCategory] | None = None


class ShootingCandidateResponse(ResponseDTO):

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

    access_verified: bool
    elevation_verified: bool


class NearbyCandidateResponse(ResponseDTO):

    candidate: ShootingCandidateResponse
    distance_m: float


class NearbyCandidatesResponse(ResponseDTO):

    count: int
    latitude: float
    longitude: float
    radius_m: float

    distance_type: str = "projected_straight_line"

    results: list[NearbyCandidateResponse]


class CandidateStatusResponse(ResponseDTO):

    ready: bool
    candidate_count: int

    supported_categories: list[CandidateCategory]

    default_radius_m: float = DEFAULT_RADIUS_M
    default_limit: int = DEFAULT_LIMIT

    max_radius_m: float = MAX_RADIUS_M
    max_limit: int = MAX_LIMIT

    projected_crs: str = "EPSG:6677"

    access_verified: bool = False
    elevation_verified: bool = False
    vertical_epoch_verified: bool = False
