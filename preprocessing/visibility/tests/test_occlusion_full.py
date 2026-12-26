import numpy as np
import pytest

from preprocessing.visibility.occlusion_models import (
    FullClearModel,
    FullBlockedModel,
    OcclusionType,
    estimate_visible_fraction,
    estimate_blocked_fraction,
    evaluate_sampling,
)

from preprocessing.visibility.sampling_candidates import (
    sample_sunflower,
)


SAMPLE_COUNTS = (
    1,
    2,
    3,
    7,
    16,
    32,
    64,
    128,
    256,
    512,
    1024,
    2048,
    4096,
)

MODEL_CASES = (
    pytest.param(
        (
            FullClearModel,
            OcclusionType.FULL_CLEAR,
            False,
            1.0,
        ),
        id="full-clear",
    ),
    pytest.param(
        (
            FullBlockedModel,
            OcclusionType.FULL_BLOCKED,
            True,
            0.0,
        ),
        id="full-blocked",
    ),
)

@pytest.fixture(params=MODEL_CASES)
def full_model_case(request):

    model_class, model_type, blocked, visible = (
        request.param
    )

    return (
        model_class(),
        model_type,
        blocked,
        visible,
    )


# --------------------------------------------------
# 1. Model metadata
# --------------------------------------------------

def test_full_model_type(full_model_case):

    model, model_type, _, _ = full_model_case

    assert model.model_type == model_type


# --------------------------------------------------
# 2. Blocked mask
# --------------------------------------------------

@pytest.mark.parametrize("count", SAMPLE_COUNTS)
def test_full_model_blocked_mask(
    full_model_case,
    count,
):

    model, _, blocked, _ = full_model_case

    sampling = sample_sunflower(count)

    mask = model.blocked_mask(
        sampling.coordinates
    )

    assert isinstance(mask, np.ndarray)

    assert mask.shape == (count,)

    assert mask.dtype == np.bool_

    expected = np.full(
        count,
        blocked,
        dtype=np.bool_,
    )

    np.testing.assert_array_equal(
        mask,
        expected,
    )


# --------------------------------------------------
# 3. Visible mask
# --------------------------------------------------

@pytest.mark.parametrize("count", SAMPLE_COUNTS)
def test_full_model_visible_mask(
    full_model_case,
    count,
):

    model, _, blocked, _ = full_model_case

    sampling = sample_sunflower(count)

    mask = model.visible_mask(
        sampling.coordinates
    )

    expected = np.full(
        count,
        not blocked,
        dtype=np.bool_,
    )

    assert mask.shape == (count,)

    assert mask.dtype == np.bool_

    np.testing.assert_array_equal(
        mask,
        expected,
    )


# --------------------------------------------------
# 4. Mask complement
# --------------------------------------------------

@pytest.mark.parametrize("count", SAMPLE_COUNTS)
def test_full_model_mask_complement(
    full_model_case,
    count,
):

    model, _, _, _ = full_model_case

    sampling = sample_sunflower(count)

    blocked = model.blocked_mask(
        sampling.coordinates
    )

    visible = model.visible_mask(
        sampling.coordinates
    )

    np.testing.assert_array_equal(
        visible,
        np.logical_not(blocked),
    )

    assert not np.any(
        blocked & visible
    )

    assert np.all(
        blocked | visible
    )


# --------------------------------------------------
# 5. Exact visible fraction
# --------------------------------------------------

@pytest.mark.parametrize("count", SAMPLE_COUNTS)
def test_full_model_visible_fraction(
    full_model_case,
    count,
):

    model, _, _, expected = full_model_case

    sampling = sample_sunflower(count)

    blocked = model.blocked_mask(
        sampling.coordinates
    )

    fraction = estimate_visible_fraction(
        blocked,
        sampling.weights,
    )

    assert fraction == expected


# --------------------------------------------------
# 6. Exact blocked fraction
# --------------------------------------------------

@pytest.mark.parametrize("count", SAMPLE_COUNTS)
def test_full_model_blocked_fraction(
    full_model_case,
    count,
):

    model, _, _, expected = full_model_case

    sampling = sample_sunflower(count)

    blocked = model.blocked_mask(
        sampling.coordinates
    )

    fraction = estimate_blocked_fraction(
        blocked,
        sampling.weights,
    )

    assert fraction == 1.0 - expected


# --------------------------------------------------
# 7. Integrated sampling evaluation
# --------------------------------------------------

@pytest.mark.parametrize("count", SAMPLE_COUNTS)
def test_full_model_evaluate_sampling(
    full_model_case,
    count,
):

    model, _, _, expected = full_model_case

    sampling = sample_sunflower(count)

    result = evaluate_sampling(
        model,
        sampling,
    )

    assert result == expected


# --------------------------------------------------
# 8. Non-uniform and zero weights
# --------------------------------------------------

@pytest.mark.parametrize(
    "weights",
    (
        (0.25, 0.25, 0.25, 0.25),
        (0.1, 0.2, 0.3, 0.4),
        (1.0, 0.0, 0.0, 0.0),
        (0.0, 0.3, 0.0, 0.7),
        (0.0, 0.2, 0.3, 0.5),
        (1e-15, 0.0, 0.0, 1.0 - 1e-15),
    ),
)
def test_full_model_arbitrary_weights(
    full_model_case,
    weights,
):

    model, _, _, expected = full_model_case

    coordinates = np.array(
        [
            [-0.5, 0.0],
            [0.5, 0.0],
            [0.0, -0.5],
            [0.0, 0.5],
        ],
        dtype=np.float64,
    )

    weights = np.asarray(
        weights,
        dtype=np.float64,
    )

    blocked = model.blocked_mask(
        coordinates
    )

    visible_fraction = estimate_visible_fraction(
        blocked,
        weights,
    )

    blocked_fraction = estimate_blocked_fraction(
        blocked,
        weights,
    )

    assert visible_fraction == expected

    assert blocked_fraction == 1.0 - expected

    assert visible_fraction + blocked_fraction == 1.0


# --------------------------------------------------
# 9. Center and disk boundary
# --------------------------------------------------

def test_full_model_boundary_coordinates(
    full_model_case,
):

    model, _, blocked, _ = full_model_case

    angles = np.linspace(
        0.0,
        2.0 * np.pi,
        360,
        endpoint=False,
    )

    boundary = np.column_stack(
        (
            np.cos(angles),
            np.sin(angles),
        )
    )

    near_boundary = (
        boundary * np.nextafter(1.0, 0.0)
    )

    coordinates = np.vstack(
        (
            [[0.0, 0.0]],
            [[1.0, 0.0]],
            [[-1.0, 0.0]],
            [[0.0, 1.0]],
            [[0.0, -1.0]],
            boundary,
            near_boundary,
        )
    )

    mask = model.blocked_mask(
        coordinates
    )

    assert mask.shape == (
        len(coordinates),
    )

    assert np.all(mask == blocked)


# --------------------------------------------------
# 10. Input data isolation
# --------------------------------------------------

@pytest.mark.parametrize("count", SAMPLE_COUNTS)
def test_full_model_input_isolation(
    full_model_case,
    count,
):

    model, _, _, _ = full_model_case

    sampling = sample_sunflower(count)

    coordinates = sampling.coordinates.copy()

    weights = sampling.weights.copy()

    coordinates_before = coordinates.copy()

    weights_before = weights.copy()

    blocked = model.blocked_mask(
        coordinates
    )

    model.visible_mask(coordinates)

    estimate_visible_fraction(
        blocked,
        weights,
    )

    estimate_blocked_fraction(
        blocked,
        weights,
    )

    np.testing.assert_array_equal(
        coordinates,
        coordinates_before,
    )

    np.testing.assert_array_equal(
        weights,
        weights_before,
    )


# --------------------------------------------------
# 11. Independent output arrays
# --------------------------------------------------

@pytest.mark.parametrize("count", SAMPLE_COUNTS)
def test_full_model_output_isolation(
    full_model_case,
    count,
):

    model, _, _, _ = full_model_case

    sampling = sample_sunflower(count)

    first = model.blocked_mask(
        sampling.coordinates
    )

    second = model.blocked_mask(
        sampling.coordinates
    )

    visible = model.visible_mask(
        sampling.coordinates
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
        sampling.coordinates,
    )

    np.testing.assert_array_equal(
        first,
        second,
    )