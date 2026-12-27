from dataclasses import dataclass
from datetime import datetime


@dataclass(frozen=True, slots=True)
class HourlyWeather:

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


@dataclass(frozen=True, slots=True)
class WeatherForecast:

    requested_latitude: float
    requested_longitude: float

    model_latitude: float
    model_longitude: float
    model_elevation_m: float | None

    fetched_at_utc: datetime

    hourly: tuple[HourlyWeather, ...]

    provider: str = "Open-Meteo"


@dataclass(frozen=True, slots=True)
class WeatherResult:

    requested_datetime_utc: datetime

    weather: HourlyWeather

    forecast_latitude: float
    forecast_longitude: float

    model_latitude: float
    model_longitude: float

    fetched_at_utc: datetime

    stale: bool

    provider: str = "Open-Meteo"

    spatially_approximated: bool = True

    temporal_method: str = "nearest_hour"

    visibility_confirmed: bool = False