import math

import numpy as np
import pytest

from preprocessing.visibility.occlusion_models import (
    CircularObstacleModel,
    EdgeOcclusionModel,
    StraightEdgeModel,
    OcclusionType,
    evaluate_sampling,
)

from preprocessing.visibility.sampling_candidates import (
    sample_sunflower,
)


ABS_TOL = 1e-12

COUNTS = (16, 64, 256, 1024, 4096)

CENTERS = (
    (0.0, 0.0),
    (0.25, -0.25),
    (-0.5, 0.5),
    (0.9, 0.0),
    (1.1, 0.0),
    (0.0, -0.9),
)

RADII = (
    0.0001,
    0.01,
    0.1,
    0.25,
    0.5,
    1.0,
)

ANGLES = (
    0, 17, 45, 90,
    137, 180, 270, 359,
)

OFFSETS = (
    0.5,
    0.9,
    0.95,
    0.99,
    0.999,
    1.0,
)


# --------------------------------------------------
# 1. Independent reference projection
# --------------------------------------------------

def reference_projection(coordinates, angle_deg):

    normalized = angle_deg % 360.0

    normals = {
        0.0: (1.0, 0.0),
        90.0: (0.0, 1.0),
        180.0: (-1.0, 0.0),
        270.0: (0.0, -1.0),
    }

    if normalized in normals:
        nx, ny = normals[normalized]
    else:
        angle = math.radians(normalized)
        nx = math.cos(angle)
        ny = math.sin(angle)

    return np.asarray(
        [
            math.fsum(
                (float(x) * nx, float(y) * ny)
            )
            for x, y in coordinates
        ],
        dtype=np.float64,
    )


# --------------------------------------------------
# 2. Model metadata
# --------------------------------------------------

def test_circular_obstacle_model_type():

    assert (
        CircularObstacleModel().model_type
        == OcclusionType.CIRCULAR_OBSTACLE
    )


def test_edge_occlusion_model_type():

    assert (
        EdgeOcclusionModel().model_type
        == OcclusionType.EDGE_OCCLUSION
    )


# --------------------------------------------------
# 3. Circular obstacle reference mask
# --------------------------------------------------

@pytest.mark.parametrize("count", COUNTS)
@pytest.mark.parametrize("cx,cy", CENTERS)
@pytest.mark.parametrize("radius", RADII)
def test_circle_reference_mask(
    count,
    cx,
    cy,
    radius,
):

    sampling = sample_sunflower(count)

    coordinates = sampling.coordinates

    model = CircularObstacleModel(
        center_x=cx,
        center_y=cy,
        radius=radius,
    )

    distances = np.asarray(
        [
            math.dist(
                (float(x), float(y)),
                (cx, cy),
            )
            for x, y in coordinates
        ],
        dtype=np.float64,
    )

    expected = distances <= radius

    stable = (
        np.abs(distances - radius)
        > ABS_TOL
    )

    actual = model.blocked_mask(coordinates)

    assert actual.shape == (count,)

    assert actual.dtype == np.bool_

    assert np.any(stable)

    np.testing.assert_array_equal(
        actual[stable],
        expected[stable],
    )

    np.testing.assert_array_equal(
        model.visible_mask(coordinates),
        ~actual,
    )


# --------------------------------------------------
# 4. Exact circular boundaries
# --------------------------------------------------

@pytest.mark.parametrize(
    "radius",
    (0.125, 0.25, 0.5, 1.0),
)
def test_circle_exact_boundary(radius):

    coordinates = np.array(
        [
            [0.0, 0.0],
            [radius, 0.0],
            [-radius, 0.0],
            [0.0, radius],
            [0.0, -radius],
        ],
        dtype=np.float64,
    )

    model = CircularObstacleModel(
        center_x=0.0,
        center_y=0.0,
        radius=radius,
    )

    np.testing.assert_array_equal(
        model.blocked_mask(coordinates),
        np.ones(5, dtype=np.bool_),
    )


@pytest.mark.parametrize(
    "radius",
    (0.125, 0.25, 0.5),
)
@pytest.mark.parametrize(
    "axis",
    (0, 1),
)
@pytest.mark.parametrize(
    "sign",
    (-1.0, 1.0),
)
def test_circle_nextafter_boundary(
    radius,
    axis,
    sign,
):

    distances = np.array(
        [
            np.nextafter(radius, 0.0),
            radius,
            np.nextafter(radius, np.inf),
        ],
        dtype=np.float64,
    )

    coordinates = np.zeros(
        (3, 2),
        dtype=np.float64,
    )

    coordinates[:, axis] = sign * distances

    model = CircularObstacleModel(
        center_x=0.0,
        center_y=0.0,
        radius=radius,
    )

    np.testing.assert_array_equal(
        model.blocked_mask(coordinates),
        [True, True, False],
    )


# --------------------------------------------------
# 5. Shifted circular boundaries
# --------------------------------------------------

@pytest.mark.parametrize(
    "cx,cy",
    (
        (0.25, 0.25),
        (-0.25, 0.25),
        (0.25, -0.25),
        (-0.25, -0.25),
    ),
)
@pytest.mark.parametrize(
    "radius",
    (0.125, 0.25),
)
def test_circle_shifted_boundary(
    cx,
    cy,
    radius,
):

    coordinates = np.array(
        [
            [cx, cy],
            [cx + radius, cy],
            [cx - radius, cy],
            [cx, cy + radius],
            [cx, cy - radius],
            [cx + 2 * radius, cy],
        ],
        dtype=np.float64,
    )

    model = CircularObstacleModel(
        center_x=cx,
        center_y=cy,
        radius=radius,
    )

    np.testing.assert_array_equal(
        model.blocked_mask(coordinates),
        [True, True, True, True, True, False],
    )


# --------------------------------------------------
# 6. Full coverage and no overlap
# --------------------------------------------------

@pytest.mark.parametrize("count", COUNTS)
def test_circle_full_coverage(count):

    sampling = sample_sunflower(count)

    model = CircularObstacleModel(
        center_x=0.0,
        center_y=0.0,
        radius=1.0,
    )

    assert np.all(
        model.blocked_mask(sampling.coordinates)
    )

    assert evaluate_sampling(
        model,
        sampling,
    ) == 0.0


@pytest.mark.parametrize("count", COUNTS)
def test_circle_no_overlap(count):

    sampling = sample_sunflower(count)

    model = CircularObstacleModel(
        center_x=1.5,
        center_y=0.0,
        radius=0.25,
    )

    assert not np.any(
        model.blocked_mask(sampling.coordinates)
    )

    assert evaluate_sampling(
        model,
        sampling,
    ) == 1.0


def test_circle_tangent_to_disk():

    coordinates = np.array(
        [
            [1.0, 0.0],
            [0.99, 0.0],
            [0.0, 0.0],
            [-1.0, 0.0],
        ],
        dtype=np.float64,
    )

    model = CircularObstacleModel(
        center_x=1.5,
        center_y=0.0,
        radius=0.5,
    )

    np.testing.assert_array_equal(
        model.blocked_mask(coordinates),
        [True, False, False, False],
    )


# --------------------------------------------------
# 7. Radius monotonicity
# --------------------------------------------------

@pytest.mark.parametrize("count", COUNTS)
@pytest.mark.parametrize("cx,cy", CENTERS)
def test_circle_radius_monotonicity(
    count,
    cx,
    cy,
):

    sampling = sample_sunflower(count)

    previous_mask = None

    previous_fraction = None

    for radius in RADII:

        model = CircularObstacleModel(
            center_x=cx,
            center_y=cy,
            radius=radius,
        )

        mask = model.blocked_mask(
            sampling.coordinates
        )

        fraction = evaluate_sampling(
            model,
            sampling,
        )

        if previous_mask is not None:

            assert not np.any(
                previous_mask & ~mask
            )

            assert (
                fraction
                <= previous_fraction + ABS_TOL
            )

        previous_mask = mask

        previous_fraction = fraction


# --------------------------------------------------
# 8. Edge occlusion reference mask
# --------------------------------------------------

@pytest.mark.parametrize("count", COUNTS)
@pytest.mark.parametrize("angle", ANGLES)
@pytest.mark.parametrize("offset", OFFSETS)
def test_edge_reference_mask(
    count,
    angle,
    offset,
):

    sampling = sample_sunflower(count)

    coordinates = sampling.coordinates

    model = EdgeOcclusionModel(
        angle_deg=angle,
        offset=offset,
    )

    projection = reference_projection(
        coordinates,
        angle,
    )

    expected = projection >= offset

    stable = (
        np.abs(projection - offset)
        > ABS_TOL
    )

    actual = model.blocked_mask(coordinates)

    assert actual.shape == (count,)

    assert actual.dtype == np.bool_

    assert np.any(stable)

    np.testing.assert_array_equal(
        actual[stable],
        expected[stable],
    )

    np.testing.assert_array_equal(
        model.visible_mask(coordinates),
        ~actual,
    )


# --------------------------------------------------
# 9. Edge boundary semantics
# --------------------------------------------------

@pytest.mark.parametrize(
    "offset",
    (0.5, 0.75, 0.875, 0.9375),
)
@pytest.mark.parametrize(
    "angle",
    (0, 90, 180, 270),
)
def test_edge_nextafter_boundary(
    offset,
    angle,
):

    values = np.array(
        [
            np.nextafter(offset, -np.inf),
            offset,
            np.nextafter(offset, np.inf),
        ],
        dtype=np.float64,
    )

    normals = {
        0: (1.0, 0.0),
        90: (0.0, 1.0),
        180: (-1.0, 0.0),
        270: (0.0, -1.0),
    }

    normal = np.asarray(
        normals[angle],
        dtype=np.float64,
    )

    coordinates = (
        values[:, None] * normal[None, :]
    )

    model = EdgeOcclusionModel(
        angle_deg=angle,
        offset=offset,
    )

    np.testing.assert_array_equal(
        model.blocked_mask(coordinates),
        [False, True, True],
    )


def test_edge_tangent_boundary():

    coordinates = np.array(
        [
            [np.nextafter(1.0, 0.0), 0.0],
            [1.0, 0.0],
            [0.0, 0.0],
            [-1.0, 0.0],
        ],
        dtype=np.float64,
    )

    model = EdgeOcclusionModel(
        angle_deg=0.0,
        offset=1.0,
    )

    np.testing.assert_array_equal(
        model.blocked_mask(coordinates),
        [False, True, False, False],
    )


# --------------------------------------------------
# 10. Equivalence to straight-edge model
# --------------------------------------------------

@pytest.mark.parametrize("count", COUNTS)
@pytest.mark.parametrize("angle", ANGLES)
@pytest.mark.parametrize("offset", OFFSETS)
def test_edge_straight_equivalence(
    count,
    angle,
    offset,
):

    sampling = sample_sunflower(count)

    edge = EdgeOcclusionModel(
        angle_deg=angle,
        offset=offset,
    )

    straight = StraightEdgeModel(
        angle_deg=angle,
        offset=offset,
    )

    np.testing.assert_array_equal(
        edge.blocked_mask(sampling.coordinates),
        straight.blocked_mask(sampling.coordinates),
    )

    assert evaluate_sampling(
        edge,
        sampling,
    ) == evaluate_sampling(
        straight,
        sampling,
    )


# --------------------------------------------------
# 11. Edge offset monotonicity
# --------------------------------------------------

@pytest.mark.parametrize("count", COUNTS)
@pytest.mark.parametrize("angle", ANGLES)
def test_edge_offset_monotonicity(
    count,
    angle,
):

    sampling = sample_sunflower(count)

    previous_mask = None

    previous_fraction = None

    for offset in OFFSETS:

        model = EdgeOcclusionModel(
            angle_deg=angle,
            offset=offset,
        )

        mask = model.blocked_mask(
            sampling.coordinates
        )

        fraction = evaluate_sampling(
            model,
            sampling,
        )

        if previous_mask is not None:

            assert not np.any(
                mask & ~previous_mask
            )

            assert (
                fraction
                >= previous_fraction - ABS_TOL
            )

        previous_mask = mask

        previous_fraction = fraction


# --------------------------------------------------
# 12. Independent weighted fraction
# --------------------------------------------------

MODELS = (
    CircularObstacleModel(
        center_x=0.15,
        center_y=-0.1,
        radius=0.35,
    ),
    CircularObstacleModel(
        center_x=0.9,
        center_y=0.0,
        radius=0.01,
    ),
    EdgeOcclusionModel(
        angle_deg=37,
        offset=0.9,
    ),
    EdgeOcclusionModel(
        angle_deg=17,
        offset=0.999,
    ),
)

MODEL_IDS = (
    "circle-normal",
    "circle-small",
    "edge-normal",
    "edge-small",
)


@pytest.mark.parametrize("count", COUNTS)
@pytest.mark.parametrize(
    "model",
    MODELS,
    ids=MODEL_IDS,
)
def test_circle_edge_weighted_fraction(
    count,
    model,
):

    sampling = sample_sunflower(count)

    blocked = model.blocked_mask(
        sampling.coordinates
    )

    expected = math.fsum(
        float(weight)
        for weight, is_blocked in zip(
            sampling.weights,
            blocked,
        )
        if not is_blocked
    ) / math.fsum(sampling.weights)

    actual = evaluate_sampling(
        model,
        sampling,
    )

    assert 0.0 <= actual <= 1.0

    assert math.isclose(
        actual,
        expected,
        rel_tol=0.0,
        abs_tol=ABS_TOL,
    )


# --------------------------------------------------
# 13. Input and output isolation
# --------------------------------------------------

@pytest.mark.parametrize("count", COUNTS)
@pytest.mark.parametrize(
    "model",
    MODELS,
    ids=MODEL_IDS,
)
def test_circle_edge_array_isolation(
    count,
    model,
):

    sampling = sample_sunflower(count)

    coordinates = sampling.coordinates.copy()

    before = coordinates.copy()

    first = model.blocked_mask(coordinates)

    second = model.blocked_mask(coordinates)

    visible = model.visible_mask(coordinates)

    np.testing.assert_array_equal(
        coordinates,
        before,
    )

    np.testing.assert_array_equal(
        first,
        second,
    )

    assert not np.shares_memory(first, second)

    assert not np.shares_memory(first, visible)

    assert not np.shares_memory(first, coordinates)