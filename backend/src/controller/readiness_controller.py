"""Lightweight application readiness endpoint."""

from fastapi import APIRouter, Request
from fastapi.responses import JSONResponse

from src.controller.routing_controller import files_present


router = APIRouter(
    prefix="/api",
    tags=["health"],
)


REQUIRED_SERVICES = {
    "visibility": "visibility_service",
    "astronomy": "astronomy_service",
    "celestial_visibility": "celestial_visibility_service",
    "elevation": "elevation_service",
    "candidates": "candidate_service",
    "weather": "weather_service",
    "bikeshare": "bikeshare_service",
}


def collect_readiness(state) -> dict[str, bool]:

    checks = {
        name: getattr(state, attribute, None) is not None
        for name, attribute in REQUIRED_SERVICES.items()
    }

    dem = getattr(state, "dem_repository", None)

    checks["dem"] = (
        dem is not None
        and bool(dem.is_loaded)
    )

    shooting = getattr(state, "shooting_service", None)

    checks["shooting"] = (
        shooting is not None
        and bool(shooting.is_ready)
    )

    routing_directory = getattr(
        state,
        "routing_directory",
        None,
    )

    checks["routing"] = (
        files_present(routing_directory)
        and checks["bikeshare"]
    )

    return checks


@router.get("/ready")
def readiness(request: Request):

    checks = collect_readiness(request.app.state)

    unavailable = [
        name
        for name, available in checks.items()
        if not available
    ]

    ready = not unavailable

    return JSONResponse(
        status_code=200 if ready else 503,
        content={
            "status": "ready" if ready else "not_ready",
            "ready": ready,
            "checks": checks,
            "unavailable": unavailable,
        },
        headers={
            "Cache-Control": "no-store",
        },
    )