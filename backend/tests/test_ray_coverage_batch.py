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
