"""Integration tests for the shooting framing API."""

import math
from copy import deepcopy

import pytest

from fastapi.testclient import TestClient

from src.main import app


BASE_REQUEST = {
    "latitude": 35.4549,
    "longitude": 139.6314,
    "radius_m": 2000.0,
    "body": "sun",
    "datetime_value": "2026-12-29T16:00:00+09:00",
    "quality": "standard",
    "limit": 5,
}


@pytest.fixture(scope="module")
def client():

    with TestClient(app) as test_client:

        service = test_client.app.state.shooting_service

        if service is None or not service.is_ready:
            pytest.skip("Shooting dataset unavailable")

        # Disable external weather requests during testing.
        original_weather = service.weather
        service.weather = None

        try:
            yield test_client

        finally:
            service.weather = original_weather


def search(client, **changes):

    response = client.post(
        "/api/shooting/search",
        json=BASE_REQUEST | changes,
    )

    assert response.status_code == 200, response.text

    return response.json()


@pytest.fixture(scope="module")
def normal_result(client):

    result = search(client)

    assert result["result_count"] == 5

    return result


@pytest.fixture(scope="module")
def framed_result(client):

    return search(
        client,
        include_framing=True,
        framing_limit=3,
    )


@pytest.mark.integration
def test_normal_search(normal_result):

    assert normal_result["results"]

    assert "framing_summary" not in normal_result

    assert all(
        "framing" not in row
        for row in normal_result["results"]
    )


@pytest.mark.integration
def test_framing_search(framed_result):

    summary = framed_result["framing_summary"]

    assert summary["requested"] is True
    assert summary["attempted_count"] == 3
    assert summary["available_count"] == 3
    assert summary["unavailable_count"] == 0

    for row in framed_result["results"][:3]:

        assert row["framing"]["status"] == "available"

        assert row["framing"]["framing_verified"] is True


@pytest.mark.integration
def test_ranking_unchanged(
    normal_result,
    framed_result,
):

    def ranking(data):

        return [
            (
                row["candidate"]["candidate_id"],
                row["landmark"]["landmark_id"],
            )
            for row in data["results"]
        ]

    assert ranking(normal_result) == ranking(framed_result)


@pytest.mark.integration
def test_scores_unchanged(
    normal_result,
    framed_result,
):

    assert [
        row["score"]
        for row in normal_result["results"]
    ] == [
        row["score"]
        for row in framed_result["results"]
    ]


@pytest.mark.integration
def test_backward_compatibility(
    normal_result,
    framed_result,
):

    expected = deepcopy(normal_result)
    actual = deepcopy(framed_result)

    actual.pop("framing_summary")

    for row in actual["results"]:
        row.pop("framing", None)

    # Execution time naturally varies between requests.
    for data in (expected, actual):

        for key in (
            "elapsed_ms",
            "prefilter_elapsed_ms",
            "composition_elapsed_ms",
        ):
            data.pop(key, None)

    assert actual == expected


@pytest.mark.integration
def test_framing_limit(framed_result):

    rows = framed_result["results"]

    assert len(rows) == 5

    assert all(
        "framing" in row
        for row in rows[:3]
    )

    assert all(
        "framing" not in row
        for row in rows[3:]
    )


@pytest.mark.integration
def test_framing_limit_exceeds_result_count(client):

    result = search(
        client,
        limit=1,
        include_framing=True,
        framing_limit=5,
    )

    assert result["result_count"] == 1

    assert (
        result["framing_summary"]["attempted_count"]
        == 1
    )


@pytest.mark.integration
def test_evaluate_api(client, framed_result):

    row = framed_result["results"][0]

    payload = {
        "candidate_id": row["candidate"]["candidate_id"],
        "landmark_id": row["landmark"]["landmark_id"],
        "body": BASE_REQUEST["body"],
        "datetime_value": BASE_REQUEST["datetime_value"],
        "quality": BASE_REQUEST["quality"],
        "include_framing": True,
    }

    response = client.post(
        "/api/shooting/evaluate",
        json=payload,
    )

    assert response.status_code == 200, response.text

    data = response.json()

    assert data["framing"]["status"] == "available"
    assert data["framing"]["framing_verified"] is True

    assert (
        data["framing"]["landmark_id"]
        == payload["landmark_id"]
    )


@pytest.mark.parametrize(
    "changes",
    [
        {"include_framing": "true"},
        {"include_framing": 1},
        {"framing_limit": 0},
        {"framing_limit": -1},
        {"framing_limit": 6},
        {"framing_limit": 1.5},
        {"framing_limit": True},
        {"aspect_ratio": 0},
        {"aspect_ratio": 0.49},
        {"aspect_ratio": 3.01},
        {"aspect_ratio": "1.33"},
        {"margin_ratio": -0.01},
        {"margin_ratio": 0.51},
        {"margin_ratio": "0.1"},
    ],
)
def test_invalid_request(changes):

    from unittest.mock import Mock

    from fastapi import FastAPI

    from src.controller.shooting_controller import (
        router,
        get_shooting_service,
    )

    validation_app = FastAPI()
    validation_app.include_router(router)

    mock_service = Mock()
    mock_service.is_ready = True

    validation_app.dependency_overrides[
        get_shooting_service
    ] = lambda: mock_service

    with TestClient(validation_app) as validation_client:

        response = validation_client.post(
            "/api/shooting/search",
            json=BASE_REQUEST | changes,
        )

    assert response.status_code == 422, response.text

    mock_service.search.assert_not_called()
@pytest.mark.integration
def test_empty_search(client):

    result = search(
        client,
        latitude=0.0,
        longitude=0.0,
        radius_m=100.0,
        include_framing=True,
    )

    assert result["result_count"] == 0
    assert result["results"] == []

    summary = result["framing_summary"]

    assert summary["attempted_count"] == 0
    assert summary["available_count"] == 0
    assert summary["unavailable_count"] == 0


@pytest.mark.integration
def test_framing_failure(
    client,
    normal_result,
    monkeypatch,
):

    from src.algorithm.optimization.framing_optimizer import (
        FramingUnavailableError,
    )

    def fail(**kwargs):

        raise FramingUnavailableError(
            "Simulated framing failure"
        )

    monkeypatch.setattr(
        "src.service.shooting_framing_service."
        "evaluate_framed_composition",
        fail,
    )

    result = search(
        client,
        include_framing=True,
        framing_limit=1,
    )

    summary = result["framing_summary"]

    assert summary["attempted_count"] == 1
    assert summary["available_count"] == 0
    assert summary["unavailable_count"] == 1

    assert result["result_count"] == (
        normal_result["result_count"]
    )

    framing = result["results"][0]["framing"]

    assert framing["status"] == "unavailable"
    assert framing["framing_verified"] is False

    assert [
        row["score"]
        for row in result["results"]
    ] == [
        row["score"]
        for row in normal_result["results"]
    ]


@pytest.mark.integration
def test_field_of_view(framed_result):

    for row in framed_result["results"][:3]:

        fov = row["framing"]["field_of_view"]

        for direction in ("horizontal", "vertical"):

            minimum = fov[
                f"minimum_{direction}_fov_deg"
            ]

            recommended = fov[
                f"recommended_{direction}_fov_deg"
            ]

            assert 0 < minimum <= recommended < 180

        horizontal = math.radians(
            fov["recommended_horizontal_fov_deg"]
        )

        vertical = math.radians(
            fov["recommended_vertical_fov_deg"]
        )

        ratio = (
            math.tan(horizontal / 2)
            / math.tan(vertical / 2)
        )

        assert ratio == pytest.approx(
            fov["aspect_ratio"]
        )


@pytest.mark.integration
def test_image_bounds(framed_result):

    for row in framed_result["results"][:3]:

        image = row["framing"]["image_bounds"]

        assert image["coordinate_system"] == (
            "normalized_top_left"
        )

        for target in ("landmark", "celestial"):

            bounds = image[target]

            assert (
                0 <= bounds["min_x"]
                <= bounds["max_x"] <= 1
            )

            assert (
                0 <= bounds["min_y"]
                <= bounds["max_y"] <= 1
            )
