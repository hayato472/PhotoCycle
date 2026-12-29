"""Integrated high-resolution composition evaluation."""

import numpy as np

from src.model.landmark import Landmark

from src.model.composition_evaluation import (
    PreparedCompositionScene,
    CompositionEvaluation,
)

from src.algorithm.composition.angular_geometry import (
    direction_to_angles,
)

from src.algorithm.composition.camera_projection import (
    create_camera_frame,
)

from src.algorithm.composition.landmark_silhouette import (
    build_landmark_silhouette,
)

from src.algorithm.composition.prepared_landmark_geometry import (
    prepare_landmark_geometry,
)

from src.algorithm.composition.celestial_projection import (
    DEFAULT_BOUNDARY_COUNT,
    MIN_FORWARD_DEPTH,
    minimum_disk_forward_depth,
    project_celestial_disk,
)

from src.algorithm.visibility.celestial_disk import (
    CelestialDisk,
)

from src.algorithm.scoring.composition_score import (
    calculate_composition_score,
)


class CompositionUnavailableError(ValueError):
    """A valid scene cannot be evaluated in the projection domain."""

    def __init__(self, reason: str):

        self.reason = reason

        super().__init__(reason)


def prepare_composition_scene(
    observer,
    landmark: Landmark,
) -> PreparedCompositionScene:
    """Prepare reusable landmark geometry in a fixed camera frame."""

    origin = np.asarray(
        observer,
        dtype=np.float64,
    )

    if origin.shape != (3,):

        raise ValueError(
            "Invalid observer shape"
        )

    if not np.isfinite(origin).all():

        raise ValueError(
            "Non-finite observer coordinates"
        )

    minimum = np.asarray(
        landmark.bounds_min,
        dtype=np.float64,
    )

    maximum = np.asarray(
        landmark.bounds_max,
        dtype=np.float64,
    )

    if (
        minimum.shape != (3,)
        or maximum.shape != (3,)
        or not np.isfinite(minimum).all()
        or not np.isfinite(maximum).all()
        or np.any(minimum > maximum)
    ):

        raise ValueError(
            "Invalid landmark bounds"
        )

    if np.all(
        (origin[:2] >= minimum[:2])
        & (origin[:2] <= maximum[:2])
    ):

        raise CompositionUnavailableError(
            "observer_inside_landmark_horizontal_bounds"
        )

    azimuth, altitude = direction_to_angles(
        landmark.center - origin
    )

    frame = create_camera_frame(
        origin=origin,
        grid_azimuth_deg=azimuth,
        altitude_deg=altitude,
    )

    silhouette = build_landmark_silhouette(
        frame=frame,
        vertices=landmark.vertices,
        faces=landmark.faces,
    )

    if silhouette.is_empty:

        raise CompositionUnavailableError(
            "empty_landmark_silhouette"
        )

    prepared = prepare_landmark_geometry(
        silhouette
    )

    return PreparedCompositionScene(
        landmark_id=landmark.landmark_id,
        frame=frame,
        silhouette=silhouette,
        prepared_geometry=prepared,
        evaluation_grid_azimuth_deg=azimuth,
        evaluation_altitude_deg=altitude,
    )


def evaluate_prepared_composition(
    scene: PreparedCompositionScene,
    disk: CelestialDisk,
) -> CompositionEvaluation:
    """Evaluate a grid-north celestial disk in a prepared scene."""

    if (
        scene.prepared_geometry.geometry
        is not scene.silhouette.geometry
    ):

        raise ValueError(
            "Prepared geometry does not match silhouette"
        )

    minimum_depth = minimum_disk_forward_depth(
        frame=scene.frame,
        disk=disk,
    )

    if minimum_depth <= MIN_FORWARD_DEPTH:

        raise CompositionUnavailableError(
            "celestial_disk_outside_projection_domain"
        )

    projection = project_celestial_disk(
        frame=scene.frame,
        disk=disk,
        boundary_count=DEFAULT_BOUNDARY_COUNT,
    )

    score = calculate_composition_score(
        scene.silhouette,
        projection,
        prepared=scene.prepared_geometry,
    )

    return CompositionEvaluation(
        landmark_id=scene.landmark_id,

        score=score,

        celestial_projection=projection,

        evaluation_grid_azimuth_deg=(
            scene.evaluation_grid_azimuth_deg
        ),

        evaluation_altitude_deg=(
            scene.evaluation_altitude_deg
        ),

        celestial_grid_azimuth_deg=(
            disk.azimuth_deg
        ),

        celestial_altitude_deg=(
            disk.altitude_deg
        ),

        celestial_angular_diameter_deg=(
            disk.angular_diameter_deg
        ),
    )


def evaluate_landmark_composition(
    observer,
    landmark: Landmark,
    disk: CelestialDisk,
) -> CompositionEvaluation:
    """Evaluate one observer, landmark and celestial disk."""

    scene = prepare_composition_scene(
        observer=observer,
        landmark=landmark,
    )

    return evaluate_prepared_composition(
        scene=scene,
        disk=disk,
    )
