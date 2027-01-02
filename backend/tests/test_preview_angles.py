import unittest
from dataclasses import asdict
from src.algorithm.composition.angular_geometry import AngularBounds
from src.algorithm.composition.celestial_composition import evaluate_composition


class TestPreviewAngles(unittest.TestCase):
    def test_north_wrap(self):
        bounds = AngularBounds(359, 4, -2, 2, -1, 9)
        result = evaluate_composition(bounds, 2, 12, 0.5)
        self.assertAlmostEqual(result.frame_width_deg, 5.25)
        self.assertAlmostEqual(result.frame_height_deg, 13.25)
        self.assertAlmostEqual((result.camera_grid_azimuth_deg +
                                result.landmark_heading_delta_deg) % 360, 359)
        self.assertEqual(asdict(result)["landmark_pitch_deg"], 4)

    def test_asymmetric_silhouette(self):
        result = evaluate_composition(AngularBounds(90, 5, -2, 6, 0, 12), 91, 4, 0.5)
        self.assertEqual(result.frame_width_deg, result.landmark_width_deg)
        self.assertEqual(result.frame_height_deg, result.landmark_height_deg)
        self.assertEqual(result.camera_grid_azimuth_deg, 92)
        self.assertEqual(result.landmark_heading_delta_deg, 0)
