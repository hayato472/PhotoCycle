from dataclasses import dataclass
from time import perf_counter

import numpy as np
import shapely

from shapely.geometry import (
    Polygon,
    MultiPolygon,
)

from shapely.geometry.base import BaseGeometry

from src.algorithm.composition.camera_projection import (
    CameraFrame,
    world_to_camera,
    project_camera_coordinates,
)

from src.algorithm.composition.triangle_clipping import (
    DEFAULT_NEAR_PLANE,
    clip_triangles_to_near_plane,
)


@dataclass(frozen=True, slots=True)
class LandmarkSilhouette:

    geometry: BaseGeometry

    input_triangle_count: int
    clipped_triangle_count: int
    projected_triangle_count: int
    degenerate_triangle_count: int

    component_count: int
    hole_count: int

    area: float

    bounds: tuple[
        float,
        float,
        float,
        float,
    ] | None

    near_plane_clipped: bool
    elapsed_ms: float

    @property
    def is_empty(self) -> bool:

        return self.geometry.is_empty


def _count_components_and_holes(
    geometry,
):

    if geometry.is_empty:
        return 0, 0

    if isinstance(geometry, Polygon):

        return (
            1,
            len(geometry.interiors),
        )

    if isinstance(geometry, MultiPolygon):

        return (
            len(geometry.geoms),
            sum(
                len(polygon.interiors)
                for polygon in geometry.geoms
            ),
        )

    raise ValueError(
        "Unexpected silhouette geometry type"
    )


def build_landmark_silhouette(
    frame: CameraFrame,
    vertices,
    faces,
    near_plane: float = DEFAULT_NEAR_PLANE,
) -> LandmarkSilhouette:

    start = perf_counter()

    vertices = np.asarray(
        vertices,
        dtype=np.float64,
    )

    faces = np.asarray(faces)

    if (
        vertices.ndim != 2
        or vertices.shape[1] != 3
    ):
        raise ValueError(
            "Expected Nx3 vertices"
        )

    if not np.isfinite(vertices).all():
        raise ValueError(
            "Non-finite vertices"
        )

    if (
        faces.ndim != 2
        or faces.shape[1] != 3
    ):
        raise ValueError(
            "Expected Nx3 faces"
        )

    if not np.issubdtype(
        faces.dtype,
        np.integer,
    ):
        raise ValueError(
            "Face indices must be integers"
        )

    if (
        len(faces)
        and (
            np.any(faces < 0)
            or np.any(faces >= len(vertices))
        )
    ):
        raise ValueError(
            "Face index out of range"
        )

    camera_vertices = world_to_camera(
        frame,
        vertices,
    )

    triangles = camera_vertices[faces]

    near_plane_clipped = bool(
        np.any(
            triangles[:, :, 2] < near_plane
        )
    )

    clipped = clip_triangles_to_near_plane(
        triangles,
        near_plane=near_plane,
    )

    clipped_count = len(clipped)

    projected_count = 0
    degenerate_count = 0

    geometry = Polygon()

    if clipped_count:

        projected = (
            project_camera_coordinates(
                clipped.reshape(-1, 3),
                near_plane=near_plane,
            ).reshape(-1, 3, 2)
        )

        if not np.isfinite(projected).all():
            raise ValueError(
                "Non-finite projected triangles"
            )

        first = (
            projected[:, 1]
            - projected[:, 0]
        )

        second = (
            projected[:, 2]
            - projected[:, 0]
        )

        double_areas = np.abs(
            first[:, 0] * second[:, 1]
            - first[:, 1] * second[:, 0]
        )

        if not np.isfinite(double_areas).all():
            raise ValueError(
                "Non-finite projected areas"
            )

        valid = double_areas > 0.0

        projected_count = int(
            np.count_nonzero(valid)
        )

        degenerate_count = (
            clipped_count - projected_count
        )

        if projected_count:

            polygons = shapely.polygons(
                projected[valid]
            )

            if not np.all(
                shapely.is_valid(polygons)
            ):
                raise ValueError(
                    "Invalid projected polygons"
                )

            geometry = shapely.union_all(
                polygons
            )

            if not geometry.is_valid:
                raise ValueError(
                    "Invalid silhouette union"
                )

    component_count, hole_count = (
        _count_components_and_holes(
            geometry
        )
    )

    area = float(geometry.area)

    if not np.isfinite(area):
        raise ValueError(
            "Non-finite silhouette area"
        )

    bounds = (
        tuple(
            float(value)
            for value in geometry.bounds
        )
        if not geometry.is_empty
        else None
    )

    return LandmarkSilhouette(
        geometry=geometry,
        input_triangle_count=len(faces),
        clipped_triangle_count=clipped_count,
        projected_triangle_count=projected_count,
        degenerate_triangle_count=degenerate_count,
        component_count=component_count,
        hole_count=hole_count,
        area=area,
        bounds=bounds,
        near_plane_clipped=near_plane_clipped,
        elapsed_ms=(
            perf_counter() - start
        ) * 1000,
    )