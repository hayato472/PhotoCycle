from datetime import date, datetime, timedelta

from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    AwareDatetime,
    model_validator,
)

from src.model.astronomy import (
    CelestialBody,
    CelestialEventType,
    TimeWindowType,
    Observer,
)


class RequestDTO(BaseModel):

    model_config = ConfigDict(
        extra="forbid",
        allow_inf_nan=False,
    )


class ResponseDTO(BaseModel):

    model_config = ConfigDict(
        from_attributes=True,
        allow_inf_nan=False,
    )


# ==========================
# Observer
# ==========================

class ObserverRequest(RequestDTO):

    latitude: float = Field(
        ge=-90.0,
        le=90.0,
    )

    longitude: float = Field(
        ge=-180.0,
        le=180.0,
    )

    ellipsoid_height_m: float = Field(
        default=0.0,
        ge=-500.0,
        le=10000.0,
    )

    def to_model(self) -> Observer:

        return Observer(
            latitude=self.latitude,
            longitude=self.longitude,
            ellipsoid_height_m=self.ellipsoid_height_m,
        )


class ObserverResponse(ResponseDTO):

    latitude: float
    longitude: float
    ellipsoid_height_m: float


# ==========================
# Position
# ==========================

class PositionRequest(RequestDTO):

    body: CelestialBody
    observer: ObserverRequest
    datetime_value: AwareDatetime


class PositionBatchRequest(RequestDTO):

    body: CelestialBody
    observer: ObserverRequest

    datetimes: list[AwareDatetime] = Field(
        min_length=1,
        max_length=1000,
    )


class PositionResponse(ResponseDTO):

    body: CelestialBody
    observer: ObserverResponse

    datetime_utc: datetime

    azimuth_deg: float
    altitude_deg: float

    distance_km: float
    angular_diameter_deg: float

    phase_angle_deg: float | None = None
    illumination_percent: float | None = None

    refraction_applied: bool

    above_geometric_horizon: bool | None


class PositionBatchResponse(ResponseDTO):

    count: int
    positions: list[PositionResponse]


# ==========================
# Search period
# ==========================

class SearchPeriodRequest(RequestDTO):

    observer: ObserverRequest

    start: AwareDatetime
    end: AwareDatetime

    @model_validator(mode="after")
    def validate_period(self):

        if self.start >= self.end:

            raise ValueError(
                "Start must be earlier than end."
            )

        if (
            self.end - self.start
            > timedelta(days=31)
        ):

            raise ValueError(
                "Search period must not exceed 31 days."
            )

        return self


# ==========================
# Events
# ==========================

class EventsRequest(SearchPeriodRequest):

    body: CelestialBody


class EventResponse(ResponseDTO):

    event_type: CelestialEventType

    datetime_utc: datetime

    azimuth_deg: float
    altitude_deg: float


class EventsResponse(ResponseDTO):

    count: int
    events: list[EventResponse]


# ==========================
# Time windows
# ==========================

class TimeWindowsRequest(SearchPeriodRequest):

    pass


class TimeWindowResponse(ResponseDTO):

    window_type: TimeWindowType

    start_utc: datetime
    end_utc: datetime

    duration_seconds: float


class TimeWindowsResponse(ResponseDTO):

    count: int
    time_windows: list[TimeWindowResponse]


# ==========================
# Daily summary
# ==========================

class DailySummaryRequest(RequestDTO):

    observer: ObserverRequest

    local_date: date

    timezone_name: str = Field(
        default="Asia/Tokyo",
        min_length=1,
        max_length=100,
    )


class DailySummaryResponse(ResponseDTO):

    observer: ObserverResponse

    local_date: date
    timezone_name: str

    start_utc: datetime
    end_utc: datetime

    sun_events: list[EventResponse]
    moon_events: list[EventResponse]

    time_windows: list[TimeWindowResponse]

    terrain_checked: bool
    buildings_checked: bool
    weather_checked: bool


# ==========================
# Ephemeris / Status
# ==========================

class EphemerisInfoResponse(ResponseDTO):

    dataset: str
    provider: str

    size_bytes: int

    md5: str
    sha256: str

    start_jd: float
    end_jd: float

    time_scale: str
    segment_count: int


class AstronomyStatusResponse(ResponseDTO):

    ready: bool

    ephemeris: EphemerisInfoResponse | None = None

    supported_bodies: list[CelestialBody]

    max_position_batch_size: int

    max_search_days: int