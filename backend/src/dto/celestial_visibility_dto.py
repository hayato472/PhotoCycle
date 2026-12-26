"""Request and response DTOs for celestial visibility."""

from datetime import datetime, timedelta

from pydantic import (
    AwareDatetime,
    Field,
    model_validator,
)

from src.dto.astronomy_dto import (
    RequestDTO,
    ResponseDTO,
    PositionResponse,
)

from src.model.astronomy import CelestialBody
from src.model.vertical_datum import HeightReference

from src.algorithm.visibility.disk_sampling import (
    SamplingQuality,
    DEFAULT_QUALITY,
)


MAX_BATCH_SIZE = 100
MAX_WINDOW_EVALUATIONS = 300
MAX_SEARCH_HOURS = 24


class ObservationRequest(RequestDTO):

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

    height_m: float = Field(
        ge=-500.0,
        le=10000.0,
        strict=True,
    )

    height_reference: HeightReference

    body: CelestialBody

    quality: SamplingQuality = DEFAULT_QUALITY


class VisibilityCheckRequest(ObservationRequest):

    datetime_value: AwareDatetime


class VisibilityBatchRequest(RequestDTO):

    observations: list[VisibilityCheckRequest] = Field(
        min_length=1,
        max_length=MAX_BATCH_SIZE,
    )


class VisibilityWindowsRequest(ObservationRequest):

    start: AwareDatetime

    end: AwareDatetime

    step_minutes: int = Field(
        default=5,
        ge=1,
        le=60,
        strict=True,
    )

    min_visible_fraction: float = Field(
        default=0.9,
        ge=0.0,
        le=1.0,
        strict=True,
    )

    max_unknown_fraction: float = Field(
        default=0.0,
        ge=0.0,
        le=1.0,
        strict=True,
    )

    @model_validator(mode="after")
    def validate_period(self):

        duration = self.end - self.start

        if duration <= timedelta(0):
            raise ValueError(
                "Start must be earlier than end."
            )

        if duration > timedelta(
            hours=MAX_SEARCH_HOURS
        ):
            raise ValueError(
                "Search period must not exceed 24 hours."
            )

        step = timedelta(
            minutes=self.step_minutes
        )

        evaluations = (
            (duration + step - timedelta(microseconds=1))
            // step
        )

        if evaluations > MAX_WINDOW_EVALUATIONS:
            raise ValueError(
                "Search must not exceed 300 evaluations."
            )

        return self


class HeightConversionResponse(ResponseDTO):

    latitude: float
    longitude: float

    ellipsoid_height_m: float
    orthometric_height_m: float
    geoid_height_m: float

    input_reference: HeightReference

    geoid_model: str
    geoid_version: str

    geographic_crs: str
    vertical_crs: str


class VisibilityCheckResponse(ResponseDTO):

    position: PositionResponse

    height_conversion: HeightConversionResponse

    visible_fraction: float
    blocked_fraction: float
    below_horizon_fraction: float
    unknown_fraction: float

    sample_count: int

    clear_count: int
    blocked_count: int
    below_horizon_count: int
    unknown_count: int

    sampled_fully_clear: bool

    local_origin: tuple[float, float, float]

    grid_azimuth_deg: float

    mesh_code: str
    inside_coverage: bool

    quality: SamplingQuality

    coverage_scope: str

    terrain_checked: bool
    weather_checked: bool
    full_visibility_confirmed: bool

    @classmethod
    def from_result(cls, result):

        visibility = result.visibility

        return cls(
            position=PositionResponse.model_validate(
                result.position
            ),

            height_conversion=(
                HeightConversionResponse.model_validate(
                    result.height_conversion
                )
            ),

            visible_fraction=visibility.clear_fraction,
            blocked_fraction=visibility.blocked_fraction,
            below_horizon_fraction=(
                visibility.below_horizon_fraction
            ),
            unknown_fraction=visibility.unknown_fraction,

            sample_count=(
                visibility.clear_count
                + visibility.blocked_count
                + visibility.below_horizon_count
                + visibility.unknown_count
            ),

            clear_count=visibility.clear_count,
            blocked_count=visibility.blocked_count,
            below_horizon_count=(
                visibility.below_horizon_count
            ),
            unknown_count=visibility.unknown_count,

            sampled_fully_clear=(
                visibility.sampled_fully_clear
            ),

            local_origin=result.local_origin,
            grid_azimuth_deg=result.grid_azimuth_deg,

            mesh_code=result.mesh_code,
            inside_coverage=result.inside_coverage,

            quality=result.quality,

            coverage_scope=result.coverage_scope,

            terrain_checked=result.terrain_checked,
            weather_checked=result.weather_checked,
            full_visibility_confirmed=(
                result.full_visibility_confirmed
            ),
        )


class VisibilityBatchResponse(ResponseDTO):

    count: int

    results: list[VisibilityCheckResponse]


class VisibilityWindowResponse(ResponseDTO):

    start_utc: datetime

    last_matching_sample_utc: datetime

    sample_count: int

    min_visible_fraction: float

    mean_visible_fraction: float

    max_visible_fraction: float

    max_unknown_fraction: float


class VisibilityWindowsResponse(ResponseDTO):

    body: CelestialBody

    start_utc: datetime
    end_utc: datetime

    step_minutes: int

    evaluation_count: int

    min_visible_fraction: float
    max_unknown_fraction: float

    quality: SamplingQuality

    windows: list[VisibilityWindowResponse]

    samples: list[VisibilityCheckResponse]

    approximate: bool = True

    terrain_checked: bool = False
    weather_checked: bool = False


class VisibilityStatusResponse(ResponseDTO):

    ready: bool

    supported_bodies: list[CelestialBody]

    supported_qualities: list[SamplingQuality]

    default_quality: SamplingQuality

    max_batch_size: int

    max_search_hours: int

    max_window_evaluations: int

    terrain_checked: bool = False

    weather_checked: bool = False
