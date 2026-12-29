"""Optimize camera orientation using complete projection bounds."""

from dataclasses import dataclass
import math
from time import perf_counter

import numpy as np

from scipy.optimize import minimize

from src.algorithm.composition.angular_geometry import (
    direction_to_angles,
)

from src.algorithm.composition.camera_projection import (
    CameraFrame,
    create_camera_frame,
    unproject_directions,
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

from src.algorithm.composition.camera_framing import (
    DEFAULT_ASPECT_RATIO,
    DEFAULT_MARGIN_RATIO,
    FramingResult,
    calculate_framing,
)

from src.algorithm.composition.triangle_clipping import (
    DEFAULT_NEAR_PLANE,
)

from src.algorithm.optimization.framing_objective import (
    FramingObjective,
    calculate_framing_objective,
)

from src.algorithm.optimization.prepared_framing_geometry import (
    prepare_framing_geometry,
    calculate_prepared_landmark_projection_bounds,
)

from src.algorithm.visibility.celestial_disk import (
    CelestialDisk,
)

from src.utils.numeric_validation import (
    validate_real_scalar,
)


DEFAULT_METHOD = "Nelder-Mead"

SUPPORTED_METHODS = (
    "Nelder-Mead",
    "Powell",
)

DEFAULT_MAX_ITERATIONS = 500

DEFAULT_ANGLE_TOLERANCE = 1e-7

DEFAULT_OBJECTIVE_TOLERANCE = 1e-10


class FramingUnavailableError(ValueError):
    """No verified framing was found by this search."""


@dataclass(frozen=True, slots=True)
class FramingCandidate:

    grid_azimuth_deg: float
    altitude_deg: float

    framing: FramingResult

    @property
    def objective(self) -> float:

        return (
            self.framing
            .minimum_vertical_half_extent
        )


@dataclass(frozen=True, slots=True)
class OptimizationRun:

    initial_grid_azimuth_deg: float
    initial_altitude_deg: float
    initial_objective: float

    final_grid_azimuth_deg: float | None
    final_altitude_deg: float | None
    final_objective: float | None

    success: bool
    iterations: int
    function_evaluations: int

    message: str


@dataclass(frozen=True, slots=True, eq=False)
class FramingOptimizationResult:

    frame: CameraFrame
    framing: FramingResult

    method: str

    initial_objective: float
    final_objective: float

    initial_candidate_count: int
    feasible_initial_candidate_count: int

    evaluation_count: int
    feasible_evaluation_count: int
    infeasible_evaluation_count: int

    runs: tuple[OptimizationRun, ...]

    elapsed_ms: float

    framing_verified: bool = True
    visibility_verified: bool = False

    global_optimum_verified: bool = False

    @property
    def camera_grid_azimuth_deg(self):

        return self.frame.grid_azimuth_deg

    @property
    def camera_altitude_deg(self):

        return self.frame.altitude_deg

    @property
    def improvement_fraction(self):

        return (
            1.0
            - self.final_objective
            / self.initial_objective
        )


def _normalize_angles(
    azimuth,
    altitude,
):

    azimuth = float(azimuth) % 360.0

    altitude = float(altitude)

    if not math.isfinite(azimuth):

        raise ValueError("Invalid azimuth")

    if (
        not math.isfinite(altitude)
        or not -90.0 <= altitude <= 90.0
    ):

        raise ValueError("Invalid altitude")

    if azimuth >= 360.0:

        azimuth = 0.0

    return azimuth, altitude


def _validate_observer(observer):

    if np.ma.isMaskedArray(observer):

        raise ValueError(
            "Masked observer arrays are not supported"
        )

    origin = np.asarray(observer)

    if (
        origin.shape != (3,)
        or origin.dtype.kind not in "iuf"
    ):

        raise ValueError("Invalid observer")

    origin = origin.astype(
        np.float64,
        copy=True,
    )

    if not np.isfinite(origin).all():

        raise ValueError("Invalid observer")

    return origin


def _validate_mesh(vertices, faces):

    if (
        np.ma.isMaskedArray(vertices)
        or np.ma.isMaskedArray(faces)
    ):

        raise ValueError(
            "Masked mesh arrays are not supported"
        )

    vertices = np.asarray(vertices)
    faces = np.asarray(faces)

    if (
        vertices.ndim != 2
        or vertices.shape[1] != 3
        or len(vertices) == 0
        or vertices.dtype.kind not in "iuf"
    ):

        raise ValueError("Invalid mesh vertices")

    vertices = vertices.astype(
        np.float64,
        copy=True,
    )

    if not np.isfinite(vertices).all():

        raise ValueError("Non-finite mesh vertices")

    if (
        faces.ndim != 2
        or faces.shape[1] != 3
        or len(faces) == 0
        or faces.dtype.kind not in "iu"
    ):

        raise ValueError("Invalid mesh faces")

    if (
        np.any(faces < 0)
        or np.any(faces >= len(vertices))
    ):

        raise ValueError("Mesh face index out of range")

    faces = faces.astype(
        np.int64,
        copy=True,
    )

    return vertices, faces


def optimize_camera_framing(
    observer,
    vertices,
    faces,
    disk: CelestialDisk,
    *,
    aspect_ratio: float = DEFAULT_ASPECT_RATIO,
    margin_ratio: float = DEFAULT_MARGIN_RATIO,
    method: str = DEFAULT_METHOD,
    max_iterations: int = DEFAULT_MAX_ITERATIONS,
    angle_tolerance: float = DEFAULT_ANGLE_TOLERANCE,
    objective_tolerance: float = DEFAULT_OBJECTIVE_TOLERANCE,
) -> FramingOptimizationResult:
    """Find a verified local framing solution.

    The objective uses complete mesh projection bounds
    and analytical celestial disk projection bounds.

    A failed search does not prove global infeasibility.
    """

    started = perf_counter()

    if not isinstance(disk, CelestialDisk):

        raise TypeError("Expected CelestialDisk")

    if method not in SUPPORTED_METHODS:

        raise ValueError(
            "Unsupported optimization method"
        )

    if (
        isinstance(max_iterations, (bool, np.bool_))
        or not isinstance(
            max_iterations,
            (int, np.integer),
        )
        or max_iterations <= 0
    ):

        raise ValueError("Invalid max_iterations")

    aspect_ratio = validate_real_scalar(
        aspect_ratio,
        "aspect_ratio",
    )

    margin_ratio = validate_real_scalar(
        margin_ratio,
        "margin_ratio",
    )

    angle_tolerance = validate_real_scalar(
        angle_tolerance,
        "angle_tolerance",
    )

    objective_tolerance = validate_real_scalar(
        objective_tolerance,
        "objective_tolerance",
    )

    if aspect_ratio <= 0.0:

        raise ValueError("Invalid aspect ratio")

    if margin_ratio < 0.0:

        raise ValueError("Invalid margin ratio")

    if (
        angle_tolerance <= 0.0
        or objective_tolerance <= 0.0
    ):

        raise ValueError(
            "Optimization tolerances must be positive"
        )

    origin = _validate_observer(observer)

    vertices, faces = _validate_mesh(
        vertices,
        faces,
    )

    prepared_geometry = prepare_framing_geometry(
        origin,
        vertices,
        faces,
    )

    referenced_vertices = (
        prepared_geometry.referenced_vertices
    )

    relative_vertices = (
        prepared_geometry.relative_vertices
    )

    if not np.isfinite(relative_vertices).all():

        raise ValueError(
            "Non-finite relative vertices"
        )

    if np.any(
        np.linalg.norm(
            relative_vertices,
            axis=1,
        ) <= DEFAULT_NEAR_PLANE
    ):

        raise FramingUnavailableError(
            "Observer too close to a referenced vertex"
        )

    @dataclass(frozen=True, slots=True)
    class _ObjectiveCandidate:

        grid_azimuth_deg: float
        altitude_deg: float
        framing: FramingObjective

        @property
        def objective(self) -> float:

            return self.framing.objective

    evaluation_count = 0

    feasible_evaluation_count = 0

    infeasible_evaluation_count = 0

    best_candidate = None

    def evaluate(azimuth, altitude):

        nonlocal evaluation_count
        nonlocal feasible_evaluation_count
        nonlocal infeasible_evaluation_count
        nonlocal best_candidate

        evaluation_count += 1

        if (
            not math.isfinite(azimuth)
            or not math.isfinite(altitude)
            or not -90.0 <= altitude <= 90.0
        ):

            infeasible_evaluation_count += 1

            return None

        azimuth, altitude = _normalize_angles(
            azimuth,
            altitude,
        )

        frame = create_camera_frame(
            origin=origin,
            grid_azimuth_deg=azimuth,
            altitude_deg=altitude,
        )

        # Explicitly distinguish infeasible directions
        # from unexpected numerical or input errors.

        minimum_depth = float(
            (relative_vertices @ frame.forward).min()
        )

        if minimum_depth <= DEFAULT_NEAR_PLANE:

            infeasible_evaluation_count += 1

            return None

        if minimum_disk_forward_depth(
            frame,
            disk,
        ) <= MIN_FORWARD_DEPTH:

            infeasible_evaluation_count += 1

            return None

        landmark_bounds = (
            calculate_prepared_landmark_projection_bounds(
                frame,
                prepared_geometry,
            )
        )

        celestial_bounds = (
            calculate_celestial_projection_bounds(
                frame,
                disk,
            )
        )

        framing = calculate_framing_objective(
            landmark_bounds.bounds,
            celestial_bounds.bounds,
            aspect_ratio=aspect_ratio,
            margin_ratio=margin_ratio,
        )

        candidate = _ObjectiveCandidate(
            grid_azimuth_deg=azimuth,
            altitude_deg=altitude,
            framing=framing,
        )

        feasible_evaluation_count += 1

        if (
            best_candidate is None
            or candidate.objective
            < best_candidate.objective
        ):

            best_candidate = candidate

        return candidate

    initial_angles = []

    def add_initial_angles(azimuth, altitude):

        angles = _normalize_angles(
            azimuth,
            altitude,
        )

        if angles not in initial_angles:

            initial_angles.append(angles)

    center = (
        referenced_vertices.min(axis=0) / 2.0
        + referenced_vertices.max(axis=0) / 2.0
    )

    landmark_vector = center - origin

    landmark_norm = float(
        np.linalg.norm(landmark_vector)
    )

    if (
        math.isfinite(landmark_norm)
        and landmark_norm > 1e-12
    ):

        landmark_direction = (
            landmark_vector / landmark_norm
        )

        add_initial_angles(
            *direction_to_angles(
                landmark_direction
            )
        )

        midpoint = (
            landmark_direction
            + disk.center_direction
        )

        if np.linalg.norm(midpoint) > 1e-12:

            add_initial_angles(
                *direction_to_angles(midpoint)
            )

    add_initial_angles(
        disk.azimuth_deg,
        disk.altitude_deg,
    )

    feasible_initial_candidates = []

    for azimuth, altitude in tuple(initial_angles):

        candidate = evaluate(
            azimuth,
            altitude,
        )

        if candidate is not None:

            feasible_initial_candidates.append(
                candidate
            )

    # Generate additional initial directions from
    # the combined projection center of feasible seeds.

    for candidate in tuple(
        feasible_initial_candidates
    ):

        frame = create_camera_frame(
            origin=origin,
            grid_azimuth_deg=(
                candidate.grid_azimuth_deg
            ),
            altitude_deg=(
                candidate.altitude_deg
            ),
        )

        image_center = np.array(
            [
                candidate.framing
                .combined_bounds.center
            ],
            dtype=np.float64,
        )

        direction = unproject_directions(
            frame,
            image_center,
        )[0]

        angles = _normalize_angles(
            *direction_to_angles(direction)
        )

        if angles in initial_angles:

            continue

        initial_angles.append(angles)

        refined = evaluate(*angles)

        if refined is not None:

            feasible_initial_candidates.append(
                refined
            )

    if not feasible_initial_candidates:

        raise FramingUnavailableError(
            "No feasible initial camera direction found"
        )

    initial_objective = min(
        candidate.objective
        for candidate in feasible_initial_candidates
    )

    runs = []

    for initial in feasible_initial_candidates:

        reference_azimuth = (
            initial.grid_azimuth_deg
        )

        reference_altitude = (
            initial.altitude_deg
        )

        def objective(parameters):

            azimuth = (
                reference_azimuth
                + float(parameters[0])
            )

            altitude = (
                reference_altitude
                + float(parameters[1])
            )

            candidate = evaluate(
                azimuth,
                altitude,
            )

            if candidate is None:

                return math.inf

            return candidate.objective

        bounds = (
            (-180.0, 180.0),
            (
                -90.0 - reference_altitude,
                90.0 - reference_altitude,
            ),
        )

        if method == "Nelder-Mead":

            # Explicit simplex prevents tiny steps
            # when the initial offsets are zero.

            altitude_step = (
                1.0
                if reference_altitude <= 89.0
                else -1.0
            )

            options = {
                "maxiter": int(max_iterations),
                "xatol": angle_tolerance,
                "fatol": objective_tolerance,
                "initial_simplex": np.array([
                    [0.0, 0.0],
                    [1.0, 0.0],
                    [0.0, altitude_step],
                ]),
            }

        else:

            options = {
                "maxiter": int(max_iterations),
                "xtol": angle_tolerance,
                "ftol": objective_tolerance,
            }

        result = minimize(
            objective,
            x0=np.zeros(2, dtype=np.float64),
            method=method,
            bounds=bounds,
            options=options,
        )

        final = None

        if np.isfinite(result.x).all():

            final = evaluate(
                reference_azimuth
                + float(result.x[0]),
                reference_altitude
                + float(result.x[1]),
            )

        runs.append(
            OptimizationRun(
                initial_grid_azimuth_deg=(
                    initial.grid_azimuth_deg
                ),
                initial_altitude_deg=(
                    initial.altitude_deg
                ),
                initial_objective=(
                    initial.objective
                ),
                final_grid_azimuth_deg=(
                    final.grid_azimuth_deg
                    if final is not None
                    else None
                ),
                final_altitude_deg=(
                    final.altitude_deg
                    if final is not None
                    else None
                ),
                final_objective=(
                    final.objective
                    if final is not None
                    else None
                ),
                success=bool(
                    result.success
                    and final is not None
                ),
                iterations=int(result.nit),
                function_evaluations=int(
                    result.nfev
                ),
                message=str(result.message),
            )
        )

    # Preserve the best feasible direction evaluated,
    # even if an optimizer reports non-convergence.

    selected = best_candidate

    if selected is None:

        raise FramingUnavailableError(
            "No feasible camera direction found"
        )

    verified = evaluate(
        selected.grid_azimuth_deg,
        selected.altitude_deg,
    )

    if verified is None:

        raise ArithmeticError(
            "Final framing verification failed"
        )

    if verified.framing != selected.framing:

        raise ArithmeticError(
            "Final framing is not reproducible"
        )

    if verified.objective > initial_objective:

        raise ArithmeticError(
            "Optimized framing degraded"
        )

    frame = create_camera_frame(
        origin=origin,
        grid_azimuth_deg=(
            verified.grid_azimuth_deg
        ),
        altitude_deg=(
            verified.altitude_deg
        ),
    )

    # Independently verify the final result using
    # the original, non-prepared projection calculation.

    reference_landmark_bounds = (
        calculate_landmark_projection_bounds(
            frame,
            vertices,
            faces,
        )
    )

    reference_celestial_bounds = (
        calculate_celestial_projection_bounds(
            frame,
            disk,
        )
    )

    reference_framing = calculate_framing(
        reference_landmark_bounds.bounds,
        reference_celestial_bounds.bounds,
        aspect_ratio=aspect_ratio,
        margin_ratio=margin_ratio,
    )

    # Generate detailed framing only for the
    # selected final camera direction.

    final_landmark_bounds = (
        calculate_prepared_landmark_projection_bounds(
            frame,
            prepared_geometry,
        )
    )

    final_framing = calculate_framing(
        final_landmark_bounds.bounds,
        reference_celestial_bounds.bounds,
        aspect_ratio=aspect_ratio,
        margin_ratio=margin_ratio,
    )

    if final_framing != reference_framing:

        raise ArithmeticError(
            "Prepared and reference framing results differ"
        )

    for name in (
        "combined_bounds",
        "minimum_horizontal_half_extent",
        "minimum_vertical_half_extent",
        "recommended_horizontal_half_extent",
        "recommended_vertical_half_extent",
    ):

        if (
            getattr(final_framing, name)
            != getattr(verified.framing, name)
        ):

            raise ArithmeticError(
                f"Objective and detailed framing differ: {name}"
            )

    if not final_framing.framing_verified:

        raise ArithmeticError(
            "Final containment verification failed"
        )

    return FramingOptimizationResult(
        frame=frame,
        framing=final_framing,
        method=method,
        initial_objective=initial_objective,
        final_objective=verified.objective,
        initial_candidate_count=len(
            initial_angles
        ),
        feasible_initial_candidate_count=len(
            feasible_initial_candidates
        ),
        evaluation_count=evaluation_count,
        feasible_evaluation_count=(
            feasible_evaluation_count
        ),
        infeasible_evaluation_count=(
            infeasible_evaluation_count
        ),
        runs=tuple(runs),
        elapsed_ms=(
            perf_counter() - started
        ) * 1000.0,
    )
