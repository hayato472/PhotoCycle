from io import BytesIO

import numpy as np
import pytest
import shapely as sh

from preprocessing.dem.build_terrain_bounds import accumulate, triangles


def test_shared_edge_and_missing_point():
    tree = sh.STRtree(sh.points([[0.5, 0.5], [0.1, 0.1], [2, 2]]))
    low = np.full(3, np.inf)
    high = -low
    xyz = np.array([
        [[0, 0, 1], [0, 1, 2], [1, 0, 3], [0, 0, 1]],
        [[1, 1, 9], [0, 1, 2], [1, 0, 3], [1, 1, 9]],
    ])
    accumulate(tree, xyz, low, high)
    np.testing.assert_array_equal(low, [1, 1, np.inf])
    np.testing.assert_array_equal(high, [9, 3, -np.inf])


@pytest.mark.parametrize('value', [np.nan, 1.0])
def test_invalid_ring(value):
    xyz = np.zeros((1, 4, 3))
    xyz[0, 0, 0] = value
    with pytest.raises(ValueError):
        accumulate(None, xyz, None, None)


def test_degenerate():
    with pytest.raises(ValueError):
        accumulate(None, np.zeros((1, 4, 3)), None, None)


def test_split_stream():
    data = b'<gml:Triangle><gml:posList>123</gml:posList></gml:Triangle>'
    stream = BytesIO(b' ' * (2**22 - 30) + data * 2)
    assert list(triangles(stream)) == [b'123', b'123']


@pytest.mark.parametrize('data', [b'<gml:Triangle>', b'<gml:Triangle></gml:Triangle>'])
def test_incomplete(data):
    with pytest.raises(ValueError):
        list(triangles(BytesIO(data)))
