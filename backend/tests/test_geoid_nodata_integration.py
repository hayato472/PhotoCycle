"""Integration tests for real geoid NoData boundaries."""

import numpy as np
import pytest
import rasterio

from src.config.settings import get_settings

from src.repository.geoid_repository import (
    GeoidCoverageError,
    GeoidRepository,
)


pytestmark = pytest.mark.integration

ATOL = 1e-9
BATCH_SIZE = 10000
BOUNDARY_EPSILON = 1e-6

EXPECTED_DISTRIBUTION = np.array(
    [
        1992991,
        302,
        5564,
        74,
        159869,
    ],
    dtype=np.int64,
)


@pytest.fixture(scope="module")
def repository():

    settings = get_settings()

    repo = GeoidRepository(
        grid_path=settings.geoid_grid_path,
        metadata_path=settings.geoid_metadata_path,
    )

    repo.load()

    return repo


@pytest.fixture(scope="module")
def real_grid():

    settings = get_settings()

    with rasterio.open(
        settings.geoid_grid_path
    ) as dataset:

        masked = dataset.read(
            1,
            masked=True,
        )

        values = np.asarray(masked.data)

        valid = (
            ~np.ma.getmaskarray(masked)
            & np.isfinite(values)
            & (values != dataset.nodata)
        )

        transform = dataset.transform

    counts = (
        valid[:-1, :-1].astype(np.uint8)
        + valid[:-1, 1:].astype(np.uint8)
        + valid[1:, :-1].astype(np.uint8)
        + valid[1:, 1:].astype(np.uint8)
    )

    return values, valid, counts, transform


def to_coordinates(transform, u, v):

    longitude, latitude = transform @ (
        np.asarray(u, dtype=np.float64) + 0.5,
        np.asarray(v, dtype=np.float64) + 0.5,
    )

    return latitude, longitude


def interpolate(repository, transform, u, v):

    latitude, longitude = to_coordinates(
        transform,
        u,
        v,
    )

    return repository.get_geoid_height(
        latitude=float(latitude),
        longitude=float(longitude),
    )


def interpolate_many(
    repository,
    transform,
    u,
    v,
):

    latitudes, longitudes = to_coordinates(
        transform,
        u,
        v,
    )

    return repository.get_geoid_heights(
        latitudes=latitudes,
        longitudes=longitudes,
    )


class TestRealGridDistribution:

    def test_grid_shape(self, real_grid):

        values, _, counts, _ = real_grid

        assert values.shape == (1800, 1201)
        assert counts.shape == (1799, 1200)

    def test_valid_sample_count(self, real_grid):

        _, valid, _, _ = real_grid

        assert int(valid.sum()) == 162782

    def test_invalid_sample_count(self, real_grid):

        _, valid, _, _ = real_grid

        assert int((~valid).sum()) == 1999018

    def test_neighbor_distribution(self, real_grid):

        _, _, counts, _ = real_grid

        actual = np.bincount(
            counts.ravel(),
            minlength=5,
        )

        np.testing.assert_array_equal(
            actual,
            EXPECTED_DISTRIBUTION,
        )

    def test_mixed_cell_count(self, real_grid):

        _, _, counts, _ = real_grid

        mixed = (counts > 0) & (counts < 4)

        assert int(mixed.sum()) == 5940


class TestValidInterpolationCells:

    def test_all_valid_cell_centers(
        self,
        repository,
        real_grid,
    ):

        values, _, counts, transform = real_grid

        rows, columns = np.where(counts == 4)

        assert rows.size == 159869

        max_error = 0.0

        for offset in range(
            0,
            rows.size,
            BATCH_SIZE,
        ):

            r = rows[offset:offset + BATCH_SIZE]
            c = columns[offset:offset + BATCH_SIZE]

            expected = (
                values[r, c].astype(np.float64)
                + values[r, c + 1].astype(np.float64)
                + values[r + 1, c].astype(np.float64)
                + values[r + 1, c + 1].astype(np.float64)
            ) / 4.0

            actual = interpolate_many(
                repository,
                transform,
                c + 0.5,
                r + 0.5,
            )

            assert np.all(np.isfinite(actual))

            np.testing.assert_allclose(
                actual,
                expected,
                rtol=0,
                atol=ATOL,
            )

            max_error = max(
                max_error,
                float(
                    np.max(
                        np.abs(actual - expected)
                    )
                ),
            )

        print(
            f"\nValid cells: {rows.size:,}"
            f" | Max error: {max_error:.12e} m"
        )


class TestNoDataInterpolationCells:

    @pytest.mark.parametrize(
        "neighbor_count,expected_count",
        [
            (1, 302),
            (2, 5564),
            (3, 74),
        ],
    )
    def test_all_mixed_cell_centers(
        self,
        repository,
        real_grid,
        neighbor_count,
        expected_count,
    ):

        _, _, counts, transform = real_grid

        rows, columns = np.where(
            counts == neighbor_count
        )

        assert rows.size == expected_count

        for row, column in zip(
            rows,
            columns,
            strict=True,
        ):

            with pytest.raises(GeoidCoverageError):

                interpolate(
                    repository,
                    transform,
                    column + 0.5,
                    row + 0.5,
                )

    def test_fully_invalid_sample(
        self,
        repository,
        real_grid,
    ):

        _, _, counts, transform = real_grid

        candidates = np.flatnonzero(
            counts == 0
        )

        rng = np.random.default_rng(42)

        selected = rng.choice(
            candidates,
            size=1000,
            replace=False,
        )

        rows, columns = np.unravel_index(
            selected,
            counts.shape,
        )

        for row, column in zip(
            rows,
            columns,
            strict=True,
        ):

            with pytest.raises(GeoidCoverageError):

                interpolate(
                    repository,
                    transform,
                    column + 0.5,
                    row + 0.5,
                )


class TestNoDataTransitions:

    @pytest.mark.parametrize(
        "direction",
        ["east", "west", "south", "north"],
    )
    def test_valid_to_invalid_transition(
        self,
        repository,
        real_grid,
        direction,
    ):

        _, _, counts, transform = real_grid

        valid = counts == 4

        if direction == "east":

            rows, columns = np.where(
                valid[:, :-1]
                & ~valid[:, 1:]
            )

        elif direction == "west":

            rows, columns = np.where(
                ~valid[:, :-1]
                & valid[:, 1:]
            )

        elif direction == "south":

            rows, columns = np.where(
                valid[:-1, :]
                & ~valid[1:, :]
            )

        else:

            rows, columns = np.where(
                ~valid[:-1, :]
                & valid[1:, :]
            )

        assert rows.size > 0

        rng = np.random.default_rng(42)

        selected = rng.choice(
            rows.size,
            size=min(100, rows.size),
            replace=False,
        )

        epsilon = BOUNDARY_EPSILON

        for index in selected:

            row = float(rows[index])
            column = float(columns[index])

            if direction == "east":

                boundary = column + 1.0

                valid_point = (
                    boundary - epsilon,
                    row + 0.5,
                )

                invalid_point = (
                    boundary + epsilon,
                    row + 0.5,
                )

            elif direction == "west":

                boundary = column + 1.0

                valid_point = (
                    boundary + epsilon,
                    row + 0.5,
                )

                invalid_point = (
                    boundary - epsilon,
                    row + 0.5,
                )

            elif direction == "south":

                boundary = row + 1.0

                valid_point = (
                    column + 0.5,
                    boundary - epsilon,
                )

                invalid_point = (
                    column + 0.5,
                    boundary + epsilon,
                )

            else:

                boundary = row + 1.0

                valid_point = (
                    column + 0.5,
                    boundary + epsilon,
                )

                invalid_point = (
                    column + 0.5,
                    boundary - epsilon,
                )

            result = interpolate(
                repository,
                transform,
                *valid_point,
            )

            assert np.isfinite(result)

            with pytest.raises(GeoidCoverageError):

                interpolate(
                    repository,
                    transform,
                    *invalid_point,
                )

        print(
            f"\nDirection: {direction}"
            f" | Boundaries tested: {selected.size}"
        )


class TestYokohamaCoverage:

    def test_dense_target_grid(
        self,
        repository,
    ):

        latitudes = np.linspace(
            35.440,
            35.470,
            101,
        )

        longitudes = np.linspace(
            139.620,
            139.660,
            101,
        )

        lon_grid, lat_grid = np.meshgrid(
            longitudes,
            latitudes,
        )

        actual = repository.get_geoid_heights(
            latitudes=lat_grid.ravel(),
            longitudes=lon_grid.ravel(),
        )

        assert actual.shape == (10201,)

        assert np.all(np.isfinite(actual))

        assert actual.min() == pytest.approx(
            36.182355790212,
            rel=0,
            abs=ATOL,
        )

        assert actual.max() == pytest.approx(
            36.439705183166,
            rel=0,
            abs=ATOL,
        )

        assert actual.mean() == pytest.approx(
            36.306908297392,
            rel=0,
            abs=ATOL,
        )

    def test_target_rectangle_cells(
        self,
        real_grid,
    ):

        _, _, counts, transform = real_grid

        inverse = ~transform

        longitudes = np.array([
            139.620,
            139.660,
            139.620,
            139.660,
        ])

        latitudes = np.array([
            35.440,
            35.440,
            35.470,
            35.470,
        ])

        columns, rows = inverse @ (
            longitudes,
            latitudes,
        )

        columns -= 0.5
        rows -= 0.5

        c_min = int(np.floor(columns.min()))
        c_max = int(np.floor(columns.max()))

        r_min = int(np.floor(rows.min()))
        r_max = int(np.floor(rows.max()))

        assert 0 <= c_min <= c_max < counts.shape[1]
        assert 0 <= r_min <= r_max < counts.shape[0]

        target_cells = counts[
            r_min:r_max + 1,
            c_min:c_max + 1,
        ]

        assert target_cells.size == 9

        assert np.all(target_cells == 4)