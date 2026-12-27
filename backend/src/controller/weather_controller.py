from fastapi import (
    APIRouter,
    Depends,
    HTTPException,
    Request,
)

from src.client.open_meteo_client import (
    WeatherProviderError,
)

from src.dto.weather_dto import (
    WeatherRequest,
    WeatherBatchRequest,
    WeatherResponse,
    WeatherBatchResponse,
    WeatherForecastResponse,
    WeatherStatusResponse,
    HourlyWeatherResponse,
)

from src.service.weather_service import WeatherService


router = APIRouter(
    prefix="/api/weather",
    tags=["Weather"],
)


def get_weather_service(
    request: Request,
) -> WeatherService:

    service = getattr(
        request.app.state,
        "weather_service",
        None,
    )

    if service is None:

        raise HTTPException(
            status_code=503,
            detail="Weather service is unavailable",
        )

    return service


@router.get(
    "/status",
    response_model=WeatherStatusResponse,
)
def get_status(
    service: WeatherService = Depends(
        get_weather_service
    ),
):

    return service.get_status()


@router.get(
    "/forecast",
    response_model=WeatherForecastResponse,
)
def get_forecast(
    service: WeatherService = Depends(
        get_weather_service
    ),
):

    try:

        forecast, stale = service.get_forecast()

        return WeatherForecastResponse(
            requested_latitude=(
                forecast.requested_latitude
            ),
            requested_longitude=(
                forecast.requested_longitude
            ),
            model_latitude=forecast.model_latitude,
            model_longitude=forecast.model_longitude,
            model_elevation_m=(
                forecast.model_elevation_m
            ),
            fetched_at_utc=forecast.fetched_at_utc,
            provider=forecast.provider,
            stale=stale,
            hourly=[
                HourlyWeatherResponse.model_validate(
                    item
                )
                for item in forecast.hourly
            ],
        )

    except WeatherProviderError as error:

        raise HTTPException(
            status_code=503,
            detail=str(error),
        ) from error


@router.post(
    "/at",
    response_model=WeatherResponse,
)
def get_weather_at(
    body: WeatherRequest,
    service: WeatherService = Depends(
        get_weather_service
    ),
):

    try:

        result = service.get_weather(
            body.datetime_value
        )

        return WeatherResponse.model_validate(
            result
        )

    except WeatherProviderError as error:

        raise HTTPException(
            status_code=503,
            detail=str(error),
        ) from error

    except ValueError as error:

        raise HTTPException(
            status_code=422,
            detail=str(error),
        ) from error


@router.post(
    "/batch",
    response_model=WeatherBatchResponse,
)
def get_weather_batch(
    body: WeatherBatchRequest,
    service: WeatherService = Depends(
        get_weather_service
    ),
):

    try:

        results = service.get_weather_batch(
            body.datetimes
        )

        return WeatherBatchResponse(
            count=len(results),
            results=[
                WeatherResponse.model_validate(
                    result
                )
                for result in results
            ],
        )

    except WeatherProviderError as error:

        raise HTTPException(
            status_code=503,
            detail=str(error),
        ) from error

    except ValueError as error:

        raise HTTPException(
            status_code=422,
            detail=str(error),
        ) from error