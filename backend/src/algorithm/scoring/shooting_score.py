
from dataclasses import dataclass

import math


@dataclass(frozen=True, slots=True)
class ScoreWeights:

    composition: float = 0.35
    celestial_visibility: float = 0.25
    landmark_visibility: float = 0.20
    weather: float = 0.15
    location: float = 0.05


@dataclass(frozen=True, slots=True)
class ShootingScore:

    total_score: float

    composition_score: float
    celestial_visibility: float
    landmark_visibility: float | None
    weather_score: float | None
    location_score: float

    eligible: bool
    rejection_reasons: tuple[str, ...]

    weather_available: bool
    approximate: bool = True


def _validate_fraction(value, name):

    if isinstance(value, bool):
        raise ValueError(f"Invalid {name}")

    value = float(value)

    if (
        not math.isfinite(value)
        or not 0.0 <= value <= 1.0
    ):
        raise ValueError(f"Invalid {name}")

    return value


def calculate_shooting_score(
    composition_score: float,
    celestial_visibility: float,
    landmark_visibility: float | None,
    weather_score: float | None,
    location_score: float,
    unknown_fraction: float = 0.0,
    weights: ScoreWeights = ScoreWeights(),
) -> ShootingScore:

    composition_score = _validate_fraction(
        composition_score,
        "composition_score",
    )

    celestial_visibility = _validate_fraction(
        celestial_visibility,
        "celestial_visibility",
    )

    location_score = _validate_fraction(
        location_score,
        "location_score",
    )

    unknown_fraction = _validate_fraction(
        unknown_fraction,
        "unknown_fraction",
    )

    if landmark_visibility is not None:

        landmark_visibility = _validate_fraction(
            landmark_visibility,
            "landmark_visibility",
        )

    if weather_score is not None:

        weather_score = _validate_fraction(
            weather_score,
            "weather_score",
        )

    weight_values = (
        weights.composition,
        weights.celestial_visibility,
        weights.landmark_visibility,
        weights.weather,
        weights.location,
    )

    for value in weight_values:
        _validate_fraction(value, "weight")

    if not math.isclose(
        sum(weight_values),
        1.0,
        abs_tol=1e-9,
    ):
        raise ValueError("Weights must sum to 1")

    if celestial_visibility + unknown_fraction > 1.0 + 1e-9:
        raise ValueError("Invalid visibility fractions")

    reasons = []

    if composition_score < 0.10:
        reasons.append("poor_composition")

    if celestial_visibility < 0.50:
        reasons.append("celestial_body_obstructed")

    if landmark_visibility is None:
        reasons.append("landmark_visibility_unknown")

    elif landmark_visibility < 0.30:
        reasons.append("landmark_obstructed")

    if unknown_fraction > 0:
        reasons.append("unknown_celestial_visibility")

    eligible = not reasons

    score = 100.0 * (
        weights.composition * composition_score
        + weights.celestial_visibility
        * celestial_visibility
        + weights.landmark_visibility
        * (landmark_visibility or 0.0)
        + weights.weather * (weather_score or 0.0)
        + weights.location * location_score
    )

    if not eligible:
        score = 0.0

    return ShootingScore(
        total_score=round(score, 4),
        composition_score=composition_score,
        celestial_visibility=celestial_visibility,
        landmark_visibility=landmark_visibility,
        weather_score=weather_score,
        location_score=location_score,
        eligible=eligible,
        rejection_reasons=tuple(reasons),
        weather_available=weather_score is not None,
    )


LOCATION_SCORES = {
    "viewpoint": 1.00,
    "park": 0.95,
    "square": 0.95,
    "pedestrian_area": 0.85,
    "public_space": 0.85,
    "garden": 0.80,
    "recreation_ground": 0.80,
    "footway": 0.60,
}


def calculate_location_score(category) -> float:

    value = getattr(category, "value", category)

    if value not in LOCATION_SCORES:
        raise ValueError(
            f"Unknown candidate category: {value}"
        )

    return LOCATION_SCORES[value]
