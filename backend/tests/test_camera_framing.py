"""Tests for geometric camera framing."""

import math

import numpy as np
import pytest

from src.algorithm.composition.camera_framing import (
    FramingBounds,
    calculate_framing,
    combine_framing_bounds,
    contains_bounds,
    normalize_image_bounds,
)


LANDMARK = (-0.4, -0.3, 0.1, 0.5)

CELESTIAL = (0.3, 0.2, 0.5, 0.4)


def test_combined_bounds():

    result = combine_framing_bounds(
        LANDMARK,
        CELESTIAL,
    )

    assert result.bounds == (
        -0.4, -0.3, 0.5, 0.5
    )


def test_known_framing():

    result = calculate_framing(
        LANDMARK,
        CELESTIAL,
        aspect_ratio=4 / 3,
        margin_ratio=0.10,
    )

    assert result.framing_verified
    assert not result.visibility_verified

    assert result.minimum_vertical_half_extent == (
        pytest.approx(0.5)
    )

    assert result.minimum_horizontal_half_extent == (
        pytest.approx(2 / 3)
    )

    assert result.recommended_vertical_half_extent == (
        pytest.approx(0.55)
    )

    assert result.recommended_horizontal_half_extent == (
        pytest.approx(11 / 15)
    )


@pytest.mark.parametrize(
    "aspect_ratio",
    [9/16, 3/4, 1.0, 4/3, 3/2, 16/9, 2.0],
)
@pytest.mark.parametrize(
    "margin_ratio",
    [0.0, 0.01, 0.10, 0.25, 0.50],
)
def test_aspect_ratio_and_margin(
    aspect_ratio,
    margin_ratio,
):

    result = calculate_framing(
        LANDMARK,
        CELESTIAL,
        aspect_ratio=aspect_ratio,
        margin_ratio=margin_ratio,
    )

    h = result.minimum_horizontal_half_extent
    v = result.minimum_vertical_half_extent

    rh = result.recommended_horizontal_half_extent
    rv = result.recommended_vertical_half_extent

    assert h / v == pytest.approx(
        aspect_ratio,
        rel=1e-14,
    )

    assert rh / rv == pytest.approx(
        aspect_ratio,
        rel=1e-14,
    )

    assert rh == pytest.approx(
        h * (1 + margin_ratio),
        rel=1e-14,
    )

    assert rv == pytest.approx(
        v * (1 + margin_ratio),
        rel=1e-14,
    )

    assert contains_bounds(
        result.combined_bounds,
        h,
        v,
    )

    assert contains_bounds(
        result.combined_bounds,
        rh,
        rv,
    )

    assert result.framing_verified


@pytest.mark.parametrize(
    "aspect_ratio",
    [0.5, 1.0, 4/3, 2.0],
)
def test_minimum_extent(aspect_ratio):

    result = calculate_framing(
        LANDMARK,
        CELESTIAL,
        aspect_ratio=aspect_ratio,
        margin_ratio=0.0,
    )

    smaller_vertical = (
        result.minimum_vertical_half_extent
        * (1 - 1e-10)
    )

    smaller_horizontal = (
        smaller_vertical * aspect_ratio
    )

    assert not contains_bounds(
        result.combined_bounds,
        smaller_horizontal,
        smaller_vertical,
    )


def test_fov_conversion():

    result = calculate_framing(
        LANDMARK,
        CELESTIAL,
    )

    pairs = (
        (
            result.minimum_horizontal_fov_deg,
            result.minimum_horizontal_half_extent,
        ),
        (
            result.minimum_vertical_fov_deg,
            result.minimum_vertical_half_extent,
        ),
        (
            result.recommended_horizontal_fov_deg,
            result.recommended_horizontal_half_extent,
        ),
        (
            result.recommended_vertical_fov_deg,
            result.recommended_vertical_half_extent,
        ),
    )

    for fov, extent in pairs:

        assert math.tan(
            math.radians(fov / 2)
        ) == pytest.approx(
            extent,
            rel=1e-14,
        )


def test_image_coordinate_orientation():

    result = normalize_image_bounds(
        (-0.5, 0.0, 0.0, 0.5),
        0.5,
        0.5,
    )

    assert result.bounds == (
        0.0, 0.0, 0.5, 0.5
    )


def test_full_image_bounds():

    result = normalize_image_bounds(
        (-2.0, -1.0, 2.0, 1.0),
        2.0,
        1.0,
    )

    assert result.bounds == (
        0.0, 0.0, 1.0, 1.0
    )


def test_no_silent_image_clipping():

    result = normalize_image_bounds(
        (-2.0, -1.0, 2.0, 1.0),
        1.0,
        1.0,
    )

    assert result.min_x < 0.0
    assert result.max_x > 1.0


@pytest.mark.parametrize(
    "seed",
    range(30),
)
def test_random_framing(seed):

    rng = np.random.default_rng(seed)

    for _ in range(100):

        first = rng.uniform(
            -100.0,
            100.0,
            size=(2, 2),
        )

        second = rng.uniform(
            -100.0,
            100.0,
            size=(2, 2),
        )

        landmark = np.concatenate([
            first.min(axis=0),
            first.max(axis=0),
        ])

        celestial = np.concatenate([
            second.min(axis=0),
            second.max(axis=0),
        ])

        aspect_ratio = float(
            rng.uniform(0.4, 2.5)
        )

        margin_ratio = float(
            rng.uniform(0.0, 0.5)
        )

        result = calculate_framing(
            landmark,
            celestial,
            aspect_ratio=aspect_ratio,
            margin_ratio=margin_ratio,
        )

        assert result.framing_verified

        for bounds in (
            result.landmark_image_bounds,
            result.celestial_image_bounds,
        ):

            assert all(
                0.0 <= value <= 1.0
                for value in bounds.bounds
            )

        expected = max(
            abs(result.combined_bounds.min_y),
            abs(result.combined_bounds.max_y),
            abs(result.combined_bounds.min_x)
            / aspect_ratio,
            abs(result.combined_bounds.max_x)
            / aspect_ratio,
        )

        assert (
            result.minimum_vertical_half_extent
            == pytest.approx(
                expected,
                rel=1e-14,
            )
        )


@pytest.mark.parametrize(
    "aspect_ratio",
    [0.0, -1.0, np.nan, np.inf, True, "4:3"],
)
def test_invalid_aspect_ratio(aspect_ratio):

    with pytest.raises(ValueError):

        calculate_framing(
            LANDMARK,
            CELESTIAL,
            aspect_ratio=aspect_ratio,
        )


@pytest.mark.parametrize(
    "margin_ratio",
    [-0.1, np.nan, np.inf, True, "0.1"],
)
def test_invalid_margin_ratio(margin_ratio):

    with pytest.raises(ValueError):

        calculate_framing(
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
        (0.0, 0.0, 1.0),
        (False, 0.0, 1.0, 1.0),
    ],
)
def test_invalid_bounds(bounds):

    with pytest.raises(ValueError):

        calculate_framing(
            bounds,
            CELESTIAL,
        )


def test_zero_extent():

    with pytest.raises(ValueError):

        calculate_framing(
            (0.0, 0.0, 0.0, 0.0),
            (0.0, 0.0, 0.0, 0.0),
        )


def test_exact_containment_boundary():

    assert contains_bounds(
        (-1.0, -1.0, 1.0, 1.0),
        1.0,
        1.0,
    )

    assert not contains_bounds(
        (-1.0, -1.0, math.nextafter(1.0, math.inf), 1.0),
        1.0,
        1.0,
    )


def test_bounds_properties():

    bounds = FramingBounds(
        -2.0,
        -1.0,
        4.0,
        3.0,
    )

    assert bounds.width == 6.0
    assert bounds.height == 4.0
    assert bounds.center == (1.0, 1.0)
