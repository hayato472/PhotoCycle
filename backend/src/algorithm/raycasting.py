import time

from dataclasses import dataclass
from threading import Lock

import numpy as np
import trimesh

from numpy.typing import ArrayLike, NDArray
from trimesh.ray.ray_pyembree import RayMeshIntersector

from src.model.building_mesh import BuildingMesh


@dataclass(frozen=True, slots=True)
class RayHit:

    hit: bool

    distance: float | None = None

    location: tuple[float, float, float] | None = None

    face_index: int | None = None

    building_id: str | None = None

    lod: int | None = None


class RaycastingEngine:

    def __init__(
        self,
        building_mesh: BuildingMesh
    ):

        self.building_mesh = building_mesh

        self._lock = Lock()

        self._mesh = trimesh.Trimesh(
            vertices=building_mesh.vertices,
            faces=building_mesh.faces,
            process=False
        )

        self._intersector = RayMeshIntersector(
            self._mesh
        )

        self._warmed_up = False

    @property
    def is_warmed_up(self) -> bool:

        return self._warmed_up

    @staticmethod
    def _prepare_rays(
        origins: ArrayLike,
        directions: ArrayLike
    ) -> tuple[
        NDArray[np.float64],
        NDArray[np.float64]
    ]:

        origins = np.asarray(
            origins,
            dtype=np.float64
        )

        directions = np.asarray(
            directions,
            dtype=np.float64
        )

        if origins.ndim == 1:
            origins = origins.reshape(1, -1)

        if directions.ndim == 1:
            directions = directions.reshape(1, -1)

        if (
            origins.ndim != 2
            or origins.shape[1] != 3
        ):

            raise ValueError(
                "Origins must have shape (N, 3)"
            )

        if (
            directions.ndim != 2
            or directions.shape[1] != 3
        ):

            raise ValueError(
                "Directions must have shape (N, 3)"
            )

        if len(origins) != len(directions):

            raise ValueError(
                "Origins and directions count mismatch"
            )

        if len(origins) == 0:

            raise ValueError(
                "At least one ray is required"
            )

        if not np.isfinite(origins).all():

            raise ValueError(
                "Origins contain non-finite values"
            )

        if not np.isfinite(directions).all():

            raise ValueError(
                "Directions contain non-finite values"
            )

        norms = np.linalg.norm(
            directions,
            axis=1
        )

        if (
            not np.isfinite(norms).all()
            or np.any(norms <= 1e-12)
        ):

            raise ValueError(
                "Invalid direction vector"
            )

        directions = (
            directions / norms[:, None]
        )

        return (
            np.ascontiguousarray(origins),
            np.ascontiguousarray(directions)
        )

    def warmup(self) -> float:

        start = time.perf_counter()

        with self._lock:

            if self._warmed_up:
                return 0.0

            center = (
                self.building_mesh.bounds_min
                + self.building_mesh.bounds_max
            ) / 2

            origin = np.array([[
                center[0],
                center[1],
                self.building_mesh.bounds_max[2] + 100
            ]])

            direction = np.array([
                [0.0, 0.0, -1.0]
            ])

            self._intersector.intersects_any(
                ray_origins=origin,
                ray_directions=direction
            )

            self._warmed_up = True

        elapsed = time.perf_counter() - start

        return elapsed

    def intersects_any(
        self,
        origins: ArrayLike,
        directions: ArrayLike
    ) -> NDArray[np.bool_]:

        origins, directions = self._prepare_rays(
            origins,
            directions
        )

        with self._lock:

            hits = self._intersector.intersects_any(
                ray_origins=origins,
                ray_directions=directions
            )

        return np.asarray(
            hits,
            dtype=np.bool_
        )

    def cast_rays(
        self,
        origins: ArrayLike,
        directions: ArrayLike
    ) -> list[RayHit]:

        origins, directions = self._prepare_rays(
            origins,
            directions
        )

        results = [
            RayHit(hit=False)
            for _ in range(len(origins))
        ]

        with self._lock:

            locations, ray_indices, face_indices = (
                self._intersector.intersects_location(
                    ray_origins=origins,
                    ray_directions=directions,
                    multiple_hits=False
                )
            )

        for location, ray_index, face_index in zip(
            locations,
            ray_indices,
            face_indices
        ):

            ray_index = int(ray_index)

            face_index = int(face_index)

            distance = float(
                np.linalg.norm(
                    location - origins[ray_index]
                )
            )

            results[ray_index] = RayHit(

                hit=True,

                distance=distance,

                location=(
                    float(location[0]),
                    float(location[1]),
                    float(location[2])
                ),

                face_index=face_index,

                building_id=(
                    self.building_mesh
                    .get_face_building_id(face_index)
                ),

                lod=(
                    self.building_mesh
                    .get_face_lod(face_index)
                )
            )

        return results

    def cast_ray(
        self,
        origin: ArrayLike,
        direction: ArrayLike
    ) -> RayHit:

        origin = np.asarray(
            origin,
            dtype=np.float64
        )

        direction = np.asarray(
            direction,
            dtype=np.float64
        )

        if origin.shape != (3,):

            raise ValueError(
                "Origin must have shape (3,)"
            )

        if direction.shape != (3,):

            raise ValueError(
                "Direction must have shape (3,)"
            )

        return self.cast_rays(
            origins=origin,
            directions=direction
        )[0]