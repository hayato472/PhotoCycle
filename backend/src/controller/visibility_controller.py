import time

from fastapi import (
    APIRouter,
    Depends,
    HTTPException,
    Request
)

from src.dto.visibility_dto import (
    ObservationRequest,
    VisibilityResponse,
    VisibilityBatchRequest,
    VisibilityBatchResponse,
    VisibilityEngineStatusResponse
)

from src.service.visibility_service import (
    VisibilityService
)


router = APIRouter(
    prefix="/api/visibility",
    tags=["Visibility"]
)


def get_visibility_service(
    request: Request
) -> VisibilityService:

    service = getattr(
        request.app.state,
        "visibility_service",
        None
    )

    if service is None:

        raise HTTPException(
            status_code=503,
            detail="Visibility engine is not ready"
        )

    return service


@router.get(
    "/status",
    response_model=VisibilityEngineStatusResponse
)
def get_status(
    request: Request
) -> VisibilityEngineStatusResponse:

    service = getattr(
        request.app.state,
        "visibility_service",
        None
    )

    if service is None:

        return VisibilityEngineStatusResponse(
            ready=False,
            message="Visibility engine is not ready"
        )

    engine = service.engine

    mesh = engine.building_mesh

    return VisibilityEngineStatusResponse(

        ready=engine.is_warmed_up,

        warmed_up=engine.is_warmed_up,

        buildings=mesh.building_count,

        lod1_buildings=mesh.lod1_count,

        lod2_buildings=mesh.lod2_count,

        vertices=mesh.vertex_count,

        triangles=mesh.face_count,

        mesh_codes=list(mesh.mesh_codes),

        missing_meshes=list(mesh.missing_meshes),

        horizontal_crs=mesh.horizontal_crs,

        terrain_checked=False,

        message="Visibility engine is ready"
    )


@router.post(
    "/check",
    response_model=VisibilityResponse
)
def check_visibility(
    observation: ObservationRequest,
    service: VisibilityService = Depends(
        get_visibility_service
    )
) -> VisibilityResponse:

    result = service.check(
        observation.to_observation()
    )

    return VisibilityResponse.from_result(
        result
    )


@router.post(
    "/batch",
    response_model=VisibilityBatchResponse
)
def check_visibility_batch(
    request: VisibilityBatchRequest,
    service: VisibilityService = Depends(
        get_visibility_service
    )
) -> VisibilityBatchResponse:

    start = time.perf_counter()

    results = []

    for observation in request.observations:

        result = service.check(
            observation.to_observation()
        )

        results.append(
            VisibilityResponse.from_result(
                result
            )
        )

    elapsed_ms = (
        time.perf_counter() - start
    ) * 1000

    return VisibilityBatchResponse(

        count=len(results),

        elapsed_ms=elapsed_ms,

        results=results
    )