"""Build API-safe results from verified camera framing."""

from dataclasses import asdict

from src.algorithm.composition.framed_composition import (
    evaluate_framed_composition,
)

from src.algorithm.composition.composition_evaluator import (
    CompositionUnavailableError,
)

from src.algorithm.composition.framing_verification import (
    FramingConsistencyError,
)

from src.algorithm.optimization.framing_optimizer import (
    FramingUnavailableError,
)

from src.algorithm.visibility.celestial_disk import (
    CelestialDisk,
)


def build_shooting_framing(
    *,
    origin,
    landmark,
    grid_azimuth_deg,
    altitude_deg,
    angular_diameter_deg,
    meridian_convergence_deg,
    aspect_ratio=4.0 / 3.0,
    margin_ratio=0.10,
):
    """Evaluate framing without modifying search ranking."""

    disk = CelestialDisk(
        azimuth_deg=grid_azimuth_deg,
        altitude_deg=altitude_deg,
        angular_diameter_deg=angular_diameter_deg,
    )

    try:
        result = evaluate_framed_composition(
            observer=origin,
            landmark=landmark,
            disk=disk,
            aspect_ratio=aspect_ratio,
            margin_ratio=margin_ratio,
        )

    except (
        CompositionUnavailableError,
        FramingUnavailableError,
    ):
        return {
            "status": "unavailable",
            "reason": "framing_unavailable",
            "framing_verified": False,
        }

    except FramingConsistencyError:
        return {
            "status": "unavailable",
            "reason": "framing_verification_failed",
            "framing_verified": False,
        }

    if not result.framing_verified:
        return {
            "status": "unavailable",
            "reason": "framing_verification_failed",
            "framing_verified": False,
        }

    optimization = result.framing_optimization
    framing = optimization.framing

    grid_azimuth = float(
        optimization.camera_grid_azimuth_deg
    )

    true_azimuth = (
        grid_azimuth + meridian_convergence_deg
    ) % 360.0

    return {
        "status": "available",
        "landmark_id": result.landmark_id,

        "camera": {
            "grid_azimuth_deg": grid_azimuth,
            "azimuth_deg": float(true_azimuth),
            "azimuth_reference": "true_north",
            "altitude_deg": float(
                optimization.camera_altitude_deg
            ),
        },

        "field_of_view": {
            "aspect_ratio": framing.aspect_ratio,
            "margin_ratio": framing.margin_ratio,

            "minimum_horizontal_fov_deg": (
                framing.minimum_horizontal_fov_deg
            ),
            "minimum_vertical_fov_deg": (
                framing.minimum_vertical_fov_deg
            ),
            "recommended_horizontal_fov_deg": (
                framing.recommended_horizontal_fov_deg
            ),
            "recommended_vertical_fov_deg": (
                framing.recommended_vertical_fov_deg
            ),
        },

        "image_bounds": {
            "coordinate_system": "normalized_top_left",
            "landmark": asdict(
                framing.landmark_image_bounds
            ),
            "celestial": asdict(
                framing.celestial_image_bounds
            ),
        },

        "composition": {
            "ranking_score": float(
                result.ranking_score
            ),
            "framed_score": float(
                result.framed_score
            ),
            "score_difference": float(
                result.score_difference
            ),
            "composition_type_changed": (
                result.composition_type_changed
            ),
        },

        "optimization": {
            "method": optimization.method,
            "evaluation_count": (
                optimization.evaluation_count
            ),
            "improvement_fraction": float(
                optimization.improvement_fraction
            ),
        },

        "framing_verified": result.framing_verified,
        "visibility_verified": result.visibility_verified,
        "global_optimum_verified": (
            result.global_optimum_verified
        ),
        "approximate": result.approximate,
        "elapsed_ms": round(result.elapsed_ms, 3),
    }