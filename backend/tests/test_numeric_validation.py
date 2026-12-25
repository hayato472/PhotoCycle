"""Unit tests for shared numeric validation."""

import numpy as np
import pytest

from src.utils.numeric_validation import (
    validate_real_scalar,
    validate_real_array,
)


class TestValidateRealScalar:

    @pytest.mark.parametrize(
        "value, expected",
        [
            (0, 0.0),
            (10, 10.0),
            (-10, -10.0),
            (10.5, 10.5),
            (-5.5, -5.5),
            (np.int32(10), 10.0),
            (np.int64(10), 10.0),
            (np.uint32(10), 10.0),
            (np.uint64(10), 10.0),
            (np.float32(10.5), 10.5),
            (np.float64(10.5), 10.5),
        ],
    )
    def test_valid_scalar(self, value, expected):
        result = validate_real_scalar(value, "value")

        assert isinstance(result, float)
        assert result == expected

    @pytest.mark.parametrize(
        "value",
        [
            True,
            False,
            np.bool_(True),
            np.bool_(False),
            "10",
            "10.5",
            "",
            None,
            1 + 2j,
            np.complex64(1 + 2j),
            [],
            {},
            np.array([10]),
        ],
    )
    def test_invalid_scalar_type(self, value):
        with pytest.raises(ValueError):
            validate_real_scalar(value, "value")

    @pytest.mark.parametrize(
        "value",
        [
            float("nan"),
            float("inf"),
            float("-inf"),
            np.float32("nan"),
            np.float64("inf"),
        ],
    )
    def test_nonfinite_scalar(self, value):
        with pytest.raises(ValueError, match="finite"):
            validate_real_scalar(value, "value")

    def test_integer_overflow(self):
        with pytest.raises(ValueError):
            validate_real_scalar(10**1000, "value")

    def test_error_contains_parameter_name(self):
        with pytest.raises(ValueError, match="latitude"):
            validate_real_scalar(True, "latitude")


class TestValidateRealArray:

    @pytest.mark.parametrize(
        "values",
        [
            [1, 2, 3],
            [1.0, 2.0, 3.0],
            (1, 2, 3),
            np.array([1, 2, 3], dtype=np.int32),
            np.array([1, 2, 3], dtype=np.int64),
            np.array([1, 2, 3], dtype=np.uint32),
            np.array([1, 2, 3], dtype=np.uint64),
            np.array([1, 2, 3], dtype=np.float32),
            np.array([1, 2, 3], dtype=np.float64),
            np.array([1, 2, 3], dtype=object),
        ],
    )
    def test_valid_array(self, values):
        result = validate_real_array(values, "values")

        assert result.dtype == np.float64
        assert result.ndim == 1

        np.testing.assert_array_equal(
            result,
            [1.0, 2.0, 3.0],
        )

    def test_negative_and_fractional_values(self):
        result = validate_real_array(
            [-10, 0, 2.5],
            "values",
        )

        np.testing.assert_array_equal(
            result,
            [-10.0, 0.0, 2.5],
        )

    @pytest.mark.parametrize(
        "values",
        [
            [True, False],
            [1, True],
            [1.0, np.bool_(True)],
            np.array([True, False]),
            ["1", "2"],
            [1, "2"],
            np.array(["1", "2"]),
            [None],
            [1 + 2j],
            np.array([1 + 2j]),
            np.array([1, True], dtype=object),
            np.array([1, "2"], dtype=object),
        ],
    )
    def test_invalid_element_types(self, values):
        with pytest.raises(ValueError):
            validate_real_array(values, "values")

    @pytest.mark.parametrize(
        "values",
        [
            [float("nan")],
            [float("inf")],
            [float("-inf")],
            [1, float("nan")],
            np.array([1.0, np.nan]),
            np.array([1.0, np.inf]),
        ],
    )
    def test_nonfinite_elements(self, values):
        with pytest.raises(ValueError, match="finite"):
            validate_real_array(values, "values")

    @pytest.mark.parametrize(
        "values",
        [
            [],
            (),
            np.array([]),
        ],
    )
    def test_empty_array(self, values):
        with pytest.raises(ValueError, match="empty"):
            validate_real_array(values, "values")

    @pytest.mark.parametrize(
        "values",
        [
            10,
            None,
            "10",
            [[1, 2]],
            np.array([[1, 2]]),
            np.zeros((1, 1, 1)),
        ],
    )
    def test_invalid_dimensions(self, values):
        with pytest.raises(ValueError, match="one-dimensional"):
            validate_real_array(values, "values")

    def test_integer_overflow(self):
        with pytest.raises(ValueError):
            validate_real_array(
                [10**1000],
                "values",
            )

    def test_error_contains_element_index(self):
        with pytest.raises(ValueError, match=r"values\[1\]"):
            validate_real_array(
                [10, True],
                "values",
            )

    def test_input_not_modified(self):
        original = np.array(
            [1, 2, 3],
            dtype=np.int32,
        )

        before = original.copy()

        validate_real_array(original, "values")

        np.testing.assert_array_equal(
            original,
            before,
        )

    def test_float64_fast_path(self):
        original = np.array(
            [1.0, 2.0, 3.0],
            dtype=np.float64,
        )

        result = validate_real_array(
            original,
            "values",
        )

        assert np.shares_memory(result, original)