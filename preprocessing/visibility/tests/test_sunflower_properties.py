import math

import numpy as np
import pytest

from preprocessing.visibility.sampling_candidates import (
    SamplingMethod,
    sample_sunflower,
)


ABS_TOL = 1e-12

GOLDEN_ANGLE = math.pi * (
    3.0 - math.sqrt(5.0)
)

SAMPLE_COUNTS = (
    1,
    2,
    3,
    5,
    7,
    16,
    31,
    32,
    64,
    100,
    128,
    256,
    512,
    1000,
    1024,
    2048,
    4096,
)

DISTRIBUTION_COUNTS = (
    64,
    128,
    256,
    512,
    1024,
    2048,
    4096,
)


# --------------------------------------------------
# 1. Independent mathematical reference
# --------------------------------------------------

@pytest.mark.parametrize("count", SAMPLE_COUNTS)
def test_sunflower_reference_coordinates(count):

    sampling = sample_sunflower(count)

    expected = []

    for index in range(count):

        radius = math.sqrt(
            (index + 0.5) / count
        )

        angle = index * GOLDEN_ANGLE

        expected.append(
            (
                radius * math.cos(angle),
                radius * math.sin(angle),
            )
        )

    expected = np.asarray(
        expected,
        dtype=np.float64,
    )

    np.testing.assert_allclose(
        sampling.coordinates,
        expected,
        rtol=0.0,
        atol=ABS_TOL,
    )


# --------------------------------------------------
# 2. Equal-area radial placement
# --------------------------------------------------

@pytest.mark.parametrize("count", SAMPLE_COUNTS)
def test_sunflower_squared_radii(count):

    sampling = sample_sunflower(count)

    coordinates = sampling.coordinates

    squared_radii = np.sum(
        coordinates ** 2,
        axis=1,
    )

    expected = (
        np.arange(count, dtype=np.float64) + 0.5
    ) / count

    np.testing.assert_allclose(
        squared_radii,
        expected,
        rtol=0.0,
        atol=ABS_TOL,
    )


@pytest.mark.parametrize("count", SAMPLE_COUNTS)
def test_sunflower_radial_spacing(count):

    sampling = sample_sunflower(count)

    squared_radii = np.sum(
        sampling.coordinates ** 2,
        axis=1,
    )

    differences = np.diff(squared_radii)

    assert np.all(differences > 0.0)

    np.testing.assert_allclose(
        differences,
        1.0 / count,
        rtol=0.0,
        atol=ABS_TOL,
    )


# --------------------------------------------------
# 3. Golden-angle rotation
# --------------------------------------------------

@pytest.mark.parametrize(
    "count",
    SAMPLE_COUNTS[1:],
)
def test_sunflower_golden_angle(count):

    sampling = sample_sunflower(count)

    coordinates = sampling.coordinates

    first = coordinates[:-1]
    second = coordinates[1:]

    cross = (
        first[:, 0] * second[:, 1]
        - first[:, 1] * second[:, 0]
    )

    dot = np.sum(
        first * second,
        axis=1,
    )

    angles = np.arctan2(cross, dot)

    angles = np.mod(
        angles,
        2.0 * math.pi,
    )

    # Account for floating-point rounding in
    # angle multiplication and reconstruction.
    eps = np.finfo(np.float64).eps

    angle_tolerance = max(
        ABS_TOL,
        4.0 * eps * count * abs(GOLDEN_ANGLE),
    )

    np.testing.assert_allclose(
        angles,
        GOLDEN_ANGLE,
        rtol=0.0,
        atol=angle_tolerance,
    )

# --------------------------------------------------
# 4. Equal weights
# --------------------------------------------------

@pytest.mark.parametrize("count", SAMPLE_COUNTS)
def test_sunflower_equal_weights(count):

    sampling = sample_sunflower(count)

    assert sampling.method == SamplingMethod.SUNFLOWER

    assert sampling.actual_count == count

    assert sampling.seed is None

    np.testing.assert_allclose(
        sampling.weights,
        1.0 / count,
        rtol=0.0,
        atol=ABS_TOL,
    )

    assert math.isclose(
        math.fsum(sampling.weights),
        1.0,
        rel_tol=0.0,
        abs_tol=ABS_TOL,
    )


# --------------------------------------------------
# 5. Unique points strictly inside the disk
# --------------------------------------------------

@pytest.mark.parametrize("count", SAMPLE_COUNTS)
def test_sunflower_unique_interior_points(count):

    sampling = sample_sunflower(count)

    coordinates = sampling.coordinates

    unique_coordinates = np.unique(
        coordinates,
        axis=0,
    )

    assert len(unique_coordinates) == count

    radii = np.hypot(
        coordinates[:, 0],
        coordinates[:, 1],
    )

    assert np.all(radii > 0.0)

    assert np.all(radii < 1.0)


# --------------------------------------------------
# 6. Exact radial CDF discrepancy
# --------------------------------------------------

@pytest.mark.parametrize("count", SAMPLE_COUNTS)
def test_sunflower_radial_cdf_discrepancy(count):

    sampling = sample_sunflower(count)

    squared_radii = np.sum(
        sampling.coordinates ** 2,
        axis=1,
    )

    order = np.argsort(squared_radii)

    squared_radii = squared_radii[order]

    weights = sampling.weights[order]

    cdf_right = np.cumsum(weights)

    cdf_left = np.concatenate(
        (
            np.array([0.0]),
            cdf_right[:-1],
        )
    )

    left_error = np.abs(
        cdf_left - squared_radii
    )

    right_error = np.abs(
        cdf_right - squared_radii
    )

    discrepancy = max(
        float(np.max(left_error)),
        float(np.max(right_error)),
    )

    expected = 1.0 / (2.0 * count)

    assert math.isclose(
        discrepancy,
        expected,
        rel_tol=0.0,
        abs_tol=ABS_TOL,
    )


# --------------------------------------------------
# 7. Exact radial moments
# --------------------------------------------------

@pytest.mark.parametrize("count", SAMPLE_COUNTS)
def test_sunflower_second_radial_moment(count):

    sampling = sample_sunflower(count)

    squared_radii = np.sum(
        sampling.coordinates ** 2,
        axis=1,
    )

    estimated = math.fsum(
        sampling.weights * squared_radii
    )

    assert math.isclose(
        estimated,
        0.5,
        rel_tol=0.0,
        abs_tol=ABS_TOL,
    )


@pytest.mark.parametrize("count", SAMPLE_COUNTS)
def test_sunflower_fourth_radial_moment(count):

    sampling = sample_sunflower(count)

    squared_radii = np.sum(
        sampling.coordinates ** 2,
        axis=1,
    )

    estimated = math.fsum(
        sampling.weights * squared_radii ** 2
    )

    expected = (
        1.0 / 3.0
        - 1.0 / (12.0 * count ** 2)
    )

    assert math.isclose(
        estimated,
        expected,
        rel_tol=0.0,
        abs_tol=ABS_TOL,
    )


# --------------------------------------------------
# 8. Weighted centroid
# --------------------------------------------------

@pytest.mark.parametrize(
    "count",
    DISTRIBUTION_COUNTS,
)
def test_sunflower_centroid_bound(count):

    sampling = sample_sunflower(count)

    x = sampling.coordinates[:, 0]
    y = sampling.coordinates[:, 1]

    mean_x = math.fsum(
        sampling.weights * x
    )

    mean_y = math.fsum(
        sampling.weights * y
    )

    centroid_error = math.hypot(
        mean_x,
        mean_y,
    )

    bound = 1.0 / (
        count * abs(
            math.sin(GOLDEN_ANGLE / 2.0)
        )
    )

    assert centroid_error <= bound + ABS_TOL


# --------------------------------------------------
# 9. Directional second moments
# --------------------------------------------------

@pytest.mark.parametrize(
    "count",
    DISTRIBUTION_COUNTS,
)
def test_sunflower_directional_moments(count):

    sampling = sample_sunflower(count)

    x = sampling.coordinates[:, 0]
    y = sampling.coordinates[:, 1]

    weights = sampling.weights

    mean_x2 = math.fsum(weights * x ** 2)

    mean_y2 = math.fsum(weights * y ** 2)

    mean_xy = math.fsum(weights * x * y)

    anisotropy = math.hypot(
        mean_x2 - mean_y2,
        2.0 * mean_xy,
    )

    bound = 1.0 / (
        count * abs(math.sin(GOLDEN_ANGLE))
    )

    assert anisotropy <= bound + ABS_TOL

    assert math.isclose(
        mean_x2 + mean_y2,
        0.5,
        rel_tol=0.0,
        abs_tol=ABS_TOL,
    )

    assert abs(mean_x2 - 0.25) <= (
        bound / 2.0 + ABS_TOL
    )

    assert abs(mean_y2 - 0.25) <= (
        bound / 2.0 + ABS_TOL
    )

    assert abs(mean_xy) <= (
        bound / 2.0 + ABS_TOL
    )


# --------------------------------------------------
# 10. Deterministic reproducibility
# --------------------------------------------------

@pytest.mark.parametrize("count", SAMPLE_COUNTS)
def test_sunflower_exact_reproducibility(count):

    first = sample_sunflower(count)

    sample_sunflower(count + 1)

    second = sample_sunflower(count)

    assert first is not second

    assert np.array_equal(
        first.coordinates,
        second.coordinates,
    )

    assert np.array_equal(
        first.weights,
        second.weights,
    )

    assert first.requested_count == (
        second.requested_count
    )

    assert first.actual_count == (
        second.actual_count
    )

    assert first.seed == second.seed