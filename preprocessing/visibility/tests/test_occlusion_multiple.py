import math
from itertools import permutations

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
    MultipleBuildingsModel,
    evaluate_sampling,
)

from preprocessing.visibility.sampling_candidates import (
    sample_sunflower,
)


ABS_TOL = 1e-12

COUNTS = (
    1, 2, 16, 64, 256, 1024, 4096
)

BASE_MODELS = (
    StraightEdgeModel(
        angle_deg=0,
        offset=0.35,
    ),
    StraightEdgeModel(
        angle_deg=180,
        offset=0.35,
    ),
    CircularObstacleModel(
        center_x=0.1,
        center_y=-0.1,
        radius=0.35,
    ),
    ThinObstacleModel(
        angle_deg=90,
        center=0.2,
        width=0.1,
    ),
)

COMBINATIONS = (
    (
        FullClearModel(),
    ),
    (
        FullBlockedModel(),
    ),
    (
        BASE_MODELS[0],
    ),
    (
        BASE_MODELS[0],
        BASE_MODELS[1],
    ),
    (
        BASE_MODELS[0],
        BASE_MODELS[2],
    ),
    BASE_MODELS,
    (
        BASE_MODELS[0],
        BASE_MODELS[0],
    ),
    (
        FullClearModel(),
        BASE_MODELS[2],
    ),
    (
        FullBlockedModel(),
        BASE_MODELS[2],
    ),
    (
        BuildingCornerModel(),
        NarrowGapModel(),
        EdgeOcclusionModel(),
    ),
)

COMBINATION_IDS = (
    "full-clear",
    "full-blocked",
    "single",
    "disjoint",
    "partial-overlap",
    "four-models",
    "duplicate",
    "clear-neutral",
    "blocked-dominant",
    "mixed-types",
)


@pytest.fixture(params=COUNTS)
def sampling(request):

    return sample_sunflower(request.param)


@pytest.fixture(
    params=COMBINATIONS,
    ids=COMBINATION_IDS,
)
def components(request):

    return request.param


# --------------------------------------------------
# 1. Model metadata
# --------------------------------------------------

def test_multiple_model_type():

    model = MultipleBuildingsModel(
        models=BASE_MODELS,
    )

    assert isinstance(model, OcclusionModel)

    assert (
        model.model_type
        == OcclusionType.MULTIPLE_BUILDINGS
    )


# --------------------------------------------------
# 2. Independent union reference
# --------------------------------------------------

def test_multiple_reference_union(
    sampling,
    components,
):

    coordinates = sampling.coordinates

    model = MultipleBuildingsModel(
        models=components,
    )

    component_masks = [
        component.blocked_mask(coordinates)
        for component in components
    ]

    expected = np.asarray(
        [
            any(bool(flag) for flag in flags)
            for flags in zip(*component_masks)
        ],
        dtype=np.bool_,
    )

    actual = model.blocked_mask(coordinates)

    assert actual.shape == (
        sampling.actual_count,
    )

    assert actual.dtype == np.bool_

    np.testing.assert_array_equal(
        actual,
        expected,
    )


# --------------------------------------------------
# 3. Mask complementarity
# --------------------------------------------------

def test_multiple_mask_complementarity(
    sampling,
    components,
):

    model = MultipleBuildingsModel(
        models=components,
    )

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

    assert not np.any(blocked & visible)

    assert np.all(blocked | visible)


# --------------------------------------------------
# 4. Weighted fraction
# --------------------------------------------------

def test_multiple_weighted_fraction(
    sampling,
    components,
):

    model = MultipleBuildingsModel(
        models=components,
    )

    blocked = model.blocked_mask(
        sampling.coordinates
    )

    weights = sampling.weights

    expected = math.fsum(
        float(weight)
        for weight, flag in zip(
            weights,
            blocked,
        )
        if not flag
    ) / math.fsum(weights)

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
# 5. Explicit overlapping regions
# --------------------------------------------------

def test_multiple_overlap_not_double_counted():

    coordinates = np.array(
        [
            [-0.5, -0.5],
            [0.5, -0.5],
            [-0.5, 0.5],
            [0.5, 0.5],
        ],
        dtype=np.float64,
    )

    first = StraightEdgeModel(
        angle_deg=0,
        offset=0.0,
    )

    second = StraightEdgeModel(
        angle_deg=90,
        offset=0.0,
    )

    model = MultipleBuildingsModel(
        models=(first, second),
    )

    np.testing.assert_array_equal(
        first.blocked_mask(coordinates),
        [False, True, False, True],
    )

    np.testing.assert_array_equal(
        second.blocked_mask(coordinates),
        [False, False, True, True],
    )

    actual = model.blocked_mask(coordinates)

    np.testing.assert_array_equal(
        actual,
        [False, True, True, True],
    )

    assert np.count_nonzero(actual) == 3


# --------------------------------------------------
# 6. Single-model equivalence
# --------------------------------------------------

@pytest.mark.parametrize(
    "component",
    BASE_MODELS,
)
def test_multiple_single_equivalence(
    sampling,
    component,
):

    model = MultipleBuildingsModel(
        models=(component,),
    )

    np.testing.assert_array_equal(
        model.blocked_mask(sampling.coordinates),
        component.blocked_mask(sampling.coordinates),
    )

    assert evaluate_sampling(
        model,
        sampling,
    ) == evaluate_sampling(
        component,
        sampling,
    )


# --------------------------------------------------
# 7. Idempotence
# --------------------------------------------------

@pytest.mark.parametrize(
    "component",
    BASE_MODELS,
)
def test_multiple_idempotence(
    sampling,
    component,
):

    model = MultipleBuildingsModel(
        models=(component, component, component),
    )

    np.testing.assert_array_equal(
        model.blocked_mask(sampling.coordinates),
        component.blocked_mask(sampling.coordinates),
    )

    assert evaluate_sampling(
        model,
        sampling,
    ) == evaluate_sampling(
        component,
        sampling,
    )


# --------------------------------------------------
# 8. Full-clear neutrality
# --------------------------------------------------

@pytest.mark.parametrize(
    "component",
    BASE_MODELS,
)
def test_multiple_full_clear_neutrality(
    sampling,
    component,
):

    model = MultipleBuildingsModel(
        models=(
            FullClearModel(),
            component,
            FullClearModel(),
        ),
    )

    np.testing.assert_array_equal(
        model.blocked_mask(sampling.coordinates),
        component.blocked_mask(sampling.coordinates),
    )


# --------------------------------------------------
# 9. Full-blocked dominance
# --------------------------------------------------

@pytest.mark.parametrize(
    "component",
    BASE_MODELS,
)
def test_multiple_full_blocked_dominance(
    sampling,
    component,
):

    model = MultipleBuildingsModel(
        models=(
            component,
            FullBlockedModel(),
        ),
    )

    assert np.all(
        model.blocked_mask(sampling.coordinates)
    )

    assert evaluate_sampling(
        model,
        sampling,
    ) == 0.0


# --------------------------------------------------
# 10. Component order invariance
# --------------------------------------------------

def test_multiple_component_order_invariance(
    sampling,
):

    reference = MultipleBuildingsModel(
        models=BASE_MODELS,
    )

    expected_mask = reference.blocked_mask(
        sampling.coordinates
    )

    expected_fraction = evaluate_sampling(
        reference,
        sampling,
    )

    for ordered in permutations(BASE_MODELS):

        model = MultipleBuildingsModel(
            models=ordered,
        )

        np.testing.assert_array_equal(
            model.blocked_mask(sampling.coordinates),
            expected_mask,
        )

        assert evaluate_sampling(
            model,
            sampling,
        ) == expected_fraction


# --------------------------------------------------
# 11. Monotonicity under added obstacles
# --------------------------------------------------

def test_multiple_obstacle_monotonicity(
    sampling,
):

    previous_mask = np.zeros(
        sampling.actual_count,
        dtype=np.bool_,
    )

    previous_fraction = 1.0

    for size in range(
        1,
        len(BASE_MODELS) + 1,
    ):

        model = MultipleBuildingsModel(
            models=BASE_MODELS[:size],
        )

        current_mask = model.blocked_mask(
            sampling.coordinates
        )

        current_fraction = evaluate_sampling(
            model,
            sampling,
        )

        assert not np.any(
            previous_mask & ~current_mask
        )

        assert (
            current_fraction
            <= previous_fraction + ABS_TOL
        )

        previous_mask = current_mask

        previous_fraction = current_fraction


# --------------------------------------------------
# 12. Coordinate permutation invariance
# --------------------------------------------------

def test_multiple_coordinate_permutation(
    sampling,
    components,
):

    model = MultipleBuildingsModel(
        models=components,
    )

    coordinates = sampling.coordinates

    order = np.random.default_rng(
        42
    ).permutation(sampling.actual_count)

    original = model.blocked_mask(
        coordinates
    )

    reordered = model.blocked_mask(
        coordinates[order]
    )

    np.testing.assert_array_equal(
        reordered,
        original[order],
    )


# --------------------------------------------------
# 13. Batch partition invariance
# --------------------------------------------------

def test_multiple_batch_partition(
    sampling,
    components,
):

    model = MultipleBuildingsModel(
        models=components,
    )

    coordinates = sampling.coordinates

    complete = model.blocked_mask(
        coordinates
    )

    parts = np.array_split(
        coordinates,
        min(7, sampling.actual_count),
    )

    combined = np.concatenate(
        [
            model.blocked_mask(part)
            for part in parts
        ]
    )

    np.testing.assert_array_equal(
        combined,
        complete,
    )


# --------------------------------------------------
# 14. Repeated evaluation
# --------------------------------------------------

def test_multiple_reproducibility(
    sampling,
    components,
):

    model = MultipleBuildingsModel(
        models=components,
    )

    first = model.blocked_mask(
        sampling.coordinates
    )

    fraction = evaluate_sampling(
        model,
        sampling,
    )

    for _ in range(3):

        np.testing.assert_array_equal(
            model.blocked_mask(sampling.coordinates),
            first,
        )

        assert evaluate_sampling(
            model,
            sampling,
        ) == fraction


# --------------------------------------------------
# 15. Input and output isolation
# --------------------------------------------------

def test_multiple_array_isolation(
    sampling,
    components,
):

    model = MultipleBuildingsModel(
        models=components,
    )

    coordinates = sampling.coordinates.copy()

    before = coordinates.copy()

    weights_before = sampling.weights.copy()

    first = model.blocked_mask(coordinates)

    second = model.blocked_mask(coordinates)

    visible = model.visible_mask(coordinates)

    evaluate_sampling(model, sampling)

    np.testing.assert_array_equal(
        coordinates,
        before,
    )

    np.testing.assert_array_equal(
        sampling.weights,
        weights_before,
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


# --------------------------------------------------
# 16. Maximum supported component count
# --------------------------------------------------

def test_multiple_maximum_component_count(
    sampling,
):

    component = BASE_MODELS[2]

    model = MultipleBuildingsModel(
        models=(component,) * 128,
    )

    np.testing.assert_array_equal(
        model.blocked_mask(sampling.coordinates),
        component.blocked_mask(sampling.coordinates),
    )

    assert evaluate_sampling(
        model,
        sampling,
    ) == evaluate_sampling(
        component,
        sampling,
    )