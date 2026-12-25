"""Tests for masked numeric inputs and ndarray normalization."""

import numpy as np
import pytest

from src.utils.numeric_validation import (
    validate_real_scalar,
    validate_real_array,
)


class TestMaskedScalarInputs:

    @pytest.mark.parametrize(
        "value",
        [
            np.ma.masked,
            np.ma.array(35.4, mask=False),
            np.ma.array(35.4, mask=True),
            np.ma.array([35.4], mask=False),
            np.ma.array([35.4], mask=True),
        ],
    )
    def test_reject_masked_scalar(self, value):

        with pytest.raises(
            ValueError,
            match="masked array",
        ):
            validate_real_scalar(value, "latitude")

    def test_error_contains_parameter_name(self):

        with pytest.raises(
            ValueError,
            match="height_m.*masked array",
        ):
            validate_real_scalar(
                np.ma.masked,
                "height_m",
            )


class TestMaskedArrayInputs:

    @pytest.mark.parametrize(
        "values",
        [
            np.ma.array(
                [35.4, 35.5],
                mask=[False, True],
            ),
            np.ma.array(
                [35.4, 35.5],
                mask=[True, True],
            ),
            np.ma.array(
                [35.4, 35.5],
                mask=False,
            ),
            np.ma.array(
                [35.4, np.nan],
                mask=[False, True],
            ),
            np.ma.array(
                [35.4, np.inf],
                mask=[False, True],
            ),
            np.ma.array(
                [35.4, -np.inf],
                mask=[False, True],
            ),
            np.ma.array(
                [35, 36],
                mask=[False, True],
            ),
            np.ma.array(
                [35, 36],
                mask=False,
                dtype=np.int32,
            ),
            np.ma.array(
                [35.4, 35.5],
                mask=np.ma.nomask,
            ),
            np.ma.array(
                [],
                mask=False,
            ),
            np.ma.array(
                35.4,
                mask=False,
            ),
            np.ma.masked,
        ],
    )
    def test_reject_masked_array(self, values):

        with pytest.raises(
            ValueError,
            match="masked array",
        ):
            validate_real_array(
                values,
                "latitudes",
            )

    def test_error_contains_parameter_name(self):

        with pytest.raises(
            ValueError,
            match="longitudes.*masked array",
        ):
            validate_real_array(
                np.ma.array([139.6], mask=True),
                "longitudes",
            )

    def test_masked_input_not_modified(self):

        values = np.ma.array(
            [35.4, 35.5],
            mask=[False, True],
        )

        original_data = values.data.copy()
        original_mask = values.mask.copy()

        with pytest.raises(ValueError):
            validate_real_array(
                values,
                "latitudes",
            )

        np.testing.assert_array_equal(
            values.data,
            original_data,
        )

        np.testing.assert_array_equal(
            values.mask,
            original_mask,
        )


class TestMaskedElements:

    @pytest.mark.parametrize(
        "values",
        [
            [35.4, np.ma.masked],
            (35.4, np.ma.masked),
            np.array(
                [35.4, np.ma.masked],
                dtype=object,
            ),
        ],
    )
    def test_reject_masked_element(self, values):

        with pytest.raises(
            ValueError,
            match=r"values\[1\].*masked array",
        ):
            validate_real_array(
                values,
                "values",
            )


class TestNormalArrayBehavior:

    @pytest.mark.parametrize(
        "values",
        [
            [35.4, 35.5],
            (35.4, 35.5),
            np.array(
                [35.4, 35.5],
                dtype=np.float64,
            ),
            np.array(
                [35.4, 35.5],
                dtype=np.float32,
            ),
        ],
    )
    def test_normal_array_is_accepted(self, values):

        result = validate_real_array(
            values,
            "values",
        )

        assert type(result) is np.ndarray
        assert result.dtype == np.float64

        assert not np.ma.isMaskedArray(result)

        np.testing.assert_allclose(
            result,
            [35.4, 35.5],
            rtol=0,
            atol=1e-5,
        )

    def test_float64_fast_path_preserved(self):

        original = np.array(
            [35.4, 35.5],
            dtype=np.float64,
        )

        result = validate_real_array(
            original,
            "values",
        )

        assert np.shares_memory(
            result,
            original,
        )

    def test_ndarray_subclass_normalized(self):

        class CustomArray(np.ndarray):
            pass

        original = np.array(
            [35.4, 35.5],
            dtype=np.float64,
        ).view(CustomArray)

        result = validate_real_array(
            original,
            "values",
        )

        assert type(result) is np.ndarray

        np.testing.assert_array_equal(
            result,
            original,
        )

    def test_noncontiguous_array(self):

        original = np.arange(
            10,
            dtype=np.float64,
        )[::2]

        result = validate_real_array(
            original,
            "values",
        )

        np.testing.assert_array_equal(
            result,
            [0, 2, 4, 6, 8],
        )

    def test_readonly_array(self):

        original = np.array(
            [35.4, 35.5],
            dtype=np.float64,
        )

        original.setflags(write=False)

        result = validate_real_array(
            original,
            "values",
        )

        np.testing.assert_array_equal(
            result,
            original,
        )

        assert not original.flags.writeable