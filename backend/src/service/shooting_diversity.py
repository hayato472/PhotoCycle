"""Deterministic diversity selection over already eligible shooting results."""

from math import exp, hypot, isfinite

def similarity(a, b, scale_m):
    pa, pb = a["candidate"], b["candidate"]
    distance = hypot(pa["projected_east_m"] - pb["projected_east_m"], pa["projected_north_m"] - pb["projected_north_m"])
    value = exp(-distance / scale_m)
    if a["landmark"]["landmark_id"] != b["landmark"]["landmark_id"]:
        value *= 0.5
    ca, cb = a["composition"], b["composition"]
    ha, hb = ca.get("camera_grid_azimuth_deg"), cb.get("camera_grid_azimuth_deg")
    if ha is not None and hb is not None:
        angle = abs((ha - hb + 180) % 360 - 180)
        value *= max(0.0, 1.0 - angle / 90.0)
    if ca.get("composition_type") != cb.get("composition_type"):
        value *= 0.5
    return value

def rerank(results, limit, *, quality_weight=0.95, scale_m=50.0):
    """Select up to limit rows; photo scores are never changed."""
    if not isinstance(limit, int) or isinstance(limit, bool) or limit < 0:
        raise ValueError("limit must be a non-negative integer")
    if not isfinite(quality_weight) or not 0 <= quality_weight <= 1:
        raise ValueError("quality_weight must be between 0 and 1")
    if not isfinite(scale_m) or scale_m <= 0:
        raise ValueError("scale_m must be positive and finite")
    ordered = sorted(results, key=lambda r: (-r["score"]["total_score"], r["distance_m"], r["candidate"]["candidate_id"], r["landmark"]["landmark_id"]))
    active = list(range(len(ordered)))
    max_sim = [0.0] * len(ordered)
    selected = []
    while active and len(selected) < limit:
        best = max(active, key=lambda i: (quality_weight * ordered[i]["score"]["total_score"] / 100.0 - (1.0 - quality_weight) * max_sim[i], -i))
        active.remove(best)
        selected.append(ordered[best])
        for i in active:
            max_sim[i] = max(max_sim[i], similarity(ordered[i], ordered[best], scale_m))
    return selected
