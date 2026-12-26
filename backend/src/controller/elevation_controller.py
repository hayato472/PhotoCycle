from fastapi import (
    APIRouter,
    Depends,
    HTTPException,
    Request,
)

from src.dto.elevation_dto import (
    GroundElevationRequest,
    GroundElevationResponse,
    ObserverElevationRequest,
    ObserverElevationResponse,
    ElevationBatchRequest,
    ElevationBatchResponse,
    ElevationStatusResponse,
)

from src.model.elevation import InterpolationMethod

from src.repository.dem_repository import DEMRepository

from src.service.elevation_service import ElevationService


router = APIRouter(
    prefix="/api/elevation",
    tags=["Elevation"],
)


def get_repository(request: Request) -> DEMRepository:

    repository = getattr(
        request.app.state,
        "dem_repository",
        None,
    )

    if repository is None or not repository.is_loaded:

        raise HTTPException(
            status_code=503,
            detail="DEM repository is unavailable.",
        )

    return repository


def get_elevation_service(
    request: Request,
) -> ElevationService:

    service = getattr(
        request.app.state,
        "elevation_service",
        None,
    )

    if service is None or not service.is_ready:

        raise HTTPException(
            status_code=503,
            detail="Observer elevation service is unavailable.",
        )

    return service


@router.get(
    "/status",
    response_model=ElevationStatusResponse,
)
def get_status(request: Request):

    repository = getattr(
        request.app.state,
        "dem_repository",
        None,
    )

    service = getattr(
        request.app.state,
        "elevation_service",
        None,
    )

    ground_ready = (
        repository is not None
        and repository.is_loaded
    )

    observer_ready = (
        service is not None
        and service.is_ready
    )

    return ElevationStatusResponse(
        ready=observer_ready,
        ground_ready=ground_ready,
        observer_ready=observer_ready,
        supported_interpolations=list(
            InterpolationMethod
        ),
    )


@router.post(
    "/ground",
    response_model=GroundElevationResponse,
)
def get_ground(
    payload: GroundElevationRequest,
    repository: DEMRepository = Depends(
        get_repository
    ),
):

    try:

        result = repository.get_elevation(
            **payload.model_dump(mode="python")
        )

    except ValueError as error:

        raise HTTPException(
            status_code=422,
            detail=str(error),
        ) from error

    return GroundElevationResponse.model_validate(
        result
    )


@router.post(
    "/observer",
    response_model=ObserverElevationResponse,
)
def get_observer(
    payload: ObserverElevationRequest,
    service: ElevationService = Depends(
        get_elevation_service
    ),
):

    try:

        result = service.get_observer_elevation(
            **payload.model_dump(mode="python")
        )

    except ValueError as error:

        raise HTTPException(
            status_code=422,
            detail=str(error),
        ) from error

    return ObserverElevationResponse.model_validate(
        result
    )


@router.post(
    "/batch",
    response_model=ElevationBatchResponse,
)
def get_batch(
    payload: ElevationBatchRequest,
    repository: DEMRepository = Depends(
        get_repository
    ),
):

    try:

        results = repository.get_elevations(
            latitudes=[
                point.latitude
                for point in payload.points
            ],
            longitudes=[
                point.longitude
                for point in payload.points
            ],
            interpolation=payload.interpolation,
        )

    except ValueError as error:

        raise HTTPException(
            status_code=422,
            detail=str(error),
        ) from error

    return ElevationBatchResponse(
        count=len(results),
        available_count=sum(
            result.available
            for result in results
        ),
        results=[
            GroundElevationResponse.model_validate(
                result
            )
            for result in results
        ],
    )
