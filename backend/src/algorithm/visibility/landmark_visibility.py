
from dataclasses import dataclass
from threading import Lock

import numpy as np
import trimesh

from trimesh.ray.ray_pyembree import (
    RayMeshIntersector,
)

from src.model.landmark import Landmark

from src.algorithm.raycasting import (
    RaycastingEngine,
)

from src.algorithm.composition.angular_geometry import (
    calculate_angular_bounds,
)

from src.algorithm.visibility.disk_sampling import (
    SamplingQuality,
)


@dataclass(frozen=True, slots=True)
class LandmarkVisibilityResult:

    landmark_id: str

    sample_count: int
    target_count: int
    visible_count: int
    blocked_count: int

    visible_fraction: float | None

    approximate: bool = True
    terrain_checked: bool = False
    coverage_verified: bool = False


class LandmarkVisibilityEngine:

    def __init__(
        self,
        city_engine: RaycastingEngine,
        landmarks: tuple[Landmark, ...],
    ):

        self.city_engine = city_engine

        self._lock = Lock()
        self._intersectors = {}
        self._synthetic_ids = []

        for landmark in landmarks:

            mesh = trimesh.Trimesh(
                vertices=landmark.vertices,
                faces=landmark.faces,
                process=False,
            )

            self._intersectors[
                landmark.landmark_id
            ] = RayMeshIntersector(mesh)

            if landmark.is_synthetic:

                self._synthetic_ids.append(
                    landmark.landmark_id
                )

    def _first_distances(
        self,
        landmark_id,
        origins,
        directions,
    ):

        intersector = self._intersectors[
            landmark_id
        ]

        distances = np.full(
            len(origins),
            np.inf,
        )

        with self._lock:

            locations, ray_indices, _ = (
                intersector.intersects_location(
                    ray_origins=origins,
                    ray_directions=directions,
                    multiple_hits=False,
                )
            )

        if len(ray_indices):

            distances[ray_indices] = (
                np.linalg.norm(
                    locations - origins[ray_indices],
                    axis=1,
                )
            )

        return distances

    def evaluate(
        self,
        origin,
        landmark: Landmark,
        quality: SamplingQuality = (
            SamplingQuality.STANDARD
        ),
    ) -> LandmarkVisibilityResult:

        origin = np.asarray(
            origin,
            dtype=np.float64,
        )

        if (
            origin.shape != (3,)
            or not np.isfinite(origin).all()
        ):
            raise ValueError("Invalid origin")

        bounds = calculate_angular_bounds(
            origin,
            landmark.vertices,
        )

        resolutions = {
            SamplingQuality.FAST: 8,
            SamplingQuality.STANDARD: 16,
            SamplingQuality.HIGH: 32,
        }

        resolution = resolutions[quality]

        if landmark.is_synthetic:
            resolution = max(resolution, 64)

        fractions = (
            np.arange(resolution) + 0.5
        ) / resolution

        azimuths = np.radians(
            bounds.center_azimuth_deg
            + bounds.min_azimuth_offset_deg
            + fractions * bounds.width_deg
        )

        # Equal solid-angle sampling.
        lower = np.sin(
            np.radians(bounds.min_altitude_deg)
        )

        upper = np.sin(
            np.radians(bounds.max_altitude_deg)
        )

        altitudes = np.arcsin(
            lower + fractions * (upper - lower)
        )

        azimuth, altitude = np.meshgrid(
            azimuths,
            altitudes,
        )

        azimuth = azimuth.ravel()
        altitude = altitude.ravel()

        directions = np.column_stack((
            np.cos(altitude) * np.sin(azimuth),
            np.cos(altitude) * np.cos(azimuth),
            np.sin(altitude),
        ))

        origins = np.repeat(
            origin[None, :],
            len(directions),
            axis=0,
        )

        target_distances = self._first_distances(
            landmark.landmark_id,
            origins,
            directions,
        )

        target_mask = np.isfinite(
            target_distances
        )

        target_count = int(
            np.count_nonzero(target_mask)
        )

        if target_count == 0:

            return LandmarkVisibilityResult(
                landmark_id=landmark.landmark_id,
                sample_count=len(directions),
                target_count=0,
                visible_count=0,
                blocked_count=0,
                visible_fraction=None,
            )

        target_origins = origins[target_mask]
        target_directions = directions[target_mask]

        target_distances = target_distances[
            target_mask
        ]

        city_hits = self.city_engine.cast_rays(
            origins=target_origins,
            directions=target_directions,
        )

        city_distances = np.array([
            hit.distance if hit.hit else np.inf
            for hit in city_hits
        ])

        # Synthetic structures can also obstruct
        # other landmarks.
        for synthetic_id in self._synthetic_ids:

            if synthetic_id == landmark.landmark_id:
                continue

            synthetic_distances = (
                self._first_distances(
                    synthetic_id,
                    target_origins,
                    target_directions,
                )
            )

            city_distances = np.minimum(
                city_distances,
                synthetic_distances,
            )

        # Numerical tolerance: 2 cm.
        visible = (
            city_distances
            >= target_distances - 0.02
        )

        visible_count = int(
            np.count_nonzero(visible)
        )

        return LandmarkVisibilityResult(
            landmark_id=landmark.landmark_id,
            sample_count=len(directions),
            target_count=target_count,
            visible_count=visible_count,
            blocked_count=(
                target_count - visible_count
            ),
            visible_fraction=(
                visible_count / target_count
            ),
        )
