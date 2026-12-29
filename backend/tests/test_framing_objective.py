"""Permanent regression tests for lightweight framing objectives."""

from dataclasses import fields
import math

import numpy as np
import pytest

from src.algorithm.composition.camera_framing import (
    FramingBounds,
    calculate_framing,
    contains_bounds,
)

from src.algorithm.optimization.framing_objective import (
    FramingObjective,
    calculate_framing_objective,
)


LANDMARK = (-0.4, -0.3, 0.1, 0.5)
CELESTIAL = (0.3, 0.2, 0.5, 0.4)


COMMON_FIELDS = (
    "combined_bounds",
    "minimum_horizontal_half_extent",
    "minimum_vertical_half_extent",
    "recommended_horizontal_half_extent",
    "recommended_vertical_half_extent",
)


def assert_exact_objective(actual, expected):

    assert isinstance(actual, FramingObjective)

    assert tuple(
        field.name
        for field in fields(actual)
    ) == COMMON_FIELDS

    for name in COMMON_FIELDS:

        assert getattr(actual, name) == (
            getattr(expected, name)
        ), name

    assert actual.objective == (
        expected.minimum_vertical_half_extent
    )

    assert expected.framing_verified

    assert not expected.visibility_verified

    assert contains_bounds(
        actual.combined_bounds,
        actual.minimum_horizontal_half_extent,
        actual.minimum_vertical_half_extent,
    )

    assert contains_bounds(
        actual.combined_bounds,
        actual.recommended_horizontal_half_extent,
        actual.recommended_vertical_half_extent,
    )


def compare_valid(
    landmark,
    celestial,
    **options,
):

    expected = calculate_framing(
        landmark, celestial,
        **options,
    )

    actual = calculate_framing_objective(
        landmark, celestial,
        **options,
    )

    assert_exact_objective(actual, expected)

    return actual


def compare_invalid(
    landmark,
    celestial,
    **options,
):

    with pytest.raises(
        (ValueError, ArithmeticError),
    ) as reference_error:

        calculate_framing(
            landmark, celestial,
            **options,
        )

    with pytest.raises(
        type(reference_error.value),
    ) as objective_error:

        calculate_framing_objective(
            landmark, celestial,
            **options,
        )

    assert type(objective_error.value) is (
        type(reference_error.value)
    )

    assert str(objective_error.value) == (
        str(reference_error.value)
    )


def compare_outcome(
    landmark,
    celestial,
    **options,
):

    try:

        expected = calculate_framing(
            landmark, celestial,
            **options,
        )

    except (ValueError, ArithmeticError) as error:

        with pytest.raises(type(error)) as actual:

            calculate_framing_objective(
                landmark, celestial,
                **options,
            )

        assert type(actual.value) is type(error)

        assert str(actual.value) == str(error)

        return False

    actual = calculate_framing_objective(
        landmark, celestial,
        **options,
    )

    assert_exact_objective(actual, expected)

    return True


def test_default_parameters():

    compare_valid(
        LANDMARK, CELESTIAL,
    )


def test_known_objective():

    result = compare_valid(
        LANDMARK,
        CELESTIAL,
        aspect_ratio=4 / 3,
        margin_ratio=0.10,
    )

    assert result.combined_bounds.bounds == (
        -0.4, -0.3, 0.5, 0.5,
    )

    assert result.objective == 0.5

    assert result.minimum_vertical_half_extent == 0.5

    assert result.minimum_horizontal_half_extent == (
        0.5 * (4 / 3)
    )

    assert result.recommended_vertical_half_extent == (
        0.5 * (1.0 + 0.10)
    )


@pytest.mark.parametrize(
    "aspect_ratio",
    [
        0.25, 9/16, 3/4, 1.0,
        4/3, 3/2, 16/9, 2.0, 4.0,
    ],
)
@pytest.mark.parametrize(
    "margin_ratio",
    [0.0, 0.01, 0.10, 0.25, 0.50, 1.0],
)
def test_aspect_ratios_and_margins(
    aspect_ratio,
    margin_ratio,
):

    compare_valid(
        LANDMARK,
        CELESTIAL,
        aspect_ratio=aspect_ratio,
        margin_ratio=margin_ratio,
    )


@pytest.mark.parametrize(
    "representation",
    ["tuple", "list", "numpy", "dataclass"],
)
def test_bounds_representations(representation):

    def convert(values):

        if representation == "tuple":

            return tuple(values)

        if representation == "list":

            return list(values)

        if representation == "numpy":

            return np.array(values)

        return FramingBounds(*values)

    compare_valid(
        convert(LANDMARK),
        convert(CELESTIAL),
    )


def test_horizontal_limited_framing():

    result = compare_valid(
        (-2.0, -0.1, 1.0, 0.1),
        (0.0, -0.1, 3.0, 0.1),
        aspect_ratio=2.0,
        margin_ratio=0.0,
    )

    assert result.minimum_horizontal_half_extent == 3.0
    assert result.minimum_vertical_half_extent == 1.5
    assert result.objective == 1.5


def test_vertical_limited_framing():

    result = compare_valid(
        (-0.1, -2.0, 0.1, 1.0),
        (-0.1, 0.0, 0.1, 3.0),
        aspect_ratio=2.0,
        margin_ratio=0.0,
    )

    assert result.minimum_horizontal_half_extent == 6.0
    assert result.minimum_vertical_half_extent == 3.0
    assert result.objective == 3.0


@pytest.mark.parametrize(
    "landmark,celestial",
    [
        ((1.0, 2.0, 3.0, 4.0),
         (5.0, 6.0, 7.0, 8.0)),

        ((-8.0, -7.0, -6.0, -5.0),
         (-4.0, -3.0, -2.0, -1.0)),

        ((-8.0, 1.0, -4.0, 3.0),
         (2.0, -5.0, 7.0, -1.0)),

        ((-1.0, -1.0, 1.0, 1.0),
         (-1.0, -1.0, 1.0, 1.0)),

        ((-10.0, -10.0, 10.0, 10.0),
         (-0.1, -0.1, 0.1, 0.1)),

        ((-1.0, 0.0, 1.0, 0.0),
         (0.0, 0.0, 0.0, 0.0)),

        ((0.0, -1.0, 0.0, 1.0),
         (0.0, 0.0, 0.0, 0.0)),

        ((1.0, 1.0, 1.0, 1.0),
         (2.0, 2.0, 2.0, 2.0)),
    ],
)
def test_asymmetric_and_degenerate_bounds(
    landmark, celestial,
):

    compare_valid(
        landmark, celestial,
    )


def test_zero_margin_preserves_minimum():

    result = compare_valid(
        LANDMARK,
        CELESTIAL,
        margin_ratio=0.0,
    )

    assert result.minimum_horizontal_half_extent == (
        result.recommended_horizontal_half_extent
    )

    assert result.minimum_vertical_half_extent == (
        result.recommended_vertical_half_extent
    )


@pytest.mark.parametrize(
    "extent",
    [
        math.nextafter(1.0, 0.0),
        1.0,
        math.nextafter(1.0, math.inf),
        math.nextafter(0.1, 0.0),
        0.1,
        math.nextafter(0.1, math.inf),
    ],
)
@pytest.mark.parametrize(
    "aspect_ratio",
    [0.3, 0.7, 1.1, 4/3, 16/9],
)
def test_floating_point_boundaries(
    extent, aspect_ratio,
):

    compare_valid(
        (-extent, -extent / 10, extent, extent / 10),
        (0.0, 0.0, 0.0, 0.0),
        aspect_ratio=aspect_ratio,
        margin_ratio=0.0,
    )


def test_rounding_correction_is_exercised():

    rng = np.random.default_rng(2026)

    corrected_cases = 0

    for _ in range(2000):

        required_horizontal = float(
            rng.uniform(0.01, 100.0)
        )

        aspect_ratio = float(
            rng.uniform(0.1, 4.0)
        )

        raw_vertical = (
            required_horizontal / aspect_ratio
        )

        raw_horizontal = (
            raw_vertical * aspect_ratio
        )

        if raw_horizontal >= required_horizontal:

            continue

        result = compare_valid(
            (
                -required_horizontal,
                -raw_vertical / 10,
                required_horizontal,
                raw_vertical / 10,
            ),
            (0.0, 0.0, 0.0, 0.0),
            aspect_ratio=aspect_ratio,
            margin_ratio=0.0,
        )

        assert result.minimum_vertical_half_extent > (
            raw_vertical
        )

        assert result.minimum_horizontal_half_extent >= (
            required_horizontal
        )

        corrected_cases += 1

    assert corrected_cases > 0


@pytest.mark.parametrize(
    "scale",
    [
        1e-300,
        1e-200,
        1e-100,
        1e-20,
        1e-10,
        1e-5,
        1.0,
        1e5,
        1e10,
        1e12,
    ],
)
def test_representable_extreme_scales(scale):

    landmark = tuple(
        value * scale
        for value in LANDMARK
    )

    celestial = tuple(
        value * scale
        for value in CELESTIAL
    )

    compare_valid(
        landmark, celestial,
    )


@pytest.mark.parametrize(
    "scale",
    [
        1e16,
        1e20,
        1e100,
        1e200,
        1e300,
        np.finfo(np.float64).max,
        np.nextafter(0.0, 1.0),
    ],
)
@pytest.mark.parametrize(
    "aspect_ratio",
    [1e-100, 0.5, 1.0, 4/3, 2.0, 1e100],
)
@pytest.mark.parametrize(
    "margin_ratio",
    [0.0, 0.10, 1e100],
)
def test_extreme_numeric_outcome(
    scale,
    aspect_ratio,
    margin_ratio,
):

    scale = float(scale)

    landmark = tuple(
        value * scale
        for value in LANDMARK
    )

    celestial = tuple(
        value * scale
        for value in CELESTIAL
    )

    compare_outcome(
        landmark,
        celestial,
        aspect_ratio=aspect_ratio,
        margin_ratio=margin_ratio,
    )


@pytest.mark.parametrize(
    "aspect_ratio",
    [
        0.0, -1.0,
        np.nan, np.inf, -np.inf,
        True, False,
        "4:3", "1.0",
        1 + 2j,
    ],
)
def test_invalid_aspect_ratio(aspect_ratio):

    compare_invalid(
        LANDMARK,
        CELESTIAL,
        aspect_ratio=aspect_ratio,
    )


@pytest.mark.parametrize(
    "margin_ratio",
    [
        -0.1, -1.0,
        np.nan, np.inf, -np.inf,
        True, False,
        "0.1",
        1 + 2j,
    ],
)
def test_invalid_margin_ratio(margin_ratio):

    compare_invalid(
        LANDMARK,
        CELESTIAL,
        margin_ratio=margin_ratio,
    )


@pytest.mark.parametrize(
    "bounds",
    [
        (1.0, 0.0, -1.0, 1.0),
        (0.0, 1.0, 1.0, -1.0),
        (0.0, 0.0, np.nan, 1.0),
        (0.0, 0.0, 1.0, np.inf),
        (-np.inf, 0.0, 1.0, 1.0),
        (0.0, 0.0, 1.0),
        (0.0, 0.0, 1.0, 1.0, 2.0),
        (False, 0.0, 1.0, 1.0),
        ("0", "0", "1", "1"),
        (0j, 0j, 1j, 1j),
        np.zeros((2, 2)),
        np.ma.array(
            [0.0, 0.0, 1.0, 1.0],
            mask=True,
        ),
    ],
)
@pytest.mark.parametrize(
    "target",
    ["landmark", "celestial"],
)
def test_invalid_bounds(bounds, target):

    if target == "landmark":

        compare_invalid(
            bounds, CELESTIAL,
        )

    else:

        compare_invalid(
            LANDMARK, bounds,
        )


def test_zero_extent():

    compare_invalid(
        (0.0, 0.0, 0.0, 0.0),
        (0.0, 0.0, 0.0, 0.0),
    )


def test_minimum_extent_overflow():

    compare_invalid(
        (-1e308, -1.0, 1e308, 1.0),
        (0.0, 0.0, 0.0, 0.0),
        aspect_ratio=0.1,
    )


def test_recommended_extent_overflow():

    compare_invalid(
        (-1e100, -1e100, 1e100, 1e100),
        (0.0, 0.0, 0.0, 0.0),
        aspect_ratio=1.0,
        margin_ratio=1e300,
    )


def test_unrepresentable_fov():

    compare_invalid(
        (-1e100, -1e100, 1e100, 1e100),
        (0.0, 0.0, 0.0, 0.0),
        aspect_ratio=1.0,
        margin_ratio=0.0,
    )


@pytest.mark.parametrize("seed", range(40))
def test_random_exact_equivalence(seed):

    rng = np.random.default_rng(seed)

    for _ in range(200):

        scale = float(
            10.0 ** rng.uniform(-10.0, 10.0)
        )

        first = rng.uniform(
            -1.0, 1.0,
            size=(2, 2),
        ) * scale

        second = rng.uniform(
            -1.0, 1.0,
            size=(2, 2),
        ) * scale

        landmark = np.concatenate([
            first.min(axis=0),
            first.max(axis=0),
        ])

        celestial = np.concatenate([
            second.min(axis=0),
            second.max(axis=0),
        ])

        aspect_ratio = float(
            rng.uniform(0.25, 4.0)
        )

        margin_ratio = float(
            rng.uniform(0.0, 1.0)
        )

        compare_valid(
            landmark,
            celestial,
            aspect_ratio=aspect_ratio,
            margin_ratio=margin_ratio,
        )
