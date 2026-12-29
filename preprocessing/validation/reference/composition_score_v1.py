from dataclasses import dataclass

import math

from src.model.composition import (
    CompositionType,
)

from src.algorithm.composition.composition_classifier import (
    classify_composition,
)

from src.algorithm.composition.apparent_geometry import (
    calculate_apparent_geometry,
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


def calculate_composition_score(
    landmark,
    celestial,
) -> CompositionScore:

    classification = classify_composition(
        landmark,
        celestial,
    )

    apparent = calculate_apparent_geometry(
        landmark,
        celestial,
    )

    overlap = classification.overlap_fraction
    opening = classification.opening_fraction
    outside = classification.outside_fraction

    distance = (
        classification.normalized_boundary_distance
    )

    # Individual geometric scores.

    proximity = calculate_proximity_score(
        distance
    )

    size = calculate_size_score(
        apparent.equivalent_diameter_ratio
    )

    overlap_score = calculate_overlap_score(
        overlap
    )

    direction = calculate_direction_score(
        classification.direction_deg,
        classification.direction_spread_deg,
        classification.direction_ambiguous,
    )

    fill = None
    clearance = None

    if apparent.opening_fill_ratio is not None:

        fill = calculate_opening_fill_score(
            apparent.opening_fill_ratio
        )

    if (
        apparent.normalized_opening_clearance
        is not None
    ):

        clearance = (
            calculate_opening_clearance_score(
                apparent.normalized_opening_clearance
            )
        )

    # Continuous suitability factors.

    near_membership = (
        1.0 - _smoothstep(
            distance,
            1.5,
            2.5,
        )
    )

    scenic_membership = _smoothstep(
        distance,
        1.5,
        2.5,
    )

    overlap_membership = _smoothstep(
        overlap,
        0.0,
        0.05,
    )

    opening_membership = _smoothstep(
        opening,
        0.0,
        0.10,
    )

    # 1. Near-contour composition.

    near_score = (
        0.55 * proximity
        + 0.30 * size
        + 0.15 * (
            direction
            if direction is not None
            else 0.0
        )
    )

    near_score *= (
        near_membership
        * outside
    )

    # 2. Partial overlap composition.

    partial_overlap_score = (
        0.70 * overlap_score
        + 0.30 * size
    )

    partial_overlap_score *= (
        overlap_membership
        * (1.0 - overlap)
        * (1.0 - opening)
    )

    # 3. Complete opening composition.

    opening_score = 0.0

    if (
        apparent.fully_inside_opening
        and fill is not None
        and clearance is not None
    ):

        opening_fit = (
            0.60 * fill
            + 0.40 * clearance
        )

        opening_score = (
            0.80 * opening_fit
            + 0.20 * size
        )

    # 4. Partial opening composition.

    partial_opening_score = (
        0.60 * opening
        + 0.20 * overlap_score
        + 0.20 * size
    )

    partial_opening_score *= (
        opening_membership
        * (1.0 - overlap)
    )

    # 5. Scenic composition.

    scenic_proximity = _gaussian(
        distance,
        3.0,
        2.0,
    )

    scenic_score = (
        0.60 * scenic_proximity
        + 0.40 * size
    )

    scenic_score *= (
        scenic_membership
        * outside
    )

    # Avoid abrupt score changes when the disk
    # crosses the boundary of an opening.
    #
    # A fully contained disk may also be scored
    # by the partial-opening baseline.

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

    dominant = max(
        scores,
        key=scores.get,
    )

    score = scores[dominant]

    if (
        classification.composition_type
        == CompositionType.OCCULTED
    ):

        score = 0.0
        dominant = "occulted"

    return CompositionScore(
        score=_clip(score),

        composition_type=(
            classification.composition_type
        ),

        proximity_score=proximity,
        size_score=size,
        overlap_score=overlap_score,

        opening_fill_score=fill,

        opening_clearance_score=clearance,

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