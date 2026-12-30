from types import SimpleNamespace

import numpy as np
from pyproj import Transformer
import pytest
from rasterio.transform import from_origin
import shapely as sh

from preprocessing.validation.audit_coastal_gaps import GRID, classify, harbor, missing_pixels


def way(*points):
    return {"tags": {"natural": "coastline"},
            "geometry": [dict(lon=x, lat=y) for x, y in points]}


coast = way((139.64, 35.42), (139.64, 35.49))


def test_island():
    island = way((139.65, 35.45), (139.655, 35.45), (139.655, 35.46),
                 (139.65, 35.46), (139.65, 35.45))
    sea = harbor({"elements": [coast, island]})
    assert not sea.contains(sh.Point(GRID(139.652, 35.455)))
    assert sea.contains(sh.Point(GRID(139.645, 35.455)))
    assert not sea.contains(sh.Point(GRID(139.62, 35.455)))


@pytest.mark.parametrize("data", [
    {}, {"remark": "timeout", "elements": [coast]},
    {"elements": [way((139.64, 35.42), (139.64, 35.45))]},
    {"elements": [way((139.619, 35.42), (139.619, 35.49))]},
])
def test_unusable(data):
    with pytest.raises(ValueError):
        harbor(data)


def test_pixels():
    repo = SimpleNamespace(_transformer=Transformer.from_crs(3857, 3857),
                           _transform=from_origin(0, 2, 1, 1), _height=2, _width=2,
                           _codes=np.array([[0, 1], [2, 0]]))
    coords = np.ones(2)
    assert missing_pixels(repo, coords, coords) == {(0, 0), (1, 1)}
    with pytest.raises(ValueError):
        missing_pixels(repo, coords, coords * 3)


def test_margin():
    x, y = Transformer.from_crs(4326, 3857, always_xy=True).transform(139.64, 35.45)
    repo = SimpleNamespace(_transform=from_origin(x - 30, y + 10, 20, 20))
    sea = harbor({"elements": [coast]})
    assert classify(repo, set(), sea) == (0, 0, 0)
    assert classify(repo, {(0, 0), (0, 1), (0, 2)}, sea) == (1, 1, 1)
    with pytest.raises(ValueError):
        classify(repo, {(0, 1000)}, sea)


@pytest.mark.parametrize("codes,expected", [
    ([[1, 0], [1, 0]], True),
    ([[0, 0], [1, 0]], False),
    ([[1, 1], [1, 1]], False),
])
def test_only_missing_offshore_corners(codes, expected):
    from preprocessing.validation.audit_coastal_gaps import offshore_only

    x, y = Transformer.from_crs(4326, 3857, always_xy=True).transform(139.64, 35.45)
    repo = SimpleNamespace(_transformer=Transformer.from_crs(3857, 3857),
                           _transform=from_origin(x - 20, y + 20, 20, 20),
                           _height=2, _width=2, _codes=np.array(codes))
    sea = harbor({"elements": [coast]}).buffer(-5)
    result = offshore_only(repo, np.full(2, y), np.full(2, x), sea)
    assert result.tolist() == [expected, expected]
