"""Tests for camera framing orientation optimization."""

import math

import numpy as np
import pytest

from src.algorithm.composition.camera_projection import (
    create_camera_frame,
)

from src.algorithm.composition.camera_framing import (
    calculate_framing,
)

from src.algorithm.composition.landmark_projection_bounds import (
    calculate_landmark_projection_bounds,
)

from src.algorithm.composition.celestial_projection_bounds import (
    calculate_celestial_projection_bounds,
)

from src.algorithm.optimization.framing_optimizer import (
    FramingUnavailableError,
    optimize_camera_framing,
)

from src.algorithm.visibility.celestial_disk import (
    CelestialDisk,
)


METHODS = (
    "Nelder-Mead",
    "Powell",
)


@pytest.fixture
def scene():

    origin = np.zeros(3)

    vertices = np.array([
        [-10.0, 100.0, -5.0],
        [ 10.0, 100.0, -5.0],
        [ 10.0, 100.0,  5.0],
        [-10.0, 100.0,  5.0],
    ])

    faces = np.array([
        [0, 1, 2],
        [0, 2, 3],
    ], dtype=np.int64)

    return origin, vertices, faces


def make_disk(
    azimuth=20.0,
    altitude=8.0,
    diameter=0.55,
):

    return CelestialDisk(
        azimuth_deg=azimuth,
        altitude_deg=altitude,
        angular_diameter_deg=diameter,
    )


def angular_difference(first, second):

    return abs(
        (first - second + 180.0)
        % 360.0 - 180.0
    )


def fixed_framing(
    scene,
    disk,
    aspect_ratio=4 / 3,
    margin_ratio=0.10,
):

    origin, vertices, faces = scene

    frame = create_camera_frame(
        origin,
        0.0,
        0.0,
    )

    landmark_bounds = (
        calculate_landmark_projection_bounds(
            frame,
            vertices,
            faces,
        )
    )

    celestial_bounds = (
        calculate_celestial_projection_bounds(
            frame,
            disk,
        )
    )

    return calculate_framing(
        landmark_bounds.bounds,
        celestial_bounds.bounds,
        aspect_ratio=aspect_ratio,
        margin_ratio=margin_ratio,
    )


def assert_verified(
    result,
    scene,
    disk,
    aspect_ratio=4 / 3,
    margin_ratio=0.10,
):

    _, vertices, faces = scene

    assert result.framing_verified
    assert result.framing.framing_verified

    assert not result.visibility_verified
    assert not result.global_optimum_verified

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

    assert math.isfinite(
        result.final_objective
    )

    assert (
        0.0
        < result.final_objective
        <= result.initial_objective
    )

    assert result.evaluation_count == (
        result.feasible_evaluation_count
        + result.infeasible_evaluation_count
    )

    assert (
        len(result.runs)
        == result.feasible_initial_candidate_count
    )

    assert (
        result.feasible_initial_candidate_count
        <= result.initial_candidate_count
    )

    landmark_bounds = (
        calculate_landmark_projection_bounds(
            result.frame,
            vertices,
            faces,
        )
    )

    celestial_bounds = (
        calculate_celestial_projection_bounds(
            result.frame,
            disk,
        )
    )

    recalculated = calculate_framing(
        landmark_bounds.bounds,
        celestial_bounds.bounds,
        aspect_ratio=aspect_ratio,
        margin_ratio=margin_ratio,
    )

    assert recalculated == result.framing

    assert result.final_objective == (
        recalculated
        .minimum_vertical_half_extent
    )

    for bounds in (
        landmark_bounds.bounds,
        celestial_bounds.bounds,
    ):

        xmin, ymin, xmax, ymax = bounds

        assert max(
            abs(xmin),
            abs(xmax),
        ) <= (
            result.framing
            .recommended_horizontal_half_extent
        )

        assert max(
            abs(ymin),
            abs(ymax),
        ) <= (
            result.framing
            .recommended_vertical_half_extent
        )


@pytest.mark.parametrize("method", METHODS)
def test_symmetric(scene, method):

    disk = make_disk(0.0, 0.0)

    result = optimize_camera_framing(
        *scene,
        disk,
        method=method,
    )

    assert math.isclose(
        result.final_objective,
        0.075,
        rel_tol=1e-9,
        abs_tol=1e-12,
    )

    assert_verified(
        result,
        scene,
        disk,
    )


@pytest.mark.parametrize("method", METHODS)
def test_asymmetric(scene, method):

    disk = make_disk()

    baseline = fixed_framing(
        scene,
        disk,
    )

    result = optimize_camera_framing(
        *scene,
        disk,
        method=method,
    )

    assert result.final_objective < (
        baseline.minimum_vertical_half_extent
    )

    assert_verified(
        result,
        scene,
        disk,
    )


def test_method_agreement(scene):

    disk = make_disk()

    first = optimize_camera_framing(
        *scene,
        disk,
        method="Nelder-Mead",
    )

    second = optimize_camera_framing(
        *scene,
        disk,
        method="Powell",
    )

    assert math.isclose(
        first.final_objective,
        second.final_objective,
        rel_tol=1e-8,
        abs_tol=1e-10,
    )


@pytest.mark.parametrize(
    "azimuth",
    [359.0, 1.0, 340.0, 20.0],
)
def test_azimuth_wrap(scene, azimuth):

    disk = make_disk(
        azimuth,
        5.0,
    )

    result = optimize_camera_framing(
        *scene,
        disk,
    )

    assert angular_difference(
        result.camera_grid_azimuth_deg,
        0.0,
    ) < 45.0

    assert_verified(
        result,
        scene,
        disk,
    )


@pytest.mark.parametrize(
    "aspect_ratio",
    [
        9 / 16,
        3 / 4,
        1.0,
        4 / 3,
        3 / 2,
        16 / 9,
        2.0,
    ],
)
def test_aspect_ratio(
    scene,
    aspect_ratio,
):

    disk = make_disk()

    result = optimize_camera_framing(
        *scene,
        disk,
        aspect_ratio=aspect_ratio,
    )

    assert_verified(
        result,
        scene,
        disk,
        aspect_ratio=aspect_ratio,
    )


@pytest.mark.parametrize(
    "margin_ratio",
    [0.0, 0.01, 0.10, 0.25, 0.50],
)
def test_margin(scene, margin_ratio):

    disk = make_disk()

    result = optimize_camera_framing(
        *scene,
        disk,
        margin_ratio=margin_ratio,
    )

    assert_verified(
        result,
        scene,
        disk,
        margin_ratio=margin_ratio,
    )


def test_margin_independence(scene):

    disk = make_disk()

    first = optimize_camera_framing(
        *scene,
        disk,
        margin_ratio=0.0,
    )

    second = optimize_camera_framing(
        *scene,
        disk,
        margin_ratio=0.50,
    )

    assert first.final_objective == (
        second.final_objective
    )

    assert first.camera_grid_azimuth_deg == (
        second.camera_grid_azimuth_deg
    )

    assert first.camera_altitude_deg == (
        second.camera_altitude_deg
    )


def test_repeatability(scene):

    disk = make_disk()

    first = optimize_camera_framing(
        *scene,
        disk,
    )

    second = optimize_camera_framing(
        *scene,
        disk,
    )

    assert first.framing == second.framing

    assert first.final_objective == (
        second.final_objective
    )

    assert first.camera_grid_azimuth_deg == (
        second.camera_grid_azimuth_deg
    )

    assert first.camera_altitude_deg == (
        second.camera_altitude_deg
    )

    assert first.runs == second.runs

    assert first.evaluation_count == (
        second.evaluation_count
    )


def test_translation_invariance(scene):

    origin, vertices, faces = scene

    disk = make_disk()

    offset = np.array([
        1000.0,
        -2000.0,
        100.0,
    ])

    first = optimize_camera_framing(
        origin,
        vertices,
        faces,
        disk,
    )

    second = optimize_camera_framing(
        origin + offset,
        vertices + offset,
        faces,
        disk,
    )

    assert math.isclose(
        first.final_objective,
        second.final_objective,
        rel_tol=1e-10,
        abs_tol=1e-12,
    )


def test_unused_vertex(scene):

    origin, vertices, faces = scene

    disk = make_disk()

    expanded = np.vstack([
        vertices,
        [100000.0, -100000.0, 100000.0],
    ])

    first = optimize_camera_framing(
        origin,
        vertices,
        faces,
        disk,
    )

    second = optimize_camera_framing(
        origin,
        expanded,
        faces,
        disk,
    )

    assert first.framing == second.framing

    assert first.final_objective == (
        second.final_objective
    )

    assert first.runs == second.runs


def test_iteration_limit(scene):

    disk = make_disk()

    result = optimize_camera_framing(
        *scene,
        disk,
        max_iterations=1,
    )

    assert any(
        not run.success
        for run in result.runs
    )

    assert_verified(
        result,
        scene,
        disk,
    )


@pytest.mark.parametrize("method", METHODS)
def test_opposite_direction(scene, method):

    disk = make_disk(
        180.0,
        0.0,
    )

    with pytest.raises(
        FramingUnavailableError,
    ):

        optimize_camera_framing(
            *scene,
            disk,
            method=method,
        )


def test_observer_at_vertex(scene):

    _, vertices, faces = scene

    with pytest.raises(
        FramingUnavailableError,
    ):

        optimize_camera_framing(
            vertices[0],
            vertices,
            faces,
            make_disk(),
        )


@pytest.mark.parametrize(
    "observer",
    [
        [0.0, 0.0],
        [0.0, 0.0, np.nan],
        [0.0, 0.0, np.inf],
        [True, False, True],
        [1j, 0j, 0j],
    ],
)
def test_invalid_observer(scene, observer):

    _, vertices, faces = scene

    with pytest.raises(ValueError):

        optimize_camera_framing(
            observer,
            vertices,
            faces,
            make_disk(),
        )


@pytest.mark.parametrize(
    "faces",
    [
        [[0, 1, -1]],
        [[0, 1, 4]],
        [[0.0, 1.0, 2.0]],
        [[0, 1]],
        np.empty((0, 3), dtype=np.int64),
    ],
)
def test_invalid_faces(scene, faces):

    origin, vertices, _ = scene

    with pytest.raises(ValueError):

        optimize_camera_framing(
            origin,
            vertices,
            faces,
            make_disk(),
        )


@pytest.mark.parametrize(
    "vertices",
    [
        [[0.0, 1.0]],
        np.empty((0, 3)),
        [[0.0, np.nan, 0.0]],
        [[0.0, np.inf, 0.0]],
        [[True, False, True]],
        [[0j, 1j, 2j]],
    ],
)
def test_invalid_vertices(
    scene,
    vertices,
):

    origin, _, faces = scene

    with pytest.raises(ValueError):

        optimize_camera_framing(
            origin,
            vertices,
            faces,
            make_disk(),
        )


@pytest.mark.parametrize(
    "options",
    [
        {"method": "invalid"},
        {"max_iterations": 0},
        {"max_iterations": -1},
        {"max_iterations": True},
        {"max_iterations": 1.5},
        {"aspect_ratio": 0.0},
        {"aspect_ratio": -1.0},
        {"aspect_ratio": np.nan},
        {"aspect_ratio": np.inf},
        {"aspect_ratio": True},
        {"margin_ratio": -0.1},
        {"margin_ratio": np.nan},
        {"margin_ratio": np.inf},
        {"margin_ratio": True},
        {"angle_tolerance": 0.0},
        {"angle_tolerance": -1.0},
        {"angle_tolerance": np.nan},
        {"objective_tolerance": 0.0},
        {"objective_tolerance": -1.0},
        {"objective_tolerance": np.inf},
    ],
)
def test_invalid_options(scene, options):

    with pytest.raises(ValueError):

        optimize_camera_framing(
            *scene,
            make_disk(),
            **options,
        )


def test_invalid_disk(scene):

    with pytest.raises(TypeError):

        optimize_camera_framing(
            *scene,
            None,
        )
