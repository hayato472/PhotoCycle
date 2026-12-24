import logging

from contextlib import asynccontextmanager

from fastapi import FastAPI

from src.config.settings import get_settings

from src.repository.building_repository import (
    BuildingRepository,
)

from src.repository.ephemeris_repository import (
    EphemerisRepository,
)

from src.algorithm.raycasting import (
    RaycastingEngine,
)

from src.service.visibility_service import (
    VisibilityService,
)

from src.service.astronomy_service import (
    AstronomyService,
)

from src.controller.visibility_controller import (
    router as visibility_router,
)

from src.controller.astronomy_controller import (
    router as astronomy_router,
)


logger = logging.getLogger("uvicorn.error")


@asynccontextmanager
async def lifespan(app: FastAPI):

    settings = get_settings()

    app.state.visibility_service = None
    app.state.astronomy_service = None

    ephemeris_repository = None

    try:

        # ==========================
        # Visibility Engine
        # ==========================

        logger.info(
            "Initializing PhotoCycle visibility engine"
        )

        try:

            repository = BuildingRepository(
                mesh_path=settings.building_mesh_path,
                report_path=settings.building_report_path,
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
                warmup_seconds,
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

        # ==========================
        # Astronomy Engine
        # ==========================

        logger.info(
            "Initializing PhotoCycle astronomy engine"
        )

        try:

            ephemeris_repository = EphemerisRepository(
                ephemeris_path=settings.ephemeris_path,
                metadata_path=settings.astronomy_metadata_path,
            )

            ephemeris_info = ephemeris_repository.load()

            astronomy_service = AstronomyService(
                ephemeris_repository
            )

            app.state.astronomy_service = astronomy_service

            logger.info(
                "Astronomy engine ready. "
                "Dataset: %s",
                ephemeris_info.dataset,
            )

        except FileNotFoundError:

            if ephemeris_repository is not None:

                ephemeris_repository.close()
                ephemeris_repository = None

            logger.warning(
                "Astronomy data files are missing. "
                "Astronomy API is unavailable."
            )

        except Exception:

            logger.exception(
                "Astronomy engine initialization failed"
            )

            raise

        # ==========================
        # Application running
        # ==========================

        logger.info(
            "PhotoCycle backend initialization completed"
        )

        yield

    finally:

        # ==========================
        # Resource cleanup
        # ==========================

        app.state.visibility_service = None
        app.state.astronomy_service = None

        if ephemeris_repository is not None:

            ephemeris_repository.close()

            logger.info(
                "Ephemeris repository closed"
            )

        logger.info(
            "PhotoCycle backend shutting down"
        )


app = FastAPI(
    title="PhotoCycle API",
    version="0.1.0",
    lifespan=lifespan,
)


app.include_router(
    visibility_router
)

app.include_router(
    astronomy_router
)


@app.get("/api/health")
def health():

    return {
        "status": "ok"
    }