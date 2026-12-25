"""Unit tests for internal geoid grid boundary snapping."""

from pathlib import Path
from types import SimpleNamespace

import numpy as np
import pytest
from affine import Affine

from src.repository.geoid_repository import (
    GeoidCoverageError,
    GeoidRepository,
)


SNAP_TOLERANCE = 1e-11
NEAR_EPSILON = 1e-12
FAR_EPSILON = 1e-8
ATOL = 1e-9


@pytest.fixture
def repository():
    repo = GeoidRepository(
        grid_path=Path("unused.tif"),
        metadata_path=Path("unused.json"),
    )

    rows, columns = np.indices((4, 4))

    values = (
        20.0 + columns * 2.0 + rows * 3.0
    ).astype(np.float32)

    valid_mask = np.ones(
        (4, 4),
        dtype=bool,
    )

    repo._values = values
    repo._valid_mask = valid_mask

    # Pixel centers correspond to:
    # longitude = column + 0.5
    # latitude = -(row + 0.5)
    repo._inverse_transform = Affine.scale(
        1.0,
        -1.0,
    )

    repo._info = SimpleNamespace(
        width=4,
        height=4,
    )

    return repo


def to_coordinates(column, row):
    return (
        -(row + 0.5),
        column + 0.5,
    )


def interpolate(repository, column, row):
    latitude, longitude = to_coordinates(
        column,
        row,
    )

    return repository.get_geoid_height(
        latitude=latitude,
        longitude=longitude,
    )


def expected_value(column, row):
    return 20.0 + column * 2.0 + row * 3.0


def test_snap_tolerance_configuration():
    assert (
        GeoidRepository.GRID_INTEGER_SNAP_TOLERANCE
        == SNAP_TOLERANCE
    )


@pytest.mark.parametrize(
    "column,row",
    [
        (1.0, 0.5),
        (2.0, 1.5),
        (0.5, 1.0),
        (1.5, 2.0),
        (1.0, 1.0),
        (1.0, 2.0),
        (2.0, 1.0),
        (2.0, 2.0),
    ],
)
def test_exact_internal_boundaries(
    repository,
    column,
    row,
):
    actual = interpolate(
        repository,
        column,
        row,
    )

    assert actual == pytest.approx(
        expected_value(column, row),
        abs=ATOL,
        rel=0,
    )


@pytest.mark.parametrize(
    "delta",
    [-NEAR_EPSILON, 0.0, NEAR_EPSILON],
)
def test_vertical_boundary_selects_east_cell(
    repository,
    delta,
):
    # West cell is valid.
    # East cell contains NoData.
    repository._valid_mask[0, 2] = False

    with pytest.raises(
        GeoidCoverageError,
        match="Missing neighboring grid values",
    ):
        interpolate(
            repository,
            1.0 + delta,
            0.5,
        )


@pytest.mark.parametrize(
    "delta",
    [-NEAR_EPSILON, 0.0, NEAR_EPSILON],
)
def test_vertical_boundary_accepts_valid_east_cell(
    repository,
    delta,
):
    # West cell contains NoData.
    # East cell is valid.
    repository._valid_mask[0, 0] = False

    actual = interpolate(
        repository,
        1.0 + delta,
        0.5,
    )

    assert actual == expected_value(1.0, 0.5)


@pytest.mark.parametrize(
    "delta",
    [-NEAR_EPSILON, 0.0, NEAR_EPSILON],
)
def test_horizontal_boundary_selects_south_cell(
    repository,
    delta,
):
    # North cell is valid.
    # South cell contains NoData.
    repository._valid_mask[2, 0] = False

    with pytest.raises(
        GeoidCoverageError,
        match="Missing neighboring grid values",
    ):
        interpolate(
            repository,
            0.5,
            1.0 + delta,
        )


@pytest.mark.parametrize(
    "delta",
    [-NEAR_EPSILON, 0.0, NEAR_EPSILON],
)
def test_horizontal_boundary_accepts_valid_south_cell(
    repository,
    delta,
):
    repository._valid_mask[0, 0] = False

    actual = interpolate(
        repository,
        0.5,
        1.0 + delta,
    )

    assert actual == expected_value(0.5, 1.0)


@pytest.mark.parametrize(
    "column_delta",
    [-NEAR_EPSILON, 0.0, NEAR_EPSILON],
)
@pytest.mark.parametrize(
    "row_delta",
    [-NEAR_EPSILON, 0.0, NEAR_EPSILON],
)
def test_internal_node_selects_southeast_cell(
    repository,
    column_delta,
    row_delta,
):
    # Only the southeast cell contains this NoData node.
    repository._valid_mask[2, 2] = False

    with pytest.raises(
        GeoidCoverageError,
        match="Missing neighboring grid values",
    ):
        interpolate(
            repository,
            1.0 + column_delta,
            1.0 + row_delta,
        )


@pytest.mark.parametrize(
    "column_delta",
    [-NEAR_EPSILON, 0.0, NEAR_EPSILON],
)
@pytest.mark.parametrize(
    "row_delta",
    [-NEAR_EPSILON, 0.0, NEAR_EPSILON],
)
def test_internal_node_accepts_valid_southeast_cell(
    repository,
    column_delta,
    row_delta,
):
    # All neighboring cells except southeast contain NoData.
    repository._valid_mask[0, :] = False
    repository._valid_mask[:, 0] = False

    actual = interpolate(
        repository,
        1.0 + column_delta,
        1.0 + row_delta,
    )

    assert actual == expected_value(1.0, 1.0)


def test_vertical_offset_outside_snap_tolerance(
    repository,
):
    repository._valid_mask[0, 2] = False

    column = 1.0 - FAR_EPSILON

    actual = interpolate(
        repository,
        column,
        0.5,
    )

    assert actual == pytest.approx(
        expected_value(column, 0.5),
        abs=ATOL,
        rel=0,
    )

    with pytest.raises(GeoidCoverageError):
        interpolate(
            repository,
            1.0 + FAR_EPSILON,
            0.5,
        )


def test_horizontal_offset_outside_snap_tolerance(
    repository,
):
    repository._valid_mask[2, 0] = False

    row = 1.0 - FAR_EPSILON

    actual = interpolate(
        repository,
        0.5,
        row,
    )

    assert actual == pytest.approx(
        expected_value(0.5, row),
        abs=ATOL,
        rel=0,
    )

    with pytest.raises(GeoidCoverageError):
        interpolate(
            repository,
            0.5,
            1.0 + FAR_EPSILON,
        )


@pytest.mark.parametrize(
    "column,row",
    [
        (1.0 - FAR_EPSILON, 0.5),
        (1.0 + FAR_EPSILON, 0.5),
        (0.5, 1.0 - FAR_EPSILON),
        (0.5, 1.0 + FAR_EPSILON),
        (1.0 - FAR_EPSILON, 1.0 - FAR_EPSILON),
        (1.0 + FAR_EPSILON, 1.0 + FAR_EPSILON),
    ],
)
def test_coordinates_outside_tolerance_are_not_snapped(
    repository,
    column,
    row,
):
    actual = interpolate(
        repository,
        column,
        row,
    )

    expected = expected_value(column, row)

    assert actual == pytest.approx(
        expected,
        abs=ATOL,
        rel=0,
    )


def test_batch_matches_scalar_at_internal_boundaries(
    repository,
):
    columns = np.array([
        1.0 - NEAR_EPSILON,
        1.0,
        1.0 + NEAR_EPSILON,
        2.0,
        1.5,
    ])

    rows = np.array([
        1.0,
        1.0 - NEAR_EPSILON,
        1.0 + NEAR_EPSILON,
        2.0,
        1.5,
    ])

    latitudes, longitudes = to_coordinates(
        columns,
        rows,
    )

    actual = repository.get_geoid_heights(
        latitudes,
        longitudes,
    )

    expected = np.array([
        interpolate(repository, c, r)
        for c, r in zip(columns, rows)
    ])

    np.testing.assert_array_equal(
        actual,
        expected,
    )


@pytest.mark.parametrize(
    "invalid_index",
    [0, 1, 2],
)
def test_mixed_batch_rejects_invalid_boundary(
    repository,
    invalid_index,
):
    repository._valid_mask[2, 2] = False

    columns = np.full(3, 0.25)
    rows = np.full(3, 0.25)

    columns[invalid_index] = (
        1.0 - NEAR_EPSILON
    )

    rows[invalid_index] = (
        1.0 - NEAR_EPSILON
    )

    latitudes, longitudes = to_coordinates(
        columns,
        rows,
    )

    with pytest.raises(
        GeoidCoverageError,
        match=(
            "Missing neighboring grid values "
            f"at index {invalid_index}"
        ),
    ):
        repository.get_geoid_heights(
            latitudes,
            longitudes,
        )

    # A rejected batch must not corrupt repository state.
    actual = interpolate(
        repository,
        0.25,
        0.25,
    )

    assert actual == expected_value(0.25, 0.25)