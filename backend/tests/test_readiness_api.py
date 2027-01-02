"""Tests for application readiness."""

from types import SimpleNamespace

import pytest

from fastapi import FastAPI
from fastapi.testclient import TestClient

from src.controller.readiness_controller import (
    REQUIRED_SERVICES,
    router,
)


@pytest.fixture
def ready_app(tmp_path):

    app = FastAPI()
    app.include_router(router)

    for attribute in REQUIRED_SERVICES.values():
        setattr(app.state, attribute, object())

    app.state.dem_repository = SimpleNamespace(
        is_loaded=True,
    )

    app.state.shooting_service = SimpleNamespace(
        is_ready=True,
    )

    for mode in ("walk", "bike"):
        for extension in ("graphml", "json"):
            path = tmp_path / f"{mode}.{extension}"
            path.touch()

    app.state.routing_directory = tmp_path

    # Routing is intentionally initialized lazily.
    app.state.routing_service = None

    return app


def test_ready_without_initialized_routing(ready_app):

    with TestClient(ready_app) as client:
        response = client.get("/api/ready")

    assert response.status_code == 200

    data = response.json()

    assert data["ready"] is True
    assert data["status"] == "ready"
    assert data["unavailable"] == []
    assert all(data["checks"].values())

    assert ready_app.state.routing_service is None


@pytest.mark.parametrize(
    "name,attribute",
    list(REQUIRED_SERVICES.items()),
)
def test_missing_service(ready_app, name, attribute):

    setattr(ready_app.state, attribute, None)

    with TestClient(ready_app) as client:
        response = client.get("/api/ready")

    assert response.status_code == 503

    data = response.json()

    assert data["ready"] is False
    assert name in data["unavailable"]


def test_missing_routing_file(ready_app):

    path = (
        ready_app.state.routing_directory
        / "walk.graphml"
    )

    path.unlink()

    with TestClient(ready_app) as client:
        response = client.get("/api/ready")

    assert response.status_code == 503
    assert "routing" in response.json()["unavailable"]


def test_shooting_not_ready(ready_app):

    ready_app.state.shooting_service.is_ready = False

    with TestClient(ready_app) as client:
        response = client.get("/api/ready")

    assert response.status_code == 503
    assert "shooting" in response.json()["unavailable"]


def test_dem_not_loaded(ready_app):

    ready_app.state.dem_repository.is_loaded = False

    with TestClient(ready_app) as client:
        response = client.get("/api/ready")

    assert response.status_code == 503
    assert "dem" in response.json()["unavailable"]


def test_uninitialized_application():

    app = FastAPI()
    app.include_router(router)

    with TestClient(app) as client:
        response = client.get("/api/ready")

    assert response.status_code == 503
    assert response.json()["ready"] is False


def test_readiness_is_not_cached(ready_app):

    with TestClient(ready_app) as client:
        response = client.get("/api/ready")

    assert response.headers["cache-control"] == "no-store"