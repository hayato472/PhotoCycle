"""Analytic profiles, independent of Yokohama files."""


import numpy as np
import pytest
from pyproj import Transformer

from src.algorithm.visibility.terrain_occlusion import apply_terrain
from src.model.celestial_visibility import DiskRayStatus as Ray


class Profile:
    is_loaded = True

    def __init__(self, peak, gap):
        self.peak = peak
        self.gap = gap
        self.calls = 0

    def terrain_bounds(self, lat, lon):
        self.calls += 1
        grid = Transformer.from_crs(4326, 6677, always_xy=True)
        x, y = grid.transform(lon, lat)
        x0, y0 = grid.transform(139.63, 35.45)
        d = np.hypot(x-x0, y-y0)
        assert d.min() == pytest.approx(5, abs=0.001)
        assert d.max() == pytest.approx(1000, abs=0.001)
        heights = np.where(np.isclose(x-x0, 100), self.peak, 0.0)
        if self.gap:
            heights[d > 900] = np.nan
        return heights, heights.copy()


@pytest.mark.parametrize('gap', [False, True])
@pytest.mark.parametrize('peak', [19., 20., 21.])
def test_east_ridge_and_missing_data(gap, peak):
    # Orthometric observer at 10 m. East ray reaches 20 m at 100 m.
    source = np.array([1, 1, 0, 2, 3], dtype=np.uint8)
    source.setflags(write=False)
    rays = np.array([[1, 0, .1], [0, 1, .1], [1, 0, .1], [0, 1, .1], [0, 1, -.1]])
    repo = Profile(peak, gap)
    actual = apply_terrain(source, rays, repo, 35.45, 139.63, 10.)
    clear = Ray.UNKNOWN if gap else Ray.CLEAR_IN_MODEL
    expected = [Ray.BLOCKED if peak >= 20 else clear, clear,
                Ray.BLOCKED if peak >= 20 else Ray.UNKNOWN, Ray.BLOCKED, Ray.BELOW_HORIZON]
    np.testing.assert_array_equal(actual, expected)
    assert repo.calls == 1


def test_no_queries_for_already_blocked_or_below_horizon():
    statuses = np.array([2, 3], dtype=np.uint8)
    repo = Profile(100, True)
    actual = apply_terrain(statuses, np.zeros((2, 3)), repo, 35.45, 139.63, 10.)
    np.testing.assert_array_equal(actual, statuses)
    assert repo.calls == 0


@pytest.mark.parametrize('low, high, expected', [
    (18, 19, Ray.CLEAR_IN_MODEL), (19, 20, Ray.UNKNOWN),
    (19, 21, Ray.UNKNOWN), (20, 21, Ray.BLOCKED),
    (np.nan, np.nan, Ray.UNKNOWN),
])
def test_terrain_envelope(low, high, expected):
    class DEM:
        def terrain_bounds(self, lat, lon):
            lower = np.zeros_like(lat)
            upper = np.zeros_like(lat)
            lower[19], upper[19] = low, high
            return lower, upper

    result = apply_terrain(np.array([1], dtype=np.uint8), np.array([[1., 0., .1]]),
                           DEM(), 35.45, 139.63, 10.)
    assert result[0] == expected


def test_mixed_cells_keep_original_elevation_contract():
    from rasterio.transform import from_origin
    from src.repository.dem_repository import DEMRepository

    repo = DEMRepository('dem', 'source', 'metadata')
    repo._loaded = True
    repo._width = repo._height = 2
    repo._transform = from_origin(-1, 1, 1, 1)
    repo._heights = np.array([[11., 12.], [30., 9.]])
    repo._codes = np.array([[1, 1], [4, 4]])
    lat = lon = np.zeros(2)
    lower, upper = repo.terrain_bounds(lat, lon)
    np.testing.assert_array_equal(lower, [9., 9.])
    np.testing.assert_array_equal(upper, [30., 30.])
    assert repo.get_elevations(lat, lon)[0].status.value == 'mixed_source'
    repo._codes[0, 0] = 0
    assert np.isnan(repo.terrain_bounds(lat, lon)).all()
    assert np.isnan(repo.terrain_bounds([35., 35.], [139., 139.])).all()
