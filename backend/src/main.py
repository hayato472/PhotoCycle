import logging

from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.exceptions import RequestValidationError

from src.validation_errors import validation_exception_handler
from src.config.settings import get_settings

from src.repository.building_repository import BuildingRepository
from src.repository.ephemeris_repository import EphemerisRepository
from src.repository.geoid_repository import GeoidRepository
from src.repository.dem_repository import DEMRepository
from src.repository.candidate_repository import CandidateRepository
from src.client.gbfs_client import GBFSClient
from src.controller.routing_controller import configure_routing, router as routing_router
from src.controller.bikeshare_controller import router as bikeshare_router
from src.repository.bikeshare_repository import BikeShareRepository
from src.service.bikeshare_service import BikeShareService
from src.service.candidate_service import CandidateService
from src.client.open_meteo_client import OpenMeteoClient
from src.service.weather_service import WeatherService
from src.controller.weather_controller import router as weather_router
from src.controller.candidate_controller import router as candidate_router

from src.algorithm.raycasting import RaycastingEngine
from src.controller.readiness_controller import (
    router as readiness_router,
)
from src.service.visibility_service import VisibilityService
from src.service.astronomy_service import AstronomyService
from src.service.celestial_visibility_service import (
    CelestialVisibilityService,
)
from src.service.elevation_service import ElevationService

from src.utils.vertical_datum import VerticalDatumConverter

from src.controller.visibility_controller import (
    router as visibility_router,
)
from src.controller.astronomy_controller import (
    router as astronomy_router,
)
from src.controller.celestial_visibility_controller import (
    router as celestial_visibility_router,
)
from src.controller.elevation_controller import (
    router as elevation_router,
)

from src.repository.landmark_repository import LandmarkRepository
from src.service.shooting_search_service import ShootingSearchService
from src.controller.shooting_controller import router as shooting_router

from fastapi.middleware.cors import CORSMiddleware
logger = logging.getLogger("uvicorn.error")


@asynccontextmanager
async def lifespan(app: FastAPI):

    settings = get_settings()

    app.state.visibility_service = None
    app.state.astronomy_service = None
    app.state.celestial_visibility_service = None
    app.state.dem_repository = None
    app.state.elevation_service = None

    app.state.bikeshare_service = None
    gbfs_client = None
    app.state.candidate_service = None
    app.state.weather_service = None
    app.state.shooting_service = None
    ephemeris_repository = None
    vertical_converter = None
    building_mesh = None

    try:

        # ==========================
        # Visibility Engine
        # ==========================

        try:

            repository = BuildingRepository(
                mesh_path=settings.building_mesh_path,
                report_path=settings.building_report_path,
            )

            building_mesh = repository.load()

            engine = RaycastingEngine(building_mesh)

            warmup_seconds = engine.warmup()

            app.state.visibility_service = (
                VisibilityService(engine)
            )

            logger.info(
                "Visibility engine ready. Warmup: %.3f seconds",
                warmup_seconds,
            )

        except FileNotFoundError:

            logger.warning(
                "PLATEAU model files are missing. "
                "Visibility API is unavailable."
            )

        # ==========================
        # Astronomy Engine
        # ==========================

        try:

            ephemeris_repository = EphemerisRepository(
                ephemeris_path=settings.ephemeris_path,
                metadata_path=settings.astronomy_metadata_path,
            )

            ephemeris_info = ephemeris_repository.load()

            app.state.astronomy_service = (
                AstronomyService(ephemeris_repository)
            )

            logger.info(
                "Astronomy engine ready. Dataset: %s",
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

        # ==========================
        # Vertical Datum Engine
        # ==========================

        try:

            geoid_repository = GeoidRepository(
                grid_path=settings.geoid_grid_path,
                metadata_path=settings.geoid_metadata_path,
            )

            geoid_repository.load()

            vertical_converter = VerticalDatumConverter(
                geoid_repository
            )

            logger.info("Vertical datum engine ready")

        except FileNotFoundError:

            logger.warning(
                "Geoid data files are missing."
            )

        # ==========================
        # DEM Repository
        # ==========================

        try:

            dem_repository = DEMRepository(
                dem_path=settings.dem_path,
                source_path=settings.dem_source_path,
                metadata_path=settings.dem_metadata_path,
            )

            dem_repository.load()
            if settings.terrain_relief_sha256:
                try:
                    dem_repository.load_relief(settings.terrain_relief_sha256)
                except Exception:
                    logger.exception("Optional relief unavailable, using DEM alone")
                else:
                    logger.info("Terrain relief bounds enabled")

            app.state.dem_repository = dem_repository

            logger.info("DEM repository ready")

        except FileNotFoundError:

            logger.warning(
                "DEM data files are missing. "
                "Elevation API is unavailable."
            )

        # ==========================
        # Elevation Service
        # ==========================

        if (
            app.state.dem_repository is not None
            and vertical_converter is not None
        ):

            app.state.elevation_service = ElevationService(
                repository=app.state.dem_repository,
                vertical_converter=vertical_converter,
            )

            logger.info("Elevation service ready")

        else:

            logger.warning(
                "Observer elevation dependencies "
                "are unavailable."
            )

        # ==========================
        # Celestial Visibility
        # ==========================

        if (
            app.state.visibility_service is not None
            and app.state.astronomy_service is not None
            and vertical_converter is not None
        ):

            app.state.celestial_visibility_service = (
                CelestialVisibilityService(
                    astronomy_service=(
                        app.state.astronomy_service
                    ),
                    visibility_service=(
                        app.state.visibility_service
                    ),
                    vertical_converter=vertical_converter,
                )
            )

            logger.info(
                "Celestial visibility service ready"
            )

        else:

            logger.warning(
                "Celestial visibility dependencies "
                "are unavailable."
            )

        # ==========================
        # Shooting Candidates
        # ==========================

        try:
            candidate_repository = CandidateRepository(
                candidate_path=settings.candidate_path,
                metadata_path=settings.candidate_metadata_path,
            )

            candidate_repository.load()

            app.state.candidate_service = CandidateService(
                candidate_repository
            )

            logger.info(
                "Candidate service ready. Candidates: %d",
                candidate_repository.count,
            )

        except FileNotFoundError:
            logger.warning(
                "Candidate data files are missing. "
                "Candidate API is unavailable."
            )

        # Weather service (lazy external API access)

        weather_client = OpenMeteoClient(
            base_url=settings.weather_api_base_url,
        )

        app.state.weather_service = WeatherService(
            client=weather_client,
        )

        logger.info("Weather service configured")
        # ==========================
        # Shooting Search Service
        # ==========================

        if (
            building_mesh is not None
            and app.state.candidate_service is not None
            and app.state.celestial_visibility_service is not None
        ):

            try:

                landmark_repository = LandmarkRepository(
                    landmark_path=settings.landmark_path,
                    metadata_path=settings.landmark_metadata_path,
                    mesh_path=settings.building_mesh_path,
                    building_mesh=building_mesh,
                )

                landmark_repository.load()

                app.state.shooting_service = (
                    ShootingSearchService(
                        candidate_service=(
                            app.state.candidate_service
                        ),
                        landmark_repository=landmark_repository,
                        celestial_visibility_service=(
                            app.state.celestial_visibility_service
                        ),
                        weather_service=(
                            app.state.weather_service
                        ),
                    )
                )

                logger.info(
                    "Shooting search service ready. "
                    "Landmarks: %d",
                    landmark_repository.count,
                )

            except FileNotFoundError:

                logger.warning(
                    "Landmark data files are missing. "
                    "Shooting search API is unavailable."
                )

        else:

            logger.warning(
                "Shooting search dependencies "
                "are unavailable."
            )
        gbfs_client = GBFSClient()
        app.state.bikeshare_service = BikeShareService(
            repository=BikeShareRepository(client=gbfs_client),
            candidate_service=app.state.candidate_service,
        )

        logger.info(
            "PhotoCycle backend initialization completed"
        )

        data_dir = getattr(settings, "resolved_data_dir", None)
        configure_routing(app, data_dir / "processed/routing" if data_dir else None)
        yield

    except Exception:

        logger.exception(
            "PhotoCycle backend lifespan failed"
        )

        raise

    finally:
        app.state.routing_service = None
        app.state.bikeshare_service = None
        if gbfs_client is not None:
            gbfs_client.close()


        app.state.shooting_service = None

        if app.state.weather_service is not None:
            app.state.weather_service.close()
            app.state.weather_service = None

        app.state.candidate_service = None

        app.state.celestial_visibility_service = None
        app.state.elevation_service = None
        app.state.dem_repository = None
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
app.add_exception_handler(RequestValidationError, validation_exception_handler)

cors_origins = get_settings().resolved_cors_origins

if cors_origins:
    app.add_middleware(
        CORSMiddleware,
        allow_origins=cors_origins,
        allow_credentials=False,
        allow_methods=["GET", "POST"],
        allow_headers=["Content-Type", "Authorization"],
        max_age=600,
    )

app.include_router(visibility_router)
app.include_router(astronomy_router)
app.include_router(celestial_visibility_router)
app.include_router(elevation_router)
app.include_router(candidate_router)
app.include_router(weather_router)
app.include_router(bikeshare_router)
app.include_router(routing_router)
app.include_router(shooting_router)
app.include_router(readiness_router)

@app.get("/api/health")
def health():

    return {
        "status": "ok"
    }
