import math

import numpy as np
import pytest

from preprocessing.visibility.occlusion_models import (
    NarrowGapModel,
    ThinObstacleModel,
    OcclusionType,
    evaluate_sampling,
)

from preprocessing.visibility.sampling_candidates import (
    sample_sunflower,
)


ABS_TOL = 1e-12

COUNTS = (16, 64, 256, 1024, 4096)

ANGLES = (0, 17, 45, 90, 137, 180, 270, 359)

CENTERS = (-0.5, 0.0, 0.5)

WIDTHS = (0.0001, 0.001, 0.01, 0.1, 0.5, 1.0)

MODEL_CLASSES = (
    NarrowGapModel,
    ThinObstacleModel,
)


# --------------------------------------------------
# 1. Independent reference projection
# --------------------------------------------------

def reference_projection(coordinates, angle_deg):

    normalized = angle_deg % 360.0

    cardinal_normals = {
        0.0: (1.0, 0.0),
        90.0: (0.0, 1.0),
        180.0: (-1.0, 0.0),
        270.0: (0.0, -1.0),
    }

    if normalized in cardinal_normals:
        nx, ny = cardinal_normals[normalized]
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

def test_narrow_gap_model_type():

    assert (
        NarrowGapModel().model_type
        == OcclusionType.NARROW_GAP
    )


def test_thin_obstacle_model_type():

    assert (
        ThinObstacleModel().model_type
        == OcclusionType.THIN_OBSTACLE
    )


# --------------------------------------------------
# 3. Independent geometric reference masks
# --------------------------------------------------

@pytest.mark.parametrize("count", COUNTS)
@pytest.mark.parametrize("angle", ANGLES)
@pytest.mark.parametrize("center", CENTERS)
@pytest.mark.parametrize("width", WIDTHS)
@pytest.mark.parametrize(
    "model_class",
    MODEL_CLASSES,
    ids=("gap", "thin"),
)
def test_strip_reference_mask(
    count,
    angle,
    center,
    width,
    model_class,
):

    sampling = sample_sunflower(count)

    coordinates = sampling.coordinates

    model = model_class(
        angle_deg=angle,
        center=center,
        width=width,
    )

    projection = reference_projection(
        coordinates,
        angle,
    )

    distance = np.abs(
        projection - center
    )

    half_width = width / 2.0

    if model_class is NarrowGapModel:
        expected = distance >= half_width
    else:
        expected = distance <= half_width

    stable = (
        np.abs(distance - half_width)
        > ABS_TOL
    )

    actual = model.blocked_mask(
        coordinates
    )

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
# 4. Exact boundary semantics
# --------------------------------------------------

@pytest.mark.parametrize(
    "angle",
    (0, 90, 180, 270),
)
@pytest.mark.parametrize(
    "width",
    (0.125, 0.25, 0.5, 1.0),
)
@pytest.mark.parametrize(
    "model_class",
    MODEL_CLASSES,
    ids=("gap", "thin"),
)
def test_strip_exact_boundary(
    angle,
    width,
    model_class,
):

    half_width = width / 2.0

    values = np.array(
        [
            -width,
            -half_width,
            0.0,
            half_width,
            width,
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

    model = model_class(
        angle_deg=angle,
        center=0.0,
        width=width,
    )

    if model_class is NarrowGapModel:
        expected = [
            True, True, False, True, True
        ]
    else:
        expected = [
            False, True, True, True, False
        ]

    np.testing.assert_array_equal(
        model.blocked_mask(coordinates),
        expected,
    )


# --------------------------------------------------
# 5. Adjacent floating-point boundaries
# --------------------------------------------------

@pytest.mark.parametrize(
    "width",
    (0.125, 0.25, 0.5, 1.0),
)
@pytest.mark.parametrize(
    "model_class",
    MODEL_CLASSES,
    ids=("gap", "thin"),
)
def test_strip_nextafter_boundary(
    width,
    model_class,
):

    half_width = width / 2.0

    lower = -half_width

    upper = half_width

    x = np.array(
        [
            np.nextafter(lower, -np.inf),
            lower,
            np.nextafter(lower, np.inf),
            np.nextafter(upper, -np.inf),
            upper,
            np.nextafter(upper, np.inf),
        ],
        dtype=np.float64,
    )

    coordinates = np.column_stack(
        (x, np.zeros_like(x))
    )

    model = model_class(
        angle_deg=0.0,
        center=0.0,
        width=width,
    )

    if model_class is NarrowGapModel:
        expected = [
            True, True, False,
            False, True, True,
        ]
    else:
        expected = [
            False, True, True,
            True, True, False,
        ]

    np.testing.assert_array_equal(
        model.blocked_mask(coordinates),
        expected,
    )


# --------------------------------------------------
# 6. Non-zero center boundaries
# --------------------------------------------------

@pytest.mark.parametrize(
    "center",
    (-0.5, -0.25, 0.25, 0.5),
)
@pytest.mark.parametrize(
    "width",
    (0.125, 0.25, 0.5),
)
@pytest.mark.parametrize(
    "model_class",
    MODEL_CLASSES,
    ids=("gap", "thin"),
)
def test_strip_shifted_center(
    center,
    width,
    model_class,
):

    half_width = width / 2.0

    x = np.array(
        [
            center - width,
            center - half_width,
            center,
            center + half_width,
            center + width,
        ],
        dtype=np.float64,
    )

    coordinates = np.column_stack(
        (x, np.zeros_like(x))
    )

    model = model_class(
        angle_deg=0.0,
        center=center,
        width=width,
    )

    if model_class is NarrowGapModel:
        expected = [
            True, True, False, True, True
        ]
    else:
        expected = [
            False, True, True, True, False
        ]

    np.testing.assert_array_equal(
        model.blocked_mask(coordinates),
        expected,
    )


# --------------------------------------------------
# 7. Complementary relationship
# --------------------------------------------------

@pytest.mark.parametrize("count", COUNTS)
@pytest.mark.parametrize("angle", ANGLES)
@pytest.mark.parametrize("width", WIDTHS)
def test_strip_complement_away_from_boundary(
    count,
    angle,
    width,
):

    sampling = sample_sunflower(count)

    coordinates = sampling.coordinates

    center = 0.125

    gap = NarrowGapModel(
        angle_deg=angle,
        center=center,
        width=width,
    )

    thin = ThinObstacleModel(
        angle_deg=angle,
        center=center,
        width=width,
    )

    gap_mask = gap.blocked_mask(
        coordinates
    )

    thin_mask = thin.blocked_mask(
        coordinates
    )

    projection = reference_projection(
        coordinates,
        angle,
    )

    stable = (
        np.abs(
            np.abs(projection - center)
            - width / 2.0
        )
        > ABS_TOL
    )

    assert np.any(stable)

    np.testing.assert_array_equal(
        gap_mask[stable],
        ~thin_mask[stable],
    )


def test_strip_shared_blocked_boundary():

    coordinates = np.array(
        [
            [-0.25, 0.0],
            [0.25, 0.0],
        ],
        dtype=np.float64,
    )

    gap = NarrowGapModel(
        angle_deg=0.0,
        center=0.0,
        width=0.5,
    )

    thin = ThinObstacleModel(
        angle_deg=0.0,
        center=0.0,
        width=0.5,
    )

    assert np.all(
        gap.blocked_mask(coordinates)
    )

    assert np.all(
        thin.blocked_mask(coordinates)
    )


# --------------------------------------------------
# 8. Width monotonicity
# --------------------------------------------------

@pytest.mark.parametrize("count", COUNTS)
@pytest.mark.parametrize("angle", ANGLES)
@pytest.mark.parametrize(
    "model_class",
    MODEL_CLASSES,
    ids=("gap", "thin"),
)
def test_strip_width_monotonicity(
    count,
    angle,
    model_class,
):

    sampling = sample_sunflower(count)

    previous_mask = None

    previous_fraction = None

    for width in WIDTHS:

        model = model_class(
            angle_deg=angle,
            center=0.0,
            width=width,
        )

        mask = model.blocked_mask(
            sampling.coordinates
        )

        fraction = evaluate_sampling(
            model,
            sampling,
        )

        if previous_mask is not None:

            if model_class is NarrowGapModel:

                assert not np.any(
                    mask & ~previous_mask
                )

                assert (
                    fraction
                    >= previous_fraction - ABS_TOL
                )

            else:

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
# 9. Independent weighted fraction
# --------------------------------------------------

@pytest.mark.parametrize("count", COUNTS)
@pytest.mark.parametrize("width", WIDTHS)
@pytest.mark.parametrize(
    "model_class",
    MODEL_CLASSES,
    ids=("gap", "thin"),
)
def test_strip_weighted_fraction(
    count,
    width,
    model_class,
):

    sampling = sample_sunflower(count)

    model = model_class(
        angle_deg=37.0,
        center=0.15,
        width=width,
    )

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
# 10. Input and output isolation
# --------------------------------------------------

@pytest.mark.parametrize("count", COUNTS)
@pytest.mark.parametrize(
    "model_class",
    MODEL_CLASSES,
    ids=("gap", "thin"),
)
def test_strip_array_isolation(
    count,
    model_class,
):

    sampling = sample_sunflower(count)

    coordinates = sampling.coordinates.copy()

    before = coordinates.copy()

    model = model_class(
        angle_deg=37.0,
        center=0.15,
        width=0.01,
    )

    first = model.blocked_mask(
        coordinates
    )

    second = model.blocked_mask(
        coordinates
    )

    visible = model.visible_mask(
        coordinates
    )

    np.testing.assert_array_equal(
        coordinates,
        before,
    )

    np.testing.assert_array_equal(
        first,
        second,
    )

    assert not np.shares_memory(
        first,
        second,
    )

    assert not np.shares_memory(
        first,
        visible,
    )

    assert not np.shares_memory(
        first,
        coordinates,
    )