"""Tests for sampling-independent ray classification."""

import numpy as np
import pytest

from src.algorithm.visibility.celestial_disk import (
    CelestialDisk,
)

from src.algorithm.visibility.celestial_visibility import (
    CelestialVisibilityEngine,
)

from src.algorithm.visibility.disk_sampling import (
    sample_disk,
)

from src.algorithm.visibility.disk_grid_sampling import (
    SUPPORTED_RESOLUTIONS,
    sample_disk_grid,
)

from src.model.celestial_visibility import (
    DiskRayStatus,
)


ORIGIN = np.array([10.0, 20.0, 30.0])


class FakeRaycastingEngine:

    def __init__(self, predicate):
        self.predicate = predicate
        self.calls = []

    def intersects_any(self, origins, directions):

        self.calls.append(
            (origins.copy(), directions.copy())
        )

        return self.predicate(directions)


def no_hits(directions):
    return np.zeros(len(directions), dtype=bool)


def all_hits(directions):
    return np.ones(len(directions), dtype=bool)


def make_disk(altitude=20.0):
    return CelestialDisk(180.0, altitude, 0.53)


@pytest.mark.parametrize(
    "resolution", SUPPORTED_RESOLUTIONS
)
@pytest.mark.parametrize(
    "blocked", [False, True]
)
def test_grid_full_classification(
    resolution,
    blocked,
):

    samples = sample_disk_grid(
        make_disk(),
        resolution,
    )

    fake = FakeRaycastingEngine(
        all_hits if blocked else no_hits
    )

    engine = CelestialVisibilityEngine(fake)

    statuses = engine.classify_directions(
        ORIGIN,
        samples.directions,
        np.ones(samples.sample_count, dtype=bool),
    )

    expected = (
        DiskRayStatus.BLOCKED
        if blocked
        else DiskRayStatus.CLEAR_IN_MODEL
    )

    assert statuses.shape == (
        samples.sample_count,
    )

    assert statuses.dtype == np.uint8
    assert not statuses.flags.writeable
    assert np.all(statuses == expected)
    assert len(fake.calls) == 1


@pytest.mark.parametrize(
    "resolution", SUPPORTED_RESOLUTIONS
)
def test_grid_mixed_four_states(resolution):

    samples = sample_disk_grid(
        make_disk(0.0),
        resolution,
    )

    engine = CelestialVisibilityEngine(
        FakeRaycastingEngine(
            lambda directions: directions[:, 0] > 0
        )
    )

    coverage = (
        np.arange(samples.sample_count) % 2 == 0
    )

    statuses = engine.classify_directions(
        ORIGIN,
        samples.directions,
        coverage,
    )

    expected = []

    for direction, covered in zip(
        samples.directions,
        coverage,
        strict=True,
    ):

        if direction[2] < 0:
            status = DiskRayStatus.BELOW_HORIZON

        elif direction[0] > 0:
            status = DiskRayStatus.BLOCKED

        elif covered:
            status = DiskRayStatus.CLEAR_IN_MODEL

        else:
            status = DiskRayStatus.UNKNOWN

        expected.append(status)

    np.testing.assert_array_equal(
        statuses,
        np.asarray(expected, dtype=np.uint8),
    )

    assert len(np.unique(statuses)) == 4


def test_missing_coverage():

    samples = sample_disk_grid(make_disk())

    engine = CelestialVisibilityEngine(
        FakeRaycastingEngine(no_hits)
    )

    statuses = engine.classify_directions(
        ORIGIN,
        samples.directions,
    )

    assert np.all(
        statuses == DiskRayStatus.UNKNOWN
    )


def test_blocked_without_coverage():

    samples = sample_disk_grid(make_disk())

    engine = CelestialVisibilityEngine(
        FakeRaycastingEngine(all_hits)
    )

    statuses = engine.classify_directions(
        ORIGIN,
        samples.directions,
    )

    assert np.all(
        statuses == DiskRayStatus.BLOCKED
    )


def test_below_horizon_skips_raycasting():

    samples = sample_disk_grid(
        make_disk(-20.0)
    )

    fake = FakeRaycastingEngine(all_hits)

    engine = CelestialVisibilityEngine(fake)

    statuses = engine.classify_directions(
        ORIGIN,
        samples.directions,
    )

    assert np.all(
        statuses == DiskRayStatus.BELOW_HORIZON
    )

    assert len(fake.calls) == 0


def test_horizon_is_active():

    fake = FakeRaycastingEngine(no_hits)

    engine = CelestialVisibilityEngine(fake)

    statuses = engine.classify_directions(
        ORIGIN,
        [[0.0, 1.0, 0.0]],
        [True],
    )

    assert statuses[0] == (
        DiskRayStatus.CLEAR_IN_MODEL
    )

    assert len(fake.calls) == 1


def test_legacy_samples_match():

    samples = sample_disk(make_disk(0.0))

    engine = CelestialVisibilityEngine(
        FakeRaycastingEngine(
            lambda directions: directions[:, 0] > 0
        )
    )

    coverage = (
        np.arange(samples.sample_count) % 2 == 0
    )

    direct = engine.classify_directions(
        ORIGIN,
        samples.directions,
        coverage,
    )

    legacy = engine.evaluate_samples(
        ORIGIN,
        samples,
        coverage,
    )

    np.testing.assert_array_equal(
        direct,
        legacy.ray_statuses,
    )


@pytest.mark.parametrize(
    "directions",
    [
        None,
        [],
        [0.0, 1.0, 0.0],
        [[0.0, 1.0]],
        [[0.0, 0.0, 0.0]],
        [[0.0, 2.0, 0.0]],
        [[0.0, float("nan"), 0.0]],
        [[0.0, float("inf"), 0.0]],
        [[False, 1.0, 0.0]],
        [["0", 1.0, 0.0]],
        [[0.0, 1.0 + 0j, 0.0]],
        np.ma.array([[0.0, 1.0, 0.0]]),
        [np.ma.array([0.0, 1.0, 0.0])],
    ],
)
def test_invalid_directions(directions):

    fake = FakeRaycastingEngine(no_hits)

    engine = CelestialVisibilityEngine(fake)

    with pytest.raises(ValueError):
        engine.classify_directions(
            ORIGIN,
            directions,
        )

    assert len(fake.calls) == 0


@pytest.mark.parametrize(
    "coverage",
    [
        True,
        [],
        [True, False],
        [1],
        [[True]],
        np.ma.array([True]),
    ],
)
def test_invalid_coverage(coverage):

    engine = CelestialVisibilityEngine(
        FakeRaycastingEngine(no_hits)
    )

    with pytest.raises(ValueError):
        engine.classify_directions(
            ORIGIN,
            [[0.0, 1.0, 0.0]],
            coverage,
        )


@pytest.mark.parametrize(
    "hits",
    [
        True,
        [],
        [1],
        [True, False],
        [[True]],
        np.ma.array([True]),
    ],
)
def test_invalid_backend_result(hits):

    engine = CelestialVisibilityEngine(
        FakeRaycastingEngine(
            lambda directions: hits
        )
    )

    with pytest.raises(RuntimeError):
        engine.classify_directions(
            ORIGIN,
            [[0.0, 1.0, 0.0]],
            [True],
        )


def test_input_isolation():

    samples = sample_disk_grid(make_disk())

    directions = samples.directions.copy()
    original = directions.copy()

    origin = ORIGIN.copy()

    coverage = np.ones(
        samples.sample_count,
        dtype=bool,
    )

    engine = CelestialVisibilityEngine(
        FakeRaycastingEngine(no_hits)
    )

    statuses = engine.classify_directions(
        origin,
        directions,
        coverage,
    )

    np.testing.assert_array_equal(
        directions,
        original,
    )

    np.testing.assert_array_equal(
        origin,
        ORIGIN,
    )

    assert coverage.all()

    directions[:] = 0.0
    coverage[:] = False
    origin[:] = 0.0

    assert np.all(
        statuses == DiskRayStatus.CLEAR_IN_MODEL
    )
