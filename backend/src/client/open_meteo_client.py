import math

from datetime import datetime, timezone

import httpx

from src.model.weather import (
    HourlyWeather,
    WeatherForecast,
)


WEATHER_UNITS = {
    "temperature_2m": "°C",
    "cloud_cover": "%",
    "cloud_cover_low": "%",
    "cloud_cover_mid": "%",
    "cloud_cover_high": "%",
    "visibility": "m",
    "precipitation": "mm",
    "precipitation_probability": "%",
    "shortwave_radiation": "W/m²",
    "direct_normal_irradiance": "W/m²",
    "wind_speed_10m": "m/s",
    "wind_gusts_10m": "m/s",
    "weather_code": "wmo code",
}

WEATHER_VARIABLES = tuple(WEATHER_UNITS)

PERCENT_VARIABLES = {
    "cloud_cover",
    "cloud_cover_low",
    "cloud_cover_mid",
    "cloud_cover_high",
    "precipitation_probability",
}


class WeatherProviderError(RuntimeError):
    pass


class OpenMeteoClient:

    def __init__(
        self,
        base_url: str,
        timeout_seconds: float = 10.0,
        transport=None,
    ):

        self._client = httpx.Client(
            base_url=base_url.rstrip("/") + "/",
            timeout=timeout_seconds,
            transport=transport,
        )

    def close(self):
        self._client.close()

    @staticmethod
    def _parse_number(value, variable):

        if value is None:
            return None

        if (
            isinstance(value, bool)
            or not isinstance(value, (int, float))
            or not math.isfinite(value)
        ):
            raise ValueError(
                f"Invalid weather value: {variable}"
            )

        if variable in PERCENT_VARIABLES:
            if not 0 <= value <= 100:
                raise ValueError(
                    f"Invalid percentage: {variable}"
                )

        elif variable == "weather_code":

            if value < 0 or int(value) != value:
                raise ValueError(
                    "Invalid weather code"
                )

            return int(value)

        elif variable != "temperature_2m":

            if value < 0:
                raise ValueError(
                    f"Negative weather value: {variable}"
                )

        return float(value)

    def fetch_forecast(
        self,
        latitude: float,
        longitude: float,
        forecast_days: int = 7,
    ) -> WeatherForecast:

        params = {
            "latitude": latitude,
            "longitude": longitude,
            "hourly": ",".join(WEATHER_VARIABLES),
            "timezone": "GMT",
            "forecast_days": forecast_days,
            "wind_speed_unit": "ms",
        }

        try:

            response = self._client.get(
                "forecast",
                params=params,
            )

            response.raise_for_status()

            data = response.json()

            return self._parse_response(
                data=data,
                latitude=latitude,
                longitude=longitude,
            )

        except (
            httpx.HTTPError,
            ValueError,
            TypeError,
            KeyError,
            OverflowError,
        ) as error:

            raise WeatherProviderError(
                "Failed to retrieve valid weather forecast"
            ) from error

    def _parse_response(
        self,
        data,
        latitude,
        longitude,
    ):

        if not isinstance(data, dict):
            raise ValueError(
                "Unexpected response format"
            )

        if data["utc_offset_seconds"] != 0:
            raise ValueError(
                "Unexpected timezone offset"
            )

        hourly = data["hourly"]
        units = data["hourly_units"]

        times = hourly["time"]

        if not times:
            raise ValueError(
                "Empty weather forecast"
            )

        count = len(times)

        for variable in WEATHER_VARIABLES:

            if units[variable] != WEATHER_UNITS[variable]:
                raise ValueError(
                    f"Unexpected unit: {variable}"
                )

            if len(hourly[variable]) != count:
                raise ValueError(
                    f"Invalid array length: {variable}"
                )

        records = []
        previous_time = None

        for index, time_value in enumerate(times):

            timestamp = datetime.fromisoformat(
                time_value
            )

            if timestamp.tzinfo is None:
                timestamp = timestamp.replace(
                    tzinfo=timezone.utc
                )
            else:
                timestamp = timestamp.astimezone(
                    timezone.utc
                )

            if (
                previous_time is not None
                and (
                    timestamp - previous_time
                ).total_seconds() != 3600
            ):
                raise ValueError(
                    "Invalid hourly time interval"
                )

            values = {
                variable: self._parse_number(
                    hourly[variable][index],
                    variable,
                )
                for variable in WEATHER_VARIABLES
            }

            records.append(
                HourlyWeather(
                    datetime_utc=timestamp,
                    **values,
                )
            )

            previous_time = timestamp

        model_latitude = float(data["latitude"])
        model_longitude = float(data["longitude"])

        if not (
            -90 <= model_latitude <= 90
            and -180 <= model_longitude <= 180
        ):
            raise ValueError(
                "Invalid weather model coordinates"
            )

        elevation = data.get("elevation")

        if elevation is not None:
            elevation = float(elevation)

            if not math.isfinite(elevation):
                raise ValueError(
                    "Invalid model elevation"
                )

        return WeatherForecast(
            requested_latitude=latitude,
            requested_longitude=longitude,
            model_latitude=model_latitude,
            model_longitude=model_longitude,
            model_elevation_m=elevation,
            fetched_at_utc=datetime.now(timezone.utc),
            hourly=tuple(records),
        )