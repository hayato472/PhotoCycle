from pydantic import AwareDatetime, Field

from src.dto.astronomy_dto import (
    RequestDTO,
    ResponseDTO,
)

from src.dto.celestial_visibility_dto import (
    VisibilityCheckResponse,
)

from src.model.elevation import (
    DEMSource,
    ElevationStatus,
    InterpolationMethod,
)

from src.model.astronomy import CelestialBody

from src.algorithm.visibility.disk_sampling import (
    SamplingQuality,
    DEFAULT_QUALITY,
)


MAX_ELEVATION_BATCH_SIZE = 1000

DEFAULT_EYE_HEIGHT_M = 1.5


class GroundElevationRequest(RequestDTO):

    latitude: float = Field(
        ge=-85.05112878,
        le=85.05112878,
        strict=True,
    )

    longitude: float = Field(
        ge=-180.0,
        le=180.0,
        strict=True,
    )

    interpolation: InterpolationMethod = (
        InterpolationMethod.BILINEAR
    )


class ObserverElevationRequest(GroundElevationRequest):

    eye_height_m: float = Field(
        default=DEFAULT_EYE_HEIGHT_M,
        ge=0.0,
        le=10.0,
        strict=True,
    )


class ElevationPointRequest(RequestDTO):

    latitude: float = Field(
        ge=-85.05112878,
        le=85.05112878,
        strict=True,
    )

    longitude: float = Field(
        ge=-180.0,
        le=180.0,
        strict=True,
    )


class ElevationBatchRequest(RequestDTO):

    points: list[ElevationPointRequest] = Field(
        min_length=1,
        max_length=MAX_ELEVATION_BATCH_SIZE,
    )

    interpolation: InterpolationMethod = (
        InterpolationMethod.BILINEAR
    )


class GroundElevationResponse(ResponseDTO):

    latitude: float
    longitude: float

    status: ElevationStatus

    available: bool

    ground_elevation_m: float | None

    source: DEMSource | None

    interpolation: InterpolationMethod

    vertical_reference: str


class ObserverElevationResponse(ResponseDTO):

    ground: GroundElevationResponse

    available: bool

    eye_height_m: float

    orthometric_height_m: float | None

    ellipsoid_height_m: float | None

    geoid_height_m: float | None


class ElevationBatchResponse(ResponseDTO):

    count: int

    available_count: int

    results: list[GroundElevationResponse]


class ElevationStatusResponse(ResponseDTO):

    ready: bool

    ground_ready: bool

    observer_ready: bool

    supported_interpolations: list[InterpolationMethod]

    default_interpolation: InterpolationMethod = (
        InterpolationMethod.BILINEAR
    )

    default_eye_height_m: float = DEFAULT_EYE_HEIGHT_M

    max_batch_size: int = MAX_ELEVATION_BATCH_SIZE

    vertical_reference: str = "orthometric"

    vertical_epoch_verified: bool = False


class AutoVisibilityRequest(ObserverElevationRequest):

    body: CelestialBody

    datetime_value: AwareDatetime

    quality: SamplingQuality = DEFAULT_QUALITY


class AutoVisibilityResponse(ResponseDTO):

    available: bool

    elevation: ObserverElevationResponse

    visibility: VisibilityCheckResponse | None
