
"""Regression tests for nested celestial disk inputs."""

import numpy as np
import pytest

from src.algorithm.visibility.celestial_disk import (
    CelestialDisk,
)


@pytest.fixture
def disk():
    return CelestialDisk(135, 45, 0.53)


# ============================================================
# Masked rows inside lists and tuples
# ============================================================


@pytest.mark.parametrize(
    "mask",
    [
        True,
        False,
        [True, False],
        [False, True],
        [True, True],
        [False, False],
        np.ma.nomask,
    ],
)
@pytest.mark.parametrize(
    "container",
    [list, tuple],
)
def test_reject_nested_masked_row(
    disk,
    mask,
    container,
):
    row = np.ma.array(
        [0.3, 0.4],
        mask=mask,
    )

    points = container([row])

    with pytest.raises(
        ValueError,
        match="masked array",
    ):
        disk.directions_at(points)


@pytest.mark.parametrize(
    "index",
    [0, 1, 2],
)
@pytest.mark.parametrize(
    "container",
    [list, tuple],
)
def test_reject_mixed_masked_rows(
    disk,
    index,
    container,
):
    points = [
        [0.0, 0.0],
        [0.3, 0.4],
        [0.0, 1.0],
    ]

    points[index] = np.ma.array(
        [0.3, 0.4],
        mask=[True, False],
    )

    points = container(points)

    with pytest.raises(
        ValueError,
        match=(
            rf"disk_coordinates\[{index}\]"
            r".*masked array"
        ),
    ):
        disk.directions_at(points)


# ============================================================
# Masked scalar inputs
# ============================================================


@pytest.mark.parametrize(
    "value",
    [
        np.ma.masked,
        np.ma.array(0.3, mask=True),
        np.ma.array(0.3, mask=False),
    ],
)
@pytest.mark.parametrize(
    "column",
    [0, 1],
)
def test_reject_nested_masked_scalar(
    disk,
    value,
    column,
):
    row = [0.3, 0.4]
    row[column] = value

    with pytest.raises(ValueError):
        disk.directions_at([row])


# ============================================================
# Object arrays containing masked arrays
# ============================================================


@pytest.mark.parametrize(
    "mask",
    [True, False],
)
def test_reject_object_array_with_masked_row(
    disk,
    mask,
):
    points = np.empty(1, dtype=object)

    points[0] = np.ma.array(
        [0.3, 0.4],
        mask=mask,
    )

    with pytest.raises(ValueError):
        disk.directions_at(points)


@pytest.mark.parametrize(
    "mask",
    [True, False],
)
def test_reject_object_array_with_masked_scalar(
    disk,
    mask,
):
    points = np.empty((1, 2), dtype=object)

    points[0, 0] = np.ma.array(
        0.3,
        mask=mask,
    )

    points[0, 1] = 0.4

    with pytest.raises(ValueError):
        disk.directions_at(points)


# ============================================================
# Other invalid nested ndarray types
# ============================================================


@pytest.mark.parametrize(
    "row",
    [
        np.array([True, False]),
        np.array(["0.3", "0.4"]),
        np.array([b"0.3", b"0.4"]),
        np.array([0.3 + 0j, 0.4 + 0j]),
        np.array(
            ["2027-01-01", "2027-01-02"],
            dtype="datetime64[D]",
        ),
        np.array([np.nan, 0.4]),
        np.array([np.inf, 0.4]),
        np.array([True, 0.4], dtype=object),
    ],
)
def test_reject_invalid_ndarray_row(
    disk,
    row,
):
    with pytest.raises(ValueError):
        disk.directions_at([row])


# ============================================================
# Valid nested input formats
# ============================================================


@pytest.mark.parametrize(
    "container",
    [list, tuple],
)
@pytest.mark.parametrize(
    "row_factory",
    [
        list,
        tuple,
        lambda row: np.array(
            row,
            dtype=np.float64,
        ),
        lambda row: np.array(
            row,
            dtype=np.float32,
        ),
        lambda row: np.array(
            row,
            dtype=object,
        ),
    ],
)
def test_accept_valid_nested_rows(
    disk,
    container,
    row_factory,
):
    points = container(
        [
            row_factory([0.0, 0.0]),
            row_factory([0.3, 0.4]),
            row_factory([0.0, 1.0]),
        ]
    )

    original = np.asarray(
        points,
        dtype=object,
    ).copy()

    expected = disk.directions_at(
        np.asarray(
            points,
            dtype=np.float64,
        )
    )

    actual = disk.directions_at(points)

    np.testing.assert_allclose(
        actual,
        expected,
        rtol=0.0,
        atol=1e-12,
    )

    np.testing.assert_array_equal(
        np.asarray(points, dtype=object),
        original,
    )


def test_accept_mixed_valid_row_types(disk):
    points = [
        [0.0, 0.0],
        (0.3, 0.4),
        np.array([0.0, 1.0]),
    ]

    expected = disk.directions_at(
        np.array(
            points,
            dtype=np.float64,
        )
    )

    actual = disk.directions_at(points)

    np.testing.assert_array_equal(
        actual,
        expected,
    )


# ============================================================
# Input preservation and recovery
# ============================================================


@pytest.mark.parametrize(
    "mask",
    [
        True,
        False,
        [True, False],
        [False, True],
    ],
)
def test_masked_row_is_not_modified(
    disk,
    mask,
):
    row = np.ma.array(
        [0.3, 0.4],
        mask=mask,
    )

    original_data = row.data.copy()
    original_mask = np.ma.getmaskarray(
        row
    ).copy()

    with pytest.raises(ValueError):
        disk.directions_at([row])

    np.testing.assert_array_equal(
        row.data,
        original_data,
    )

    np.testing.assert_array_equal(
        np.ma.getmaskarray(row),
        original_mask,
    )


def test_recovery_after_nested_masked_input(
    disk,
):
    valid = np.array(
        [
            [0.0, 0.0],
            [0.3, 0.4],
            [0.0, 1.0],
        ]
    )

    expected = disk.directions_at(valid)
    original_basis = disk.basis_matrix.copy()
    original_input = valid.copy()

    invalid = [
        [0.0, 0.0],
        np.ma.array(
            [0.3, 0.4],
            mask=[True, False],
        ),
    ]

    for _ in range(100):
        with pytest.raises(ValueError):
            disk.directions_at(invalid)

        np.testing.assert_array_equal(
            disk.directions_at(valid),
            expected,
        )

        np.testing.assert_array_equal(
            disk.basis_matrix,
            original_basis,
        )

        np.testing.assert_array_equal(
            valid,
            original_input,
        )


# ============================================================
# Ordinary ndarray fast path
# ============================================================


def test_float64_validation_preserves_memory():
    points = np.array(
        [
            [0.0, 0.0],
            [0.3, 0.4],
            [0.0, 1.0],
        ],
        dtype=np.float64,
    )

    validated = (
        CelestialDisk._validate_disk_coordinates(
            points
        )
    )

    assert validated.dtype == np.float64

    assert np.shares_memory(
        validated,
        points,
    )


def test_readonly_ndarray_remains_valid(disk):
    points = np.array(
        [
            [0.0, 0.0],
            [0.3, 0.4],
        ]
    )

    expected = disk.directions_at(points)

    points.setflags(write=False)

    actual = disk.directions_at(points)

    np.testing.assert_array_equal(
        actual,
        expected,
    )

    assert not points.flags.writeable
