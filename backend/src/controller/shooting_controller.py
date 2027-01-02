from src.service.shooting_diversity import rerank
from fastapi import (
    APIRouter,
    Depends,
    HTTPException,
    Request,
)

from src.controller.routing_controller import get_service as get_routing_service
from src.dto.shooting_plan_dto import PlanQuery, PlanResponse
from src.service.bikeshare_service import BikeShareUnavailableError
from src.service.shooting_plan_service import build_plan
from src.dto.shooting_dto import (
    ShootingEvaluateRequest,
    ShootingSearchRequest,
    ShootingWindowsRequest,
)

from src.service.shooting_time_service import (
    ShootingTimeService,
)

from src.service.shooting_search_service import (
    ShootingSearchService,
)


router = APIRouter(
    prefix="/api/shooting",
    tags=["shooting"],
)


def get_shooting_service(
    request: Request,
) -> ShootingSearchService:

    service = getattr(
        request.app.state,
        "shooting_service",
        None,
    )

    if service is None or not service.is_ready:

        raise HTTPException(
            status_code=503,
            detail="Shooting search service unavailable",
        )

    return service


@router.get("/status")
def get_status(request: Request):

    service = getattr(
        request.app.state,
        "shooting_service",
        None,
    )

    ready = (
        service is not None
        and service.is_ready
    )

    return {
        "ready": ready,
        "candidate_count": (
            service.candidates.count
            if ready
            else 0
        ),
        "landmark_count": (
            service.landmarks.count
            if ready
            else 0
        ),
        "synthetic_model_count": (
            service.composite_engine.synthetic_count
            if ready
            else 0
        ),
        "supported_bodies": ["sun", "moon"],
        "supported_qualities": [
            "fast",
            "standard",
            "high",
        ],
        "max_radius_m": 10000,
        "max_results": 50,
        "approximate": True,
    }


@router.get("/landmarks")
def get_landmarks(
    service: ShootingSearchService = Depends(
        get_shooting_service
    ),
):

    landmarks = service.get_landmarks()

    return {
        "count": len(landmarks),
        "landmarks": landmarks,
    }


def _shooting_parameters(request, payload):
    parameters = payload.model_dump()
    if parameters.pop("include_terrain"):
        dem = getattr(request.app.state, "dem_repository", None)
        if dem is None or not dem.is_loaded:
            raise HTTPException(status_code=503, detail="Terrain DEM unavailable.")
        parameters["terrain_repository"] = dem
    return parameters


@router.post("/evaluate")
def evaluate(
    request: Request,
    payload: ShootingEvaluateRequest,
    service: ShootingSearchService = Depends(
        get_shooting_service
    ),
):

    try:

        return service.evaluate(
            **_shooting_parameters(request, payload)
        )

    except ValueError as exc:

        raise HTTPException(
            status_code=422,
            detail=str(exc),
        ) from exc


@router.post("/search")
def search(
    request: Request,
    payload: ShootingSearchRequest,
    service: ShootingSearchService = Depends(
        get_shooting_service
    ),
):

    try:

        return service.search(
            **_shooting_parameters(request, payload)
        )

    except ValueError as exc:

        raise HTTPException(
            status_code=422,
            detail=str(exc),
        ) from exc


@router.post("/windows")
def find_windows(
    request: Request,
    payload: ShootingWindowsRequest,
    service: ShootingSearchService = Depends(
        get_shooting_service
    ),
):
    """指定地点における撮影可能時間帯を検索する。"""

    try:

        parameters = _shooting_parameters(
            request,
            payload,
        )

        time_service = ShootingTimeService(service)

        return time_service.find_windows(
            **parameters
        )

    except ValueError as exc:

        raise HTTPException(
            status_code=422,
            detail=str(exc),
        ) from exc


@router.post("/plan", response_model=PlanResponse)
def plan(request: Request, payload: PlanQuery,
         service: ShootingSearchService = Depends(get_shooting_service)):
    """Return ranked shots reachable by the setup deadline."""
    try:
        ranked = service.search(**_shooting_parameters(request, payload.shooting))
        ranked["results"] = rerank(ranked["results"], len(ranked["results"]))
        routing = get_routing_service(request.app.state) if ranked["results"] else None
        return build_plan(payload, ranked, routing)
    except BikeShareUnavailableError as exc:
        raise HTTPException(503, "Station information unavailable") from exc
    except OverflowError as exc:
        raise HTTPException(422, "Time outside supported range") from exc
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from exc
