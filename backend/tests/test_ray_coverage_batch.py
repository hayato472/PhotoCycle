"""Regression checks for batched coverage, without PLATEAU files."""
from types import SimpleNamespace

import numpy as np
import pytest
from shapely.geometry import LineString, box
from shapely.prepared import prep

from src.algorithm.visibility.ray_coverage import RayCoverageEvaluator


def evaluate(vectors):
    region = box(-10, -10, 10, 10).difference(box(2, -1, 3, 1))
    scene = SimpleNamespace(region=region, prepared_region=prep(region),
                            max_height=1.0, MAX_HORIZONTAL_DISTANCE_M=10.0)
    rays = np.asarray(vectors, dtype=float)
    rays /= np.linalg.norm(rays, axis=1, keepdims=True)
    return RayCoverageEvaluator.evaluate(scene, np.zeros(3), rays)


def test_mixed_order_hole_boundary_and_distance():
    rays = [[5, 0, 1], [0, 0, 1], [1, 0, 0], [-10, 0, 1],
            [0, 0, -1], [-10.01, 0, 1], [2, 0, 1], [0, 5, 1]]
    np.testing.assert_array_equal(evaluate(rays),
                                  [False, True, False, True, False, False, True, True])


@pytest.mark.parametrize('z', [-1, 0, 1])
def test_no_moving_segments(z):
    ray = [0, 0, z] if z else [0, 1, 0]
    np.testing.assert_array_equal(evaluate([ray]), [z > 0])


def test_random_segments_match_scalar_predicate():
    region = box(-10, -10, 10, 10).difference(box(2, -1, 3, 1))
    points = np.random.default_rng(42).uniform(-12, 12, (1024, 2))
    expected = [np.hypot(x, y) <= 10 and region.covers(LineString([(0, 0), (x, y)]))
                for x, y in points]
    np.testing.assert_array_equal(evaluate(np.column_stack((points, np.ones(len(points))))), expected)

def test_covered_envelope_skips_segment_construction(monkeypatch):
    from src.algorithm.visibility import ray_coverage
    region = box(-1, -1, 1, 1)
    scene = SimpleNamespace(region=region, prepared_region=prep(region), max_height=1.0, MAX_HORIZONTAL_DISTANCE_M=10.0)
    rays = np.tile([[1., 1., 1.], [-1., -1., 1.]], (32, 1))
    rays /= np.linalg.norm(rays, axis=1, keepdims=True)
    monkeypatch.setattr(ray_coverage, "linestrings", lambda _: pytest.fail("fallback"))
    actual = RayCoverageEvaluator.evaluate(scene, np.zeros(3), rays)
    np.testing.assert_array_equal(actual, np.ones(len(rays), dtype=bool))

@pytest.mark.parametrize("points", [
    np.tile([[4., 0.], [0., 4.], [-4., -4.]], (16, 1)),
    np.tile([[4., 0.], [-4., 0.]], (32, 1)),
    np.tile([[1., 1.], [-1., -1.]], (15, 1)),
])
def test_fallback_matches_scalar(monkeypatch, points):
    from src.algorithm.visibility import ray_coverage
    original = ray_coverage.linestrings
    calls = []
    def track(segments):
        calls.append(len(segments))
        return original(segments)
    monkeypatch.setattr(ray_coverage, "linestrings", track)
    region = box(-10, -10, 10, 10).difference(box(2, -1, 3, 1))
    expected = [region.covers(LineString([(0, 0), p])) for p in points]
    actual = evaluate(np.column_stack((points, np.ones(len(points)))))
    np.testing.assert_array_equal(actual, expected)
    assert calls == [len(points)]

def test_fast_path_preserves_mixed_ray_order(monkeypatch):
    from src.algorithm.visibility import ray_coverage

    points = np.random.default_rng(17).uniform(-1, 1, (64, 2))
    rays = np.column_stack((points, np.ones(len(points))))
    special = np.array([[0., 0., 1.], [20., 0., 1.], [1., 0., 0.], [1., 0., -1.]])
    rays = np.vstack((rays[:16], special, rays[16:]))
    expected = np.ones(len(rays), dtype=bool)
    expected[17:20] = False
    monkeypatch.setattr(ray_coverage, "linestrings", lambda _: pytest.fail("fallback"))
    np.testing.assert_array_equal(evaluate(rays), expected)
