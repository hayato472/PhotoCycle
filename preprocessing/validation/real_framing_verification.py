"""Shared numerical verification for real landmark framing."""

import math

import numpy as np

from src.algorithm.composition.camera_projection import (
    project_world_points,
    project_directions,
)

from src.algorithm.composition.celestial_projection import (
    generate_boundary_directions,
)

from src.algorithm.composition.landmark_projection_bounds import (
    calculate_landmark_projection_bounds,
)

from src.algorithm.composition.celestial_projection_bounds import (
    calculate_celestial_projection_bounds,
)

from src.algorithm.composition.camera_framing import (
    calculate_framing,
)


RTOL = 1e-12
ATOL = 1e-14

QUALITY_TOLERANCE = 1e-8

BOUNDARY_COUNT = 2048

SEEDS = (42, 123, 2026)


def require(condition, message):

    if not condition:
        raise AssertionError(message)


def verify_close(actual, expected, name):

    require(
        math.isfinite(actual)
        and math.isfinite(expected),
        f"Non-finite value: {name}",
    )

    require(
        math.isclose(
            actual,
            expected,
            rel_tol=RTOL,
            abs_tol=ATOL,
        ),
        f"{name}: {actual} != {expected}",
    )


def verify_point_containment(
    points,
    horizontal_extent,
    vertical_extent,
):

    limits = np.array([
        horizontal_extent,
        vertical_extent,
    ], dtype=np.float64)

    require(
        np.isfinite(limits).all()
        and np.all(limits > 0.0),
        "Invalid framing extents",
    )

    require(
        points.ndim == 2
        and points.shape[1] == 2
        and len(points) > 0,
        "Invalid projected point shape",
    )

    require(
        np.isfinite(points).all(),
        "Non-finite projected points",
    )

    excess = np.abs(points) - limits

    tolerance = ATOL + RTOL * limits

    require(
        np.all(excess <= tolerance),
        f"Containment failure: {float(excess.max())}",
    )

    return max(
        0.0,
        float(excess.max()),
    )


def verify_framing_geometry(
    case,
    frame,
    framing,
):

    require(
        framing.framing_verified,
        "Framing is not verified",
    )

    require(
        not framing.visibility_verified,
        "Unexpected visibility verification",
    )

    require(
        np.array_equal(
            frame.origin,
            case.origin,
        ),
        "Camera origin mismatch",
    )

    verify_close(
        framing.aspect_ratio,
        case.aspect_ratio,
        "Aspect ratio",
    )

    verify_close(
        framing.margin_ratio,
        case.margin_ratio,
        "Margin ratio",
    )

    referenced = case.vertices[
        np.unique(
            case.faces.reshape(-1)
        )
    ]

    landmark_points = project_world_points(
        frame,
        referenced,
    )

    celestial_points = project_directions(
        frame,
        generate_boundary_directions(
            case.disk,
            boundary_count=BOUNDARY_COUNT,
        ),
    )

    landmark_bounds = (
        calculate_landmark_projection_bounds(
            frame,
            case.vertices,
            case.faces,
        )
    )

    celestial_bounds = (
        calculate_celestial_projection_bounds(
            frame,
            case.disk,
        )
    )

    reference_framing = calculate_framing(
        landmark_bounds.bounds,
        celestial_bounds.bounds,
        **case.options,
    )

    require(
        framing == reference_framing,
        "Detailed framing reconstruction mismatch",
    )

    results = {}

    for prefix in (
        "minimum",
        "recommended",
    ):

        horizontal = getattr(
            framing,
            f"{prefix}_horizontal_half_extent",
        )

        vertical = getattr(
            framing,
            f"{prefix}_vertical_half_extent",
        )

        horizontal_fov = getattr(
            framing,
            f"{prefix}_horizontal_fov_deg",
        )

        vertical_fov = getattr(
            framing,
            f"{prefix}_vertical_fov_deg",
        )

        verify_close(
            horizontal / vertical,
            case.aspect_ratio,
            f"{prefix} aspect ratio",
        )

        verify_close(
            horizontal_fov,
            math.degrees(
                2.0 * math.atan(horizontal)
            ),
            f"{prefix} horizontal FOV",
        )

        verify_close(
            vertical_fov,
            math.degrees(
                2.0 * math.atan(vertical)
            ),
            f"{prefix} vertical FOV",
        )

        require(
            0.0 < horizontal_fov < 180.0
            and 0.0 < vertical_fov < 180.0,
            "FOV outside valid range",
        )

        results[f"{prefix}_landmark_excess"] = (
            verify_point_containment(
                landmark_points,
                horizontal,
                vertical,
            )
        )

        results[f"{prefix}_celestial_excess"] = (
            verify_point_containment(
                celestial_points,
                horizontal,
                vertical,
            )
        )

    for axis in (
        "horizontal",
        "vertical",
    ):

        minimum = getattr(
            framing,
            f"minimum_{axis}_half_extent",
        )

        recommended = getattr(
            framing,
            f"recommended_{axis}_half_extent",
        )

        verify_close(
            recommended,
            minimum * (1.0 + case.margin_ratio),
            f"{axis} margin",
        )

    results.update({
        "referenced_vertex_count": len(referenced),
        "celestial_boundary_count": len(celestial_points),
        "framing_verified": True,
        "visibility_verified": False,
    })

    return results


def verify_local_result(case, result):

    require(
        result.method == "Nelder-Mead",
        "Unexpected optimization method",
    )

    require(
        result.framing_verified,
        "Local framing not verified",
    )

    require(
        not result.visibility_verified,
        "Unexpected visibility verification",
    )

    require(
        not result.global_optimum_verified,
        "Unexpected global optimum claim",
    )

    require(
        math.isfinite(result.initial_objective)
        and math.isfinite(result.final_objective)
        and 0.0 < result.final_objective
        <= result.initial_objective,
        "Invalid local optimization objective",
    )

    require(
        result.evaluation_count
        == result.feasible_evaluation_count
        + result.infeasible_evaluation_count,
        "Evaluation count mismatch",
    )

    require(
        result.final_objective
        == result.framing.minimum_vertical_half_extent,
        "Objective and framing mismatch",
    )

    return verify_framing_geometry(
        case,
        result.frame,
        result.framing,
    )
