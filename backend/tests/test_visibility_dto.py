import pytest

from pydantic import ValidationError

from src.dto.visibility_dto import (
    ObservationRequest,
    VisibilityResponse,
    VisibilityBatchRequest
)

from src.model.visibility import (
    Observation,
    VisibilityResult,
    VisibilityStatus
)


VALID_OBSERVATION = {
    "latitude": 35.4549,
    "longitude": 139.6314,
    "elevation": 10.0,
    "azimuth": 90.0,
    "altitude": 30.0
}


def test_valid_observation():

    request = ObservationRequest(
        **VALID_OBSERVATION
    )

    observation = request.to_observation()

    assert isinstance(
        observation,
        Observation
    )

    assert observation.latitude == 35.4549

    assert observation.longitude == 139.6314

    assert observation.azimuth == 90.0


@pytest.mark.parametrize(
    "field,value",
    [
        ("latitude", 91),
        ("latitude", -91),
        ("longitude", 181),
        ("longitude", -181),
        ("azimuth", -1),
        ("azimuth", 360),
        ("azimuth", 400),
        ("altitude", 91),
        ("altitude", -91),
        ("elevation", float("nan")),
        ("elevation", float("inf"))
    ]
)
def test_invalid_observation(field, value):

    data = VALID_OBSERVATION.copy()

    data[field] = value

    with pytest.raises(ValidationError):

        ObservationRequest(**data)


def test_unknown_field():

    data = VALID_OBSERVATION.copy()

    data["unknown_field"] = 123

    with pytest.raises(ValidationError):

        ObservationRequest(**data)


@pytest.mark.parametrize(
    "status,inside_coverage,expected_blocked",
    [
        (
            VisibilityStatus.BLOCKED,
            True,
            True
        ),
        (
            VisibilityStatus.CLEAR_IN_MODEL,
            True,
            False
        ),
        (
            VisibilityStatus.BELOW_HORIZON,
            True,
            None
        ),
        (
            VisibilityStatus.OUTSIDE_COVERAGE,
            False,
            None
        )
    ]
)
def test_visibility_response_conversion(
    status,
    inside_coverage,
    expected_blocked
):

    observation = Observation(
        **VALID_OBSERVATION
    )

    result = VisibilityResult(
        status=status,
        observation=observation,
        mesh_code="53391540",
        inside_coverage=inside_coverage
    )

    response = VisibilityResponse.from_result(
        result
    )

    assert response.status == status

    assert response.building_blocked == expected_blocked

    assert isinstance(
        response.observation,
        ObservationRequest
    )

    assert response.observation.latitude == 35.4549

    assert response.terrain_checked is False

    assert response.full_visibility_confirmed is False

    data = response.model_dump(mode="json")

    assert data["status"] == status.value

    assert data["observation"] == VALID_OBSERVATION


def test_valid_batch():

    request = VisibilityBatchRequest(
        observations=[
            VALID_OBSERVATION,
            VALID_OBSERVATION
        ]
    )

    assert len(request.observations) == 2


def test_empty_batch():

    with pytest.raises(ValidationError):

        VisibilityBatchRequest(
            observations=[]
        )


def test_maximum_batch():

    request = VisibilityBatchRequest(
        observations=[
            VALID_OBSERVATION
        ] * 1000
    )

    assert len(request.observations) == 1000


def test_oversized_batch():

    with pytest.raises(ValidationError):

        VisibilityBatchRequest(
            observations=[
                VALID_OBSERVATION
            ] * 1001
        )