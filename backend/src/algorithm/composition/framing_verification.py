"""Numerical verification of optimized composition framing."""

import math

import numpy as np

from src.model.framed_composition import (
    ProjectionContainmentVerification,
)

from src.utils.numeric_validation import (
    validate_real_array,
    validate_real_scalar,
)


RELATIVE_TOLERANCE = 1e-12
ABSOLUTE_TOLERANCE = 1e-14


class FramingConsistencyError(RuntimeError):
    """A computed projection contradicts its framing result."""


def _require(condition, message):

    if not condition:

        raise FramingConsistencyError(message)


def _validate_bounds(bounds, name):

    values = validate_real_array(
        bounds,
        name,
    )

    if values.shape != (4,):

        raise ValueError(
            f"{name} must contain four coordinates"
        )

    min_x, min_y, max_x, max_y = values

    if (
        min_x > max_x
        or min_y > max_y
    ):

        raise ValueError(
            f"Invalid {name} ordering"
        )

    return tuple(
        float(value)
        for value in values
    )


def _validate_points(points):

    if np.ma.isMaskedArray(points):

        raise ValueError(
            "Masked projection points are not supported"
        )

    points = np.asarray(points)

    if (
        points.ndim != 2
        or points.shape[1] != 2
        or len(points) == 0
    ):

        raise ValueError(
            "Expected non-empty Nx2 projection points"
        )

    if points.dtype.kind not in "iuf":

        raise ValueError(
            "Projection points must be real numbers"
        )

    points = points.astype(
        np.float64,
        copy=False,
    )

    if not np.isfinite(points).all():

        raise ValueError(
            "Non-finite projection points"
        )

    return points


def _validate_extent(value, name):

    value = validate_real_scalar(
        value,
        name,
    )

    if value <= 0.0:

        raise ValueError(
            f"{name} must be positive"
        )

    return value


def _bounds_corners(bounds):

    min_x, min_y, max_x, max_y = bounds

    return np.array([
        [min_x, min_y],
        [min_x, max_y],
        [max_x, min_y],
        [max_x, max_y],
    ], dtype=np.float64)


def _verify_bounds_containment(
    points,
    bounds,
    name,
):

    minimum = np.asarray(
        bounds[:2],
        dtype=np.float64,
    )

    maximum = np.asarray(
        bounds[2:],
        dtype=np.float64,
    )

    lower_excess = minimum - points
    upper_excess = points - maximum

    lower_tolerance = (
        ABSOLUTE_TOLERANCE
        + RELATIVE_TOLERANCE
        * np.abs(minimum)
    )

    upper_tolerance = (
        ABSOLUTE_TOLERANCE
        + RELATIVE_TOLERANCE
        * np.abs(maximum)
    )

    _require(
        np.all(
            lower_excess <= lower_tolerance
        )
        and np.all(
            upper_excess <= upper_tolerance
        ),
        f"{name}: projection exceeds analytical bounds",
    )

    return max(
        0.0,
        float(lower_excess.max()),
        float(upper_excess.max()),
    )


def _verify_extent_containment(
    points,
    horizontal,
    vertical,
    name,
):

    horizontal = _validate_extent(
        horizontal,
        f"{name} horizontal extent",
    )

    vertical = _validate_extent(
        vertical,
        f"{name} vertical extent",
    )

    limits = np.array([
        horizontal,
        vertical,
    ], dtype=np.float64)

    excess = np.abs(points) - limits

    tolerance = (
        ABSOLUTE_TOLERANCE
        + RELATIVE_TOLERANCE * limits
    )

    _require(
        np.all(excess <= tolerance),
        f"{name}: projection exceeds framing extents",
    )

    return max(
        0.0,
        float(excess.max()),
    )


def _recover_extent(fov_deg, name):

    fov_deg = validate_real_scalar(
        fov_deg,
        name,
    )

    if not 0.0 < fov_deg < 180.0:

        raise ValueError(
            f"{name} must be between 0 and 180 degrees"
        )

    extent = math.tan(
        math.radians(fov_deg) / 2.0
    )

    return _validate_extent(
        extent,
        name,
    )


def _verify_close(actual, expected, name):

    _require(
        math.isfinite(actual)
        and math.isfinite(expected)
        and math.isclose(
            actual,
            expected,
            rel_tol=RELATIVE_TOLERANCE,
            abs_tol=ABSOLUTE_TOLERANCE,
        ),
        f"{name}: {actual} != {expected}",
    )


def verify_projection_containment(
    *,
    projected_points,
    projected_bounds,
    analytical_bounds,
    framing,
) -> ProjectionContainmentVerification:
    """Verify projected points and continuous target bounds.

    No projection points or geometry are modified.
    Analytical bounds are included in every FOV check.
    """

    points = _validate_points(
        projected_points
    )

    projected_bounds = _validate_bounds(
        projected_bounds,
        "projected_bounds",
    )

    analytical_bounds = _validate_bounds(
        analytical_bounds,
        "analytical_bounds",
    )

    _require(
        framing.framing_verified,
        "Input framing has not been verified",
    )

    projected_corners = _bounds_corners(
        projected_bounds
    )

    analytical_corners = _bounds_corners(
        analytical_bounds
    )

    projected_targets = np.concatenate(
        (
            points,
            projected_corners,
        ),
        axis=0,
    )

    analytical_excess = (
        _verify_bounds_containment(
            projected_targets,
            analytical_bounds,
            "Analytical containment",
        )
    )

    # Include continuous analytical bounds,
    # not only sampled projection points.

    complete_targets = np.concatenate(
        (
            projected_targets,
            analytical_corners,
        ),
        axis=0,
    )

    results = {}

    for prefix in (
        "minimum",
        "recommended",
    ):

        horizontal = _validate_extent(
            getattr(
                framing,
                f"{prefix}_horizontal_half_extent",
            ),
            f"{prefix} horizontal extent",
        )

        vertical = _validate_extent(
            getattr(
                framing,
                f"{prefix}_vertical_half_extent",
            ),
            f"{prefix} vertical extent",
        )

        results[f"{prefix}_extent"] = (
            _verify_extent_containment(
                complete_targets,
                horizontal,
                vertical,
                f"{prefix} extent containment",
            )
        )

        horizontal_fov = getattr(
            framing,
            f"{prefix}_horizontal_fov_deg",
        )

        vertical_fov = getattr(
            framing,
            f"{prefix}_vertical_fov_deg",
        )

        recovered_horizontal = _recover_extent(
            horizontal_fov,
            f"{prefix} horizontal FOV",
        )

        recovered_vertical = _recover_extent(
            vertical_fov,
            f"{prefix} vertical FOV",
        )

        _verify_close(
            recovered_horizontal,
            horizontal,
            f"{prefix} horizontal FOV roundtrip",
        )

        _verify_close(
            recovered_vertical,
            vertical,
            f"{prefix} vertical FOV roundtrip",
        )

        results[f"{prefix}_roundtrip"] = (
            _verify_extent_containment(
                complete_targets,
                recovered_horizontal,
                recovered_vertical,
                f"{prefix} FOV roundtrip containment",
            )
        )

    return ProjectionContainmentVerification(
        analytical_bounds=analytical_bounds,
        projected_bounds=projected_bounds,

        analytical_bounds_max_excess=(
            analytical_excess
        ),

        minimum_extent_max_excess=(
            results["minimum_extent"]
        ),

        recommended_extent_max_excess=(
            results["recommended_extent"]
        ),

        minimum_fov_roundtrip_max_excess=(
            results["minimum_roundtrip"]
        ),

        recommended_fov_roundtrip_max_excess=(
            results["recommended_roundtrip"]
        ),

        verified=True,
    )


def verify_framed_composition(
    *,
    observer,
    landmark,
    disk,
    optimization,
    silhouette,
    celestial_projection,
    prepared_geometry,
):
    """Verify the optimized scene against its original inputs.

    This verifies numerical framing consistency and exact
    reconstruction of projected geometry and prepared data.

    It does not establish physical visibility, source model
    accuracy, or mathematical global optimality.
    """

    from src.algorithm.composition.camera_projection import (
        create_camera_frame,
        project_world_points,
    )

    from src.algorithm.composition.camera_framing import (
        calculate_framing,
    )

    from src.algorithm.composition.landmark_projection_bounds import (
        calculate_landmark_projection_bounds,
    )

    from src.algorithm.composition.celestial_projection_bounds import (
        calculate_celestial_projection_bounds,
    )

    from src.algorithm.composition.celestial_projection import (
        DEFAULT_BOUNDARY_COUNT,
        project_celestial_disk,
    )

    from src.model.framed_composition import (
        FramedCompositionVerification,
    )

    from src.algorithm.composition.projection_integrity import (
        ProjectionIntegrityError,
        verify_landmark_projection_integrity,
        verify_celestial_projection_integrity,
    )

    observer = validate_real_array(
        observer,
        "observer",
    )

    if observer.shape != (3,):

        raise ValueError(
            "observer must have shape (3,)"
        )

    frame = optimization.frame
    framing = optimization.framing

    _require(
        optimization.framing_verified,
        "Optimization framing is not verified",
    )

    _require(
        framing.framing_verified,
        "Framing result is not verified",
    )

    _require(
        np.array_equal(
            observer,
            frame.origin,
        ),
        "Observer origin mismatch",
    )

    # Reconstruct the camera basis from its reported angles.

    reconstructed_frame = create_camera_frame(
        observer,
        frame.grid_azimuth_deg,
        frame.altitude_deg,
    )

    for name in (
        "origin",
        "right",
        "up",
        "forward",
    ):

        _require(
            np.array_equal(
                getattr(frame, name),
                getattr(reconstructed_frame, name),
            ),
            f"Camera frame mismatch: {name}",
        )

    # Independently recompute the analytical projection bounds.

    landmark_bounds = (
        calculate_landmark_projection_bounds(
            frame,
            landmark.vertices,
            landmark.faces,
        )
    )

    celestial_bounds = (
        calculate_celestial_projection_bounds(
            frame,
            disk,
        )
    )

    # Reconstruct the detailed framing from original geometry.

    reconstructed_framing = calculate_framing(
        landmark_bounds.bounds,
        celestial_bounds.bounds,
        aspect_ratio=framing.aspect_ratio,
        margin_ratio=framing.margin_ratio,
    )

    _require(
        reconstructed_framing == framing,
        "Reconstructed framing differs from optimization",
    )

    _require(
        math.isfinite(optimization.initial_objective)
        and optimization.initial_objective > 0.0,
        "Invalid initial optimization objective",
    )

    _require(
        math.isfinite(optimization.final_objective)
        and optimization.final_objective > 0.0,
        "Invalid final optimization objective",
    )

    _require(
        optimization.final_objective
        == framing.minimum_vertical_half_extent,
        "Optimization objective differs from framing",
    )

    _require(
        optimization.final_objective
        <= optimization.initial_objective,
        "Optimization degraded the initial objective",
    )

    # Validate the projected landmark silhouette.

    _require(
        not silhouette.is_empty,
        "Empty optimized landmark silhouette",
    )

    _require(
        not silhouette.near_plane_clipped,
        "Optimized landmark was clipped by the near plane",
    )

    _require(
        silhouette.geometry.is_valid,
        "Invalid optimized landmark silhouette",
    )

    _require(
        math.isfinite(silhouette.area)
        and silhouette.area > 0.0,
        "Invalid landmark silhouette area",
    )

    triangle_count = len(landmark.faces)

    _require(
        silhouette.input_triangle_count
        == triangle_count,
        "Landmark input triangle count mismatch",
    )

    _require(
        silhouette.clipped_triangle_count
        == triangle_count,
        "Landmark clipped triangle count mismatch",
    )

    _require(
        (
            silhouette.projected_triangle_count
            + silhouette.degenerate_triangle_count
        )
        == triangle_count,
        "Unaccounted landmark triangles",
    )

    _require(
        silhouette.component_count > 0
        and silhouette.hole_count >= 0,
        "Invalid silhouette topology counts",
    )

    _require(
        prepared_geometry.geometry
        is silhouette.geometry,
        "Prepared geometry does not belong to silhouette",
    )

    _require(
        prepared_geometry.opening_count >= 0,
        "Invalid opening count",
    )

    # Project every vertex referenced by the original mesh.

    referenced_indices = np.unique(
        landmark.faces.reshape(-1)
    )

    _require(
        len(referenced_indices)
        == landmark_bounds.referenced_vertex_count,
        "Referenced vertex count mismatch",
    )

    landmark_points = project_world_points(
        frame,
        landmark.vertices[referenced_indices],
    )

    # Reconstruct the celestial polygon from the original disk.

    _require(
        celestial_projection.boundary_count
        == DEFAULT_BOUNDARY_COUNT,
        "Unexpected celestial boundary count",
    )

    reconstructed_celestial = project_celestial_disk(
        frame,
        disk,
        boundary_count=DEFAULT_BOUNDARY_COUNT,
    )

    _require(
        np.array_equal(
            celestial_projection.center,
            reconstructed_celestial.center,
        ),
        "Celestial projected center mismatch",
    )

    _require(
        np.array_equal(
            celestial_projection.boundary,
            reconstructed_celestial.boundary,
        ),
        "Celestial projected boundary mismatch",
    )

    _require(
        celestial_projection.geometry.equals_exact(
            reconstructed_celestial.geometry,
            tolerance=0.0,
        ),
        "Celestial polygon mismatch",
    )

    _require(
        celestial_projection.angular_diameter_deg
        == disk.angular_diameter_deg,
        "Celestial angular diameter mismatch",
    )

    _require(
        celestial_projection.geometry.is_valid
        and not celestial_projection.geometry.is_empty,
        "Invalid celestial projection geometry",
    )

    # Verify complete projection integrity before containment.
    # Reconstruct the landmark using every original mesh triangle.
    # Reuse the independently reconstructed celestial projection.

    try:

        verify_landmark_projection_integrity(
            frame=frame,
            landmark=landmark,
            silhouette=silhouette,
            prepared_geometry=prepared_geometry,
        )

        verify_celestial_projection_integrity(
            celestial_projection=celestial_projection,
            reconstructed_celestial=reconstructed_celestial,
        )

    except ProjectionIntegrityError as exc:

        raise FramingConsistencyError(
            f"Projection integrity verification failed: {exc}"
        ) from exc

    # Verify both sampled projections and analytical bounds.

    landmark_containment = verify_projection_containment(
        projected_points=landmark_points,
        projected_bounds=silhouette.geometry.bounds,
        analytical_bounds=landmark_bounds.bounds,
        framing=framing,
    )

    celestial_containment = verify_projection_containment(
        projected_points=celestial_projection.boundary,
        projected_bounds=celestial_projection.geometry.bounds,
        analytical_bounds=celestial_bounds.bounds,
        framing=framing,
    )

    return FramedCompositionVerification(
        observer_origin_matched=True,

        landmark_input_triangle_count=(
            silhouette.input_triangle_count
        ),

        landmark_clipped_triangle_count=(
            silhouette.clipped_triangle_count
        ),

        landmark_projected_triangle_count=(
            silhouette.projected_triangle_count
        ),

        landmark_degenerate_triangle_count=(
            silhouette.degenerate_triangle_count
        ),

        landmark_referenced_vertex_count=(
            len(referenced_indices)
        ),

        landmark_component_count=(
            silhouette.component_count
        ),

        landmark_hole_count=(
            silhouette.hole_count
        ),

        landmark_opening_count=(
            prepared_geometry.opening_count
        ),

        near_plane_clipped=(
            silhouette.near_plane_clipped
        ),

        celestial_boundary_count=(
            celestial_projection.boundary_count
        ),

        landmark_containment=landmark_containment,

        celestial_containment=celestial_containment,

        relative_tolerance=RELATIVE_TOLERANCE,

        absolute_tolerance=ABSOLUTE_TOLERANCE,

        framing_verified=True,

        visibility_verified=False,

        global_optimum_verified=False,
    )
