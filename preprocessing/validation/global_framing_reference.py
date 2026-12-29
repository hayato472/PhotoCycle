"""Independent numerical reference for camera framing."""

from dataclasses import dataclass

import math

import numpy as np

from scipy.optimize import differential_evolution

from src.algorithm.composition.camera_projection import (
    create_camera_frame,
    world_to_camera,
)

from src.algorithm.composition.camera_framing import (
    calculate_framing,
    FramingResult,
)

from src.algorithm.composition.celestial_projection import (
    MIN_FORWARD_DEPTH,
    minimum_disk_forward_depth,
)

from src.algorithm.composition.celestial_projection_bounds import (
    calculate_celestial_projection_bounds,
)

from src.algorithm.composition.landmark_projection_bounds import (
    calculate_landmark_projection_bounds,
)

from src.algorithm.composition.triangle_clipping import (
    DEFAULT_NEAR_PLANE,
)


INFEASIBLE_PENALTY = 1e20


@dataclass(frozen=True, slots=True)
class GlobalReferenceResult:

    grid_azimuth_deg: float
    altitude_deg: float
    objective: float
    framing: FramingResult
    evaluations: int
    feasible_evaluations: int
    infeasible_evaluations: int
    optimizer_success: bool
    optimizer_message: str
    seed: int
    global_optimum_verified: bool = False


def calculate_global_reference(
    origin,
    vertices,
    faces,
    disk,
    *,
    aspect_ratio=4 / 3,
    margin_ratio=0.10,
    seed=42,
    max_iterations=1000,
    population_size=30,
):

    origin = np.asarray(
        origin,
        dtype=np.float64,
    )

    vertices = np.asarray(
        vertices,
        dtype=np.float64,
    )

    faces = np.asarray(faces)

    referenced = vertices[
        np.unique(faces.reshape(-1))
    ]

    # Use a landmark-relative azimuth coordinate.
    # The complete 360-degree search domain is preserved.
    landmark_center = (
        referenced.min(axis=0) / 2.0
        + referenced.max(axis=0) / 2.0
    )

    center_direction = landmark_center - origin

    if not np.isfinite(center_direction).all():

        raise ValueError(
            "Non-finite landmark center direction"
        )

    horizontal_length = math.hypot(
        float(center_direction[0]),
        float(center_direction[1]),
    )

    if horizontal_length > 0.0:

        reference_azimuth_deg = (
            math.degrees(
                math.atan2(
                    float(center_direction[0]),
                    float(center_direction[1]),
                )
            )
            % 360.0
        )

    else:

        # At a vertical landmark direction,
        # use the celestial azimuth as a reference.
        reference_azimuth_deg = (
            float(disk.azimuth_deg) % 360.0
        )

    evaluation_count = 0
    feasible_count = 0
    infeasible_count = 0

    best = None

    def objective(angles):

        nonlocal evaluation_count
        nonlocal feasible_count
        nonlocal infeasible_count
        nonlocal best

        evaluation_count += 1

        azimuth = (
            reference_azimuth_deg
            + float(angles[0])
        ) % 360.0

        if azimuth >= 360.0:

            azimuth = 0.0

        altitude = float(angles[1])

        frame = create_camera_frame(
            origin,
            azimuth,
            altitude,
        )

        coordinates = world_to_camera(
            frame,
            referenced,
        )

        if (
            float(coordinates[:, 2].min())
            <= DEFAULT_NEAR_PLANE
        ):

            infeasible_count += 1

            return INFEASIBLE_PENALTY

        if (
            minimum_disk_forward_depth(frame, disk)
            <= MIN_FORWARD_DEPTH
        ):

            infeasible_count += 1

            return INFEASIBLE_PENALTY

        landmark_bounds = (
            calculate_landmark_projection_bounds(
                frame,
                vertices,
                faces,
            )
        )

        celestial_bounds = (
            calculate_celestial_projection_bounds(
                frame,
                disk,
            )
        )

        framing = calculate_framing(
            landmark_bounds.bounds,
            celestial_bounds.bounds,
            aspect_ratio=aspect_ratio,
            margin_ratio=margin_ratio,
        )

        value = framing.minimum_vertical_half_extent

        if (
            not math.isfinite(value)
            or value >= INFEASIBLE_PENALTY
        ):

            raise ArithmeticError(
                "Invalid reference objective"
            )

        assert framing.framing_verified

        feasible_count += 1

        if best is None or value < best[0]:

            best = (
                value,
                azimuth,
                altitude,
                framing,
            )

        return value

    result = differential_evolution(
        objective,
        bounds=(
            (-180.0, 180.0),
            (-90.0, 90.0),
        ),
        rng=np.random.default_rng(seed),
        maxiter=max_iterations,
        popsize=population_size,
        tol=1e-10,
        atol=1e-12,
        polish=False,
        updating="immediate",
        workers=1,
    )

    if best is None:

        raise RuntimeError(
            "Global reference found no feasible direction"
        )

    value, azimuth, altitude, framing = best

    assert evaluation_count == (
        feasible_count + infeasible_count
    )

    return GlobalReferenceResult(
        grid_azimuth_deg=azimuth,
        altitude_deg=altitude,
        objective=value,
        framing=framing,
        evaluations=evaluation_count,
        feasible_evaluations=feasible_count,
        infeasible_evaluations=infeasible_count,
        optimizer_success=bool(result.success),
        optimizer_message=str(result.message),
        seed=seed,
    )
