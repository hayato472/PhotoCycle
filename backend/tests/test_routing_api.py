"""Offline HTTP tests using the routing service fixtures."""
from concurrent.futures import ThreadPoolExecutor
from dataclasses import asdict
from datetime import timedelta, timezone

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from src.controller import routing_controller as api
from test_routing_service import ORIGIN, DESTINATION, NOW, add_pair, env  # noqa: F401

URL = "/api/routing/search"
STATUS = "/api/routing/status"
BODY = dict(origin=asdict(ORIGIN), destination=asdict(DESTINATION),
            departure_at_utc=NOW.astimezone(timezone(timedelta(hours=9))).isoformat())


@pytest.fixture
def client(tmp_path):
    app = FastAPI()
    app.include_router(api.router)
    api.configure_routing(app, tmp_path)
    with TestClient(app) as http:
        yield http


def test_missing_roads(client):
    client.app.state.bikeshare_service = object()
    status = client.get(STATUS).json()
    assert not status["ready"] and not status["files_present"]
    assert client.post(URL, json=BODY).status_code == 503


@pytest.mark.parametrize("patch", [
    {"station_limit": 11}, {"station_limit": True}, {"route_limit": 0},
    {"station_radius_m": -1}, {"departure_at_utc": "2026-01-01T12:00:00"},
    {"origin": {"latitude": 91, "longitude": 0}},
    {"destination": {"latitude": 0, "longitude": 181}}, {"unknown": 1},
])
def test_invalid_query(client, patch):
    assert client.post(URL, json=BODY | patch).status_code == 422


def test_search(client, env):
    add_pair(env[1])
    client.app.state.routing_service = env[-1]
    assert client.get(STATUS).json()["ready"]
    response = client.post(URL, json=BODY)
    assert response.status_code == 200
    data = response.json()
    assert data["walking_route"]["estimated_distance_m"] >= 0
    bike, = data["bikeshare_routes"]
    assert [s["mode"] for s in bike["segments"]] == ["walk", "bike", "walk"]
    assert bike["rental_station"]["station"]["station_key"]
    assert bike["return_station"]["station"]["station_key"]
    assert all(s["network_path"] and not s["access_verified"] for s in bike["segments"])
    assert not data["availability_guaranteed"]


def test_load_once(client, monkeypatch, env):
    state = client.app.state
    state.bikeshare_service = object()
    calls = []
    monkeypatch.setattr(api, "files_present", lambda directory: True)
    monkeypatch.setattr(api, "RoutingService", lambda **kw: env[-1])
    monkeypatch.setattr(api, "load_road_network", lambda path, mode: calls.append(mode))
    with ThreadPoolExecutor(max_workers=4) as pool:
        assert all(item is env[-1] for item in pool.map(api.get_service, [state] * 8))
    assert calls == [api.TravelMode.WALK, api.TravelMode.BIKE]


def test_corrupt_files(client, tmp_path):
    client.app.state.bikeshare_service = object()
    for mode in ("walk", "bike"):
        for ext in ("json", "graphml"):
            (tmp_path / f"{mode}.{ext}").write_text("invalid")
    assert client.get(STATUS).json()["files_present"]
    assert client.post(URL, json=BODY).status_code == 503
    assert not client.get(STATUS).json()["ready"]


def test_unconfigured_directory(client):
    api.configure_routing(client.app, None)
    client.app.state.bikeshare_service = object()
    assert not client.get(STATUS).json()["files_present"]
    assert client.post(URL, json=BODY).status_code == 503


def test_application_routes():
    from src.main import app
    paths = app.openapi()["paths"]
    assert "get" in paths[STATUS]
    assert "post" in paths[URL]
