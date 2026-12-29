"""Tests for complete landmark perspective bounds."""

import numpy as np
import pytest

from src.algorithm.composition.camera_projection import (
    create_camera_frame,
    project_world_points,
)

from src.algorithm.composition.landmark_projection_bounds import (
    calculate_landmark_projection_bounds,
)

from src.algorithm.composition.landmark_silhouette import (
    build_landmark_silhouette,
)


@pytest.fixture
def frame():

    return create_camera_frame(
        origin=np.zeros(3),
        grid_azimuth_deg=0.0,
        altitude_deg=0.0,
    )


@pytest.fixture
def mesh():

    vertices = np.array([
        [-2.0, 10.0, -1.0],
        [ 2.0, 10.0, -1.0],
        [ 2.0, 10.0,  1.0],
        [-2.0, 10.0,  1.0],
    ])

    faces = np.array([
        [0, 1, 2],
        [0, 2, 3],
    ], dtype=np.int64)

    return vertices, faces


def test_known_bounds(frame, mesh):

    vertices, faces = mesh

    result = calculate_landmark_projection_bounds(
        frame,
        vertices,
        faces,
    )

    np.testing.assert_allclose(
        result.bounds,
        [-0.2, -0.1, 0.2, 0.1],
        rtol=0,
        atol=1e-15,
    )

    assert result.width == 0.4
    assert result.height == 0.2
    assert result.minimum_forward_depth == 10.0
    assert result.referenced_vertex_count == 4
    assert result.triangle_count == 2


def test_unused_vertex(frame, mesh):

    vertices, faces = mesh

    expected = calculate_landmark_projection_bounds(
        frame,
        vertices,
        faces,
    )

    extended = np.vstack([
        vertices,
        [100000.0, -100.0, 100000.0],
    ])

    actual = calculate_landmark_projection_bounds(
        frame,
        extended,
        faces,
    )

    assert actual == expected


@pytest.mark.parametrize(
    "scale",
    [0.01, 0.1, 1.0, 10.0, 100.0],
)
def test_uniform_scaling(frame, mesh, scale):

    vertices, faces = mesh

    expected = calculate_landmark_projection_bounds(
        frame,
        vertices,
        faces,
    )

    actual = calculate_landmark_projection_bounds(
        frame,
        vertices * scale,
        faces,
    )

    np.testing.assert_allclose(
        actual.bounds,
        expected.bounds,
        rtol=1e-12,
        atol=1e-14,
    )


@pytest.mark.parametrize(
    "azimuth",
    [0.0, 5.0, 15.0, 30.0, 345.0],
)
@pytest.mark.parametrize(
    "altitude",
    [-15.0, 0.0, 15.0],
)
def test_matches_silhouette(
    mesh,
    azimuth,
    altitude,
):

    vertices, faces = mesh

    frame = create_camera_frame(
        origin=np.zeros(3),
        grid_azimuth_deg=azimuth,
        altitude_deg=altitude,
    )

    result = calculate_landmark_projection_bounds(
        frame,
        vertices,
        faces,
    )

    silhouette = build_landmark_silhouette(
        frame,
        vertices,
        faces,
    )

    assert not silhouette.is_empty
    assert not silhouette.near_plane_clipped

    np.testing.assert_allclose(
        result.bounds,
        silhouette.bounds,
        rtol=1e-12,
        atol=1e-14,
    )


@pytest.mark.parametrize("seed", range(20))
def test_triangle_interior_containment(
    frame,
    seed,
):

    rng = np.random.default_rng(seed)

    vertices = np.column_stack([
        rng.uniform(-10.0, 10.0, 30),
        rng.uniform(1.0, 100.0, 30),
        rng.uniform(-10.0, 10.0, 30),
    ])

    faces = np.arange(
        30,
        dtype=np.int64,
    ).reshape(-1, 3)

    result = calculate_landmark_projection_bounds(
        frame,
        vertices,
        faces,
    )

    weights = rng.dirichlet(
        [1.0, 1.0, 1.0],
        size=1000,
    )

    for face in faces:

        points = weights @ vertices[face]

        projected = project_world_points(
            frame,
            points,
        )

        tolerance = 1e-12 * max(
            1.0,
            *map(abs, result.bounds),
        )

        assert projected[:, 0].min() >= (
            result.min_x - tolerance
        )

        assert projected[:, 0].max() <= (
            result.max_x + tolerance
        )

        assert projected[:, 1].min() >= (
            result.min_y - tolerance
        )

        assert projected[:, 1].max() <= (
            result.max_y + tolerance
        )


@pytest.mark.parametrize(
    "depth",
    [-10.0, -1.0, 0.0],
)
def test_outside_projection_domain(
    frame,
    mesh,
    depth,
):

    vertices, faces = mesh

    vertices = vertices.copy()
    vertices[0, 1] = depth

    with pytest.raises(
        ValueError,
        match="forward projection domain",
    ):

        calculate_landmark_projection_bounds(
            frame,
            vertices,
            faces,
        )


@pytest.mark.parametrize(
    "invalid_faces",
    [
        np.array([[0, 1, -1]]),
        np.array([[0, 1, 4]]),
        np.array([[0.0, 1.0, 2.0]]),
        np.array([[0, 1]]),
        np.empty((0, 3), dtype=np.int64),
        np.array([[True, False, True]]),
    ],
)
def test_invalid_faces(
    frame,
    mesh,
    invalid_faces,
):

    vertices, _ = mesh

    with pytest.raises(ValueError):

        calculate_landmark_projection_bounds(
            frame,
            vertices,
            invalid_faces,
        )


@pytest.mark.parametrize(
    "invalid_vertices",
    [
        np.zeros((4, 2)),
        np.empty((0, 3)),
        np.full((4, 3), np.nan),
        np.full((4, 3), np.inf),
        np.full((4, 3), True),
        np.full((4, 3), 1 + 2j),
    ],
)
def test_invalid_vertices(
    frame,
    mesh,
    invalid_vertices,
):

    _, faces = mesh

    with pytest.raises(ValueError):

        calculate_landmark_projection_bounds(
            frame,
            invalid_vertices,
            faces,
        )


@pytest.mark.parametrize(
    "near_plane",
    [0.0, -1.0, np.nan, np.inf, True],
)
def test_invalid_near_plane(
    frame,
    mesh,
    near_plane,
):

    vertices, faces = mesh

    with pytest.raises(ValueError):

        calculate_landmark_projection_bounds(
            frame,
            vertices,
            faces,
            near_plane=near_plane,
        )


def test_near_plane_intersection(frame, mesh):

    vertices, faces = mesh

    vertices = vertices.copy()
    vertices[0, 1] = 0.5

    with pytest.raises(
        ValueError,
        match="forward projection domain",
    ):

        calculate_landmark_projection_bounds(
            frame,
            vertices,
            faces,
            near_plane=1.0,
        )


def test_degenerate_projection(frame):

    vertices = np.array([
        [0.0, 10.0, 0.0],
        [0.0, 10.0, 1.0],
        [0.0, 10.0, 2.0],
    ])

    faces = np.array([[0, 1, 2]])

    with pytest.raises(
        ValueError,
        match="Degenerate",
    ):

        calculate_landmark_projection_bounds(
            frame,
            vertices,
            faces,
        )
