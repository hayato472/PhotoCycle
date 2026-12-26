"""Concurrency tests for geoid and vertical datum conversion."""

import hashlib

from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from threading import Barrier

import numpy as np
import pytest

from rasterio.transform import from_origin

from src.config.settings import get_settings
from src.model.vertical_datum import (
    GeoidInfo,
    HeightReference,
)
from src.repository.geoid_repository import (
    GeoidCoverageError,
    GeoidRepository,
)
from src.utils.vertical_datum import (
    VerticalDatumConverter,
)


ATOL = 1e-9

WORKER_COUNTS = [2, 4, 8, 16]

POINT_COUNT = 64
TASK_COUNT = 64


@pytest.fixture
def synthetic_repository():

    repository = GeoidRepository(
        grid_path=Path("synthetic.tif"),
        metadata_path=Path("synthetic.json"),
    )

    values = np.array(
        [
            [10, 20, 35, 40],
            [25, 30, 50, 65],
            [40, 55, 70, 80],
            [60, 75, 90, -32768],
        ],
        dtype=np.float32,
    )

    valid_mask = values != -32768

    values.setflags(write=False)
    valid_mask.setflags(write=False)

    repository._values = values
    repository._valid_mask = valid_mask

    repository._inverse_transform = ~from_origin(
        138.5,
        36.5,
        1.0,
        1.0,
    )

    repository._info = GeoidInfo(
        dataset="Synthetic concurrency grid",
        version="1.0",
        provider="pytest",
        filename="synthetic.tif",
        size_bytes=0,
        sha256="",
        geographic_crs="EPSG:6667",
        vertical_crs="EPSG:6695",
        compound_crs="EPSG:6697",
        width=4,
        height=4,
        longitude_resolution_deg=1.0,
        latitude_resolution_deg=1.0,
        west=138.5,
        south=32.5,
        east=142.5,
        north=36.5,
        nodata=-32768.0,
        valid_cells=15,
        reported_standard_deviation_m=0.0,
    )

    return repository


@pytest.fixture(scope="module")
def real_repository():

    settings = get_settings()

    repository = GeoidRepository(
        grid_path=settings.geoid_grid_path,
        metadata_path=settings.geoid_metadata_path,
    )

    repository.load()

    return repository


def digest(array):

    return hashlib.sha256(
        array.tobytes()
    ).hexdigest()


def capture_state(repository):

    return (
        digest(repository._values),
        digest(repository._valid_mask),
        repository._values.flags.writeable,
        repository._valid_mask.flags.writeable,
        repository.array_memory_bytes,
        repository.info,
        repository.is_loaded,
    )


def make_inputs(real=False):

    rng = np.random.default_rng(42)

    if real:

        latitudes = rng.uniform(
            35.440,
            35.470,
            POINT_COUNT,
        )

        longitudes = rng.uniform(
            139.620,
            139.660,
            POINT_COUNT,
        )

    else:

        latitudes = rng.uniform(
            35.1,
            35.9,
            POINT_COUNT,
        )

        longitudes = rng.uniform(
            139.1,
            139.9,
            POINT_COUNT,
        )

    heights = rng.uniform(
        -10.0,
        300.0,
        POINT_COUNT,
    )

    latitudes.setflags(write=False)
    longitudes.setflags(write=False)
    heights.setflags(write=False)

    return latitudes, longitudes, heights


def convert_to_array(results):

    return np.array([
        [
            result.ellipsoid_height_m,
            result.orthometric_height_m,
            result.geoid_height_m,
        ]
        for result in results
    ])


def run_parallel(function, workers):

    barrier = Barrier(workers)

    def execute(index):

        # Start the first group of tasks together.
        if index < workers:

            barrier.wait(timeout=15)

        return function(index)

    with ThreadPoolExecutor(
        max_workers=workers
    ) as executor:

        return list(
            executor.map(
                execute,
                range(TASK_COUNT),
            )
        )


def verify_repository(
    repository,
    workers,
    real=False,
):

    latitudes, longitudes, _ = make_inputs(real)

    original_state = capture_state(repository)

    original_latitudes = digest(latitudes)
    original_longitudes = digest(longitudes)

    expected = repository.get_geoid_heights(
        latitudes=latitudes,
        longitudes=longitudes,
    )

    def execute(index):

        if index % 2 == 0:

            return repository.get_geoid_heights(
                latitudes=latitudes,
                longitudes=longitudes,
            )

        return np.array([
            repository.get_geoid_height(
                latitude=float(latitude),
                longitude=float(longitude),
            )
            for latitude, longitude in zip(
                latitudes,
                longitudes,
                strict=True,
            )
        ])

    results = run_parallel(
        execute,
        workers,
    )

    assert len(results) == TASK_COUNT

    for result in results:

        np.testing.assert_allclose(
            result,
            expected,
            rtol=0,
            atol=ATOL,
        )

    assert capture_state(repository) == original_state

    assert digest(latitudes) == original_latitudes

    assert digest(longitudes) == original_longitudes


def verify_converter(
    repository,
    workers,
    reference,
    real=False,
):

    converter = VerticalDatumConverter(repository)

    latitudes, longitudes, heights = make_inputs(real)

    original_state = capture_state(repository)

    original_inputs = (
        digest(latitudes),
        digest(longitudes),
        digest(heights),
    )

    expected = convert_to_array(
        converter.convert_many(
            latitudes=latitudes,
            longitudes=longitudes,
            heights_m=heights,
            reference=reference,
        )
    )

    def execute(index):

        if index % 2 == 0:

            results = converter.convert_many(
                latitudes=latitudes,
                longitudes=longitudes,
                heights_m=heights,
                reference=reference,
            )

        else:

            results = [
                converter.convert(
                    latitude=float(latitude),
                    longitude=float(longitude),
                    height_m=float(height),
                    reference=reference,
                )
                for latitude, longitude, height in zip(
                    latitudes,
                    longitudes,
                    heights,
                    strict=True,
                )
            ]

        return convert_to_array(results)

    results = run_parallel(
        execute,
        workers,
    )

    assert len(results) == TASK_COUNT

    for result in results:

        np.testing.assert_allclose(
            result,
            expected,
            rtol=0,
            atol=ATOL,
        )

        np.testing.assert_allclose(
            result[:, 0] - result[:, 1],
            result[:, 2],
            rtol=0,
            atol=ATOL,
        )

    assert capture_state(repository) == original_state

    assert original_inputs == (
        digest(latitudes),
        digest(longitudes),
        digest(heights),
    )


def verify_mixed_requests(
    repository,
    workers,
    real=False,
):

    converter = VerticalDatumConverter(repository)

    latitudes, longitudes, heights = make_inputs(real)

    original_state = capture_state(repository)

    original_inputs = (
        digest(latitudes),
        digest(longitudes),
        digest(heights),
    )

    expected = repository.get_geoid_heights(
        latitudes=latitudes,
        longitudes=longitudes,
    )

    def execute(index):

        task_type = index % 4

        if task_type == 0:

            result = repository.get_geoid_heights(
                latitudes=latitudes,
                longitudes=longitudes,
            )

            return "repository", result

        if task_type == 1:

            results = converter.convert_many(
                latitudes=latitudes,
                longitudes=longitudes,
                heights_m=heights,
                reference=HeightReference.ORTHOMETRIC,
            )

            return "converter", np.array([
                result.geoid_height_m
                for result in results
            ])

        invalid_latitudes = latitudes.copy()
        invalid_longitudes = longitudes.copy()

        if task_type == 2:

            invalid_latitudes[10] = 0.0

            expected_message = (
                "Coordinate outside geoid grid"
            )

        else:

            if real:

                invalid_latitudes[10] = 29.658333166686
                invalid_longitudes[10] = 146.9875

            else:

                invalid_latitudes[10] = 33.5
                invalid_longitudes[10] = 141.5

            expected_message = (
                "Missing neighboring grid values"
            )

        try:

            converter.convert_many(
                latitudes=invalid_latitudes,
                longitudes=invalid_longitudes,
                heights_m=heights,
                reference=HeightReference.ELLIPSOID,
            )

        except GeoidCoverageError as exc:

            assert expected_message in str(exc)

            assert "index 10." in str(exc)

            return "rejected", None

        raise AssertionError(
            "Invalid request was accepted."
        )

    results = run_parallel(
        execute,
        workers,
    )

    successful = 0
    rejected = 0

    for index, (status, result) in enumerate(results):

        expected_status = (
            "repository",
            "converter",
            "rejected",
            "rejected",
        )[index % 4]

        assert status == expected_status

        if status == "rejected":

            rejected += 1

        else:

            successful += 1

            np.testing.assert_allclose(
                result,
                expected,
                rtol=0,
                atol=ATOL,
            )

    assert successful == TASK_COUNT // 2

    assert rejected == TASK_COUNT // 2

    recovery = repository.get_geoid_heights(
        latitudes=latitudes,
        longitudes=longitudes,
    )

    np.testing.assert_allclose(
        recovery,
        expected,
        rtol=0,
        atol=ATOL,
    )

    assert capture_state(repository) == original_state

    assert original_inputs == (
        digest(latitudes),
        digest(longitudes),
        digest(heights),
    )


class TestSyntheticConcurrency:

    @pytest.mark.parametrize(
        "workers",
        WORKER_COUNTS,
    )
    def test_repository_concurrency(
        self,
        synthetic_repository,
        workers,
    ):

        verify_repository(
            synthetic_repository,
            workers,
        )

    @pytest.mark.parametrize(
        "workers",
        WORKER_COUNTS,
    )
    @pytest.mark.parametrize(
        "reference",
        [
            HeightReference.ELLIPSOID,
            HeightReference.ORTHOMETRIC,
        ],
    )
    def test_converter_concurrency(
        self,
        synthetic_repository,
        workers,
        reference,
    ):

        verify_converter(
            synthetic_repository,
            workers,
            reference,
        )

    @pytest.mark.parametrize(
        "workers",
        WORKER_COUNTS,
    )
    def test_mixed_requests(
        self,
        synthetic_repository,
        workers,
    ):

        verify_mixed_requests(
            synthetic_repository,
            workers,
        )


@pytest.mark.integration
class TestRealGeoidConcurrency:

    @pytest.mark.parametrize(
        "workers",
        WORKER_COUNTS,
    )
    def test_repository_concurrency(
        self,
        real_repository,
        workers,
    ):

        verify_repository(
            real_repository,
            workers,
            real=True,
        )

    @pytest.mark.parametrize(
        "workers",
        WORKER_COUNTS,
    )
    @pytest.mark.parametrize(
        "reference",
        [
            HeightReference.ELLIPSOID,
            HeightReference.ORTHOMETRIC,
        ],
    )
    def test_converter_concurrency(
        self,
        real_repository,
        workers,
        reference,
    ):

        verify_converter(
            real_repository,
            workers,
            reference,
            real=True,
        )

    @pytest.mark.parametrize(
        "workers",
        WORKER_COUNTS,
    )
    def test_mixed_requests(
        self,
        real_repository,
        workers,
    ):

        verify_mixed_requests(
            real_repository,
            workers,
            real=True,
        )