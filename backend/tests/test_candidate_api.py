from pathlib import Path

import numpy as np
import geopandas as gpd
import pytest

from fastapi import FastAPI
from fastapi.testclient import TestClient
from pydantic import ValidationError
from pyproj import Transformer

from src.config.settings import get_settings

from src.controller.candidate_controller import router

from src.dto.candidate_dto import (
    NearbyCandidatesRequest,
)

from src.repository.candidate_repository import (
    CandidateRepository,
)

from src.service.candidate_service import (
    CandidateService,
)


BASE_REQUEST = {
    "latitude": 35.4549,
    "longitude": 139.6314,
    "radius_m": 1000,
    "limit": 100,
}


@pytest.mark.parametrize(
    "changes",
    [
        {"latitude": 91},
        {"latitude": -91},
        {"latitude": True},
        {"latitude": "35.4549"},
        {"longitude": 181},
        {"longitude": -181},
        {"radius_m": 0},
        {"radius_m": -1},
        {"radius_m": 10001},
        {"radius_m": float("nan")},
        {"radius_m": float("inf")},
        {"limit": 0},
        {"limit": 10001},
        {"limit": True},
        {"limit": 1.5},
        {"categories": ["invalid_category"]},
        {"unexpected_field": True},
    ],
)
def test_invalid_request(changes):

    with pytest.raises(ValidationError):
        NearbyCandidatesRequest(
            **(BASE_REQUEST | changes)
        )


def test_unavailable_service():

    app = FastAPI()
    app.include_router(router)

    with TestClient(app) as client:

        status = client.get(
            "/api/candidates/status"
        )

        assert status.status_code == 200
        assert status.json()["ready"] is False
        assert status.json()["candidate_count"] == 0

        response = client.post(
            "/api/candidates/nearby",
            json=BASE_REQUEST,
        )

        assert response.status_code == 503

        response = client.get(
            "/api/candidates/unknown"
        )

        assert response.status_code == 503


@pytest.fixture(scope="module")
def repository():

    settings = get_settings()

    paths = [
        settings.candidate_path,
        settings.candidate_metadata_path,
    ]

    if not all(path.exists() for path in paths):
        pytest.skip("Candidate dataset unavailable")

    repo = CandidateRepository(
        candidate_path=settings.candidate_path,
        metadata_path=settings.candidate_metadata_path,
    )

    repo.load()

    return repo


@pytest.fixture(scope="module")
def client(repository):

    app = FastAPI()
    app.include_router(router)

    app.state.candidate_service = (
        CandidateService(repository)
    )

    with TestClient(app) as test_client:
        yield test_client


@pytest.mark.integration
def test_status(client, repository):

    response = client.get(
        "/api/candidates/status"
    )

    assert response.status_code == 200

    data = response.json()

    assert data["ready"] is True
    assert data["candidate_count"] == repository.count
    assert data["access_verified"] is False


@pytest.mark.integration
def test_nearby(client):

    response = client.post(
        "/api/candidates/nearby",
        json=BASE_REQUEST,
    )

    assert response.status_code == 200

    data = response.json()

    assert data["count"] == 100
    assert len(data["results"]) == 100

    distances = [
        result["distance_m"]
        for result in data["results"]
    ]

    assert distances == sorted(distances)
    assert all(
        0 <= distance <= 1000
        for distance in distances
    )

    assert all(
        not result["candidate"]["access_verified"]
        for result in data["results"]
    )


@pytest.mark.integration
def test_category_filter(client):

    response = client.post(
        "/api/candidates/nearby",
        json=BASE_REQUEST | {
            "categories": ["park"],
            "radius_m": 2000,
        },
    )

    assert response.status_code == 200

    results = response.json()["results"]

    assert results

    assert all(
        result["candidate"]["category"] == "park"
        for result in results
    )


@pytest.mark.integration
def test_empty_categories(client):

    response = client.post(
        "/api/candidates/nearby",
        json=BASE_REQUEST | {
            "categories": [],
        },
    )

    assert response.status_code == 200
    assert response.json()["count"] == 0


@pytest.mark.integration
def test_outside_area(client):

    response = client.post(
        "/api/candidates/nearby",
        json=BASE_REQUEST | {
            "latitude": 35.0,
            "longitude": 139.0,
        },
    )

    assert response.status_code == 200
    assert response.json()["count"] == 0


@pytest.mark.integration
def test_candidate_detail(client):

    response = client.post(
        "/api/candidates/nearby",
        json=BASE_REQUEST | {"limit": 1},
    )

    assert response.status_code == 200

    candidate = response.json()[
        "results"
    ][0]["candidate"]

    detail = client.get(
        "/api/candidates/"
        + candidate["candidate_id"]
    )

    assert detail.status_code == 200
    assert detail.json() == candidate


@pytest.mark.integration
def test_unknown_candidate(client):

    response = client.get(
        "/api/candidates/nonexistent"
    )

    assert response.status_code == 404


@pytest.mark.integration
def test_invalid_http_request(client):

    response = client.post(
        "/api/candidates/nearby",
        json=BASE_REQUEST | {"radius_m": -1},
    )

    assert response.status_code == 422


@pytest.mark.integration
@pytest.mark.parametrize(
    "latitude,longitude,radius",
    [
        (35.4549, 139.6314, 100),
        (35.4549, 139.6314, 1000),
        (35.4597, 139.6377, 500),
        (35.4526, 139.6429, 2000),
        (35.4456, 139.6505, 1000),
    ],
)
def test_against_brute_force(
    repository,
    latitude,
    longitude,
    radius,
):

    settings = get_settings()

    gdf = gpd.read_parquet(
        settings.candidate_path
    )

    transformer = Transformer.from_crs(
        "EPSG:4326",
        "EPSG:6677",
        always_xy=True,
    )

    east, north = transformer.transform(
        longitude,
        latitude,
    )

    distances = np.hypot(
        gdf.geometry.x.to_numpy() - east,
        gdf.geometry.y.to_numpy() - north,
    )

    expected = sorted(
        (
            float(distance),
            str(candidate_id),
        )
        for distance, candidate_id in zip(
            distances,
            gdf["candidate_id"],
        )
        if distance <= radius
    )

    results = repository.search_nearby(
        latitude=latitude,
        longitude=longitude,
        radius_m=radius,
        limit=10000,
    )

    actual = [
        (
            result.distance_m,
            result.candidate.candidate_id,
        )
        for result in results
    ]

    assert len(actual) == len(expected)

    assert {
        candidate_id for _, candidate_id in actual
    } == {
        candidate_id for _, candidate_id in expected
    }

    assert np.allclose(
        [distance for distance, _ in actual],
        [distance for distance, _ in expected],
        atol=1e-8,
        rtol=0,
    )


@pytest.mark.integration
def test_real_application_lifespan(repository):

    from src.main import app

    with TestClient(app) as client:

        response = client.get(
            "/api/candidates/status"
        )

        assert response.status_code == 200
        assert response.json()["ready"] is True

        assert response.json()[
            "candidate_count"
        ] == repository.count

        health = client.get("/api/health")

        assert health.status_code == 200

    assert app.state.candidate_service is None
