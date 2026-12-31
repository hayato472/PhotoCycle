"""Load both road networks once per application, on the first valid query."""
from datetime import timezone
from threading import Lock

from fastapi import APIRouter, HTTPException, Request

from src.dto.routing_dto import RoutingQuery, RoutingResponse, RoutingStatus
from src.model.routing import GeoPoint, TravelMode
from src.repository.road_network_repository import (
    RoadNetworkUnavailableError, load_road_network,
)
from src.service.bikeshare_service import BikeShareUnavailableError
from src.service.routing_service import RoutingService

router = APIRouter(prefix="/api/routing", tags=["routing"])


def configure_routing(app, directory):
    app.state.routing_directory = directory
    app.state.routing_lock = Lock()
    app.state.routing_service = None


def files_present(directory):
    return directory is not None and all(
        (directory / f"{mode.value}.{ext}").is_file()
        for mode in TravelMode for ext in ("graphml", "json")
    )


@router.get("/status")
def status(request: Request) -> RoutingStatus:
    state = request.app.state
    return RoutingStatus(
        ready=getattr(state, "routing_service", None) is not None,
        files_present=files_present(getattr(state, "routing_directory", None)),
        bikeshare_configured=getattr(state, "bikeshare_service", None) is not None,
    )


def get_service(state):
    service = getattr(state, "routing_service", None)
    if service is not None:
        return service
    directory = getattr(state, "routing_directory", None)
    bikes = getattr(state, "bikeshare_service", None)
    if bikes is None or not files_present(directory):
        raise HTTPException(503, "Routing dependencies unavailable")
    with state.routing_lock:
        if state.routing_service is None:
            try:
                state.routing_service = RoutingService(
                    walking_network=load_road_network(directory, TravelMode.WALK),
                    cycling_network=load_road_network(directory, TravelMode.BIKE),
                    bikeshare_service=bikes,
                )
            except RoadNetworkUnavailableError as exc:
                raise HTTPException(503, "Road network unavailable") from exc
        return state.routing_service


@router.post("/search", response_model=RoutingResponse)
def search(request: Request, query: RoutingQuery):
    service = get_service(request.app.state)
    try:
        return service.search(
            origin=GeoPoint(**query.origin.model_dump()),
            destination=GeoPoint(**query.destination.model_dump()),
            departure_at_utc=query.departure_at_utc.astimezone(timezone.utc),
            station_radius_m=query.station_radius_m,
            station_limit=query.station_limit,
            route_limit=query.route_limit,
        )
    except BikeShareUnavailableError as exc:
        raise HTTPException(503, "Station information unavailable") from exc
    except OverflowError as exc:
        raise HTTPException(422, "Time outside supported range") from exc
