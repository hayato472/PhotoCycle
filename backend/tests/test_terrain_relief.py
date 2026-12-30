import hashlib

import numpy as np
import pytest
from rasterio.transform import from_origin

from src.repository.dem_repository import DEMRepository


@pytest.fixture
def dem(tmp_path):
    src = tmp_path / 'source'
    src.write_bytes(b'test')
    repo = DEMRepository(tmp_path / 'dem', src, tmp_path / 'metadata')
    repo._loaded = True
    repo._width = repo._height = 2
    repo._transform = from_origin(-1, 1, 1, 1)
    repo._heights = np.array([[-9999., 8.], [12., -9999.]])
    repo._codes = np.array([[0, 1], [4, 0]])
    return repo


def write(repo, **changes):
    src = repo.source_path
    path = src.with_name('yokohama_relief_bounds.npz')
    fields = dict(source=hashlib.sha256(src.read_bytes()).hexdigest(),
                  row=[0, 1], col=[0, 1], low=[3., 10.], high=[4., 11.])
    np.savez(path, **(fields | changes))
    return hashlib.sha256(path.read_bytes()).hexdigest()


def test_relief(dem):
    coords = ([0., 0.], [0., 0.])
    assert np.isnan(dem.terrain_bounds(*coords)).all()
    dem.load_relief(write(dem))
    lo, hi = dem.terrain_bounds(*coords)
    np.testing.assert_array_equal(lo, [3., 3.])
    np.testing.assert_array_equal(hi, [12., 12.])
    assert dem.get_elevations(*coords)[0].status.value == 'no_data'
    assert np.isnan(dem.terrain_bounds([35.], [139.])).all()


def test_partial_unknown(dem):
    dem.load_relief(write(dem, row=[0], col=[0], low=[1.], high=[2.]))
    assert np.isnan(dem.terrain_bounds([0.], [0.])).all()


@pytest.mark.parametrize('change', [
    dict(source='wrong'), dict(row=[0, 2]), dict(col=[0, -1]),
    dict(low=[np.nan, 0.]), dict(high=[4., 1.]), dict(row=[1, 0]),
    dict(row=[0, 0], col=[0, 0]), dict(low=[1.]),
])
def test_invalid(dem, change):
    with pytest.raises(ValueError):
        dem.load_relief(write(dem, **change))
    assert dem._relief is None


def test_checksum(dem):
    write(dem)
    with pytest.raises(ValueError, match='checksum'):
        dem.load_relief('wrong')
