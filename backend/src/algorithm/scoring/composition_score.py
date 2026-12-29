from dataclasses import dataclass

import math

from src.model.composition import (
    CompositionType,
)

from src.algorithm.composition.composition_classifier import (
    _classify_composition_with_apparent,
)

from src.algorithm.composition.prepared_landmark_geometry import (
    PreparedLandmarkGeometry,
    prepare_landmark_geometry,
)


@dataclass(frozen=True, slots=True)
class CompositionScore:

    score: float

    composition_type: CompositionType

    proximity_score: float
    size_score: float
    overlap_score: float

    opening_fill_score: float | None
    opening_clearance_score: float | None

    direction_score: float | None

    near_score: float
    partial_overlap_score: float
    opening_score: float
    partial_opening_score: float
    scenic_score: float

    dominant_score_type: str

    classification_reason: str

    warnings: tuple[str, ...]

    approximate: bool = True

    visibility_verified: bool = False
    framing_verified: bool = False

    aesthetic_calibrated: bool = False


def _clip(value):

    if not math.isfinite(value):
        raise ValueError("Non-finite score")

    return min(1.0, max(0.0, value))


def _gaussian(value, ideal, sigma):

    return math.exp(
        -0.5 * ((value - ideal) / sigma) ** 2
    )


def _log_gaussian(value, ideal, sigma):

    if not math.isfinite(value) or value < 0:
        raise ValueError("Invalid size ratio")

    if value == 0:
        return 0.0

    return _gaussian(
        math.log(value) - math.log(ideal),
        0.0,
        sigma,
    )


def _smoothstep(value, lower, upper):

    t = _clip(
        (value - lower) / (upper - lower)
    )

    return t * t * (3.0 - 2.0 * t)


def _angular_distance(first, second):

    return abs(
        (first - second + 180.0)
        % 360.0 - 180.0
    )


def calculate_proximity_score(distance):

    if not math.isfinite(distance) or distance < 0:
        raise ValueError("Invalid boundary distance")

    return _gaussian(
        distance,
        0.25,
        0.75,
    )


def calculate_size_score(diameter_ratio):

    return _log_gaussian(
        diameter_ratio,
        0.15,
        1.2,
    )


def calculate_overlap_score(overlap):

    if not 0.0 <= overlap <= 1.0:
        raise ValueError("Invalid overlap fraction")

    return (
        _gaussian(overlap, 0.15, 0.20)
        * (1.0 - overlap)
    )


def calculate_opening_fill_score(fill_ratio):

    if not 0.0 <= fill_ratio <= 1.0:
        raise ValueError("Invalid opening fill ratio")

    return _log_gaussian(
        fill_ratio,
        0.35,
        1.0,
    )


def calculate_opening_clearance_score(clearance):

    if not math.isfinite(clearance) or clearance < 0:
        raise ValueError("Invalid opening clearance")

    return -math.expm1(
        -clearance / 0.15
    )


def calculate_direction_score(
    direction_deg,
    direction_spread_deg,
    ambiguous,
):

    if ambiguous or direction_deg is None:
        return None

    distance = min(
        _angular_distance(direction_deg, target)
        for target in (0.0, 90.0, 180.0)
    )

    # Penalize directional uncertainty.
    distance += (
        direction_spread_deg or 0.0
    ) / 2.0

    return _gaussian(
        distance,
        0.0,
        35.0,
    )



from src.algorithm.scoring.opening_score import (
    calculate_opening_score,
)


SCORING_VERSION = "2.0"

DISTANCE_IDEAL = 0.25
DISTANCE_SIGMA = 2.5


def calculate_composition_score(
    landmark,
    celestial,
    *,
    prepared: PreparedLandmarkGeometry | None = None,
) -> CompositionScore:

    if prepared is None:

        prepared = prepare_landmark_geometry(
            landmark
        )

    elif prepared.geometry is not landmark.geometry:

        raise ValueError(
            "Prepared geometry does not match landmark"
        )

    classification, apparent = (
        _classify_composition_with_apparent(
            landmark,
            celestial,
            prepared=prepared,
        )
    )

    overlap = classification.overlap_fraction
    opening = classification.opening_fraction
    outside = classification.outside_fraction

    distance = (
        classification.normalized_boundary_distance
    )

    proximity = _gaussian(
        distance,
        DISTANCE_IDEAL,
        DISTANCE_SIGMA,
    )

    size = calculate_size_score(
        apparent.equivalent_diameter_ratio
    )

    size_factor = math.sqrt(size)

    overlap_quality = _gaussian(
        overlap,
        0.15,
        0.20,
    )

    # Diagnostic only.
    # Direction uncertainty must not reduce
    # the final composition score.

    direction = calculate_direction_score(
        classification.direction_deg,
        classification.direction_spread_deg,
        classification.direction_ambiguous,
    )

    opening_result = calculate_opening_score(
        landmark,
        celestial,
        prepared=prepared,
    )

    if not math.isclose(
        opening,
        opening_result.opening_fraction,
        rel_tol=0.0,
        abs_tol=1e-9,
    ):

        raise ValueError(
            "Inconsistent opening evaluation"
        )

    # Smooth transition between separated
    # and partially overlapping compositions.

    overlap_membership = _smoothstep(
        overlap,
        0.0,
        0.15,
    )

    external_quality = (
        (1.0 - overlap_membership)
        * proximity
        + overlap_membership
        * overlap_quality
    )

    # Each visible region contributes once.

    external_score = (
        size_factor
        * outside
        * external_quality
    )

    opening_total = (
        size_factor
        * opening_result.score
    )

    # Near/scenic membership is diagnostic.
    # Their sum preserves the external score.

    scenic_membership = _smoothstep(
        distance,
        1.5,
        2.5,
    )

    near_membership = (
        1.0 - scenic_membership
    )

    non_overlap_score = (
        size_factor
        * outside
        * (1.0 - overlap_membership)
        * proximity
    )

    near_score = (
        non_overlap_score
        * near_membership
    )

    scenic_score = (
        non_overlap_score
        * scenic_membership
    )

    partial_overlap_score = (
        size_factor
        * outside
        * overlap_membership
        * overlap_quality
    )

    # Continuous decomposition of the common
    # opening score. No hard containment gate.

    complete_membership = _smoothstep(
        opening,
        0.90,
        1.0,
    )

    opening_score = (
        opening_total
        * complete_membership
    )

    partial_opening_score = (
        opening_total
        * (1.0 - complete_membership)
    )

    scores = {
        "near": _clip(near_score),

        "partial_overlap": _clip(
            partial_overlap_score
        ),

        "opening": _clip(opening_score),

        "partial_opening": _clip(
            partial_opening_score
        ),

        "scenic": _clip(scenic_score),
    }

    score = _clip(
        external_score
        + opening_total
    )

    if not math.isclose(
        score,
        math.fsum(scores.values()),
        rel_tol=0.0,
        abs_tol=1e-9,
    ):

        raise ValueError(
            "Inconsistent score decomposition"
        )

    dominant = max(
        scores,
        key=scores.get,
    )

    if (
        classification.composition_type
        == CompositionType.OCCULTED
    ):

        if score > 1e-9:

            raise ValueError(
                "Inconsistent occultation score"
            )

        score = 0.0
        dominant = "occulted"

    return CompositionScore(
        score=score,

        composition_type=(
            classification.composition_type
        ),

        proximity_score=proximity,

        size_score=size,

        overlap_score=overlap_quality,

        opening_fill_score=(
            opening_result.fill_score
        ),

        opening_clearance_score=(
            opening_result.clearance_score
        ),

        direction_score=direction,

        near_score=scores["near"],

        partial_overlap_score=(
            scores["partial_overlap"]
        ),

        opening_score=scores["opening"],

        partial_opening_score=(
            scores["partial_opening"]
        ),

        scenic_score=scores["scenic"],

        dominant_score_type=dominant,

        classification_reason=(
            classification.classification_reason
        ),

        warnings=classification.warnings,
    )
