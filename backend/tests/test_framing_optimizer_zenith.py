"""Regression tests for framing near the zenith."""

import math

import numpy as np
import pytest

from src.algorithm.composition.camera_projection import (
    create_camera_frame,
)

from src.algorithm.optimization.framing_optimizer import (
    optimize_camera_framing,
)

from src.algorithm.visibility.celestial_disk import (
    CelestialDisk,
)


@pytest.mark.parametrize(
    "method",
    ["Nelder-Mead", "Powell"],
)
@pytest.mark.parametrize(
    "altitude",
    [80.0, 85.0, 89.0, 90.0],
)
def test_near_zenith(altitude, method):

    origin = np.zeros(3)

    frame = create_camera_frame(
        origin=origin,
        grid_azimuth_deg=35.0,
        altitude_deg=altitude,
    )

    center = 100.0 * frame.forward

    vertices = np.array([
        center - 5 * frame.right - 3 * frame.up,
        center + 5 * frame.right - 3 * frame.up,
        center + 5 * frame.right + 3 * frame.up,
        center - 5 * frame.right + 3 * frame.up,
    ])

    faces = np.array([
        [0, 1, 2],
        [0, 2, 3],
    ], dtype=np.int64)

    disk = CelestialDisk(
        azimuth_deg=35.0,
        altitude_deg=altitude,
        angular_diameter_deg=0.55,
    )

    result = optimize_camera_framing(
        observer=origin,
        vertices=vertices,
        faces=faces,
        disk=disk,
        method=method,
        aspect_ratio=4 / 3,
        margin_ratio=0.10,
    )

    assert result.framing_verified

    assert result.framing.framing_verified

    assert not result.visibility_verified

    assert not result.global_optimum_verified

    assert math.isclose(
        result.final_objective,
        0.0375,
        rel_tol=1e-9,
        abs_tol=1e-12,
    )

    assert (
        result.final_objective
        <= result.initial_objective
    )

    assert (
        0.0
        <= result.camera_grid_azimuth_deg
        < 360.0
    )

    assert (
        -90.0
        <= result.camera_altitude_deg
        <= 90.0
    )

    assert result.evaluation_count == (
        result.feasible_evaluation_count
        + result.infeasible_evaluation_count
    )

    assert all(
        run.success
        for run in result.runs
    )
