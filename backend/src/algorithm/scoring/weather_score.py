from dataclasses import dataclass
import math

from src.model.astronomy import CelestialBody
from src.model.weather import WeatherResult


@dataclass(frozen=True, slots=True)
class WeatherScore:

    score: float | None

    cloud_score: float | None
    visibility_score: float | None
    precipitation_score: float | None
    radiation_score: float | None
    wind_score: float | None

    available: bool
    stale: bool

    data_coverage: float

    approximate: bool = True


def _clip(value):

    return max(0.0, min(1.0, float(value)))


def _valid(value):

    return (
        value is not None
        and math.isfinite(value)
    )


def calculate_weather_score(
    result: WeatherResult | None,
    body: CelestialBody,
    altitude_deg: float,
) -> WeatherScore:

    if not isinstance(body, CelestialBody):
        raise ValueError("Invalid celestial body")

    if (
        not math.isfinite(altitude_deg)
        or not -90 <= altitude_deg <= 90
    ):
        raise ValueError("Invalid celestial altitude")

    if result is None:

        return WeatherScore(
            score=None,
            cloud_score=None,
            visibility_score=None,
            precipitation_score=None,
            radiation_score=None,
            wind_score=None,
            available=False,
            stale=False,
            data_coverage=0.0,
        )

    weather = result.weather

    cloud_score = None
    visibility_score = None
    precipitation_score = None
    radiation_score = None
    wind_score = None

    # Cloud cover
    if _valid(weather.cloud_cover):

        cloud_score = _clip(
            1.0 - weather.cloud_cover / 100.0
        )

    # Visibility: 20 km or more receives full score
    if _valid(weather.visibility):

        visibility_score = _clip(
            weather.visibility / 20000.0
        )

    # Precipitation probability and amount
    rain_scores = []

    if _valid(weather.precipitation_probability):

        rain_scores.append(
            _clip(
                1.0
                - weather.precipitation_probability / 100.0
            )
        )

    if _valid(weather.precipitation):

        rain_scores.append(
            _clip(
                1.0 - weather.precipitation / 2.0
            )
        )

    if rain_scores:

        precipitation_score = min(rain_scores)

    # Direct normal irradiance for solar photography
    if (
        body == CelestialBody.SUN
        and altitude_deg >= 5.0
        and _valid(weather.direct_normal_irradiance)
    ):

        radiation_score = _clip(
            weather.direct_normal_irradiance / 600.0
        )

    # Wind conditions
    if _valid(weather.wind_speed_10m):

        wind_score = _clip(
            (12.0 - weather.wind_speed_10m) / 9.0
        )

    if body == CelestialBody.SUN:

        weights = {
            "cloud": 0.45,
            "visibility": 0.20,
            "precipitation": 0.15,
            "radiation": 0.15,
            "wind": 0.05,
        }

        # Avoid penalizing sunrise and sunset
        # solely because of low irradiance.
        if altitude_deg < 5.0:

            weights["cloud"] += weights["radiation"]
            weights["radiation"] = 0.0

    else:

        weights = {
            "cloud": 0.55,
            "visibility": 0.25,
            "precipitation": 0.15,
            "radiation": 0.0,
            "wind": 0.05,
        }

    scores = {
        "cloud": cloud_score,
        "visibility": visibility_score,
        "precipitation": precipitation_score,
        "radiation": radiation_score,
        "wind": wind_score,
    }

    available_weight = sum(
        weight
        for key, weight in weights.items()
        if scores[key] is not None
    )

    weighted_score = sum(
        weights[key] * value
        for key, value in scores.items()
        if value is not None
    )

    # Do not produce a reliable-looking score
    # from insufficient weather information.
    available = (
        available_weight >= 0.60
        and cloud_score is not None
    )

    score = (
        _clip(weighted_score / available_weight)
        if available
        else None
    )

    return WeatherScore(
        score=score,
        cloud_score=cloud_score,
        visibility_score=visibility_score,
        precipitation_score=precipitation_score,
        radiation_score=radiation_score,
        wind_score=wind_score,
        available=available,
        stale=result.stale,
        data_coverage=_clip(available_weight),
    )