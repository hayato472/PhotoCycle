
"""Concurrency and state isolation tests for celestial disks."""

from concurrent.futures import ThreadPoolExecutor
from threading import Barrier

import numpy as np
import pytest

from src.algorithm.visibility.celestial_disk import (
    CelestialDisk,
)


WORKER_COUNTS = [1, 2, 4, 8, 16]

ATOL = 1e-12


# ============================================================
# Shared test helpers
# ============================================================


def make_points(count, seed=42):
    rng = np.random.default_rng(seed)

    radii = np.sqrt(rng.random(count))

    angles = rng.uniform(
        0.0,
        2.0 * np.pi,
        count,
    )

    points = np.column_stack(
        (
            radii * np.cos(angles),
            radii * np.sin(angles),
        )
    )

    points.setflags(write=False)

    return points


def snapshot_disk(disk):
    return {
        "parameters": (
            disk.azimuth_deg,
            disk.altitude_deg,
            disk.angular_diameter_deg,
        ),
        "center": disk.center_direction.copy(),
        "horizontal": disk.horizontal_basis.copy(),
        "vertical": disk.vertical_basis.copy(),
        "basis": disk.basis_matrix.copy(),
    }


def assert_disk_unchanged(disk, snapshot):
    assert (
        disk.azimuth_deg,
        disk.altitude_deg,
        disk.angular_diameter_deg,
    ) == snapshot["parameters"]

    np.testing.assert_array_equal(
        disk.center_direction,
        snapshot["center"],
    )

    np.testing.assert_array_equal(
        disk.horizontal_basis,
        snapshot["horizontal"],
    )

    np.testing.assert_array_equal(
        disk.vertical_basis,
        snapshot["vertical"],
    )

    np.testing.assert_array_equal(
        disk.basis_matrix,
        snapshot["basis"],
    )


@pytest.fixture
def disk():
    return CelestialDisk(
        184.115221,
        31.404772,
        0.541946,
    )


# ============================================================
# Shared disk and shared input array
# ============================================================


@pytest.mark.parametrize(
    "workers",
    WORKER_COUNTS,
)
@pytest.mark.parametrize(
    "count",
    [1, 127, 1000],
)
def test_shared_disk_and_input(
    disk,
    workers,
    count,
):
    points = make_points(count)

    original = points.copy()
    snapshot = snapshot_disk(disk)

    expected = disk.directions_at(points)

    def task(_):
        return disk.directions_at(points)

    with ThreadPoolExecutor(
        max_workers=workers,
    ) as executor:
        results = list(
            executor.map(
                task,
                range(64),
            )
        )

    assert len(results) == 64

    for actual in results:
        np.testing.assert_array_equal(
            actual,
            expected,
        )

    np.testing.assert_array_equal(
        points,
        original,
    )

    assert not points.flags.writeable

    assert_disk_unchanged(
        disk,
        snapshot,
    )


# ============================================================
# Shared disk with different input arrays
# ============================================================


@pytest.mark.parametrize(
    "workers",
    WORKER_COUNTS,
)
def test_shared_disk_different_inputs(
    disk,
    workers,
):
    snapshot = snapshot_disk(disk)

    inputs = [
        make_points(
            127 + index,
            seed=index,
        )
        for index in range(64)
    ]

    originals = [
        points.copy()
        for points in inputs
    ]

    expected = [
        disk.directions_at(points)
        for points in inputs
    ]

    with ThreadPoolExecutor(
        max_workers=workers,
    ) as executor:
        actual = list(
            executor.map(
                disk.directions_at,
                inputs,
            )
        )

    for index in range(len(inputs)):
        np.testing.assert_array_equal(
            actual[index],
            expected[index],
        )

        np.testing.assert_array_equal(
            inputs[index],
            originals[index],
        )

    assert_disk_unchanged(
        disk,
        snapshot,
    )


# ============================================================
# Multiple celestial disks
# ============================================================


@pytest.mark.parametrize(
    "workers",
    WORKER_COUNTS,
)
def test_multiple_disk_instances(workers):
    disks = [
        CelestialDisk(
            184.115221,
            31.404772,
            0.541946,
        ),
        CelestialDisk(
            173.988353,
            40.465217,
            0.514913,
        ),
        CelestialDisk(
            90.0,
            90.0,
            0.53,
        ),
        CelestialDisk(
            270.0,
            -90.0,
            0.53,
        ),
        CelestialDisk(
            359.9,
            -0.1,
            0.53,
        ),
    ]

    snapshots = [
        snapshot_disk(item)
        for item in disks
    ]

    points = make_points(253)

    expected = [
        item.directions_at(points)
        for item in disks
    ]

    indices = [
        index % len(disks)
        for index in range(100)
    ]

    def task(index):
        return disks[index].directions_at(
            points
        )

    with ThreadPoolExecutor(
        max_workers=workers,
    ) as executor:
        results = list(
            executor.map(task, indices)
        )

    for index, result in zip(
        indices,
        results,
    ):
        np.testing.assert_array_equal(
            result,
            expected[index],
        )

    for item, snapshot in zip(
        disks,
        snapshots,
    ):
        assert_disk_unchanged(
            item,
            snapshot,
        )


# ============================================================
# Synchronized concurrent start
# ============================================================


@pytest.mark.parametrize(
    "workers",
    [2, 4, 8, 16],
)
def test_synchronized_concurrent_start(
    disk,
    workers,
):
    points = make_points(1000)

    expected = disk.directions_at(points)
    snapshot = snapshot_disk(disk)

    barrier = Barrier(workers)

    def task(_):
        barrier.wait(timeout=30)

        return disk.directions_at(points)

    with ThreadPoolExecutor(
        max_workers=workers,
    ) as executor:
        futures = [
            executor.submit(task, index)
            for index in range(workers)
        ]

        results = [
            future.result(timeout=60)
            for future in futures
        ]

    for result in results:
        np.testing.assert_array_equal(
            result,
            expected,
        )

    assert_disk_unchanged(
        disk,
        snapshot,
    )


# ============================================================
# Valid and invalid inputs running together
# ============================================================


@pytest.mark.parametrize(
    "workers",
    WORKER_COUNTS,
)
def test_mixed_valid_invalid_inputs(
    disk,
    workers,
):
    valid = make_points(1000)

    original = valid.copy()
    expected = disk.directions_at(valid)

    snapshot = snapshot_disk(disk)

    invalid_inputs = [
        [[2.0, 0.0]],
        [[np.nan, 0.0]],
        [[0.0, np.inf]],
        [[True, 0.0]],
        [],
        [[0.0, 0.0, 0.0]],
        np.ma.array(
            [[0.3, 0.4]],
            mask=True,
        ),
        [
            np.ma.array(
                [0.3, 0.4],
                mask=[True, False],
            )
        ],
    ]

    tasks = []

    for index in range(160):
        if index % 5 == 0:
            invalid_index = (
                index // 5
            ) % len(invalid_inputs)

            tasks.append(
                (
                    False,
                    invalid_inputs[invalid_index],
                )
            )

        else:
            tasks.append(
                (True, valid)
            )

    def task(item):
        is_valid, points = item

        try:
            result = disk.directions_at(
                points
            )

        except ValueError:
            if is_valid:
                raise

            return "rejected", None

        if not is_valid:
            raise AssertionError(
                "Invalid input was accepted."
            )

        return "success", result

    with ThreadPoolExecutor(
        max_workers=workers,
    ) as executor:
        results = list(
            executor.map(task, tasks)
        )

    successes = 0
    rejections = 0

    for status, result in results:
        if status == "success":
            successes += 1

            np.testing.assert_array_equal(
                result,
                expected,
            )

        else:
            assert status == "rejected"
            assert result is None

            rejections += 1

    assert successes == 128
    assert rejections == 32

    np.testing.assert_array_equal(
        disk.directions_at(valid),
        expected,
    )

    np.testing.assert_array_equal(
        valid,
        original,
    )

    assert_disk_unchanged(
        disk,
        snapshot,
    )


# ============================================================
# Scalar and batch calculations running together
# ============================================================


@pytest.mark.parametrize(
    "workers",
    WORKER_COUNTS,
)
def test_mixed_scalar_batch_calculations(
    disk,
    workers,
):
    points = make_points(127)

    expected = disk.directions_at(points)
    snapshot = snapshot_disk(disk)

    def task(index):
        if index % 2 == 0:
            point_index = index % len(points)

            x, y = points[point_index]

            return (
                point_index,
                disk.direction_at(x, y),
            )

        return (
            None,
            disk.directions_at(points),
        )

    with ThreadPoolExecutor(
        max_workers=workers,
    ) as executor:
        results = list(
            executor.map(
                task,
                range(64),
            )
        )

    for index, result in results:
        if index is None:
            np.testing.assert_array_equal(
                result,
                expected,
            )

        else:
            np.testing.assert_allclose(
                result,
                expected[index],
                rtol=0.0,
                atol=ATOL,
            )

    assert_disk_unchanged(
        disk,
        snapshot,
    )


# ============================================================
# Output isolation
# ============================================================


@pytest.mark.parametrize(
    "workers",
    WORKER_COUNTS,
)
def test_concurrent_output_isolation(
    disk,
    workers,
):
    points = make_points(127)

    original = points.copy()
    expected = disk.directions_at(points)

    snapshot = snapshot_disk(disk)

    def task(_):
        return disk.directions_at(points)

    with ThreadPoolExecutor(
        max_workers=workers,
    ) as executor:
        outputs = list(
            executor.map(
                task,
                range(32),
            )
        )

    first = outputs[0]

    for other in outputs[1:]:
        assert not np.shares_memory(
            first,
            other,
        )

    assert not np.shares_memory(
        first,
        points,
    )

    first[:] = 999.0

    for other in outputs[1:]:
        np.testing.assert_array_equal(
            other,
            expected,
        )

    np.testing.assert_array_equal(
        disk.directions_at(points),
        expected,
    )

    np.testing.assert_array_equal(
        points,
        original,
    )

    assert_disk_unchanged(
        disk,
        snapshot,
    )


# ============================================================
# Concurrent output mutation
# ============================================================


@pytest.mark.parametrize(
    "workers",
    WORKER_COUNTS,
)
def test_concurrent_output_mutation(
    disk,
    workers,
):
    points = make_points(253)

    expected = disk.directions_at(points)
    snapshot = snapshot_disk(disk)

    def task(index):
        output = disk.directions_at(points)

        np.testing.assert_array_equal(
            output,
            expected,
        )

        output[:] = float(index)

        return output

    with ThreadPoolExecutor(
        max_workers=workers,
    ) as executor:
        outputs = list(
            executor.map(
                task,
                range(64),
            )
        )

    for index, output in enumerate(outputs):
        assert np.all(
            output == float(index)
        )

    np.testing.assert_array_equal(
        disk.directions_at(points),
        expected,
    )

    assert_disk_unchanged(
        disk,
        snapshot,
    )


# ============================================================
# Concurrent basis access and mutation
# ============================================================


@pytest.mark.parametrize(
    "workers",
    WORKER_COUNTS,
)
def test_concurrent_basis_isolation(
    disk,
    workers,
):
    snapshot = snapshot_disk(disk)

    points = make_points(127)

    expected = disk.directions_at(points)

    def task(index):
        center = disk.center_direction
        horizontal = disk.horizontal_basis
        vertical = disk.vertical_basis
        basis = disk.basis_matrix

        np.testing.assert_array_equal(
            center,
            snapshot["center"],
        )

        np.testing.assert_array_equal(
            horizontal,
            snapshot["horizontal"],
        )

        np.testing.assert_array_equal(
            vertical,
            snapshot["vertical"],
        )

        np.testing.assert_array_equal(
            basis,
            snapshot["basis"],
        )

        center[:] = index
        horizontal[:] = index
        vertical[:] = index
        basis[:] = index

        return disk.directions_at(points)

    with ThreadPoolExecutor(
        max_workers=workers,
    ) as executor:
        results = list(
            executor.map(
                task,
                range(64),
            )
        )

    for result in results:
        np.testing.assert_array_equal(
            result,
            expected,
        )

    assert_disk_unchanged(
        disk,
        snapshot,
    )


# ============================================================
# Repeated concurrent workloads
# ============================================================


@pytest.mark.parametrize(
    "workers",
    [4, 8, 16],
)
def test_repeated_concurrent_workloads(
    disk,
    workers,
):
    points = make_points(1000)

    expected = disk.directions_at(points)
    snapshot = snapshot_disk(disk)

    def task(_):
        return disk.directions_at(points)

    with ThreadPoolExecutor(
        max_workers=workers,
    ) as executor:
        for _ in range(10):
            results = list(
                executor.map(
                    task,
                    range(32),
                )
            )

            for result in results:
                np.testing.assert_array_equal(
                    result,
                    expected,
                )

            assert_disk_unchanged(
                disk,
                snapshot,
            )
