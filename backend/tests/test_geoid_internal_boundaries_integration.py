"""Regression tests for real GSIGEO2011 internal boundaries."""

import numpy as np
import pytest
import rasterio

from src.config.settings import get_settings
from src.repository.geoid_repository import (
    GeoidCoverageError,
    GeoidRepository,
)


pytestmark = pytest.mark.integration

EPSILON = 1e-6
ATOL = 1e-9


# Grid coordinates where false acceptance was reproduced.
REGRESSION_POINTS = (
    (790.5, 1054.0),
    (791.5, 1054.0),
    (790.0, 1054.0),
    (791.0, 1054.0),
)


@pytest.fixture(scope="module")
def dataset():
    settings = get_settings()

    repository = GeoidRepository(
        grid_path=settings.geoid_grid_path,
        metadata_path=settings.geoid_metadata_path,
    )

    repository.load()

    with rasterio.open(
        settings.geoid_grid_path
    ) as source:
        transform = source.transform

        masked = source.read(
            1,
            masked=True,
        )

        values = np.asarray(masked.data)

        valid = (
            ~np.ma.getmaskarray(masked)
            & np.isfinite(values)
            & (values != source.nodata)
        )

    valid_cells = (
        valid[:-1, :-1]
        & valid[:-1, 1:]
        & valid[1:, :-1]
        & valid[1:, 1:]
    )

    return repository, transform, valid_cells


def to_coordinates(transform, column, row):
    longitude, latitude = transform @ (
        column + 0.5,
        row + 0.5,
    )

    return latitude, longitude


def expected_validity(valid_cells, column, row):
    c = min(
        int(np.floor(column)),
        valid_cells.shape[1] - 1,
    )

    r = min(
        int(np.floor(row)),
        valid_cells.shape[0] - 1,
    )

    return bool(valid_cells[r, c])


def assert_validity(
    repository,
    latitude,
    longitude,
    expected,
):
    if expected:
        value = repository.get_geoid_height(
            latitude,
            longitude,
        )

        assert np.isfinite(value)

    else:
        with pytest.raises(
            GeoidCoverageError,
            match="Missing neighboring grid values",
        ):
            repository.get_geoid_height(
                latitude,
                longitude,
            )


@pytest.mark.parametrize(
    "column,row",
    REGRESSION_POINTS,
)
def test_known_false_acceptance_is_rejected(
    dataset,
    column,
    row,
):
    repository, transform, valid_cells = dataset

    assert not expected_validity(
        valid_cells,
        column,
        row,
    )

    latitude, longitude = to_coordinates(
        transform,
        column,
        row,
    )

    assert_validity(
        repository,
        latitude,
        longitude,
        expected=False,
    )


@pytest.mark.parametrize(
    "column,row",
    REGRESSION_POINTS,
)
@pytest.mark.parametrize(
    "delta",
    [-EPSILON, EPSILON],
)
def test_known_boundary_offsets(
    dataset,
    column,
    row,
    delta,
):
    repository, transform, valid_cells = dataset

    offset_row = row + delta

    expected = expected_validity(
        valid_cells,
        column,
        offset_row,
    )

    latitude, longitude = to_coordinates(
        transform,
        column,
        offset_row,
    )

    assert_validity(
        repository,
        latitude,
        longitude,
        expected,
    )


def test_all_exact_vertical_boundaries(dataset):
    repository, transform, valid_cells = dataset

    rows, columns = np.where(
        valid_cells[:, :-1]
        != valid_cells[:, 1:]
    )

    assert rows.size == 3260

    for r, c in zip(rows, columns):
        column = float(c) + 1.0
        row = float(r) + 0.5

        latitude, longitude = to_coordinates(
            transform,
            column,
            row,
        )

        assert_validity(
            repository,
            latitude,
            longitude,
            expected=bool(
                valid_cells[r, c + 1]
            ),
        )


def test_all_exact_horizontal_boundaries(dataset):
    repository, transform, valid_cells = dataset

    rows, columns = np.where(
        valid_cells[:-1, :]
        != valid_cells[1:, :]
    )

    assert rows.size == 2452

    for r, c in zip(rows, columns):
        column = float(c) + 0.5
        row = float(r) + 1.0

        latitude, longitude = to_coordinates(
            transform,
            column,
            row,
        )

        assert_validity(
            repository,
            latitude,
            longitude,
            expected=bool(
                valid_cells[r + 1, c]
            ),
        )


def test_all_internal_nodes_near_nodata(dataset):
    repository, transform, valid_cells = dataset

    adjacent_count = (
        valid_cells[:-1, :-1].astype(np.uint8)
        + valid_cells[:-1, 1:].astype(np.uint8)
        + valid_cells[1:, :-1].astype(np.uint8)
        + valid_cells[1:, 1:].astype(np.uint8)
    )

    rows, columns = np.where(
        (adjacent_count > 0)
        & (adjacent_count < 4)
    )

    assert rows.size == 5712

    for r, c in zip(rows, columns):
        column = float(c) + 1.0
        row = float(r) + 1.0

        latitude, longitude = to_coordinates(
            transform,
            column,
            row,
        )

        assert_validity(
            repository,
            latitude,
            longitude,
            expected=bool(
                valid_cells[r + 1, c + 1]
            ),
        )


@pytest.mark.parametrize(
    "invalid_index",
    [0, 1, 2],
)
def test_real_mixed_batch_rejects_boundary(
    dataset,
    invalid_index,
):
    repository, transform, _ = dataset

    latitudes = np.full(3, 35.4549)
    longitudes = np.full(3, 139.6314)

    latitude, longitude = to_coordinates(
        transform,
        *REGRESSION_POINTS[0],
    )

    latitudes[invalid_index] = latitude
    longitudes[invalid_index] = longitude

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

    actual = repository.get_geoid_height(
        35.4549,
        139.6314,
    )

    assert actual == pytest.approx(
        36.3531849870862,
        abs=ATOL,
        rel=0,
    )