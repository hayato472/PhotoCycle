from datetime import datetime, timezone
from types import SimpleNamespace
from unittest.mock import Mock

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from src.client.gbfs_client import GBFSProviderError
from src.controller.bikeshare_controller import router
from src.model.bikeshare import (
    BikeShareProvider, FeedMetadata, GBFSFeed, StationInformation, StationStatus,
)
from src.repository.bikeshare_repository import BikeShareRepository
from src.service.bikeshare_service import BikeShareService

BASE = "/api/bikeshare"
NEAR = BASE + "/stations/nearby"
POINT = {"latitude": 35.45, "longitude": 139.64}
NOW = datetime(2026, 12, 30, tzinfo=timezone.utc)


def feed(provider, row):
    return GBFSFeed(FeedMetadata(provider, "2.3", 60, NOW, NOW), (row,))


def information(provider):
    return feed(provider, StationInformation(provider, "17", "横浜", **POINT))


def status(provider):
    bikes = int(provider == BikeShareProvider.DOCOMO)
    return feed(provider, StationStatus(provider, "17", bikes, 1 - bikes, True, True, True, NOW))


@pytest.fixture
def api():
    app = FastAPI()
    app.include_router(router)
    client = Mock()
    client.fetch_station_information.side_effect = information
    client.fetch_station_status.side_effect = status
    service = BikeShareService(BikeShareRepository(client=client, clock=lambda: 0.0), now=lambda: NOW)
    app.state.bikeshare_service = service
    with TestClient(app) as http:
        yield http, client, service


def test_discovery_without_refresh(api):
    http, client, _ = api
    assert http.get(BASE + "/status").json()["ready"] is True
    assert http.get(BASE + "/providers").json()["providers"] == [p.value for p in BikeShareProvider]
    assert not client.mock_calls
    assert len(http.get("/openapi.json").json()["paths"]) == 5


@pytest.mark.parametrize("field,value", [
    ("latitude", "nan"), ("latitude", 91), ("latitude", -91),
    ("longitude", "inf"), ("longitude", 181), ("longitude", -181),
    ("limit", 0), ("limit", 101), ("limit", 1.5), ("limit", "true"),
    ("radius_m", 0), ("radius_m", -1), ("radius_m", 10001), ("radius_m", "nan"),
    ("provider", "unknown"), ("purpose", "ride"), ("extra", 1),
])
def test_invalid_query(api, field, value):
    http, client, _ = api
    assert http.get(NEAR, params={**POINT, field: value}).status_code == 422
    assert not client.mock_calls


@pytest.mark.parametrize("path", [
    "/stations/nearby", "/stations/unknown/17", "/stations/hellocycling/%20",
    "/candidates/%20/nearby", "/candidates/id/nearby?latitude=35",
    "/candidates/id/nearby?limit=101", "/stations/docomo-cycle/" + "a" * 129,
])
def test_invalid_paths(api, path):
    http, client, _ = api
    assert http.get(BASE + path).status_code == 422
    assert not client.mock_calls


@pytest.mark.parametrize("purpose,expected", [
    ("all", ["docomo-cycle:17", "hellocycling:17"]),
    ("rent", ["docomo-cycle:17"]), ("return", ["hellocycling:17"]),
])
def test_filter_and_order(api, purpose, expected):
    http, client, _ = api
    data = http.get(NEAR, params={**POINT, "purpose": purpose}).json()
    assert [r["station"]["station_key"] for r in data["stations"]] == expected
    assert data["count"] == len(expected)
    assert not data["partial"] and not data["availability_guaranteed"]
    assert data["radius_m"] == 500 and data["limit"] == 20
    assert http.get(NEAR, params={"latitude": 0, "longitude": 0}).json()["count"] == 0
    assert client.fetch_station_information.call_count == 2
    assert client.fetch_station_status.call_count == 2


def test_detail(api):
    http, client, _ = api
    path = BASE + "/stations/hellocycling/"
    data = http.get(path + "17").json()
    assert data["station"]["station_key"] == "hellocycling:17"
    assert data["availability"]["returnable"] is True
    assert http.get(path + "18").status_code == 404
    assert client.fetch_station_information.call_count == 1


def test_candidates(api):
    http, client, service = api
    path = BASE + "/candidates/abc/nearby"
    assert http.get(path).status_code == 503
    candidates = service.candidate_service = Mock(is_ready=True)
    candidates.get_candidate.return_value = None
    assert http.get(path).status_code == 404
    assert not client.mock_calls
    candidates.get_candidate.return_value = SimpleNamespace(**POINT)
    data = http.get(path, params={"purpose": "return", "limit": 1}).json()
    assert data.pop("candidate_id") == "abc"
    assert data == http.get(NEAR, params={**POINT, "purpose": "return", "limit": 1}).json()


def test_missing_service(api):
    http, _, _ = api
    del http.app.state.bikeshare_service
    assert http.get(BASE + "/status").json() == {"ready": False, "providers": []}
    assert http.get(NEAR, params=POINT).status_code == 503


def test_status_outage(api):
    http, client, _ = api
    client.fetch_station_status.side_effect = GBFSProviderError("offline")
    data = http.get(NEAR, params=POINT).json()
    assert data["partial"] and data["count"] == 2
    assert data["stations"][0]["availability"]["rentable"] is None
    assert http.get(NEAR, params={**POINT, "purpose": "rent"}).json()["count"] == 0


def test_information_outage(api):
    http, client, _ = api
    client.fetch_station_information.side_effect = GBFSProviderError("offline")
    assert http.get(NEAR, params=POINT).status_code == 503
    assert http.get(BASE + "/stations/hellocycling/17").status_code == 503
    assert client.fetch_station_information.call_count == 2


def test_one_provider_down(api):
    http, client, _ = api

    def partial(provider):
        if provider == BikeShareProvider.DOCOMO:
            raise GBFSProviderError("offline")
        return information(provider)

    client.fetch_station_information.side_effect = partial
    result = http.get(NEAR, params=POINT)
    assert result.status_code == 200
    data = result.json()
    assert data["partial"] and data["count"] == 1
    assert data["stations"][0]["station"]["station_key"] == "hellocycling:17"
    assert http.get(NEAR, params={**POINT, "provider": "docomo-cycle"}).status_code == 503
    assert client.fetch_station_information.call_count == 2
