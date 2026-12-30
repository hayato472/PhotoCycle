"""HTTP endpoints for integrated celestial visibility."""

from fastapi import (
    APIRouter,
    Depends,
    HTTPException,
    Request,
)

from src.model.astronomy import CelestialBody

from src.algorithm.visibility.disk_sampling import (
    SamplingQuality,
    DEFAULT_QUALITY,
)

from src.service.celestial_visibility_service import (
    CelestialVisibilityService,
)
from src.dto.celestial_visibility_dto import (
    VisibilityMaskRequest,
    VisibilityMaskResponse,
)

from src.dto.celestial_visibility_dto import (
    MAX_BATCH_SIZE,
    MAX_SEARCH_HOURS,
    MAX_WINDOW_EVALUATIONS,
    VisibilityCheckRequest,
    VisibilityCheckResponse,
    VisibilityBatchRequest,
    VisibilityBatchResponse,
    VisibilityWindowsRequest,
    VisibilityWindowsResponse,
    VisibilityStatusResponse,
)


router = APIRouter(
    prefix="/api/celestial-visibility",
    tags=["Celestial Visibility"],
)


def get_service(
    request: Request,
) -> CelestialVisibilityService:

    service = getattr(
        request.app.state,
        "celestial_visibility_service",
        None,
    )

    if service is None or not service.is_ready:

        raise HTTPException(
            status_code=503,
            detail=(
                "Celestial visibility service "
                "is unavailable."
            ),
        )

    return service


@router.get(
    "/status",
    response_model=VisibilityStatusResponse,
)
def get_status(request: Request):

    service = getattr(
        request.app.state,
        "celestial_visibility_service",
        None,
    )

    return VisibilityStatusResponse(
        ready=(
            service is not None
            and service.is_ready
        ),

        supported_bodies=list(CelestialBody),

        supported_qualities=list(SamplingQuality),

        default_quality=DEFAULT_QUALITY,

        max_batch_size=MAX_BATCH_SIZE,

        max_search_hours=MAX_SEARCH_HOURS,

        max_window_evaluations=MAX_WINDOW_EVALUATIONS,
    )


@router.post(
    "/check",
    response_model=VisibilityCheckResponse,
)
def check_visibility(
    payload: VisibilityCheckRequest,
    service: CelestialVisibilityService = Depends(
        get_service
    ),
):

    try:

        result = service.check(
            **payload.model_dump(mode="python")
        )

    except ValueError as error:

        raise HTTPException(
            status_code=422,
            detail=str(error),
        ) from error

    return VisibilityCheckResponse.from_result(
        result
    )


@router.post(
    "/batch",
    response_model=VisibilityBatchResponse,
)
def check_batch(
    payload: VisibilityBatchRequest,
    service: CelestialVisibilityService = Depends(
        get_service
    ),
):

    try:

        results = service.check_batch([
            observation.model_dump(mode="python")
            for observation in payload.observations
        ])

    except ValueError as error:

        raise HTTPException(
            status_code=422,
            detail=str(error),
        ) from error

    return VisibilityBatchResponse(
        count=len(results),

        results=[
            VisibilityCheckResponse.from_result(result)
            for result in results
        ],
    )


@router.post(
    "/windows",
    response_model=VisibilityWindowsResponse,
)
def find_windows(
    payload: VisibilityWindowsRequest,
    service: CelestialVisibilityService = Depends(
        get_service
    ),
):

    try:

        result = service.find_windows(
            **payload.model_dump(mode="python")
        )

    except ValueError as error:

        raise HTTPException(
            status_code=422,
            detail=str(error),
        ) from error

    result["samples"] = [
        VisibilityCheckResponse.from_result(sample)
        for sample in result["samples"]
    ]

    return VisibilityWindowsResponse.model_validate(
        result
    )
# Automatic observer elevation

from src.dto.elevation_dto import (
    AutoVisibilityRequest,
    AutoVisibilityResponse,
    ObserverElevationResponse,
)

from src.controller.elevation_controller import (
    get_elevation_service,
)

from src.service.elevation_service import (
    ElevationService,
)

from src.model.vertical_datum import HeightReference


@router.post(
    "/check-auto",
    response_model=AutoVisibilityResponse,
)
def check_visibility_auto(
    payload: AutoVisibilityRequest,
    service: CelestialVisibilityService = Depends(
        get_service
    ),
    elevation_service: ElevationService = Depends(
        get_elevation_service
    ),
):

    try:

        elevation = (
            elevation_service.get_observer_elevation(
                latitude=payload.latitude,
                longitude=payload.longitude,
                eye_height_m=payload.eye_height_m,
                interpolation=payload.interpolation,
            )
        )

        elevation_response = (
            ObserverElevationResponse.model_validate(
                elevation
            )
        )

        if not elevation.available:

            return AutoVisibilityResponse(
                available=False,
                elevation=elevation_response,
                visibility=None,
            )

        result = service.check(
            latitude=payload.latitude,
            longitude=payload.longitude,
            height_m=elevation.orthometric_height_m,
            height_reference=HeightReference.ORTHOMETRIC,
            body=payload.body,
            datetime_value=payload.datetime_value,
            quality=payload.quality,
        )

    except ValueError as error:

        raise HTTPException(
            status_code=422,
            detail=str(error),
        ) from error

    return AutoVisibilityResponse(
        available=True,
        elevation=elevation_response,
        visibility=VisibilityCheckResponse.from_result(
            result
        ),
    )

@router.post(
    "/mask",
    response_model=VisibilityMaskResponse,
)
def check_visibility_mask(
    payload: VisibilityMaskRequest,
    request: Request,
    service: CelestialVisibilityService = Depends(
        get_service
    ),
):
    """Calculate a detailed celestial occlusion mask."""

    parameters = payload.model_dump(
        mode="python"
    )

    if parameters.pop("include_terrain"):
        dem = getattr(request.app.state, "dem_repository", None)
        if dem is None or not dem.is_loaded:
            raise HTTPException(status_code=503, detail="Terrain DEM unavailable.")
        parameters["terrain_repository"] = dem

    building_model = parameters.pop(
        "building_model"
    )

    try:

        if building_model == "plateau":

            result = service.check_mask(
                **parameters
            )

        else:

            shooting_service = getattr(
                request.app.state,
                "shooting_service",
                None,
            )

            if (
                shooting_service is None
                or not shooting_service.is_ready
            ):

                raise HTTPException(
                    status_code=503,
                    detail=(
                        "Composite building model "
                        "is unavailable."
                    ),
                )

            result = (
                shooting_service.check_occlusion_mask(
                    **parameters
                )
            )

    except ValueError as error:

        raise HTTPException(
            status_code=422,
            detail=str(error),
        ) from error

    return VisibilityMaskResponse.from_result(
        result
    )
