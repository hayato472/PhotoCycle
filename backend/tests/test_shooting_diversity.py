import pytest
from src.service.shooting_diversity import rerank, similarity

def row(cid, score=80.0, x=0.0, landmark="L", heading=0.0, kind="edge"):
    return {"candidate": {"candidate_id": cid, "projected_east_m": x, "projected_north_m": 0.0}, "landmark": {"landmark_id": landmark}, "composition": {"camera_grid_azimuth_deg": heading, "composition_type": kind}, "score": {"total_score": score}, "distance_m": x}

def test_empty_single_and_limit():
    a = row("a")
    assert rerank([], 5) == []
    assert rerank([a], 5) == [a]
    assert rerank([a], 0) == []

def test_similarity_wrap_and_features():
    a = row("a", heading=359)
    assert similarity(a, row("b", heading=1), 50) == pytest.approx(1 - 2 / 90)
    assert similarity(a, row("b", x=100), 50) < similarity(a, row("c"), 50)
    assert similarity(a, row("b", landmark="other"), 50) < similarity(a, row("c"), 50)
    assert similarity(a, row("b", kind="other"), 50) < similarity(a, row("c"), 50)

def test_composition_and_quality_are_preserved():
    a = row("a", score=90)
    duplicate = row("b", score=89.9)
    alternative = row("c", score=89.8, heading=90)
    assert rerank([duplicate, alternative, a], 2) == [a, alternative]
    assert alternative["score"]["total_score"] == 89.8
    assert rerank([a, row("z", score=70, x=500)], 1) == [a]

def test_deterministic_ties():
    rows = [row("b"), row("a"), row("c", x=200)]
    assert rerank(rows, 3) == rerank(list(reversed(rows)), 3)
    assert rerank(rows, 3)[0]["candidate"]["candidate_id"] == "a"

@pytest.mark.parametrize("kwargs", [{"limit": -1}, {"limit": True}, {"limit": 1, "quality_weight": float("nan")}, {"limit": 1, "quality_weight": 1.1}, {"limit": 1, "scale_m": 0}])
def test_invalid_parameters(kwargs):
    with pytest.raises(ValueError):
        rerank([], **kwargs)


def test_default_selection_balances_quality_and_local_separation():
    first = row("a", 90)
    near = row("b", 89, x=10)
    far = row("c", 84, x=200)
    pool = [near, far, first]
    assert rerank(pool, 2) == [first, far]
    assert rerank(pool, 2, quality_weight=.95, scale_m=50) == [first, near]
    assert rerank(pool, 2, quality_weight=1) == [first, near]
    # A shorter scale avoids unnecessarily displacing a strong candidate at 50 m.
    middle = row("d", 87, x=50)
    assert rerank([first, middle, far], 2) == [first, middle]
    assert rerank([first, middle, far], 2, quality_weight=.9, scale_m=50) == [first, far]
