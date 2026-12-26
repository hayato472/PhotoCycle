import math

import numpy as np
import pytest

from preprocessing.visibility.occlusion_models import (
    OcclusionModel,
    OcclusionType,
    FullClearModel,
    FullBlockedModel,
    StraightEdgeModel,
    BuildingCornerModel,
    NarrowGapModel,
    ThinObstacleModel,
    CircularObstacleModel,
    EdgeOcclusionModel,
    estimate_visible_fraction,
    estimate_blocked_fraction,
    evaluate_sampling,
)

from preprocessing.visibility.sampling_candidates import (
    sample_sunflower,
)


ABS_TOL = 1e-12

COUNTS = (
    1, 2, 16, 64, 256, 1024, 4096
)

MODELS = (
    FullClearModel(),
    FullBlockedModel(),
    StraightEdgeModel(
        angle_deg=37.0,
        offset=0.15,
    ),
    BuildingCornerModel(
        angle1_deg=17.0,
        offset1=-0.1,
        angle2_deg=107.0,
        offset2=0.2,
    ),
    NarrowGapModel(
        angle_deg=23.0,
        center=0.1,
        width=0.08,
    ),
    ThinObstacleModel(
        angle_deg=61.0,
        center=-0.1,
        width=0.03,
    ),
    CircularObstacleModel(
        center_x=0.15,
        center_y=-0.1,
        radius=0.35,
    ),
    EdgeOcclusionModel(
        angle_deg=17.0,
        offset=0.95,
    ),
)

MODEL_IDS = (
    "full-clear",
    "full-blocked",
    "straight-edge",
    "building-corner",
    "narrow-gap",
    "thin-obstacle",
    "circular-obstacle",
    "edge-occlusion",
)


@pytest.fixture(
    params=MODELS,
    ids=MODEL_IDS,
)
def model(request):

    return request.param


@pytest.fixture(params=COUNTS)
def sampling(request):

    return sample_sunflower(request.param)


# --------------------------------------------------
# 1. Common interface
# --------------------------------------------------

def test_common_interface(model):

    assert isinstance(
        model,
        OcclusionModel,
    )

    assert isinstance(
        model.model_type,
        OcclusionType,
    )

    assert callable(model.blocked_mask)

    assert callable(model.visible_mask)


# --------------------------------------------------
# 2. Unique model types
# --------------------------------------------------

def test_unique_model_types():

    model_types = [
        model.model_type
        for model in MODELS
    ]

    assert len(model_types) == 8

    assert len(set(model_types)) == 8


# --------------------------------------------------
# 3. Mask output contract
# --------------------------------------------------

def test_mask_output_contract(
    model,
    sampling,
):

    coordinates = sampling.coordinates

    blocked = model.blocked_mask(
        coordinates
    )

    visible = model.visible_mask(
        coordinates
    )

    count = sampling.actual_count

    assert isinstance(blocked, np.ndarray)

    assert isinstance(visible, np.ndarray)

    assert blocked.shape == (count,)

    assert visible.shape == (count,)

    assert blocked.dtype == np.bool_

    assert visible.dtype == np.bool_


# --------------------------------------------------
# 4. Mask complementarity
# --------------------------------------------------

def test_mask_complementarity(
    model,
    sampling,
):

    blocked = model.blocked_mask(
        sampling.coordinates
    )

    visible = model.visible_mask(
        sampling.coordinates
    )

    np.testing.assert_array_equal(
        visible,
        ~blocked,
    )

    assert not np.any(
        blocked & visible
    )

    assert np.all(
        blocked | visible
    )

    assert (
        np.count_nonzero(blocked)
        + np.count_nonzero(visible)
        == sampling.actual_count
    )


# --------------------------------------------------
# 5. Fraction range
# --------------------------------------------------

def test_fraction_range(
    model,
    sampling,
):

    blocked = model.blocked_mask(
        sampling.coordinates
    )

    visible_fraction = estimate_visible_fraction(
        blocked,
        sampling.weights,
    )

    blocked_fraction = estimate_blocked_fraction(
        blocked,
        sampling.weights,
    )

    evaluated = evaluate_sampling(
        model,
        sampling,
    )

    for fraction in (
        visible_fraction,
        blocked_fraction,
        evaluated,
    ):

        assert math.isfinite(fraction)

        assert 0.0 <= fraction <= 1.0


# --------------------------------------------------
# 6. Fraction conservation
# --------------------------------------------------

def test_fraction_conservation(
    model,
    sampling,
):

    blocked = model.blocked_mask(
        sampling.coordinates
    )

    visible_fraction = estimate_visible_fraction(
        blocked,
        sampling.weights,
    )

    blocked_fraction = estimate_blocked_fraction(
        blocked,
        sampling.weights,
    )

    assert math.isclose(
        visible_fraction + blocked_fraction,
        1.0,
        rel_tol=0.0,
        abs_tol=ABS_TOL,
    )


# --------------------------------------------------
# 7. Independent weighted aggregation
# --------------------------------------------------

def test_independent_weighted_fraction(
    model,
    sampling,
):

    blocked = model.blocked_mask(
        sampling.coordinates
    )

    weights = sampling.weights

    total = math.fsum(
        float(weight)
        for weight in weights
    )

    expected_visible = math.fsum(
        float(weight)
        for weight, flag in zip(
            weights,
            blocked,
        )
        if not flag
    ) / total

    expected_blocked = math.fsum(
        float(weight)
        for weight, flag in zip(
            weights,
            blocked,
        )
        if flag
    ) / total

    actual_visible = estimate_visible_fraction(
        blocked,
        weights,
    )

    actual_blocked = estimate_blocked_fraction(
        blocked,
        weights,
    )

    assert math.isclose(
        actual_visible,
        expected_visible,
        rel_tol=0.0,
        abs_tol=ABS_TOL,
    )

    assert math.isclose(
        actual_blocked,
        expected_blocked,
        rel_tol=0.0,
        abs_tol=ABS_TOL,
    )

    assert math.isclose(
        evaluate_sampling(model, sampling),
        expected_visible,
        rel_tol=0.0,
        abs_tol=ABS_TOL,
    )


# --------------------------------------------------
# 8. Uniform weight count equivalence
# --------------------------------------------------

def test_uniform_weight_count_equivalence(
    model,
    sampling,
):

    visible = model.visible_mask(
        sampling.coordinates
    )

    expected = (
        np.count_nonzero(visible)
        / sampling.actual_count
    )

    actual = evaluate_sampling(
        model,
        sampling,
    )

    assert math.isclose(
        actual,
        expected,
        rel_tol=0.0,
        abs_tol=ABS_TOL,
    )


# --------------------------------------------------
# 9. Repeated evaluation
# --------------------------------------------------

def test_repeated_evaluation(
    model,
    sampling,
):

    first_mask = model.blocked_mask(
        sampling.coordinates
    )

    first_fraction = evaluate_sampling(
        model,
        sampling,
    )

    for _ in range(3):

        current_mask = model.blocked_mask(
            sampling.coordinates
        )

        current_fraction = evaluate_sampling(
            model,
            sampling,
        )

        np.testing.assert_array_equal(
            current_mask,
            first_mask,
        )

        assert current_fraction == first_fraction


# --------------------------------------------------
# 10. Coordinate permutation invariance
# --------------------------------------------------

def test_coordinate_permutation_invariance(
    model,
    sampling,
):

    coordinates = sampling.coordinates

    weights = sampling.weights

    rng = np.random.default_rng(42)

    order = rng.permutation(
        sampling.actual_count
    )

    original_mask = model.blocked_mask(
        coordinates
    )

    permuted_mask = model.blocked_mask(
        coordinates[order]
    )

    np.testing.assert_array_equal(
        permuted_mask,
        original_mask[order],
    )

    original_fraction = estimate_visible_fraction(
        original_mask,
        weights,
    )

    permuted_fraction = estimate_visible_fraction(
        permuted_mask,
        weights[order],
    )

    assert math.isclose(
        original_fraction,
        permuted_fraction,
        rel_tol=0.0,
        abs_tol=ABS_TOL,
    )


# --------------------------------------------------
# 11. Batch partition invariance
# --------------------------------------------------

def test_batch_partition_invariance(
    model,
    sampling,
):

    coordinates = sampling.coordinates

    complete_mask = model.blocked_mask(
        coordinates
    )

    parts = np.array_split(
        coordinates,
        min(7, sampling.actual_count),
    )

    combined_mask = np.concatenate(
        [
            model.blocked_mask(part)
            for part in parts
        ]
    )

    np.testing.assert_array_equal(
        complete_mask,
        combined_mask,
    )


# --------------------------------------------------
# 12. Input data preservation
# --------------------------------------------------

def test_input_data_preservation(
    model,
    sampling,
):

    coordinates_before = (
        sampling.coordinates.copy()
    )

    weights_before = (
        sampling.weights.copy()
    )

    model.blocked_mask(
        sampling.coordinates
    )

    model.visible_mask(
        sampling.coordinates
    )

    evaluate_sampling(
        model,
        sampling,
    )

    np.testing.assert_array_equal(
        sampling.coordinates,
        coordinates_before,
    )

    np.testing.assert_array_equal(
        sampling.weights,
        weights_before,
    )

    assert not sampling.coordinates.flags.writeable

    assert not sampling.weights.flags.writeable


# --------------------------------------------------
# 13. Output memory independence
# --------------------------------------------------

def test_output_memory_independence(
    model,
    sampling,
):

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

    assert not np.shares_memory(
        first,
        sampling.weights,
    )


# --------------------------------------------------
# 14. Model evaluation order independence
# --------------------------------------------------

@pytest.mark.parametrize("count", COUNTS)
def test_model_evaluation_order_independence(
    count,
):

    sampling = sample_sunflower(count)

    forward = {
        model.model_type: evaluate_sampling(
            model,
            sampling,
        )
        for model in MODELS
    }

    reverse = {
        model.model_type: evaluate_sampling(
            model,
            sampling,
        )
        for model in reversed(MODELS)
    }

    assert forward == reverse