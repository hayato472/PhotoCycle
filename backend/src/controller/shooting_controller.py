from fastapi import (
    APIRouter,
    Depends,
    HTTPException,
    Request,
)

from src.dto.shooting_dto import (
    ShootingEvaluateRequest,
    ShootingSearchRequest,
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


@router.post("/evaluate")
def evaluate(
    payload: ShootingEvaluateRequest,
    service: ShootingSearchService = Depends(
        get_shooting_service
    ),
):

    try:

        return service.evaluate(
            **payload.model_dump()
        )

    except ValueError as exc:

        raise HTTPException(
            status_code=422,
            detail=str(exc),
        ) from exc


@router.post("/search")
def search(
    payload: ShootingSearchRequest,
    service: ShootingSearchService = Depends(
        get_shooting_service
    ),
):

    try:

        return service.search(
            **payload.model_dump()
        )

    except ValueError as exc:

        raise HTTPException(
            status_code=422,
            detail=str(exc),
        ) from exc