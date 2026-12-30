"""Tests for detailed celestial occlusion masks."""

import math

import numpy as np
import pytest

from src.algorithm.visibility.celestial_disk import (
    CelestialDisk,
)

from src.algorithm.visibility.celestial_visibility import (
    CelestialVisibilityEngine,
)

from src.algorithm.visibility.disk_grid_sampling import (
    SUPPORTED_RESOLUTIONS,
    sample_disk_grid,
)

from src.algorithm.visibility.celestial_occlusion_mask import (
    CelestialOcclusionMask,
    OcclusionMaskStatus,
    evaluate_occlusion_mask,
)

from src.model.celestial_visibility import (
    DiskRayStatus,
)


ORIGIN = np.array([10.0, 20.0, 30.0])


class FakeRaycastingEngine:

    def __init__(self, predicate):
        self.predicate = predicate
        self.call_count = 0

    def intersects_any(self, origins, directions):

        self.call_count += 1

        return self.predicate(directions)


def make_samples(resolution=64, altitude=20.0):

    disk = CelestialDisk(
        azimuth_deg=180.0,
        altitude_deg=altitude,
        angular_diameter_deg=0.53,
    )

    return sample_disk_grid(
        disk,
        resolution,
    )


STATUS_PAIRS = [
    (
        DiskRayStatus.CLEAR_IN_MODEL,
        OcclusionMaskStatus.VISIBLE,
        "visible",
    ),
    (
        DiskRayStatus.BLOCKED,
        OcclusionMaskStatus.BLOCKED,
        "blocked",
    ),
    (
        DiskRayStatus.BELOW_HORIZON,
        OcclusionMaskStatus.BELOW_HORIZON,
        "below_horizon",
    ),
    (
        DiskRayStatus.UNKNOWN,
        OcclusionMaskStatus.UNKNOWN,
        "unknown",
    ),
]


@pytest.mark.parametrize(
    "resolution", SUPPORTED_RESOLUTIONS
)
@pytest.mark.parametrize(
    "ray_status,mask_status,name",
    STATUS_PAIRS,
)
def test_uniform_masks(
    resolution,
    ray_status,
    mask_status,
    name,
):

    samples = make_samples(resolution)

    statuses = np.full(
        samples.sample_count,
        ray_status,
        dtype=np.uint8,
    )

    result = CelestialOcclusionMask(
        samples,
        statuses,
    )

    assert result.mask.shape == (
        resolution,
        resolution,
    )

    assert result.mask.dtype == np.uint8
    assert not result.mask.flags.writeable

    assert np.all(
        result.mask[samples.inside_mask]
        == mask_status
    )

    assert np.all(
        result.mask[~samples.inside_mask]
        == OcclusionMaskStatus.OUTSIDE_DISK
    )

    assert getattr(
        result, f"{name}_count"
    ) == samples.sample_count

    assert getattr(
        result, f"{name}_fraction"
    ) == 1.0

    assert result.sampled_fully_clear == (
        mask_status == OcclusionMaskStatus.VISIBLE
    )

    assert result.approximate is True
    assert result.full_visibility_confirmed is False


@pytest.mark.parametrize(
    "resolution", SUPPORTED_RESOLUTIONS
)
def test_mixed_status_reconstruction(resolution):

    samples = make_samples(resolution)

    statuses = np.asarray(
        [
            STATUS_PAIRS[i % 4][0]
            for i in range(samples.sample_count)
        ],
        dtype=np.uint8,
    )

    expected = np.asarray(
        [
            STATUS_PAIRS[i % 4][1]
            for i in range(samples.sample_count)
        ],
        dtype=np.uint8,
    )

    result = CelestialOcclusionMask(
        samples,
        statuses,
    )

    np.testing.assert_array_equal(
        result.mask[
            samples.row_indices,
            samples.column_indices,
        ],
        expected,
    )

    np.testing.assert_array_equal(
        result.mask != OcclusionMaskStatus.OUTSIDE_DISK,
        samples.inside_mask,
    )


@pytest.mark.parametrize(
    "resolution", SUPPORTED_RESOLUTIONS
)
def test_counts_and_fractions(resolution):

    samples = make_samples(resolution)

    statuses = np.asarray(
        [
            STATUS_PAIRS[i % 4][0]
            for i in range(samples.sample_count)
        ],
        dtype=np.uint8,
    )

    result = CelestialOcclusionMask(
        samples,
        statuses,
    )

    counts = [
        result.visible_count,
        result.blocked_count,
        result.below_horizon_count,
        result.unknown_count,
    ]

    fractions = [
        result.visible_fraction,
        result.blocked_fraction,
        result.below_horizon_fraction,
        result.unknown_fraction,
    ]

    assert sum(counts) == result.sample_count

    assert (
        sum(counts) + result.outside_count
        == resolution**2
    )

    assert math.fsum(fractions) == pytest.approx(
        1.0,
        abs=1e-12,
    )

    for count, fraction in zip(
        counts,
        fractions,
        strict=True,
    ):

        assert fraction == pytest.approx(
            count / result.sample_count
        )


@pytest.mark.parametrize(
    "resolution", SUPPORTED_RESOLUTIONS
)
def test_horizontal_occlusion_boundary(resolution):

    samples = make_samples(resolution)

    statuses = np.where(
        samples.coordinates[:, 1] < 0.0,
        DiskRayStatus.BLOCKED,
        DiskRayStatus.CLEAR_IN_MODEL,
    ).astype(np.uint8)

    result = CelestialOcclusionMask(
        samples,
        statuses,
    )

    midpoint = resolution // 2

    upper = result.mask[:midpoint]
    lower = result.mask[midpoint:]

    assert np.all(
        upper[upper != OcclusionMaskStatus.OUTSIDE_DISK]
        == OcclusionMaskStatus.VISIBLE
    )

    assert np.all(
        lower[lower != OcclusionMaskStatus.OUTSIDE_DISK]
        == OcclusionMaskStatus.BLOCKED
    )

    assert result.visible_fraction == 0.5
    assert result.blocked_fraction == 0.5


@pytest.mark.parametrize(
    "resolution", SUPPORTED_RESOLUTIONS
)
def test_vertical_occlusion_boundary(resolution):

    samples = make_samples(resolution)

    statuses = np.where(
        samples.coordinates[:, 0] < 0.0,
        DiskRayStatus.BLOCKED,
        DiskRayStatus.CLEAR_IN_MODEL,
    ).astype(np.uint8)

    result = CelestialOcclusionMask(
        samples,
        statuses,
    )

    midpoint = resolution // 2

    left = result.mask[:, :midpoint]
    right = result.mask[:, midpoint:]

    assert np.all(
        left[left != OcclusionMaskStatus.OUTSIDE_DISK]
        == OcclusionMaskStatus.BLOCKED
    )

    assert np.all(
        right[right != OcclusionMaskStatus.OUTSIDE_DISK]
        == OcclusionMaskStatus.VISIBLE
    )

    assert result.visible_fraction == 0.5
    assert result.blocked_fraction == 0.5


@pytest.mark.parametrize(
    "resolution", SUPPORTED_RESOLUTIONS
)
def test_engine_integration_clear(resolution):

    samples = make_samples(resolution)

    fake = FakeRaycastingEngine(
        lambda directions: np.zeros(
            len(directions),
            dtype=bool,
        )
    )

    engine = CelestialVisibilityEngine(fake)

    result = evaluate_occlusion_mask(
        engine,
        ORIGIN,
        samples,
        np.ones(samples.sample_count, dtype=bool),
    )

    assert result.visible_fraction == 1.0
    assert result.unknown_fraction == 0.0
    assert fake.call_count == 1


@pytest.mark.parametrize(
    "resolution", SUPPORTED_RESOLUTIONS
)
def test_engine_integration_mixed(resolution):

    samples = make_samples(
        resolution,
        altitude=0.0,
    )

    engine = CelestialVisibilityEngine(
        FakeRaycastingEngine(
            lambda directions: directions[:, 0] > 0.0
        )
    )

    coverage = (
        np.arange(samples.sample_count) % 2 == 0
    )

    result = evaluate_occlusion_mask(
        engine,
        ORIGIN,
        samples,
        coverage,
    )

    statuses = engine.classify_directions(
        ORIGIN,
        samples.directions,
        coverage,
    )

    for ray_status, mask_status, name in STATUS_PAIRS:

        expected_count = np.count_nonzero(
            statuses == ray_status
        )

        actual_count = np.count_nonzero(
            result.mask == mask_status
        )

        assert actual_count == expected_count

        assert getattr(
            result, f"{name}_count"
        ) == expected_count

    assert result.visible_count > 0
    assert result.blocked_count > 0
    assert result.below_horizon_count > 0
    assert result.unknown_count > 0


def test_missing_coverage():

    samples = make_samples()

    engine = CelestialVisibilityEngine(
        FakeRaycastingEngine(
            lambda directions: np.zeros(
                len(directions),
                dtype=bool,
            )
        )
    )

    result = evaluate_occlusion_mask(
        engine,
        ORIGIN,
        samples,
    )

    assert result.unknown_fraction == 1.0
    assert result.visible_fraction == 0.0


def test_below_horizon():

    samples = make_samples(altitude=-20.0)

    fake = FakeRaycastingEngine(
        lambda directions: np.ones(
            len(directions),
            dtype=bool,
        )
    )

    engine = CelestialVisibilityEngine(fake)

    result = evaluate_occlusion_mask(
        engine,
        ORIGIN,
        samples,
    )

    assert result.below_horizon_fraction == 1.0
    assert fake.call_count == 0


def test_input_isolation():

    samples = make_samples()

    statuses = np.full(
        samples.sample_count,
        DiskRayStatus.CLEAR_IN_MODEL,
        dtype=np.uint8,
    )

    result = CelestialOcclusionMask(
        samples,
        statuses,
    )

    original = result.mask.copy()

    statuses[:] = DiskRayStatus.BLOCKED

    np.testing.assert_array_equal(
        result.mask,
        original,
    )

    assert result.visible_fraction == 1.0


@pytest.mark.parametrize(
    "invalid_kind",
    [
        "empty",
        "wrong_length",
        "wrong_shape",
        "float",
        "bool",
        "masked",
        "unknown_code",
    ],
)
def test_invalid_statuses(invalid_kind):

    samples = make_samples(16)
    count = samples.sample_count

    valid = np.full(
        count,
        DiskRayStatus.CLEAR_IN_MODEL,
        dtype=np.uint8,
    )

    invalid = {
        "empty": np.array([], dtype=np.uint8),
        "wrong_length": valid[:-1],
        "wrong_shape": valid.reshape(-1, 1),
        "float": valid.astype(float),
        "bool": valid.astype(bool),
        "masked": np.ma.array(valid),
        "unknown_code": np.full(
            count, 255, dtype=np.uint8
        ),
    }

    with pytest.raises(ValueError):

        CelestialOcclusionMask(
            samples,
            invalid[invalid_kind],
        )


def test_invalid_samples():

    with pytest.raises(ValueError):

        CelestialOcclusionMask(
            None,
            np.array([], dtype=np.uint8),
        )


def test_invalid_engine():

    with pytest.raises(ValueError):

        evaluate_occlusion_mask(
            None,
            ORIGIN,
            make_samples(),
        )


def test_invalid_evaluation_samples():

    engine = CelestialVisibilityEngine(
        FakeRaycastingEngine(
            lambda directions: np.zeros(
                len(directions),
                dtype=bool,
            )
        )
    )

    with pytest.raises(ValueError):

        evaluate_occlusion_mask(
            engine,
            ORIGIN,
            None,
        )
