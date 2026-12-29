"""Evaluate composition before and after camera framing optimization."""

from dataclasses import replace
from time import perf_counter

from src.model.landmark import Landmark

from src.model.framed_composition import (
    FramedCompositionResult,
)

from src.model.composition_evaluation import (
    PreparedCompositionScene,
)

from src.algorithm.composition.composition_evaluator import (
    CompositionUnavailableError,
    prepare_composition_scene,
    evaluate_prepared_composition,
)

from src.algorithm.composition.camera_framing import (
    DEFAULT_ASPECT_RATIO,
    DEFAULT_MARGIN_RATIO,
)

from src.algorithm.composition.landmark_silhouette import (
    build_landmark_silhouette,
)

from src.algorithm.composition.prepared_landmark_geometry import (
    prepare_landmark_geometry,
)

from src.algorithm.composition.framing_verification import (
    FramingConsistencyError,
    verify_framed_composition,
)

from src.algorithm.optimization.framing_optimizer import (
    DEFAULT_METHOD,
    DEFAULT_MAX_ITERATIONS,
    DEFAULT_ANGLE_TOLERANCE,
    DEFAULT_OBJECTIVE_TOLERANCE,
    optimize_camera_framing,
)

from src.algorithm.visibility.celestial_disk import (
    CelestialDisk,
)

from src.utils.numeric_validation import (
    validate_real_array,
)


def evaluate_framed_composition(
    observer,
    landmark: Landmark,
    disk: CelestialDisk,
    *,
    aspect_ratio: float = DEFAULT_ASPECT_RATIO,
    margin_ratio: float = DEFAULT_MARGIN_RATIO,
    method: str = DEFAULT_METHOD,
    max_iterations: int = DEFAULT_MAX_ITERATIONS,
    angle_tolerance: float = DEFAULT_ANGLE_TOLERANCE,
    objective_tolerance: float = DEFAULT_OBJECTIVE_TOLERANCE,
) -> FramedCompositionResult:
    """Evaluate ranking and optimized framing for the same scene.

    The ranking evaluation uses the original fixed camera frame.

    The framed evaluation uses a newly projected complete mesh
    and celestial disk in the optimized camera frame.

    Both evaluations use the unchanged composition scoring
    algorithm.

    Framing consistency is verified independently before the
    result is returned.

    This function does not establish physical visibility,
    source model accuracy, aesthetic calibration, or
    mathematical global optimality.
    """

    started = perf_counter()

    if not isinstance(disk, CelestialDisk):

        raise TypeError("Expected CelestialDisk")

    origin = validate_real_array(
        observer,
        "observer",
    )

    if origin.shape != (3,):

        raise ValueError(
            "observer must have shape (3,)"
        )

    origin = origin.copy()
    origin.setflags(write=False)

    # Preserve the original ranking evaluation.

    ranking_scene = prepare_composition_scene(
        observer=origin,
        landmark=landmark,
    )

    if ranking_scene.silhouette.near_plane_clipped:

        raise CompositionUnavailableError(
            "ranking_landmark_near_plane_clipped"
        )

    ranking_evaluation = evaluate_prepared_composition(
        scene=ranking_scene,
        disk=disk,
    )

    # Optimize the camera orientation using complete
    # analytical projection bounds.

    optimization = optimize_camera_framing(
        observer=origin,
        vertices=landmark.vertices,
        faces=landmark.faces,
        disk=disk,
        aspect_ratio=aspect_ratio,
        margin_ratio=margin_ratio,
        method=method,
        max_iterations=max_iterations,
        angle_tolerance=angle_tolerance,
        objective_tolerance=objective_tolerance,
    )

    if (
        not optimization.framing_verified
        or not optimization.framing.framing_verified
    ):

        raise FramingConsistencyError(
            "Optimizer returned unverified framing"
        )

    frame = optimization.frame

    # Reproject every original mesh triangle.
    # Do not reuse the ranking silhouette.

    framed_silhouette = build_landmark_silhouette(
        frame=frame,
        vertices=landmark.vertices,
        faces=landmark.faces,
    )

    if framed_silhouette.is_empty:

        raise FramingConsistencyError(
            "Empty optimized landmark silhouette"
        )

    if framed_silhouette.near_plane_clipped:

        raise FramingConsistencyError(
            "Optimized landmark was clipped by the near plane"
        )

    # Rebuild all prepared geometry in the optimized frame.

    framed_prepared = prepare_landmark_geometry(
        framed_silhouette
    )

    framed_scene = PreparedCompositionScene(
        landmark_id=landmark.landmark_id,
        frame=frame,
        silhouette=framed_silhouette,
        prepared_geometry=framed_prepared,
        evaluation_grid_azimuth_deg=(
            frame.grid_azimuth_deg
        ),
        evaluation_altitude_deg=(
            frame.altitude_deg
        ),
    )

    # Reuse the unchanged composition evaluator.
    # This generates a new celestial projection and
    # calculates the complete V2.0 composition score.

    framed_evaluation = evaluate_prepared_composition(
        scene=framed_scene,
        disk=disk,
    )

    # Independently reconstruct and verify the actual
    # geometry used by the framed composition evaluation.

    verification = verify_framed_composition(
        observer=origin,
        landmark=landmark,
        disk=disk,
        optimization=optimization,
        silhouette=framed_silhouette,
        celestial_projection=(
            framed_evaluation.celestial_projection
        ),
        prepared_geometry=framed_prepared,
    )

    if not (
        verification.framing_verified
        and verification.landmark_containment.verified
        and verification.celestial_containment.verified
    ):

        raise FramingConsistencyError(
            "Optimized composition verification failed"
        )

    # Mark the evaluation as verified only after the
    # independent verification has succeeded.
    # Preserve the original CompositionScore unchanged.

    framed_evaluation = replace(
        framed_evaluation,
        framing_verified=True,
    )

    elapsed_ms = (
        perf_counter() - started
    ) * 1000.0

    return FramedCompositionResult(
        landmark_id=landmark.landmark_id,
        ranking_evaluation=ranking_evaluation,
        framing_optimization=optimization,
        framed_evaluation=framed_evaluation,
        framed_silhouette=framed_silhouette,
        verification=verification,
        elapsed_ms=elapsed_ms,
    )
