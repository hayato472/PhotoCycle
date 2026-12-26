from fastapi import (
    APIRouter,
    Depends,
    HTTPException,
    Request,
)

from src.dto.candidate_dto import (
    NearbyCandidatesRequest,
    NearbyCandidatesResponse,
    NearbyCandidateResponse,
    ShootingCandidateResponse,
    CandidateStatusResponse,
)

from src.model.shooting_candidate import (
    CandidateCategory,
)

from src.service.candidate_service import (
    CandidateService,
)


router = APIRouter(
    prefix="/api/candidates",
    tags=["Shooting Candidates"],
)


def get_candidate_service(
    request: Request,
) -> CandidateService:

    service = getattr(
        request.app.state,
        "candidate_service",
        None,
    )

    if service is None or not service.is_ready:
        raise HTTPException(
            status_code=503,
            detail="Candidate service is unavailable.",
        )

    return service


@router.get(
    "/status",
    response_model=CandidateStatusResponse,
)
def get_status(request: Request):

    service = getattr(
        request.app.state,
        "candidate_service",
        None,
    )

    ready = (
        service is not None
        and service.is_ready
    )

    return CandidateStatusResponse(
        ready=ready,
        candidate_count=service.count if ready else 0,
        supported_categories=list(CandidateCategory),
    )


@router.post(
    "/nearby",
    response_model=NearbyCandidatesResponse,
)
def search_nearby(
    payload: NearbyCandidatesRequest,
    service: CandidateService = Depends(
        get_candidate_service
    ),
):

    try:
        results = service.search_nearby(
            **payload.model_dump(mode="python")
        )

    except ValueError as error:
        raise HTTPException(
            status_code=422,
            detail=str(error),
        ) from error

    return NearbyCandidatesResponse(
        count=len(results),
        latitude=payload.latitude,
        longitude=payload.longitude,
        radius_m=payload.radius_m,
        results=[
            NearbyCandidateResponse.model_validate(
                result
            )
            for result in results
        ],
    )


@router.get(
    "/{candidate_id}",
    response_model=ShootingCandidateResponse,
)
def get_candidate(
    candidate_id: str,
    service: CandidateService = Depends(
        get_candidate_service
    ),
):

    candidate = service.get_candidate(candidate_id)

    if candidate is None:
        raise HTTPException(
            status_code=404,
            detail="Shooting candidate not found.",
        )

    return ShootingCandidateResponse.model_validate(
        candidate
    )
