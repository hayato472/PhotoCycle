"""Numerical and missing-evidence boundaries of plan explanations."""
from types import SimpleNamespace

from src.service.plan_reasons import explain_plan


def item(x, seconds, kind="side"):
    shooting = {
        "candidate": dict(latitude=35, longitude=139 + x / 90000,
                          projected_east_m=x, projected_north_m=0),
        "score": {"total_score": 79.99, "composition_score": .799},
        "composition": {"composition_type": kind},
        "celestial_visibility": {"visible_fraction": .899},
    }
    return SimpleNamespace(shooting=shooting, slack_seconds=899.99,
                           route=SimpleNamespace(estimated_duration_seconds=seconds))


def by_code(item):
    return {r.code: r for r in item.recommendation_reasons}


def test_distances_and_travel_comparisons_are_based_on_peers():
    one, two, three = item(0, 100, "top"), item(50, 200), item(200, 400)
    duplicate = item(200, 400)
    one.slack_seconds = 900
    explain_plan([one, two, three, duplicate])
    why = by_code(one)
    assert set(why) == {"shorter_travel", "ample_slack", "separate_location", "unique_composition"}
    assert why["shorter_travel"].value == 100
    assert why["shorter_travel"].reference == 300
    assert why["shorter_travel"].compared_count == 2
    assert why["separate_location"].value == 50
    assert why["unique_composition"].compared_count == 3
    assert not by_code(three) and not by_code(duplicate)


def test_no_comparison_on_ties_missing_or_unclassified_data():
    one, two = item(0, 120), item(49.99, 120)
    explain_plan([one, two])
    assert not by_code(one) and not by_code(two)
    for kind in (None, "unclassified", "unknown"):
        other = item(100, 120, kind)
        other.shooting["candidate"].pop("projected_east_m")
        explain_plan([one, other])
        assert not by_code(one) and not by_code(other)


def test_absent_evidence_never_becomes_a_reason():
    row = item(0, 50)
    row.shooting.pop("celestial_visibility")
    row.shooting["score"].update(total_score=float("inf"), composition_score=float("nan"))
    explain_plan([row])
    assert not by_code(row)
