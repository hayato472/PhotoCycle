"""Regression tests for geoid grid boundary handling."""

from pathlib import Path

import numpy as np
import pytest

from rasterio.transform import from_origin

from src.model.vertical_datum import GeoidInfo

from src.repository.geoid_repository import (
    GeoidRepository,
    GeoidCoverageError,
)


WIDTH = 1201
HEIGHT = 1800

TRANSFORM = from_origin(
    119.9875,
    50.0083331667267,
    0.025,
    0.0166666666667,
)

TOLERANCE = 1e-11

INTERPOLATION_ATOL = 1e-10


def expected_height(u, v):

    return 20.0 + u / 64.0 + v / 128.0


def to_coordinates(u, v):

    longitude, latitude = TRANSFORM @ (
        np.asarray(u, dtype=np.float64) + 0.5,
        np.asarray(v, dtype=np.float64) + 0.5,
    )

    return latitude, longitude


@pytest.fixture(scope="module")
def boundary_repository():

    repository = GeoidRepository(
        grid_path=Path("synthetic.tif"),
        metadata_path=Path("synthetic.json"),
    )

    columns = np.arange(
        WIDTH,
        dtype=np.float64,
    )

    rows = np.arange(
        HEIGHT,
        dtype=np.float64,
    )

    values = expected_height(
        columns[None, :],
        rows[:, None],
    ).astype(np.float32)

    valid_mask = np.ones(
        values.shape,
        dtype=bool,
    )

    values.setflags(write=False)
    valid_mask.setflags(write=False)

    repository._values = values
    repository._valid_mask = valid_mask

    repository._inverse_transform = ~TRANSFORM

    repository._info = GeoidInfo(
        dataset="Synthetic geoid",
        version="1.0",
        provider="pytest",
        filename="synthetic.tif",
        size_bytes=0,
        sha256="",
        geographic_crs="EPSG:6667",
        vertical_crs="EPSG:6695",
        compound_crs="EPSG:6697",
        width=WIDTH,
        height=HEIGHT,
        longitude_resolution_deg=TRANSFORM.a,
        latitude_resolution_deg=abs(TRANSFORM.e),
        west=TRANSFORM.c,
        south=TRANSFORM.f + HEIGHT * TRANSFORM.e,
        east=TRANSFORM.c + WIDTH * TRANSFORM.a,
        north=TRANSFORM.f,
        nodata=-32768.0,
        valid_cells=WIDTH * HEIGHT,
        reported_standard_deviation_m=0.0,
    )

    return repository


class TestExactBoundaries:

    @pytest.mark.parametrize(
        "u,v",
        [
            (0, 0),
            (WIDTH - 1, 0),
            (0, HEIGHT - 1),
            (WIDTH - 1, HEIGHT - 1),
            ((WIDTH - 1) / 2, 0),
            ((WIDTH - 1) / 2, HEIGHT - 1),
            (0, (HEIGHT - 1) / 2),
            (WIDTH - 1, (HEIGHT - 1) / 2),
        ],
    )
    def test_exact_boundary(
        self,
        boundary_repository,
        u,
        v,
    ):

        latitude, longitude = to_coordinates(u, v)

        actual = boundary_repository.get_geoid_height(
            latitude=float(latitude),
            longitude=float(longitude),
        )

        assert actual == pytest.approx(
            expected_height(u, v),
            rel=0,
            abs=INTERPOLATION_ATOL,
        )

    @pytest.mark.parametrize(
        "u,v",
        [
            (
                np.arange(WIDTH),
                np.zeros(WIDTH),
            ),
            (
                np.arange(WIDTH),
                np.full(WIDTH, HEIGHT - 1),
            ),
            (
                np.zeros(HEIGHT),
                np.arange(HEIGHT),
            ),
            (
                np.full(HEIGHT, WIDTH - 1),
                np.arange(HEIGHT),
            ),
        ],
        ids=["north", "south", "west", "east"],
    )
    def test_complete_boundary_batch(
        self,
        boundary_repository,
        u,
        v,
    ):

        latitudes, longitudes = to_coordinates(u, v)

        actual = boundary_repository.get_geoid_heights(
            latitudes=latitudes,
            longitudes=longitudes,
        )

        np.testing.assert_allclose(
            actual,
            expected_height(u, v),
            rtol=0,
            atol=INTERPOLATION_ATOL,
        )


class TestBoundaryTolerance:

    @pytest.mark.parametrize(
        "side",
        ["north", "south", "west", "east"],
    )
    def test_small_outside_offset_is_clamped(
        self,
        boundary_repository,
        side,
    ):

        epsilon = TOLERANCE / 2

        middle_u = (WIDTH - 1) / 2
        middle_v = (HEIGHT - 1) / 2

        points = {
            "north": (middle_u, -epsilon),
            "south": (
                middle_u,
                HEIGHT - 1 + epsilon,
            ),
            "west": (-epsilon, middle_v),
            "east": (
                WIDTH - 1 + epsilon,
                middle_v,
            ),
        }

        u, v = points[side]

        latitude, longitude = to_coordinates(u, v)

        # Confirm the test actually exercises clamping.
        column, row = (~TRANSFORM) @ (
            longitude,
            latitude,
        )

        actual_u = column - 0.5
        actual_v = row - 0.5

        assert (
            actual_u < 0
            or actual_u > WIDTH - 1
            or actual_v < 0
            or actual_v > HEIGHT - 1
        )

        actual = boundary_repository.get_geoid_height(
            latitude=float(latitude),
            longitude=float(longitude),
        )

        expected = expected_height(
            np.clip(u, 0, WIDTH - 1),
            np.clip(v, 0, HEIGHT - 1),
        )

        assert actual == pytest.approx(
            expected,
            rel=0,
            abs=INTERPOLATION_ATOL,
        )

    @pytest.mark.parametrize(
        "side",
        ["north", "south", "west", "east"],
    )
    @pytest.mark.parametrize(
        "epsilon",
        [1e-10, 1e-8, 1e-6, 0.01, 1.0],
    )
    def test_outside_tolerance_is_rejected(
        self,
        boundary_repository,
        side,
        epsilon,
    ):

        middle_u = (WIDTH - 1) / 2
        middle_v = (HEIGHT - 1) / 2

        points = {
            "north": (middle_u, -epsilon),
            "south": (
                middle_u,
                HEIGHT - 1 + epsilon,
            ),
            "west": (-epsilon, middle_v),
            "east": (
                WIDTH - 1 + epsilon,
                middle_v,
            ),
        }

        latitude, longitude = to_coordinates(
            *points[side]
        )

        with pytest.raises(GeoidCoverageError):

            boundary_repository.get_geoid_height(
                latitude=float(latitude),
                longitude=float(longitude),
            )

    @pytest.mark.parametrize(
        "u,v",
        [
            (-5e-12, -5e-12),
            (WIDTH - 1 + 5e-12, -5e-12),
            (-5e-12, HEIGHT - 1 + 5e-12),
            (
                WIDTH - 1 + 5e-12,
                HEIGHT - 1 + 5e-12,
            ),
        ],
    )
    def test_small_corner_offsets(
        self,
        boundary_repository,
        u,
        v,
    ):

        latitude, longitude = to_coordinates(u, v)

        actual = boundary_repository.get_geoid_height(
            latitude=float(latitude),
            longitude=float(longitude),
        )

        expected = expected_height(
            np.clip(u, 0, WIDTH - 1),
            np.clip(v, 0, HEIGHT - 1),
        )

        assert actual == pytest.approx(
            expected,
            rel=0,
            abs=INTERPOLATION_ATOL,
        )


class TestBoundaryBatchBehavior:

    def test_valid_boundaries_and_interior(
        self,
        boundary_repository,
    ):

        u = np.array(
            [0, 100.25, WIDTH - 1, 500.75]
        )

        v = np.array(
            [0, 300.5, HEIGHT - 1, 800.25]
        )

        latitudes, longitudes = to_coordinates(u, v)

        actual = boundary_repository.get_geoid_heights(
            latitudes=latitudes,
            longitudes=longitudes,
        )

        np.testing.assert_allclose(
            actual,
            expected_height(u, v),
            rtol=0,
            atol=INTERPOLATION_ATOL,
        )

    def test_mixed_valid_and_outside_coordinates(
        self,
        boundary_repository,
    ):

        u = [0, 500, WIDTH - 1 + 1e-6]
        v = [0, 500, HEIGHT - 1]

        latitudes, longitudes = to_coordinates(u, v)

        with pytest.raises(
            GeoidCoverageError,
            match="index 2",
        ):

            boundary_repository.get_geoid_heights(
                latitudes=latitudes,
                longitudes=longitudes,
            )

    def test_single_and_batch_consistency(
        self,
        boundary_repository,
    ):

        u = [0, WIDTH - 1, 500.25]
        v = [HEIGHT - 1, 0, 800.75]

        latitudes, longitudes = to_coordinates(u, v)

        batch = boundary_repository.get_geoid_heights(
            latitudes=latitudes,
            longitudes=longitudes,
        )

        single = [
            boundary_repository.get_geoid_height(
                latitude=float(latitude),
                longitude=float(longitude),
            )
            for latitude, longitude in zip(
                latitudes,
                longitudes,
                strict=True,
            )
        ]

        np.testing.assert_allclose(
            batch,
            single,
            rtol=0,
            atol=INTERPOLATION_ATOL,
        )


class TestBoundaryNoDataPolicy:

    def test_clamping_does_not_bypass_nodata(
        self,
        boundary_repository,
        monkeypatch,
    ):

        valid_mask = (
            boundary_repository._valid_mask.copy()
        )

        valid_mask[HEIGHT - 1, 0] = False

        valid_mask.setflags(write=False)

        monkeypatch.setattr(
            boundary_repository,
            "_valid_mask",
            valid_mask,
        )

        latitude, longitude = to_coordinates(
            0,
            HEIGHT - 1 + 5e-12,
        )

        with pytest.raises(GeoidCoverageError):

            boundary_repository.get_geoid_height(
                latitude=float(latitude),
                longitude=float(longitude),
            )