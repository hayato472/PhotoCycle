"""Check depth handling and exact projected extrema in the framing search."""

from unittest.mock import patch

import numpy as np
import pytest

from src.algorithm.composition.camera_projection import create_camera_frame
from src.algorithm.composition import celestial_projection_bounds as disk_bounds
from src.algorithm.optimization import prepared_framing_geometry as meshes
from src.algorithm.visibility.celestial_disk import CelestialDisk


def test_valid_disk_depth_is_computed_once():
    frame = create_camera_frame(np.zeros(3), 0, 0)
    disk = CelestialDisk(8, 12, 0.55)
    expected = disk_bounds.calculate_celestial_projection_bounds(frame, disk)
    with patch.object(disk_bounds, 'minimum_disk_forward_depth',
                      wraps=disk_bounds.minimum_disk_forward_depth) as depth:
        actual = disk_bounds.try_calculate_celestial_projection_bounds(frame, disk)
    assert actual == expected
    depth.assert_called_once()


@pytest.mark.parametrize('azimuth', [89.9, 90.0, 180.0])
def test_infeasible_depth_rejected_by_public_api(azimuth):
    frame = create_camera_frame(np.zeros(3), 0, 0)
    disk = CelestialDisk(azimuth, 0, 0.55)
    assert disk_bounds.try_calculate_celestial_projection_bounds(frame, disk) is None
    with pytest.raises(ValueError, match='outside the forward projection domain'):
        disk_bounds.calculate_celestial_projection_bounds(frame, disk)


def test_numerical_failures_propagate():
    frame = create_camera_frame(np.zeros(3), 0, 0)
    disk = CelestialDisk(0, 0, 0.55)
    with patch.object(disk_bounds, '_axis_bounds', side_effect=ValueError('numerical error')):
        with pytest.raises(ValueError, match='numerical error'):
            disk_bounds.try_calculate_celestial_projection_bounds(frame, disk)


@pytest.mark.parametrize('sign', [-1, 1])
@pytest.mark.parametrize('count', [3, 9, 257, 8734])
def test_extrema_keep_sign_of_tied_zeros(sign, count):
    frame = create_camera_frame(np.zeros(3), 0, 0)
    vertices = np.array([[0., 1., 0.], [1., 1., 0.], [0., 1., 1.]])
    prepared = meshes.prepare_framing_geometry(frame.origin, vertices, [[0, 1, 2]])
    points = np.zeros((count, 2))
    points[::2, 0] = -0.0
    points[1::2, 1] = -0.0
    points[count // 2] = [sign * 1., -sign * 2.]
    expected = np.concatenate((points.min(axis=0), points.max(axis=0)))
    with patch.object(meshes, 'project_camera_coordinates', return_value=points):
        result = meshes.calculate_prepared_landmark_projection_bounds(frame, prepared)
    assert np.asarray(result.bounds).tobytes() == expected.tobytes()
