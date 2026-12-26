"""Tests for sampled celestial visibility."""

import math

import numpy as np
import pytest

from src.algorithm.visibility.celestial_disk import (
    CelestialDisk,
)

from src.algorithm.visibility.disk_sampling import (
    SamplingQuality,
    sample_disk,
)

from src.algorithm.visibility.celestial_visibility import (
    CelestialVisibilityEngine,
)

from src.model.celestial_visibility import (
    DiskRayStatus,
)


QUALITIES = list(SamplingQuality)

ORIGIN = np.array(
    [10.0, 20.0, 30.0]
)


class FakeRaycastingEngine:

    def __init__(self, predicate):

        self.predicate = predicate
        self.calls = []

    def intersects_any(
        self,
        origins,
        directions,
    ):

        self.calls.append(
            (
                origins.copy(),
                directions.copy(),
            )
        )

        return np.asarray(
            self.predicate(directions)
        )


def make_disk(altitude=30.0):

    return CelestialDisk(
        azimuth_deg=180.0,
        altitude_deg=altitude,
        angular_diameter_deg=0.53,
    )


def no_hits(directions):

    return np.zeros(
        len(directions),
        dtype=bool,
    )


def all_hits(directions):

    return np.ones(
        len(directions),
        dtype=bool,
    )


@pytest.mark.parametrize("quality", QUALITIES)
@pytest.mark.parametrize(
    "blocked",
    [False, True],
)
def test_full_visibility(
    quality,
    blocked,
):

    fake = FakeRaycastingEngine(
        all_hits if blocked else no_hits
    )

    engine = CelestialVisibilityEngine(fake)

    coverage = np.ones(
        quality.sample_count,
        dtype=bool,
    )

    result = engine.evaluate(
        ORIGIN,
        make_disk(),
        quality,
        coverage,
    )

    assert result.sample_count == (
        quality.sample_count
    )

    assert result.clear_fraction == (
        0.0 if blocked else 1.0
    )

    assert result.blocked_fraction == (
        1.0 if blocked else 0.0
    )

    assert result.unknown_fraction == 0.0

    assert result.below_horizon_fraction == 0.0

    assert result.sampled_fully_clear == (
        not blocked
    )

    assert result.sampled_fully_blocked == blocked

    assert not result.full_visibility_confirmed

    assert len(fake.calls) == 1


@pytest.mark.parametrize("quality", QUALITIES)
def test_missing_coverage(quality):

    fake = FakeRaycastingEngine(no_hits)

    engine = CelestialVisibilityEngine(fake)

    result = engine.evaluate(
        ORIGIN,
        make_disk(),
        quality,
    )

    assert result.unknown_fraction == 1.0
    assert result.clear_fraction == 0.0
    assert result.sampled_fully_unknown


@pytest.mark.parametrize("quality", QUALITIES)
def test_blocked_with_missing_coverage(quality):

    fake = FakeRaycastingEngine(all_hits)

    engine = CelestialVisibilityEngine(fake)

    result = engine.evaluate(
        ORIGIN,
        make_disk(),
        quality,
    )

    assert result.blocked_fraction == 1.0
    assert result.unknown_fraction == 0.0


@pytest.mark.parametrize("quality", QUALITIES)
def test_fully_below_horizon(quality):

    fake = FakeRaycastingEngine(all_hits)

    engine = CelestialVisibilityEngine(fake)

    result = engine.evaluate(
        ORIGIN,
        make_disk(-10.0),
        quality,
    )

    assert result.below_horizon_fraction == 1.0

    assert result.sampled_fully_below_horizon

    assert result.clear_fraction == 0.0
    assert result.blocked_fraction == 0.0
    assert result.unknown_fraction == 0.0

    assert len(fake.calls) == 0


@pytest.mark.parametrize("quality", QUALITIES)
@pytest.mark.parametrize(
    "altitude",
    [-0.2, -0.1, 0.0, 0.1, 0.2],
)
def test_partial_horizon(
    quality,
    altitude,
):

    fake = FakeRaycastingEngine(no_hits)

    engine = CelestialVisibilityEngine(fake)

    samples = sample_disk(
        make_disk(altitude),
        quality,
    )

    coverage = np.ones(
        samples.sample_count,
        dtype=bool,
    )

    result = engine.evaluate_samples(
        ORIGIN,
        samples,
        coverage,
    )

    expected_below = np.count_nonzero(
        samples.directions[:, 2] < 0.0
    )

    assert result.below_horizon_count == (
        expected_below
    )

    assert result.clear_count == (
        samples.sample_count - expected_below
    )

    assert result.clear_fraction == (
        result.clear_count / samples.sample_count
    )

    assert len(fake.calls) == 1

    origins, directions = fake.calls[0]

    assert np.all(directions[:, 2] >= 0.0)

    assert len(origins) == result.clear_count


@pytest.mark.parametrize("quality", QUALITIES)
def test_mixed_four_states(quality):

    fake = FakeRaycastingEngine(
        lambda directions: directions[:, 0] > 0.0
    )

    engine = CelestialVisibilityEngine(fake)

    samples = sample_disk(
        make_disk(0.0),
        quality,
    )

    count = samples.sample_count

    coverage = np.arange(count) % 2 == 0

    result = engine.evaluate_samples(
        ORIGIN,
        samples,
        coverage,
    )

    directions = samples.directions

    expected = np.full(
        count,
        DiskRayStatus.UNKNOWN,
        dtype=np.uint8,
    )

    for i, direction in enumerate(directions):

        if direction[2] < 0.0:

            expected[i] = (
                DiskRayStatus.BELOW_HORIZON
            )

        elif direction[0] > 0.0:

            expected[i] = DiskRayStatus.BLOCKED

        elif coverage[i]:

            expected[i] = (
                DiskRayStatus.CLEAR_IN_MODEL
            )

    np.testing.assert_array_equal(
        result.ray_statuses,
        expected,
    )

    assert result.clear_count > 0
    assert result.blocked_count > 0
    assert result.below_horizon_count > 0
    assert result.unknown_count > 0

    assert math.fsum(
        [
            result.clear_fraction,
            result.blocked_fraction,
            result.below_horizon_fraction,
            result.unknown_fraction,
        ]
    ) == pytest.approx(
        1.0,
        abs=1e-12,
    )


@pytest.mark.parametrize("quality", QUALITIES)
def test_batch_contract(quality):

    fake = FakeRaycastingEngine(no_hits)

    engine = CelestialVisibilityEngine(fake)

    samples = sample_disk(
        make_disk(),
        quality,
    )

    result = engine.evaluate_samples(
        ORIGIN,
        samples,
        np.ones(
            samples.sample_count,
            dtype=bool,
        ),
    )

    assert len(fake.calls) == 1

    origins, directions = fake.calls[0]

    np.testing.assert_array_equal(
        origins,
        np.repeat(
            ORIGIN[None, :],
            samples.sample_count,
            axis=0,
        ),
    )

    np.testing.assert_array_equal(
        directions,
        samples.directions,
    )

    assert not result.ray_statuses.flags.writeable

    assert result.visible_percent == 100.0

    assert result.clear_solid_angle_sr == (
        samples.solid_angle_sr
    )


@pytest.mark.parametrize(
    "origin",
    [
        None,
        [],
        [1.0, 2.0],
        [1.0, 2.0, 3.0, 4.0],
        [1.0, float("nan"), 3.0],
        [1.0, float("inf"), 3.0],
        [True, 2.0, 3.0],
        ["1", 2.0, 3.0],
        [[1.0, 2.0, 3.0]],
    ],
)
def test_invalid_origin(origin):

    engine = CelestialVisibilityEngine(
        FakeRaycastingEngine(no_hits)
    )

    with pytest.raises(ValueError):

        engine.evaluate(
            origin,
            make_disk(),
        )


@pytest.mark.parametrize(
    "mask",
    [
        True,
        [],
        [True],
        np.ones(256, dtype=int),
        np.ones(256, dtype=float),
        np.ones((256, 1), dtype=bool),
        np.ma.array(
            np.ones(256, dtype=bool)
        ),
    ],
)
def test_invalid_coverage(mask):

    engine = CelestialVisibilityEngine(
        FakeRaycastingEngine(no_hits)
    )

    with pytest.raises(ValueError):

        engine.evaluate(
            ORIGIN,
            make_disk(),
            coverage_mask=mask,
        )


@pytest.mark.parametrize(
    "bad_result",
    [
        True,
        [],
        np.zeros(256, dtype=int),
        np.zeros((256, 1), dtype=bool),
        np.zeros(255, dtype=bool),
    ],
)
def test_invalid_raycasting_result(bad_result):

    engine = CelestialVisibilityEngine(
        FakeRaycastingEngine(
            lambda directions: bad_result
        )
    )

    with pytest.raises(RuntimeError):

        engine.evaluate(
            ORIGIN,
            make_disk(),
        )


@pytest.mark.parametrize(
    "invalid_engine",
    [None, {}, 1, "engine"],
)
def test_invalid_engine(invalid_engine):

    with pytest.raises(ValueError):

        CelestialVisibilityEngine(
            invalid_engine
        )


def test_input_isolation():

    engine = CelestialVisibilityEngine(
        FakeRaycastingEngine(no_hits)
    )

    samples = sample_disk(make_disk())

    origin = ORIGIN.copy()

    coverage = np.ones(
        samples.sample_count,
        dtype=bool,
    )

    original_directions = (
        samples.directions.copy()
    )

    result = engine.evaluate_samples(
        origin,
        samples,
        coverage,
    )

    np.testing.assert_array_equal(
        origin,
        ORIGIN,
    )

    np.testing.assert_array_equal(
        samples.directions,
        original_directions,
    )

    assert coverage.all()

    coverage[:] = False
    origin[:] = 0.0

    assert result.clear_fraction == 1.0

    assert np.all(
        result.ray_statuses
        == DiskRayStatus.CLEAR_IN_MODEL
    )


def test_invalid_samples():

    engine = CelestialVisibilityEngine(
        FakeRaycastingEngine(no_hits)
    )

    with pytest.raises(ValueError):

        engine.evaluate_samples(
            ORIGIN,
            None,
        )
