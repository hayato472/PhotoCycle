"""Explain only the rows that survived routing and the arrival deadline."""
from math import dist, isfinite
from statistics import median

from src.dto.shooting_plan_dto import PlanItem, PlanReason


def _finite(value):
    return isinstance(value, (int, float)) and not isinstance(value, bool) and isfinite(value)


def _position(candidate):
    point = candidate.get("projected_east_m"), candidate.get("projected_north_m")
    return point if all(map(_finite, point)) else None


def _kind(row):
    value = (row.get("composition") or {}).get("composition_type")
    return value if value and value not in ("unknown", "unclassified") else None


def explain_plan(items: list[PlanItem]) -> None:
    """Attach evidence without changing the shooting data, scores, routes or order."""
    positions = []
    kinds = []
    locations = []
    durations = {}
    for item in items:
        candidate = item.shooting["candidate"]
        location = (candidate["latitude"], candidate["longitude"])
        locations.append(location)
        durations[location] = item.route.estimated_duration_seconds
        positions.append(_position(candidate))
        kinds.append(_kind(item.shooting))

    for i, item in enumerate(items):
        row = item.shooting
        score = row["score"]
        visibility = row.get("celestial_visibility") or {}
        reasons = []
        for code, value, threshold in (
            ("high_photo_score", score.get("total_score"), 80),
            ("high_celestial_visibility", visibility.get("visible_fraction"), .9),
            ("strong_composition", score.get("composition_score"), .8),
            ("ample_slack", item.slack_seconds, 900),
        ):
            if _finite(value) and value >= threshold:
                reasons.append(PlanReason(code=code, value=value, reference=threshold))

        # A location with multiple landmarks must not bias the travel comparison.
        others = [t for key, t in durations.items() if key != locations[i]]
        if others:
            duration = durations[locations[i]]
            reference = median(others)
            if duration < reference:
                reasons.append(PlanReason(code="shorter_travel", value=duration,
                                          reference=reference, compared_count=len(others)))

        count = len(items) - 1
        if count and all(kinds) and kinds.count(kinds[i]) == 1:
            reasons.append(PlanReason(code="unique_composition", value=1,
                                      reference=1, compared_count=count))
        if count and None not in positions:
            nearest = min(dist(positions[i], p) for j, p in enumerate(positions) if i != j)
            if isfinite(nearest) and nearest >= 50:
                reasons.append(PlanReason(code="separate_location", value=nearest,
                                          reference=50, compared_count=count))
        item.recommendation_reasons = reasons
