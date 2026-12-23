import logging

from contextlib import asynccontextmanager

from fastapi import FastAPI

from src.config.settings import get_settings

from src.repository.building_repository import (
    BuildingRepository
)

from src.algorithm.raycasting import (
    RaycastingEngine
)

from src.service.visibility_service import (
    VisibilityService
)

from src.controller.visibility_controller import (
    router as visibility_router
)


logger = logging.getLogger("uvicorn.error")


@asynccontextmanager
async def lifespan(app: FastAPI):

    settings = get_settings()

    app.state.visibility_service = None

    logger.info(
        "Initializing PhotoCycle visibility engine"
    )

    try:

        repository = BuildingRepository(
            mesh_path=settings.building_mesh_path,
            report_path=settings.building_report_path
        )

        building_mesh = repository.load()

        engine = RaycastingEngine(
            building_mesh
        )

        warmup_seconds = engine.warmup()

        service = VisibilityService(
            engine
        )

        app.state.visibility_service = service

        logger.info(
            "Visibility engine ready. "
            "Warmup: %.3f seconds",
            warmup_seconds
        )

    except FileNotFoundError:

        logger.warning(
            "PLATEAU model files are missing. "
            "Visibility API is unavailable."
        )

    except Exception:

        logger.exception(
            "Visibility engine initialization failed"
        )

        raise

    try:

        yield

    finally:

        app.state.visibility_service = None

        logger.info(
            "PhotoCycle backend shutting down"
        )


app = FastAPI(
    title="PhotoCycle API",
    version="0.1.0",
    lifespan=lifespan
)


app.include_router(
    visibility_router
)


@app.get("/api/health")
def health():

    return {
        "status": "ok"
    }