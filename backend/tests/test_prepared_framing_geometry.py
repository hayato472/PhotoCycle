"""Permanent regression tests for prepared framing geometry."""

from dataclasses import fields
import math

import numpy as np
import pytest

from src.algorithm.composition.camera_projection import (
    create_camera_frame,
)

from src.algorithm.composition.landmark_projection_bounds import (
    calculate_landmark_projection_bounds,
)

from src.algorithm.composition.triangle_clipping import (
    DEFAULT_NEAR_PLANE,
)

from src.algorithm.optimization.prepared_framing_geometry import (
    PreparedFramingGeometry,
    prepare_framing_geometry,
    calculate_prepared_landmark_projection_bounds,
)


@pytest.fixture
def scene():

    origin = np.array([
        123.25, -456.5, 12.75,
    ])

    relative = np.array([
        [-2.0, 10.0, -1.0],
        [ 2.0, 10.0, -1.0],
        [ 2.0, 12.0,  1.0],
        [-2.0, 12.0,  1.0],
        [ 0.0, 15.0,  3.0],
        [100000.0, -100.0, 100000.0],
    ])

    vertices = relative + origin

    faces = np.array([
        [3, 0, 2],
        [2, 0, 1],
        [3, 2, 4],
        [3, 0, 2],
    ], dtype=np.int64)

    return origin, vertices, faces


def assert_exact_bounds(actual, expected):

    assert type(actual) is type(expected)

    assert len(fields(expected)) == 7

    for field in fields(expected):

        assert getattr(actual, field.name) == (
            getattr(expected, field.name)
        ), field.name

    assert actual.bounds == expected.bounds
    assert actual.width == expected.width
    assert actual.height == expected.height


def test_prepared_geometry_contents(scene):

    origin, vertices, faces = scene

    prepared = prepare_framing_geometry(
        origin, vertices, faces,
    )

    assert isinstance(
        prepared,
        PreparedFramingGeometry,
    )

    expected_indices = np.array(
        [0, 1, 2, 3, 4],
        dtype=np.int64,
    )

    np.testing.assert_array_equal(
        prepared.origin,
        origin,
    )

    np.testing.assert_array_equal(
        prepared.referenced_indices,
        expected_indices,
    )

    np.testing.assert_array_equal(
        prepared.referenced_vertices,
        vertices[expected_indices],
    )

    np.testing.assert_array_equal(
        prepared.relative_vertices,
        vertices[expected_indices] - origin,
    )

    assert prepared.referenced_vertex_count == 5
    assert prepared.triangle_count == 4


def test_readonly_contiguous_arrays(scene):

    prepared = prepare_framing_geometry(*scene)

    arrays = (
        prepared.origin,
        prepared.referenced_indices,
        prepared.referenced_vertices,
        prepared.relative_vertices,
    )

    for array in arrays:

        assert not array.flags.writeable
        assert array.flags.c_contiguous
        assert np.isfinite(array).all()

        with pytest.raises(ValueError):

            array.flat[0] = 0

    assert prepared.origin.dtype == np.float64

    assert prepared.referenced_indices.dtype == (
        np.int64
    )

    assert prepared.referenced_vertices.dtype == (
        np.float64
    )

    assert prepared.relative_vertices.dtype == (
        np.float64
    )


def test_independent_input_storage(scene):

    origin, vertices, faces = scene

    prepared = prepare_framing_geometry(
        origin, vertices, faces,
    )

    arrays = (
        prepared.origin,
        prepared.referenced_indices,
        prepared.referenced_vertices,
        prepared.relative_vertices,
    )

    snapshots = [
        array.copy()
        for array in arrays
    ]

    frame = create_camera_frame(
        origin, 0.0, 0.0,
    )

    expected = calculate_landmark_projection_bounds(
        frame, vertices, faces,
    )

    for array in arrays:

        for source in (origin, vertices, faces):

            assert not np.shares_memory(
                array, source,
            )

    origin[:] = -999.0
    vertices[:] = 999.0
    faces[:] = 0

    for array, snapshot in zip(
        arrays, snapshots,
    ):

        np.testing.assert_array_equal(
            array, snapshot,
        )

    actual = calculate_prepared_landmark_projection_bounds(
        frame, prepared,
    )

    assert_exact_bounds(actual, expected)


def with_layout(array, layout):

    if layout == "C":

        return np.array(
            array, copy=True, order="C",
        )

    if layout == "F":

        return np.array(
            array, copy=True, order="F",
        )

    if layout == "strided":

        storage = np.empty(
            (array.shape[0], array.shape[1] * 2),
            dtype=array.dtype,
        )

        result = storage[:, ::2]
        result[:] = array

        assert not result.flags.c_contiguous
        assert not result.flags.f_contiguous

        return result

    if layout == "negative_stride":

        result = array[::-1].copy()[::-1]

        assert result.strides[0] < 0

        return result

    raise AssertionError(layout)


@pytest.mark.parametrize(
    "vertex_layout",
    ["C", "F", "strided", "negative_stride"],
)
@pytest.mark.parametrize(
    "face_layout",
    ["C", "F", "strided", "negative_stride"],
)
def test_memory_layouts(
    scene,
    vertex_layout,
    face_layout,
):

    origin, vertices, faces = scene

    frame = create_camera_frame(
        origin, 13.0, 7.0,
    )

    expected = calculate_landmark_projection_bounds(
        frame, vertices, faces,
    )

    vertices = with_layout(
        vertices, vertex_layout,
    )

    faces = with_layout(
        faces, face_layout,
    )

    prepared = prepare_framing_geometry(
        origin, vertices, faces,
    )

    actual = calculate_prepared_landmark_projection_bounds(
        frame, prepared,
    )

    assert_exact_bounds(actual, expected)

    direct = calculate_landmark_projection_bounds(
        frame, vertices, faces,
    )

    assert_exact_bounds(actual, direct)


@pytest.mark.parametrize(
    "vertex_dtype",
    [np.float32, np.float64, np.int32, np.int64],
)
@pytest.mark.parametrize(
    "face_dtype",
    [np.int32, np.int64, np.uint32, np.uint64],
)
def test_supported_dtypes(
    scene,
    vertex_dtype,
    face_dtype,
):

    origin, vertices, faces = scene

    vertices = vertices.astype(vertex_dtype)
    faces = faces.astype(face_dtype)

    frame = create_camera_frame(
        origin, 5.0, 3.0,
    )

    prepared = prepare_framing_geometry(
        origin, vertices, faces,
    )

    expected = calculate_landmark_projection_bounds(
        frame, vertices, faces,
    )

    actual = calculate_prepared_landmark_projection_bounds(
        frame, prepared,
    )

    assert_exact_bounds(actual, expected)


@pytest.mark.parametrize(
    "azimuth",
    [0.0, 5.0, 15.0, 30.0, 345.0, 359.9],
)
@pytest.mark.parametrize(
    "altitude",
    [-20.0, -5.0, 0.0, 10.0, 25.0],
)
def test_camera_orientation(
    scene, azimuth, altitude,
):

    origin, vertices, faces = scene

    prepared = prepare_framing_geometry(
        origin, vertices, faces,
    )

    frame = create_camera_frame(
        origin, azimuth, altitude,
    )

    expected = calculate_landmark_projection_bounds(
        frame, vertices, faces,
    )

    actual = calculate_prepared_landmark_projection_bounds(
        frame, prepared,
    )

    assert_exact_bounds(actual, expected)


def test_reuse_across_camera_frames(scene):

    origin, vertices, faces = scene

    prepared = prepare_framing_geometry(
        origin, vertices, faces,
    )

    snapshot = prepared.relative_vertices.copy()

    for azimuth in (0.0, 15.0, 345.0):

        for altitude in (-10.0, 0.0, 20.0):

            frame = create_camera_frame(
                origin, azimuth, altitude,
            )

            expected = calculate_landmark_projection_bounds(
                frame, vertices, faces,
            )

            actual = calculate_prepared_landmark_projection_bounds(
                frame, prepared,
            )

            assert_exact_bounds(actual, expected)

    np.testing.assert_array_equal(
        prepared.relative_vertices,
        snapshot,
    )


def test_unused_vertex_does_not_affect_bounds(scene):

    origin, vertices, faces = scene

    frame = create_camera_frame(
        origin, 0.0, 0.0,
    )

    expected = calculate_landmark_projection_bounds(
        frame, vertices[:-1], faces,
    )

    prepared = prepare_framing_geometry(
        origin, vertices, faces,
    )

    actual = calculate_prepared_landmark_projection_bounds(
        frame, prepared,
    )

    assert prepared.referenced_vertex_count == 5

    assert_exact_bounds(actual, expected)


@pytest.mark.parametrize(
    "value", [np.nan, np.inf, -np.inf],
)
def test_nonfinite_unused_vertex_is_rejected(
    scene, value,
):

    origin, vertices, faces = scene

    vertices[-1, 0] = value

    with pytest.raises(
        ValueError,
        match="Non-finite mesh vertices",
    ):

        prepare_framing_geometry(
            origin, vertices, faces,
        )


def test_duplicate_faces_preserve_triangle_count(scene):

    origin, vertices, faces = scene

    repeated = np.concatenate([
        faces, faces, faces,
    ])

    prepared = prepare_framing_geometry(
        origin, vertices, repeated,
    )

    assert prepared.triangle_count == (
        len(faces) * 3
    )

    assert prepared.referenced_vertex_count == 5

    frame = create_camera_frame(
        origin, 0.0, 0.0,
    )

    expected = calculate_landmark_projection_bounds(
        frame, vertices, repeated,
    )

    actual = calculate_prepared_landmark_projection_bounds(
        frame, prepared,
    )

    assert_exact_bounds(actual, expected)


def test_exact_origin_mismatch(scene):

    origin, vertices, faces = scene

    prepared = prepare_framing_geometry(
        origin, vertices, faces,
    )

    changed_origin = origin.copy()

    changed_origin[0] = math.nextafter(
        float(origin[0]),
        math.inf,
    )

    frame = create_camera_frame(
        changed_origin, 0.0, 0.0,
    )

    with pytest.raises(
        ValueError,
        match="Camera origin does not match",
    ):

        calculate_prepared_landmark_projection_bounds(
            frame, prepared,
        )


def test_invalid_prepared_type(scene):

    origin, _, _ = scene

    frame = create_camera_frame(
        origin, 0.0, 0.0,
    )

    with pytest.raises(
        TypeError,
        match="Expected PreparedFramingGeometry",
    ):

        calculate_prepared_landmark_projection_bounds(
            frame, None,
        )


@pytest.mark.parametrize(
    "near_plane",
    [DEFAULT_NEAR_PLANE, 0.1, 1.0, 5.0],
)
@pytest.mark.parametrize(
    "position",
    ["below", "equal", "above"],
)
def test_near_plane_boundary(
    near_plane, position,
):

    origin = np.zeros(3)

    depth = near_plane

    if position == "below":

        depth = math.nextafter(
            near_plane, -math.inf,
        )

    elif position == "above":

        depth = math.nextafter(
            near_plane, math.inf,
        )

    vertices = np.array([
        [-1.0, depth, -1.0],
        [ 1.0, near_plane + 10.0, -1.0],
        [ 1.0, near_plane + 10.0,  1.0],
        [-1.0, near_plane + 10.0,  1.0],
    ])

    faces = np.array([
        [0, 1, 2],
        [0, 2, 3],
    ])

    frame = create_camera_frame(
        origin, 0.0, 0.0,
    )

    prepared = prepare_framing_geometry(
        origin, vertices, faces,
    )

    if position == "above":

        expected = calculate_landmark_projection_bounds(
            frame, vertices, faces,
            near_plane=near_plane,
        )

        actual = calculate_prepared_landmark_projection_bounds(
            frame, prepared,
            near_plane=near_plane,
        )

        assert_exact_bounds(actual, expected)

        assert actual.minimum_forward_depth == depth

    else:

        with pytest.raises(
            ValueError,
            match="forward projection domain",
        ):

            calculate_landmark_projection_bounds(
                frame, vertices, faces,
                near_plane=near_plane,
            )

        with pytest.raises(
            ValueError,
            match="forward projection domain",
        ):

            calculate_prepared_landmark_projection_bounds(
                frame, prepared,
                near_plane=near_plane,
            )


@pytest.mark.parametrize(
    "depth", [-100.0, -1.0, 0.0],
)
def test_behind_camera(depth):

    origin = np.zeros(3)

    vertices = np.array([
        [-1.0, depth, -1.0],
        [ 1.0, 10.0, -1.0],
        [ 1.0, 10.0,  1.0],
    ])

    faces = np.array([[0, 1, 2]])

    prepared = prepare_framing_geometry(
        origin, vertices, faces,
    )

    frame = create_camera_frame(
        origin, 0.0, 0.0,
    )

    with pytest.raises(
        ValueError,
        match="forward projection domain",
    ):

        calculate_prepared_landmark_projection_bounds(
            frame, prepared,
        )


@pytest.mark.parametrize(
    "near_plane",
    [0.0, -1.0, np.nan, np.inf, True, "0.1"],
)
def test_invalid_near_plane(scene, near_plane):

    origin, vertices, faces = scene

    prepared = prepare_framing_geometry(
        origin, vertices, faces,
    )

    frame = create_camera_frame(
        origin, 0.0, 0.0,
    )

    with pytest.raises(ValueError):

        calculate_prepared_landmark_projection_bounds(
            frame, prepared,
            near_plane=near_plane,
        )


@pytest.mark.parametrize("axis", [0, 2])
def test_degenerate_projection(axis):

    origin = np.zeros(3)

    vertices = np.array([
        [-1.0, 10.0, -1.0],
        [ 0.0, 10.0,  0.0],
        [ 1.0, 10.0,  1.0],
    ])

    vertices[:, axis] = 0.0

    faces = np.array([[0, 1, 2]])

    prepared = prepare_framing_geometry(
        origin, vertices, faces,
    )

    frame = create_camera_frame(
        origin, 0.0, 0.0,
    )

    with pytest.raises(
        ValueError,
        match="Degenerate",
    ):

        calculate_prepared_landmark_projection_bounds(
            frame, prepared,
        )


@pytest.mark.parametrize(
    "observer",
    [
        [],
        [0.0, 0.0],
        [[0.0, 0.0, 0.0]],
        [np.nan, 0.0, 0.0],
        [np.inf, 0.0, 0.0],
        [True, False, True],
        ["0", "0", "0"],
        [1j, 0j, 0j],
        np.ma.array(
            [0.0, 0.0, 0.0],
            mask=[True, False, False],
        ),
    ],
)
def test_invalid_observer(scene, observer):

    _, vertices, faces = scene

    with pytest.raises(ValueError):

        prepare_framing_geometry(
            observer, vertices, faces,
        )


@pytest.mark.parametrize(
    "vertices",
    [
        np.zeros((4, 2)),
        np.zeros((4, 4)),
        np.empty((0, 3)),
        np.zeros(3),
        np.zeros((2, 2, 3)),
        np.full((4, 3), np.nan),
        np.full((4, 3), np.inf),
        np.full((4, 3), -np.inf),
        np.full((4, 3), True),
        np.full((4, 3), 1 + 2j),
        np.full((4, 3), "1"),
        np.ma.array(
            np.zeros((4, 3)),
            mask=True,
        ),
    ],
)
def test_invalid_vertices(scene, vertices):

    origin, _, faces = scene

    with pytest.raises(ValueError):

        prepare_framing_geometry(
            origin, vertices, faces,
        )


@pytest.mark.parametrize(
    "faces",
    [
        np.array([[0, 1, -1]]),
        np.array([[0, 1, 6]]),
        np.array([[0, 1, 2]], dtype=float),
        np.array([[0, 1]]),
        np.array([0, 1, 2]),
        np.empty((0, 3), dtype=np.int64),
        np.array([[True, False, True]]),
        np.array([["0", "1", "2"]]),
        np.array([[0, 1, 2]], dtype=complex),
        np.array(
            [[0, 1, np.iinfo(np.uint64).max]],
            dtype=np.uint64,
        ),
        np.ma.array(
            [[0, 1, 2]],
            mask=True,
        ),
    ],
)
def test_invalid_faces(scene, faces):

    origin, vertices, _ = scene

    with pytest.raises(ValueError):

        prepare_framing_geometry(
            origin, vertices, faces,
        )


def test_relative_coordinate_overflow():

    origin = np.array([-1e308, 0.0, 0.0])

    vertices = np.array([
        [1e308, 10.0, -1.0],
        [1e308, 10.0,  1.0],
        [1e308, 12.0,  1.0],
    ])

    faces = np.array([[0, 1, 2]])

    with np.errstate(over="ignore"):

        with pytest.raises(
            ValueError,
            match="Non-finite relative vertices",
        ):

            prepare_framing_geometry(
                origin, vertices, faces,
            )


@pytest.mark.parametrize("seed", range(40))
def test_random_exact_equivalence(seed):

    rng = np.random.default_rng(seed)

    for _ in range(50):

        origin = rng.uniform(
            -10000.0, 10000.0,
            size=3,
        )

        azimuth = float(
            rng.uniform(0.0, 360.0)
        )

        altitude = float(
            rng.uniform(-89.0, 89.0)
        )

        frame = create_camera_frame(
            origin, azimuth, altitude,
        )

        vertex_count = int(
            rng.integers(12, 129)
        )

        depth = rng.uniform(
            1.0, 1000.0,
            size=vertex_count,
        )

        x = rng.uniform(
            -2.0, 2.0,
            size=vertex_count,
        ) * depth

        y = rng.uniform(
            -2.0, 2.0,
            size=vertex_count,
        ) * depth

        vertices = (
            origin
            + x[:, None] * frame.right
            + y[:, None] * frame.up
            + depth[:, None] * frame.forward
        )

        faces = rng.integers(
            0,
            vertex_count,
            size=(vertex_count * 2, 3),
            dtype=np.int64,
        )

        prepared = prepare_framing_geometry(
            origin, vertices, faces,
        )

        expected = calculate_landmark_projection_bounds(
            frame, vertices, faces,
        )

        actual = calculate_prepared_landmark_projection_bounds(
            frame, prepared,
        )

        assert_exact_bounds(actual, expected)
