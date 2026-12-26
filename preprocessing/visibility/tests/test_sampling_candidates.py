import math

import numpy as np
import pytest

from preprocessing.visibility.sampling_candidates import (
    SamplingMethod,
    SamplingResult,
)


SAMPLE_COUNTS = (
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

RANDOM_SEEDS = (
    0,
    1,
    42,
)

ABS_TOL = 1e-12


# --------------------------------------------------
# C-1-1. Result metadata
# --------------------------------------------------

@pytest.mark.parametrize(
    "count",
    SAMPLE_COUNTS,
)
def test_sampling_result_metadata(
    sampling_method,
    make_sampling,
    count,
):
    name, _, randomized = sampling_method

    sampling = make_sampling(
        sampling_method,
        count,
        seed=42,
    )

    assert isinstance(
        sampling,
        SamplingResult,
    )

    assert sampling.method == SamplingMethod(name)

    assert sampling.requested_count == count

    assert sampling.actual_count > 0

    assert isinstance(
        sampling.actual_count,
        (int, np.integer),
    )

    if name != "grid":
        assert sampling.actual_count == count

    if randomized:
        assert sampling.seed == 42
    else:
        assert sampling.seed is None


# --------------------------------------------------
# C-1-2. Coordinate array contract
# --------------------------------------------------

@pytest.mark.parametrize(
    "count",
    SAMPLE_COUNTS,
)
def test_coordinate_array_contract(
    sampling_method,
    make_sampling,
    count,
):
    sampling = make_sampling(
        sampling_method,
        count,
    )

    coordinates = sampling.coordinates

    assert isinstance(
        coordinates,
        np.ndarray,
    )

    assert coordinates.shape == (
        sampling.actual_count,
        2,
    )

    assert coordinates.ndim == 2

    assert coordinates.dtype == np.float64

    assert np.all(
        np.isfinite(coordinates)
    )


# --------------------------------------------------
# C-1-3. Unit disk containment
# --------------------------------------------------

@pytest.mark.parametrize(
    "count",
    SAMPLE_COUNTS,
)
def test_coordinates_inside_unit_disk(
    sampling_method,
    make_sampling,
    count,
):
    sampling = make_sampling(
        sampling_method,
        count,
    )

    coordinates = sampling.coordinates

    radii = np.hypot(
        coordinates[:, 0],
        coordinates[:, 1],
    )

    assert np.all(
        radii >= 0.0
    )

    assert np.all(
        radii <= 1.0 + ABS_TOL
    )


# --------------------------------------------------
# C-1-4. Weight array contract
# --------------------------------------------------

@pytest.mark.parametrize(
    "count",
    SAMPLE_COUNTS,
)
def test_weight_array_contract(
    sampling_method,
    make_sampling,
    count,
):
    sampling = make_sampling(
        sampling_method,
        count,
    )

    weights = sampling.weights

    assert isinstance(
        weights,
        np.ndarray,
    )

    assert weights.shape == (
        sampling.actual_count,
    )

    assert weights.ndim == 1

    assert weights.dtype == np.float64

    assert np.all(
        np.isfinite(weights)
    )

    assert np.all(
        weights >= 0.0
    )

    assert np.any(
        weights > 0.0
    )


# --------------------------------------------------
# C-1-5. Weight normalization
# --------------------------------------------------

@pytest.mark.parametrize(
    "count",
    SAMPLE_COUNTS,
)
def test_weight_normalization(
    sampling_method,
    make_sampling,
    count,
):
    sampling = make_sampling(
        sampling_method,
        count,
    )

    numpy_total = float(
        np.sum(
            sampling.weights,
            dtype=np.float64,
        )
    )

    reference_total = math.fsum(
        float(weight)
        for weight in sampling.weights
    )

    assert math.isclose(
        numpy_total,
        1.0,
        rel_tol=0.0,
        abs_tol=ABS_TOL,
    )

    assert math.isclose(
        reference_total,
        1.0,
        rel_tol=0.0,
        abs_tol=ABS_TOL,
    )

    assert math.isclose(
        numpy_total,
        reference_total,
        rel_tol=0.0,
        abs_tol=ABS_TOL,
    )


# --------------------------------------------------
# C-1-6. Read-only array contract
# --------------------------------------------------

@pytest.mark.parametrize(
    "count",
    SAMPLE_COUNTS,
)
def test_sampling_arrays_are_readonly(
    sampling_method,
    make_sampling,
    count,
):
    sampling = make_sampling(
        sampling_method,
        count,
    )

    assert not sampling.coordinates.flags.writeable

    assert not sampling.weights.flags.writeable

    coordinates_before = (
        sampling.coordinates.copy()
    )

    weights_before = (
        sampling.weights.copy()
    )

    with pytest.raises(ValueError):
        sampling.coordinates[0, 0] = 999.0

    with pytest.raises(ValueError):
        sampling.weights[0] = 999.0

    assert np.array_equal(
        sampling.coordinates,
        coordinates_before,
    )

    assert np.array_equal(
        sampling.weights,
        weights_before,
    )


# --------------------------------------------------
# C-1-7. Seed metadata
# --------------------------------------------------

@pytest.mark.parametrize(
    "seed",
    RANDOM_SEEDS,
)
def test_seed_metadata(
    sampling_method,
    make_sampling,
    seed,
):
    _, _, randomized = sampling_method

    sampling = make_sampling(
        sampling_method,
        128,
        seed=seed,
    )

    if randomized:
        assert sampling.seed == seed
    else:
        assert sampling.seed is None


# --------------------------------------------------
# C-1-8. Independence of generated results
# --------------------------------------------------

@pytest.mark.parametrize(
    "count",
    (16, 128, 1024),
)
def test_generated_result_memory_isolation(
    sampling_method,
    make_sampling,
    count,
):
    first = make_sampling(
        sampling_method,
        count,
        seed=42,
    )

    second = make_sampling(
        sampling_method,
        count,
        seed=42,
    )

    assert first is not second

    assert not np.shares_memory(
        first.coordinates,
        second.coordinates,
    )

    assert not np.shares_memory(
        first.weights,
        second.weights,
    )

    assert not np.shares_memory(
        first.coordinates,
        first.weights,
    )

    assert not np.shares_memory(
        second.coordinates,
        second.weights,
    )