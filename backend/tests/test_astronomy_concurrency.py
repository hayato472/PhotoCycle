
import math
from concurrent.futures import ThreadPoolExecutor
from dataclasses import asdict, is_dataclass
from datetime import datetime, timedelta, timezone
from threading import Barrier
from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient

from src.config.settings import get_settings
from src.model.astronomy import CelestialBody, Observer
from src.repository.ephemeris_repository import EphemerisRepository
from src.service.astronomy_service import AstronomyService

import src.main as main


pytestmark = pytest.mark.integration

JST = timezone(timedelta(hours=9))

BASE_DATETIME = datetime(
    2027, 1, 1, tzinfo=JST
)


@pytest.fixture(scope="module")
def repository():

    settings = get_settings()

    if (
        not settings.ephemeris_path.is_file()
        or not settings.astronomy_metadata_path.is_file()
    ):
        pytest.skip("DE440s data is unavailable.")

    repo = EphemerisRepository(
        settings.ephemeris_path,
        settings.astronomy_metadata_path,
    )

    repo.load()

    try:
        yield repo
    finally:
        repo.close()


@pytest.fixture(scope="module")
def service(repository):

    return AstronomyService(repository)


def assert_equivalent(expected, actual):

    if is_dataclass(expected):

        assert is_dataclass(actual)

        assert_equivalent(
            asdict(expected),
            asdict(actual),
        )

    elif isinstance(expected, dict):

        assert isinstance(actual, dict)
        assert expected.keys() == actual.keys()

        for key in expected:
            assert_equivalent(
                expected[key],
                actual[key],
            )

    elif isinstance(expected, (list, tuple)):

        assert isinstance(actual, (list, tuple))
        assert len(expected) == len(actual)

        for a, b in zip(expected, actual):
            assert_equivalent(a, b)

    elif isinstance(expected, float):

        assert isinstance(actual, (float, int))

        assert math.isclose(
            expected,
            actual,
            rel_tol=1e-12,
            abs_tol=1e-8,
        )

    else:

        assert expected == actual


def run_parallel(function, tasks, workers):

    # 最初のworkers件を同時に開始させる。
    barrier = Barrier(workers, timeout=30)

    def execute(index, task):

        if index < workers:
            barrier.wait()

        return function(task)

    with ThreadPoolExecutor(
        max_workers=workers
    ) as executor:

        futures = [
            executor.submit(execute, index, task)
            for index, task in enumerate(tasks)
        ]

        return [
            future.result(timeout=60)
            for future in futures
        ]


def create_observer(index):

    return Observer(
        latitude=35.445 + index * 0.001,
        longitude=139.625 + index * 0.001,
        ellipsoid_height_m=10.0,
    )


# ==================================================
# Concurrent position calculations
# ==================================================


@pytest.mark.parametrize("workers", [2, 4, 8, 16])
def test_concurrent_positions(service, workers):

    tasks = [
        (
            CelestialBody.SUN
            if index % 2 == 0
            else CelestialBody.MOON,
            create_observer(index),
            BASE_DATETIME + timedelta(minutes=index * 17),
        )
        for index in range(32)
    ]

    def calculate(task):

        body, observer, datetime_value = task

        return service.get_position(
            body,
            observer,
            datetime_value,
        )

    expected = [
        calculate(task)
        for task in tasks
    ]

    actual = run_parallel(
        calculate,
        tasks,
        workers,
    )

    assert_equivalent(expected, actual)


# ==================================================
# Mixed calculations
# ==================================================


@pytest.mark.parametrize("workers", [2, 4, 8])
def test_concurrent_mixed_calculations(service, workers):

    tasks = list(range(16))

    def calculate(index):

        observer = create_observer(index)
        start = BASE_DATETIME + timedelta(days=index)
        end = start + timedelta(days=1)

        operation = index % 8

        if operation == 0:

            return service.get_position(
                CelestialBody.SUN,
                observer,
                start,
            )

        if operation == 1:

            return service.get_position(
                CelestialBody.MOON,
                observer,
                start,
            )

        if operation == 2:

            return service.get_positions(
                CelestialBody.SUN,
                observer,
                [
                    start + timedelta(minutes=i * 10)
                    for i in range(144)
                ],
            )

        if operation == 3:

            return service.get_events(
                CelestialBody.SUN,
                observer,
                start,
                end,
            )

        if operation == 4:

            return service.get_events(
                CelestialBody.MOON,
                observer,
                start,
                end,
            )

        if operation == 5:

            return service.get_time_windows(
                observer,
                start,
                end,
            )

        if operation == 6:

            return service.get_daily_summary(
                observer,
                start.date(),
                "Asia/Tokyo",
            )

        with pytest.raises(
            ValueError,
            match="outside safe ephemeris coverage",
        ):

            service.get_position(
                CelestialBody.SUN,
                observer,
                datetime(
                    2200, 1, 1,
                    tzinfo=timezone.utc,
                ),
            )

        return "expected_rejection"

    expected = [
        calculate(task)
        for task in tasks
    ]

    actual = run_parallel(
        calculate,
        tasks,
        workers,
    )

    assert_equivalent(expected, actual)


# ==================================================
# Concurrent API requests
# ==================================================


@pytest.fixture(scope="module")
def api_client(tmp_path_factory):

    settings = get_settings()

    if (
        not settings.ephemeris_path.is_file()
        or not settings.astronomy_metadata_path.is_file()
    ):
        pytest.skip("DE440s data is unavailable.")

    directory = tmp_path_factory.mktemp(
        "concurrency_api"
    )

    test_settings = SimpleNamespace(
        app_name=settings.app_name,
        building_mesh_path=directory / "mesh.npz",
        building_report_path=directory / "report.json",
        ephemeris_path=settings.ephemeris_path,
        astronomy_metadata_path=(
            settings.astronomy_metadata_path
        ),
        geoid_grid_path=(directory / 'mesh.npz').parent / 'jp_gsi_gsigeo2011.tif',
        geoid_metadata_path=(directory / 'mesh.npz').parent / 'geoid.json',
        dem_path=(directory / 'mesh.npz').parent / 'yokohama_dem.tif',
        dem_source_path=(directory / 'mesh.npz').parent / 'yokohama_dem_source.tif',
        dem_metadata_path=(directory / 'mesh.npz').parent / 'dem.json',
        candidate_path=(directory / 'mesh.npz').parent / 'shooting_candidates.parquet',
        candidate_metadata_path=(directory / 'mesh.npz').parent / 'candidates.json',
        weather_api_base_url="https://api.open-meteo.com/v1",
    )

    with pytest.MonkeyPatch.context() as patch:

        patch.setattr(
            main,
            "get_settings",
            lambda: test_settings,
        )

        with TestClient(main.app) as client:

            response = client.get(
                "/api/astronomy/status"
            )

            assert response.status_code == 200
            assert response.json()["ready"] is True

            yield client


@pytest.mark.parametrize("workers", [2, 4, 8, 16])
def test_concurrent_api_requests(api_client, workers):

    tasks = list(range(32))

    def request(index):

        operation = index % 8

        observer = asdict(
            create_observer(index)
        )

        start = BASE_DATETIME + timedelta(days=index)
        end = start + timedelta(days=1)

        period = {
            "observer": observer,
            "start": start.isoformat(),
            "end": end.isoformat(),
        }

        expected_status = 200

        if operation == 0:

            response = api_client.get(
                "/api/health"
            )

        elif operation == 1:

            response = api_client.get(
                "/api/astronomy/status"
            )

        elif operation == 2:

            response = api_client.post(
                "/api/astronomy/position",
                json={
                    "body": "sun",
                    "observer": observer,
                    "datetime_value": start.isoformat(),
                },
            )

        elif operation == 3:

            response = api_client.post(
                "/api/astronomy/positions",
                json={
                    "body": "moon",
                    "observer": observer,
                    "datetimes": [
                        (
                            start + timedelta(minutes=i * 10)
                        ).isoformat()
                        for i in range(24)
                    ],
                },
            )

        elif operation == 4:

            response = api_client.post(
                "/api/astronomy/events",
                json={
                    **period,
                    "body": "sun",
                },
            )

        elif operation == 5:

            response = api_client.post(
                "/api/astronomy/time-windows",
                json=period,
            )

        elif operation == 6:

            response = api_client.post(
                "/api/astronomy/daily-summary",
                json={
                    "observer": observer,
                    "local_date": start.date().isoformat(),
                    "timezone_name": "Asia/Tokyo",
                },
            )

        else:

            expected_status = 422

            response = api_client.post(
                "/api/astronomy/position",
                json={
                    "body": "sun",
                    "observer": observer,
                    "datetime_value": "2200-01-01T00:00:00Z",
                },
            )

        assert response.status_code == expected_status

        data = response.json()

        if operation == 0:
            assert data["status"] == "ok"

        elif operation == 1:
            assert data["ready"] is True

        elif operation == 7:
            assert (
                "outside safe ephemeris coverage"
                in data["detail"]
            )

        return {
            "status": response.status_code,
            "data": data,
        }

    expected = [
        request(task)
        for task in tasks
    ]

    actual = run_parallel(
        request,
        tasks,
        workers,
    )

    assert_equivalent(expected, actual)


# ==================================================
# Service recovery after concurrent requests
# ==================================================


def test_service_remains_ready(service, repository):

    observer = create_observer(0)

    def calculate(index):

        if index % 2 == 0:

            with pytest.raises(
                ValueError,
                match="outside safe ephemeris coverage",
            ):

                service.get_position(
                    CelestialBody.SUN,
                    observer,
                    datetime(
                        2200, 1, 1,
                        tzinfo=timezone.utc,
                    ),
                )

            return "rejected"

        return service.get_position(
            CelestialBody.MOON,
            observer,
            BASE_DATETIME,
        )

    results = run_parallel(
        calculate,
        list(range(16)),
        8,
    )

    assert results.count("rejected") == 8
    assert repository.is_loaded
    assert service.is_ready

    expected = service.get_position(
        CelestialBody.MOON,
        observer,
        BASE_DATETIME,
    )

    for index in range(1, 16, 2):

        assert_equivalent(
            expected,
            results[index],
        )
