import math

import numpy as np
import pytest

from preprocessing.visibility.occlusion_models import (
    StraightEdgeModel,
    BuildingCornerModel,
    OcclusionType,
    evaluate_sampling,
)

from preprocessing.visibility.sampling_candidates import (
    sample_sunflower,
)


ABS_TOL = 1e-12

COUNTS = (16, 64, 256, 1024, 4096)

ANGLES = (0, 17, 45, 90, 137, 180, 270, 359)

OFFSETS = (-0.9, -0.5, 0.0, 0.5, 0.9)


# --------------------------------------------------
# Independent reference implementation
# --------------------------------------------------

def reference_projection(coordinates, angle_deg):

    angle = math.radians(angle_deg % 360.0)

    cardinal_normals = {
        0.0: (1.0, 0.0),
        90.0: (0.0, 1.0),
        180.0: (-1.0, 0.0),
        270.0: (0.0, -1.0),
    }

    normalized = angle_deg % 360.0

    if normalized in cardinal_normals:
        nx, ny = cardinal_normals[normalized]
    else:
        nx = math.cos(angle)
        ny = math.sin(angle)

    return np.asarray(
        [
            math.fsum((float(x) * nx, float(y) * ny))
            for x, y in coordinates
        ],
        dtype=np.float64,
    )


# --------------------------------------------------
# 1. Model metadata
# --------------------------------------------------

def test_straight_edge_model_type():

    model = StraightEdgeModel()

    assert model.model_type == OcclusionType.STRAIGHT_EDGE


def test_building_corner_model_type():

    model = BuildingCornerModel()

    assert model.model_type == OcclusionType.BUILDING_CORNER


# --------------------------------------------------
# 2. Straight-edge reference mask
# --------------------------------------------------

@pytest.mark.parametrize("count", COUNTS)
@pytest.mark.parametrize("angle", ANGLES)
@pytest.mark.parametrize("offset", OFFSETS)
def test_straight_edge_reference_mask(
    count,
    angle,
    offset,
):

    sampling = sample_sunflower(count)

    model = StraightEdgeModel(
        angle_deg=angle,
        offset=offset,
    )

    actual = model.blocked_mask(
        sampling.coordinates
    )

    projection = reference_projection(
        sampling.coordinates,
        angle,
    )

    expected = projection >= offset

    # Avoid ambiguous floating-point comparisons
    # extremely close to the mathematical boundary.
    stable = np.abs(
        projection - offset
    ) > ABS_TOL

    assert np.any(stable)

    assert actual.shape == (count,)

    assert actual.dtype == np.bool_

    np.testing.assert_array_equal(
        actual[stable],
        expected[stable],
    )

    np.testing.assert_array_equal(
        model.visible_mask(sampling.coordinates),
        ~actual,
    )


# --------------------------------------------------
# 3. Exact straight-edge boundaries
# --------------------------------------------------

@pytest.mark.parametrize(
    "angle,coordinates",
    (
        (0, [[-0.5, 0], [0, 0], [0.5, 0]]),
        (90, [[0, -0.5], [0, 0], [0, 0.5]]),
        (180, [[0.5, 0], [0, 0], [-0.5, 0]]),
        (270, [[0, 0.5], [0, 0], [0, -0.5]]),
    ),
)
def test_straight_edge_exact_boundary(
    angle,
    coordinates,
):

    model = StraightEdgeModel(
        angle_deg=angle,
        offset=0.0,
    )

    actual = model.blocked_mask(
        np.asarray(coordinates, dtype=np.float64)
    )

    np.testing.assert_array_equal(
        actual,
        [False, True, True],
    )


@pytest.mark.parametrize(
    "offset",
    (-0.5, 0.0, 0.5),
)
def test_straight_edge_nextafter_boundary(offset):

    coordinates = np.array(
        [
            [np.nextafter(offset, -np.inf), 0.0],
            [offset, 0.0],
            [np.nextafter(offset, np.inf), 0.0],
        ],
        dtype=np.float64,
    )

    model = StraightEdgeModel(
        angle_deg=0.0,
        offset=offset,
    )

    np.testing.assert_array_equal(
        model.blocked_mask(coordinates),
        [False, True, True],
    )


# --------------------------------------------------
# 4. Straight-edge extreme offsets
# --------------------------------------------------

@pytest.mark.parametrize(
    "offset,expected",
    (
        (-1.0, [True, True, True]),
        (1.0, [False, False, True]),
    ),
)
def test_straight_edge_extreme_offsets(
    offset,
    expected,
):

    coordinates = np.array(
        [
            [-1.0, 0.0],
            [0.0, 0.0],
            [1.0, 0.0],
        ],
        dtype=np.float64,
    )

    model = StraightEdgeModel(
        angle_deg=0.0,
        offset=offset,
    )

    np.testing.assert_array_equal(
        model.blocked_mask(coordinates),
        expected,
    )


# --------------------------------------------------
# 5. Building-corner reference mask
# --------------------------------------------------

CORNER_ANGLES = (
    (0, 90),
    (90, 180),
    (180, 270),
    (270, 0),
    (17, 107),
    (37, 143),
    (45, 135),
    (0, 180),
)

CORNER_OFFSETS = (
    (0.0, 0.0),
    (0.2, 0.3),
    (-0.2, -0.3),
    (-0.4, 0.4),
)


@pytest.mark.parametrize("count", COUNTS)
@pytest.mark.parametrize(
    "angle1,angle2",
    CORNER_ANGLES,
)
@pytest.mark.parametrize(
    "offset1,offset2",
    CORNER_OFFSETS,
)
def test_building_corner_reference_mask(
    count,
    angle1,
    angle2,
    offset1,
    offset2,
):

    sampling = sample_sunflower(count)

    model = BuildingCornerModel(
        angle1_deg=angle1,
        offset1=offset1,
        angle2_deg=angle2,
        offset2=offset2,
    )

    p1 = reference_projection(
        sampling.coordinates,
        angle1,
    )

    p2 = reference_projection(
        sampling.coordinates,
        angle2,
    )

    expected = (
        (p1 >= offset1)
        & (p2 >= offset2)
    )

    stable = (
        (np.abs(p1 - offset1) > ABS_TOL)
        & (np.abs(p2 - offset2) > ABS_TOL)
    )

    actual = model.blocked_mask(
        sampling.coordinates
    )

    assert np.any(stable)

    assert actual.shape == (count,)

    assert actual.dtype == np.bool_

    np.testing.assert_array_equal(
        actual[stable],
        expected[stable],
    )

    np.testing.assert_array_equal(
        model.visible_mask(sampling.coordinates),
        ~actual,
    )


# --------------------------------------------------
# 6. Building-corner logical AND
# --------------------------------------------------

def test_building_corner_logical_and():

    coordinates = np.array(
        [
            [0.5, 0.5],
            [-0.5, 0.5],
            [-0.5, -0.5],
            [0.5, -0.5],
            [0.0, 0.0],
            [0.5, 0.0],
            [0.0, 0.5],
            [-0.5, 0.0],
            [0.0, -0.5],
        ],
        dtype=np.float64,
    )

    model = BuildingCornerModel(
        angle1_deg=0.0,
        offset1=0.0,
        angle2_deg=90.0,
        offset2=0.0,
    )

    expected = [
        True,
        False,
        False,
        False,
        True,
        True,
        True,
        False,
        False,
    ]

    np.testing.assert_array_equal(
        model.blocked_mask(coordinates),
        expected,
    )


# --------------------------------------------------
# 7. Building-corner boundary precision
# --------------------------------------------------

@pytest.mark.parametrize(
    "offset",
    (-0.25, 0.0, 0.25),
)
def test_building_corner_nextafter_boundary(offset):

    below = np.nextafter(offset, -np.inf)

    above = np.nextafter(offset, np.inf)

    coordinates = np.array(
        [
            [below, above],
            [above, below],
            [offset, offset],
            [above, above],
            [below, below],
        ],
        dtype=np.float64,
    )

    model = BuildingCornerModel(
        angle1_deg=0.0,
        offset1=offset,
        angle2_deg=90.0,
        offset2=offset,
    )

    np.testing.assert_array_equal(
        model.blocked_mask(coordinates),
        [False, False, True, True, False],
    )


# --------------------------------------------------
# 8. Exchange of half-plane conditions
# --------------------------------------------------

@pytest.mark.parametrize("count", COUNTS)
@pytest.mark.parametrize(
    "angle1,angle2",
    CORNER_ANGLES,
)
def test_building_corner_condition_exchange(
    count,
    angle1,
    angle2,
):

    sampling = sample_sunflower(count)

    first = BuildingCornerModel(
        angle1_deg=angle1,
        offset1=0.15,
        angle2_deg=angle2,
        offset2=-0.25,
    )

    second = BuildingCornerModel(
        angle1_deg=angle2,
        offset1=-0.25,
        angle2_deg=angle1,
        offset2=0.15,
    )

    np.testing.assert_array_equal(
        first.blocked_mask(sampling.coordinates),
        second.blocked_mask(sampling.coordinates),
    )


# --------------------------------------------------
# 9. Independent weighted fraction
# --------------------------------------------------

@pytest.mark.parametrize("count", COUNTS)
@pytest.mark.parametrize(
    "model",
    (
        StraightEdgeModel(
            angle_deg=37,
            offset=0.15,
        ),
        BuildingCornerModel(
            angle1_deg=17,
            offset1=-0.1,
            angle2_deg=107,
            offset2=0.2,
        ),
    ),
    ids=("straight-edge", "building-corner"),
)
def test_halfplane_weighted_fraction(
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