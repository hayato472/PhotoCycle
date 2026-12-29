from threading import Lock

import numpy as np
import trimesh

from trimesh.ray.ray_pyembree import RayMeshIntersector


class CompositeRaycastingEngine:

    def __init__(
        self,
        city_engine,
        landmarks,
    ):

        self.city_engine = city_engine

        self._synthetic_engines = []
        self._lock = Lock()

        for landmark in landmarks:

            if not landmark.is_synthetic:
                continue

            mesh = trimesh.Trimesh(
                vertices=landmark.vertices,
                faces=landmark.faces,
                process=False,
            )

            intersector = RayMeshIntersector(mesh)

            self._synthetic_engines.append(
                intersector
            )

    @property
    def synthetic_count(self):

        return len(self._synthetic_engines)

    def intersects_any(
        self,
        origins,
        directions,
    ):

        origins = np.asarray(
            origins,
            dtype=np.float64,
        )

        directions = np.asarray(
            directions,
            dtype=np.float64,
        )

        hits = np.asarray(
            self.city_engine.intersects_any(
                origins=origins,
                directions=directions,
            ),
            dtype=bool,
        ).copy()

        if not self._synthetic_engines:

            return hits

        with self._lock:

            for intersector in self._synthetic_engines:

                remaining = np.flatnonzero(~hits)

                if remaining.size == 0:
                    break

                extra_hits = intersector.intersects_any(
                    origins[remaining],
                    directions[remaining],
                )

                hits[remaining] |= extra_hits

        return hits