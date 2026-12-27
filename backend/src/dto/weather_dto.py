from datetime import datetime

from pydantic import (
    AwareDatetime,
    BaseModel,
    ConfigDict,
    Field,
)


class WeatherRequest(BaseModel):

    model_config = ConfigDict(extra="forbid")

    datetime_value: AwareDatetime


class WeatherBatchRequest(BaseModel):

    model_config = ConfigDict(extra="forbid")

    datetimes: list[AwareDatetime] = Field(
        min_length=1,
        max_length=1000,
    )


class HourlyWeatherResponse(BaseModel):

    model_config = ConfigDict(from_attributes=True)

    datetime_utc: datetime

    temperature_2m: float | None
    cloud_cover: float | None
    cloud_cover_low: float | None
    cloud_cover_mid: float | None
    cloud_cover_high: float | None

    visibility: float | None
    precipitation: float | None
    precipitation_probability: float | None

    shortwave_radiation: float | None
    direct_normal_irradiance: float | None

    wind_speed_10m: float | None
    wind_gusts_10m: float | None

    weather_code: int | None


class WeatherResponse(BaseModel):

    model_config = ConfigDict(from_attributes=True)

    requested_datetime_utc: datetime

    weather: HourlyWeatherResponse

    forecast_latitude: float
    forecast_longitude: float

    model_latitude: float
    model_longitude: float

    fetched_at_utc: datetime

    stale: bool
    provider: str

    spatially_approximated: bool
    temporal_method: str
    visibility_confirmed: bool


class WeatherForecastResponse(BaseModel):

    model_config = ConfigDict(from_attributes=True)

    requested_latitude: float
    requested_longitude: float

    model_latitude: float
    model_longitude: float
    model_elevation_m: float | None

    fetched_at_utc: datetime

    provider: str
    stale: bool

    hourly: list[HourlyWeatherResponse]


class WeatherBatchResponse(BaseModel):

    count: int

    results: list[WeatherResponse]


class WeatherStatusResponse(BaseModel):

    configured: bool
    provider: str

    has_cache: bool
    cache_fresh: bool

    cache_age_seconds: float | None
    cache_ttl_seconds: int

    forecast_days: int

    latitude: float
    longitude: float

    forecast_start_utc: datetime | None
    forecast_end_utc: datetime | None