"""Read-only GBFS endpoints. Status and provider discovery never refresh feeds."""

from contextlib import contextmanager
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Path, Query, Request

from src.dto.bikeshare_dto import (
    BikeShareStatus, CandidateResponse, NearbyQuery, NearbyResponse,
    ProviderList, SearchOptions, StationResponse,
)
from src.model.bikeshare import BikeShareProvider
from src.service.bikeshare_service import (
    BikeShareCandidateNotFoundError, BikeShareCandidateUnavailableError,
    BikeShareService, BikeShareUnavailableError,
)

router = APIRouter(prefix="/api/bikeshare", tags=["bikeshare"])
Identifier = Annotated[str, Path(min_length=1, max_length=128, pattern=r"\S")]


def get_service(request: Request) -> BikeShareService:
    service = getattr(request.app.state, "bikeshare_service", None)
    if service is None:
        raise HTTPException(503, "Bikeshare service unavailable")
    return service


Service = Annotated[BikeShareService, Depends(get_service)]


@contextmanager
def translate_errors():
    try:
        yield
    except BikeShareCandidateNotFoundError as exc:
        raise HTTPException(404, "Unknown shooting candidate") from exc
    except BikeShareCandidateUnavailableError as exc:
        raise HTTPException(503, "Shooting candidates unavailable") from exc
    except BikeShareUnavailableError as exc:
        raise HTTPException(503, "Station information unavailable") from exc


@router.get("/status")
def get_status(request: Request) -> BikeShareStatus:
    service = getattr(request.app.state, "bikeshare_service", None)
    return BikeShareStatus(
        ready=service is not None,
        providers=service.get_status() if service is not None else (),
    )


@router.get("/providers")
def get_providers(service: Service) -> ProviderList:
    return ProviderList(providers=service.get_providers())


@router.get("/stations/nearby", response_model=NearbyResponse)
def nearby(service: Service, query: Annotated[NearbyQuery, Query()]):
    with translate_errors():
        return service.search_nearby(**query.model_dump())


@router.get("/stations/{provider}/{station_id}", response_model=StationResponse)
def station_detail(service: Service, provider: BikeShareProvider, station_id: Identifier):
    with translate_errors():
        result = service.get_station(provider, station_id)
    if result is None:
        raise HTTPException(404, "Unknown station")
    return result


@router.get("/candidates/{candidate_id}/nearby")
def candidate_nearby(
    service: Service, candidate_id: Identifier, query: Annotated[SearchOptions, Query()]
) -> CandidateResponse:
    with translate_errors():
        result = service.search_nearby_candidate(candidate_id, **query.model_dump())
    nearby = NearbyResponse.model_validate(result.nearby)
    return CandidateResponse(candidate_id=result.candidate_id, **nearby.model_dump())
