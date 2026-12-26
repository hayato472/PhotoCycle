
"""Input validation tests for celestial disk directions."""

from decimal import Decimal
from fractions import Fraction

import numpy as np
import pytest

from src.algorithm.visibility.celestial_disk import (
    CelestialDisk,
)


ATOL = 1e-12


@pytest.fixture
def disk():
    return CelestialDisk(
        135,
        45,
        0.53,
    )


# ============================================================
# Valid scalar inputs
# ============================================================


@pytest.mark.parametrize(
    "x, y",
    [
        (0, 0),
        (0.3, 0.4),
        (np.int32(0), np.int64(1)),
        (np.float16(0.3), np.float16(0.4)),
        (np.float32(0.3), np.float32(0.4)),
        (np.float64(0.3), np.float64(0.4)),
        (np.longdouble(0.3), np.longdouble(0.4)),
        (Fraction(3, 10), Fraction(2, 5)),
    ],
)
def test_valid_scalar_types(disk, x, y):
    expected = disk.direction_at(
        float(x),
        float(y),
    )

    actual = disk.direction_at(x, y)

    np.testing.assert_array_equal(
        actual,
        expected,
    )


# ============================================================
# Invalid scalar inputs
# ============================================================


INVALID_SCALARS = [
    True,
    False,
    np.bool_(True),
    "0.3",
    b"0.3",
    0.3 + 0.0j,
    0.3 + 1.0j,
    None,
    Decimal("0.3"),
    [],
    {},
    np.array(0.3),
    np.array([0.3]),
    np.ma.masked,
    np.ma.array(0.3, mask=False),
    float("nan"),
    float("inf"),
    float("-inf"),
    10**1000,
]


@pytest.mark.parametrize(
    "value",
    INVALID_SCALARS,
)
@pytest.mark.parametrize(
    "coordinate",
    ["x", "y"],
)
def test_invalid_scalar_types(
    disk,
    value,
    coordinate,
):
    if coordinate == "x":
        x, y = value, 0.0
    else:
        x, y = 0.0, value

    with pytest.raises(ValueError):
        disk.direction_at(x, y)


# ============================================================
# Invalid scalar coordinate ranges
# ============================================================


@pytest.mark.parametrize(
    "x, y",
    [
        (1.1, 0.0),
        (-1.1, 0.0),
        (0.0, 1.1),
        (0.0, -1.1),
        (1.0, 1.0),
        (-1.0, -1.0),
        (0.8, 0.8),
        (1e300, 0.0),
        (0.0, -1e300),
        (1e300, 1e300),
    ],
)
def test_invalid_scalar_range(disk, x, y):
    with pytest.raises(ValueError):
        disk.direction_at(x, y)


# ============================================================
# Valid batch input types
# ============================================================


def make_valid_batch_cases():
    points = [
        [0.0, 0.0],
        [0.3, 0.4],
        [0.0, 1.0],
    ]

    readonly = np.array(
        points,
        dtype=np.float64,
    )
    readonly.setflags(write=False)

    noncontiguous = np.array(
        [
            [0.0, 9.0, 0.0, 9.0],
            [0.3, 9.0, 0.4, 9.0],
            [0.0, 9.0, 1.0, 9.0],
        ]
    )[:, ::2]

    return [
        pytest.param(
            points,
            id="list",
        ),
        pytest.param(
            tuple(map(tuple, points)),
            id="tuple",
        ),
        pytest.param(
            np.array(points, dtype=np.float16),
            id="float16",
        ),
        pytest.param(
            np.array(points, dtype=np.float32),
            id="float32",
        ),
        pytest.param(
            np.array(points, dtype=np.float64),
            id="float64",
        ),
        pytest.param(
            np.array(points, dtype=np.longdouble),
            id="longdouble",
        ),
        pytest.param(
            np.array(
                [[0, 0], [1, 0]],
                dtype=np.int32,
            ),
            id="int32",
        ),
        pytest.param(
            np.array(
                [[0, 0], [0, 1]],
                dtype=np.uint64,
            ),
            id="uint64",
        ),
        pytest.param(
            [
                [
                    Fraction(3, 10),
                    Fraction(2, 5),
                ]
            ],
            id="fraction",
        ),
        pytest.param(
            np.array(points, dtype=object),
            id="object",
        ),
        pytest.param(
            readonly,
            id="readonly",
        ),
        pytest.param(
            noncontiguous,
            id="noncontiguous",
        ),
        pytest.param(
            np.asfortranarray(points),
            id="fortran",
        ),
    ]


@pytest.mark.parametrize(
    "points",
    make_valid_batch_cases(),
)
def test_valid_batch_types(disk, points):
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
        atol=ATOL,
    )

    np.testing.assert_array_equal(
        np.asarray(points, dtype=object),
        original,
    )

    assert actual.dtype == np.float64


# ============================================================
# Invalid batch shapes
# ============================================================


@pytest.mark.parametrize(
    "points",
    [
        [],
        (),
        np.empty((0, 2)),
        np.empty((2, 0)),
        [0.3, 0.4],
        [[0.3]],
        [[0.3, 0.4, 0.5]],
        [[0.0, 0.0], [0.3]],
        [[[0.3, 0.4]]],
        np.zeros((2, 2, 2)),
        np.array(0.3),
        None,
    ],
)
def test_invalid_batch_shape(disk, points):
    with pytest.raises(ValueError):
        disk.directions_at(points)


# ============================================================
# Invalid batch input types
# ============================================================


@pytest.mark.parametrize(
    "points",
    [
        pytest.param(
            [[True, 0.0]],
            id="python-bool",
        ),
        pytest.param(
            [[np.bool_(True), 0.0]],
            id="numpy-bool",
        ),
        pytest.param(
            np.array([[True, False]]),
            id="boolean-array",
        ),
        pytest.param(
            np.array([["0.3", "0.4"]]),
            id="string-array",
        ),
        pytest.param(
            np.array([[b"0.3", b"0.4"]]),
            id="bytes-array",
        ),
        pytest.param(
            np.array([[0.3 + 0j, 0.4 + 0j]]),
            id="complex-array",
        ),
        pytest.param(
            np.array(
                [[0.3 + 1j, 0.4]],
                dtype=object,
            ),
            id="complex-object",
        ),
        pytest.param(
            [[None, 0.0]],
            id="none",
        ),
        pytest.param(
            [[Decimal("0.3"), 0.4]],
            id="decimal",
        ),
        pytest.param(
            [[{"x": 0.3}, 0.4]],
            id="dictionary",
        ),
        pytest.param(
            np.ma.array(
                [[0.3, 0.4]],
                mask=[[True, False]],
            ),
            id="masked-array",
        ),
        pytest.param(
            np.ma.array(
                [[0.3, 0.4]],
                mask=False,
            ),
            id="masked-array-without-mask",
        ),
        pytest.param(
            [[np.ma.masked, 0.4]],
            id="masked-scalar",
        ),
        pytest.param(
            np.array(
                [[float("nan"), 0.4]],
                dtype=object,
            ),
            id="object-nan",
        ),
        pytest.param(
            np.array(
                [[float("inf"), 0.4]],
                dtype=object,
            ),
            id="object-infinity",
        ),
        pytest.param(
            np.array(0.3),
            id="zero-dimensional",
        ),
        pytest.param(
            np.array(
                [["2027-01-01", "2027-01-02"]],
                dtype="datetime64[D]",
            ),
            id="datetime",
        ),
        pytest.param(
            np.zeros(
                (1, 2),
                dtype=[("value", "f8")],
            ),
            id="structured-array",
        ),
        pytest.param(
            [[10**1000, 0.0]],
            id="huge-integer",
        ),
    ],
)
def test_invalid_batch_types(disk, points):
    with pytest.raises(ValueError):
        disk.directions_at(points)


# ============================================================
# Non-finite coordinates
# ============================================================


@pytest.mark.parametrize(
    "value",
    [float("nan"), float("inf"), float("-inf")],
)
@pytest.mark.parametrize(
    "column",
    [0, 1],
)
def test_nonfinite_batch_coordinates(
    disk,
    value,
    column,
):
    points = np.array(
        [
            [0.0, 0.0],
            [0.3, 0.4],
            [0.0, 1.0],
        ]
    )

    points[1, column] = value

    original = points.copy()

    with pytest.raises(ValueError):
        disk.directions_at(points)

    np.testing.assert_array_equal(
        points,
        original,
    )


# ============================================================
# Invalid batch coordinate ranges
# ============================================================


@pytest.mark.parametrize(
    "invalid_point",
    [
        [1.1, 0.0],
        [-1.1, 0.0],
        [0.0, 1.1],
        [0.0, -1.1],
        [1.0, 1.0],
        [0.8, 0.8],
        [1e300, 0.0],
        [1e300, 1e300],
    ],
)
def test_invalid_batch_range(
    disk,
    invalid_point,
):
    points = np.array(
        [
            [0.0, 0.0],
            invalid_point,
            [0.3, 0.4],
        ]
    )

    original = points.copy()

    with pytest.raises(ValueError):
        disk.directions_at(points)

    np.testing.assert_array_equal(
        points,
        original,
    )


# ============================================================
# Recovery after invalid inputs
# ============================================================


@pytest.mark.parametrize(
    "invalid_points",
    [
        [],
        [[0.3]],
        [[float("nan"), 0.0]],
        [[float("inf"), 0.0]],
        [[True, 0.0]],
        [[2.0, 0.0]],
        [[0.0, 0.0], ["invalid", 0.0]],
        np.ma.array(
            [[0.3, 0.4]],
            mask=True,
        ),
    ],
)
def test_recovery_after_invalid_batch(
    disk,
    invalid_points,
):
    valid_points = np.array(
        [
            [0.0, 0.0],
            [0.3, 0.4],
            [0.0, 1.0],
        ]
    )

    original = valid_points.copy()

    parameters = (
        disk.azimuth_deg,
        disk.altitude_deg,
        disk.angular_diameter_deg,
    )

    basis = disk.basis_matrix.copy()
    expected = disk.directions_at(valid_points)

    for _ in range(20):
        with pytest.raises(ValueError):
            disk.directions_at(invalid_points)

        actual = disk.directions_at(valid_points)

        np.testing.assert_array_equal(
            actual,
            expected,
        )

        np.testing.assert_array_equal(
            disk.basis_matrix,
            basis,
        )

        np.testing.assert_array_equal(
            valid_points,
            original,
        )

        assert (
            disk.azimuth_deg,
            disk.altitude_deg,
            disk.angular_diameter_deg,
        ) == parameters


def test_recovery_after_invalid_scalar(disk):
    expected = disk.direction_at(0.3, 0.4)

    for value in INVALID_SCALARS:
        with pytest.raises(ValueError):
            disk.direction_at(value, 0.0)

        np.testing.assert_array_equal(
            disk.direction_at(0.3, 0.4),
            expected,
        )


def test_invalid_input_does_not_affect_other_disk():
    first = CelestialDisk(135, 45, 0.53)
    second = CelestialDisk(90, 30, 0.6)

    points = [
        [0.0, 0.0],
        [0.3, 0.4],
    ]

    expected = second.directions_at(points)

    with pytest.raises(ValueError):
        first.directions_at(
            [[2.0, 0.0]]
        )

    np.testing.assert_array_equal(
        second.directions_at(points),
        expected,
    )
