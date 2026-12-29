import json
import math

import numpy as np
import pytest

from framing_test_helpers import make_test_landmark

from src.service.shooting_framing_service import (
    build_shooting_framing,
)

from src.algorithm.optimization.framing_optimizer import (
    FramingUnavailableError,
)

from src.algorithm.composition.framing_verification import (
    FramingConsistencyError,
)


BASE_ARGUMENTS = {
    "grid_azimuth_deg": 8.0,
    "altitude_deg": 8.0,
    "angular_diameter_deg": 0.55,
    "meridian_convergence_deg": 0.2,
}


def make_arguments():

    return {
        **BASE_ARGUMENTS,
        "origin": np.zeros(3, dtype=np.float64),
        "landmark": make_test_landmark("solid"),
    }


@pytest.fixture(scope="module")
def framing_result():

    return build_shooting_framing(
        **make_arguments()
    )


def test_verified_framing(framing_result):

    assert framing_result["status"] == "available"
    assert framing_result["framing_verified"] is True
    assert framing_result["visibility_verified"] is False
    assert framing_result["global_optimum_verified"] is False


def test_json_serializable(framing_result):

    encoded = json.dumps(
        framing_result,
        allow_nan=False,
    )

    assert json.loads(encoded) == framing_result


def test_camera_azimuth(framing_result):

    camera = framing_result["camera"]

    expected = (
        camera["grid_azimuth_deg"] + 0.2
    ) % 360.0

    assert camera["azimuth_deg"] == pytest.approx(
        expected
    )

    assert camera["azimuth_reference"] == "true_north"

    assert 0 <= camera["azimuth_deg"] < 360
    assert -90 <= camera["altitude_deg"] <= 90


def test_field_of_view(framing_result):

    fov = framing_result["field_of_view"]

    for direction in ("horizontal", "vertical"):

        minimum = fov[
            f"minimum_{direction}_fov_deg"
        ]

        recommended = fov[
            f"recommended_{direction}_fov_deg"
        ]

        assert 0 < minimum <= recommended < 180


def test_image_bounds(framing_result):

    image = framing_result["image_bounds"]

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


def test_score_difference(framing_result):

    composition = framing_result["composition"]

    assert composition["score_difference"] == (
        pytest.approx(
            composition["framed_score"]
            - composition["ranking_score"]
        )
    )


@pytest.mark.parametrize(
    "aspect_ratio",
    [1.0, 4.0 / 3.0, 16.0 / 9.0, 9.0 / 16.0],
)
def test_aspect_ratio(aspect_ratio):

    result = build_shooting_framing(
        **make_arguments(),
        aspect_ratio=aspect_ratio,
    )

    assert result["framing_verified"] is True

    fov = result["field_of_view"]

    horizontal = math.radians(
        fov["recommended_horizontal_fov_deg"]
    )

    vertical = math.radians(
        fov["recommended_vertical_fov_deg"]
    )

    actual_ratio = (
        math.tan(horizontal / 2)
        / math.tan(vertical / 2)
    )

    assert actual_ratio == pytest.approx(
        aspect_ratio
    )


@pytest.mark.parametrize(
    "error,reason",
    [
        (
            FramingUnavailableError,
            "framing_unavailable",
        ),
        (
            FramingConsistencyError,
            "framing_verification_failed",
        ),
    ],
)
def test_framing_failure(monkeypatch, error, reason):

    def fail(**kwargs):
        raise error("Test failure")

    monkeypatch.setattr(
        "src.service.shooting_framing_service."
        "evaluate_framed_composition",
        fail,
    )

    result = build_shooting_framing(
        **make_arguments()
    )

    assert result["status"] == "unavailable"
    assert result["reason"] == reason
    assert result["framing_verified"] is False