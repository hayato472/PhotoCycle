from fastapi import (
    APIRouter,
    Depends,
    HTTPException,
    Request,
)

from src.model.astronomy import CelestialBody

from src.service.astronomy_service import (
    AstronomyService,
)

from src.dto.astronomy_dto import (
    PositionRequest,
    PositionResponse,
    PositionBatchRequest,
    PositionBatchResponse,
    EventsRequest,
    EventResponse,
    EventsResponse,
    TimeWindowsRequest,
    TimeWindowResponse,
    TimeWindowsResponse,
    DailySummaryRequest,
    DailySummaryResponse,
    EphemerisInfoResponse,
    AstronomyStatusResponse,
)


router = APIRouter(
    prefix="/api/astronomy",
    tags=["Astronomy"],
)


def get_astronomy_service(
    request: Request,
) -> AstronomyService:

    service = getattr(
        request.app.state,
        "astronomy_service",
        None,
    )

    if service is None or not service.is_ready:

        raise HTTPException(
            status_code=503,
            detail="Astronomy service is unavailable.",
        )

    return service


@router.get(
    "/status",
    response_model=AstronomyStatusResponse,
)
def get_status(request: Request):

    service = getattr(
        request.app.state,
        "astronomy_service",
        None,
    )

    ready = (
        service is not None
        and service.is_ready
    )

    ephemeris = None

    if ready:

        ephemeris = (
            EphemerisInfoResponse.model_validate(
                service.get_ephemeris_info()
            )
        )

    return AstronomyStatusResponse(
        ready=ready,
        ephemeris=ephemeris,
        supported_bodies=[
            CelestialBody.SUN,
            CelestialBody.MOON,
        ],
        max_position_batch_size=1000,
        max_search_days=31,
    )


@router.post(
    "/position",
    response_model=PositionResponse,
)
def get_position(
    payload: PositionRequest,
    service: AstronomyService = Depends(
        get_astronomy_service
    ),
):

    try:

        result = service.get_position(
            body=payload.body,
            observer=payload.observer.to_model(),
            datetime_value=payload.datetime_value,
        )

    except ValueError as error:

        raise HTTPException(
            status_code=422,
            detail=str(error),
        ) from error

    return PositionResponse.model_validate(
        result
    )


@router.post(
    "/positions",
    response_model=PositionBatchResponse,
)
def get_positions(
    payload: PositionBatchRequest,
    service: AstronomyService = Depends(
        get_astronomy_service
    ),
):

    try:

        results = service.get_positions(
            body=payload.body,
            observer=payload.observer.to_model(),
            datetimes=payload.datetimes,
        )

    except ValueError as error:

        raise HTTPException(
            status_code=422,
            detail=str(error),
        ) from error

    return PositionBatchResponse(
        count=len(results),
        positions=[
            PositionResponse.model_validate(result)
            for result in results
        ],
    )


@router.post(
    "/events",
    response_model=EventsResponse,
)
def get_events(
    payload: EventsRequest,
    service: AstronomyService = Depends(
        get_astronomy_service
    ),
):

    try:

        events = service.get_events(
            body=payload.body,
            observer=payload.observer.to_model(),
            start=payload.start,
            end=payload.end,
        )

    except ValueError as error:

        raise HTTPException(
            status_code=422,
            detail=str(error),
        ) from error

    return EventsResponse(
        count=len(events),
        events=[
            EventResponse.model_validate(event)
            for event in events
        ],
    )


@router.post(
    "/time-windows",
    response_model=TimeWindowsResponse,
)
def get_time_windows(
    payload: TimeWindowsRequest,
    service: AstronomyService = Depends(
        get_astronomy_service
    ),
):

    try:

        windows = service.get_time_windows(
            observer=payload.observer.to_model(),
            start=payload.start,
            end=payload.end,
        )

    except ValueError as error:

        raise HTTPException(
            status_code=422,
            detail=str(error),
        ) from error

    return TimeWindowsResponse(
        count=len(windows),
        time_windows=[
            TimeWindowResponse.model_validate(window)
            for window in windows
        ],
    )


@router.post(
    "/daily-summary",
    response_model=DailySummaryResponse,
)
def get_daily_summary(
    payload: DailySummaryRequest,
    service: AstronomyService = Depends(
        get_astronomy_service
    ),
):

    try:

        summary = service.get_daily_summary(
            observer=payload.observer.to_model(),
            local_date=payload.local_date,
            timezone_name=payload.timezone_name,
        )

    except ValueError as error:

        raise HTTPException(
            status_code=422,
            detail=str(error),
        ) from error

    return DailySummaryResponse.model_validate(
        summary
    )