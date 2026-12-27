from bisect import bisect_left
from datetime import datetime, timezone
from threading import Lock
from time import monotonic

from src.client.open_meteo_client import (
    OpenMeteoClient,
    WeatherProviderError,
)

from src.model.weather import (
    WeatherForecast,
    WeatherResult,
)


class WeatherForecastRangeError(ValueError):
    pass


class WeatherService:

    def __init__(
        self,
        client: OpenMeteoClient,
        latitude: float = 35.455,
        longitude: float = 139.635,
        forecast_days: int = 7,
        cache_ttl_seconds: int = 1800,
        max_stale_seconds: int = 7200,
        retry_cooldown_seconds: int = 60,
    ):

        self.client = client

        self.latitude = latitude
        self.longitude = longitude

        self.forecast_days = forecast_days

        self.cache_ttl_seconds = cache_ttl_seconds
        self.max_stale_seconds = max_stale_seconds
        self.retry_cooldown_seconds = (
            retry_cooldown_seconds
        )

        self._forecast = None
        self._cached_at = None
        self._retry_after = 0.0

        self._lock = Lock()

    def close(self):
        self.client.close()

    @property
    def has_cache(self) -> bool:
        with self._lock:
            return self._forecast is not None

    def get_status(self):

        with self._lock:

            forecast = self._forecast

            age = (
                None
                if self._cached_at is None
                else monotonic() - self._cached_at
            )

            return {
                "configured": True,
                "provider": "Open-Meteo",
                "has_cache": forecast is not None,
                "cache_fresh": (
                    age is not None
                    and age < self.cache_ttl_seconds
                ),
                "cache_age_seconds": age,
                "cache_ttl_seconds": (
                    self.cache_ttl_seconds
                ),
                "forecast_days": self.forecast_days,
                "latitude": self.latitude,
                "longitude": self.longitude,
                "forecast_start_utc": (
                    forecast.hourly[0].datetime_utc
                    if forecast else None
                ),
                "forecast_end_utc": (
                    forecast.hourly[-1].datetime_utc
                    if forecast else None
                ),
            }

    def get_forecast(
        self,
    ) -> tuple[WeatherForecast, bool]:

        with self._lock:

            now = monotonic()

            age = (
                None
                if self._cached_at is None
                else now - self._cached_at
            )

            if (
                self._forecast is not None
                and age < self.cache_ttl_seconds
            ):
                return self._forecast, False

            if now < self._retry_after:

                if (
                    self._forecast is not None
                    and age <= self.max_stale_seconds
                ):
                    return self._forecast, True

                raise WeatherProviderError(
                    "Weather provider temporarily unavailable"
                )

            try:

                forecast = self.client.fetch_forecast(
                    latitude=self.latitude,
                    longitude=self.longitude,
                    forecast_days=self.forecast_days,
                )

            except WeatherProviderError:

                self._retry_after = (
                    monotonic()
                    + self.retry_cooldown_seconds
                )

                if (
                    self._forecast is not None
                    and (
                        monotonic() - self._cached_at
                    ) <= self.max_stale_seconds
                ):
                    return self._forecast, True

                raise

            self._forecast = forecast
            self._cached_at = monotonic()
            self._retry_after = 0.0

            return forecast, False

    @staticmethod
    def _normalize_datetime(value):

        if (
            value.tzinfo is None
            or value.utcoffset() is None
        ):
            raise ValueError(
                "Timezone-aware datetime is required"
            )

        return value.astimezone(timezone.utc)

    @staticmethod
    def _select_weather(
        forecast,
        datetime_utc,
    ):

        times = [
            item.datetime_utc
            for item in forecast.hourly
        ]

        if not times[0] <= datetime_utc <= times[-1]:
            raise WeatherForecastRangeError(
                "Requested time is outside forecast coverage"
            )

        index = bisect_left(
            times,
            datetime_utc,
        )

        if index == 0:
            return forecast.hourly[0]

        if index == len(times):
            return forecast.hourly[-1]

        before = times[index - 1]
        after = times[index]

        if datetime_utc - before <= after - datetime_utc:
            return forecast.hourly[index - 1]

        return forecast.hourly[index]

    def _create_result(
        self,
        forecast,
        stale,
        datetime_utc,
    ):

        weather = self._select_weather(
            forecast,
            datetime_utc,
        )

        return WeatherResult(
            requested_datetime_utc=datetime_utc,
            weather=weather,
            forecast_latitude=(
                forecast.requested_latitude
            ),
            forecast_longitude=(
                forecast.requested_longitude
            ),
            model_latitude=forecast.model_latitude,
            model_longitude=forecast.model_longitude,
            fetched_at_utc=forecast.fetched_at_utc,
            stale=stale,
        )

    def get_weather(
        self,
        datetime_value: datetime,
    ) -> WeatherResult:

        datetime_utc = self._normalize_datetime(
            datetime_value
        )

        forecast, stale = self.get_forecast()

        return self._create_result(
            forecast,
            stale,
            datetime_utc,
        )

    def get_weather_batch(
        self,
        datetimes: list[datetime],
    ) -> list[WeatherResult]:

        if not 1 <= len(datetimes) <= 1000:
            raise ValueError(
                "Invalid weather batch size"
            )

        normalized = [
            self._normalize_datetime(value)
            for value in datetimes
        ]

        forecast, stale = self.get_forecast()

        return [
            self._create_result(
                forecast,
                stale,
                datetime_utc,
            )
            for datetime_utc in normalized
        ]