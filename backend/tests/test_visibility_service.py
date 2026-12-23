from dataclasses import replace

import pytest

from src.model.visibility import (
    Observation,
    VisibilityStatus
)


BASE_OBSERVATION = Observation(
    latitude=35.455,
    longitude=139.635,
    elevation=10.0,
    azimuth=90.0,
    altitude=0.0
)


def test_blocked(visibility_service):

    result = visibility_service.check(
        BASE_OBSERVATION
    )

    assert result.status == VisibilityStatus.BLOCKED

    assert result.inside_coverage is True

    assert result.building_blocked is True

    assert result.mesh_code == "53391540"

    assert result.building_id == "test-building-001"

    assert result.building_lod == 2

    assert result.distance == pytest.approx(
        10.0,
        abs=0.001
    )

    assert result.hit_latitude is not None

    assert result.hit_longitude is not None

    assert result.hit_elevation == pytest.approx(
        10.0,
        abs=1e-5
    )


def test_clear_above_building(visibility_service):

    observation = replace(
        BASE_OBSERVATION,
        elevation=25.0
    )

    result = visibility_service.check(
        observation
    )

    assert result.status == VisibilityStatus.CLEAR_IN_MODEL

    assert result.inside_coverage is True

    assert result.building_blocked is False

    assert result.building_id is None

    assert result.distance is None


def test_clear_opposite_direction(visibility_service):

    observation = replace(
        BASE_OBSERVATION,
        azimuth=270.0
    )

    result = visibility_service.check(
        observation
    )

    assert result.status == VisibilityStatus.CLEAR_IN_MODEL

    assert result.building_blocked is False


def test_clear_zenith(visibility_service):

    observation = replace(
        BASE_OBSERVATION,
        altitude=90.0
    )

    result = visibility_service.check(
        observation
    )

    assert result.status == VisibilityStatus.CLEAR_IN_MODEL

    assert result.building_blocked is False


def test_below_horizon(visibility_service):

    observation = replace(
        BASE_OBSERVATION,
        altitude=-10.0
    )

    result = visibility_service.check(
        observation
    )

    assert result.status == VisibilityStatus.BELOW_HORIZON

    assert result.inside_coverage is True

    assert result.building_blocked is None

    assert result.direction is None

    assert result.distance is None


def test_outside_coverage(visibility_service):

    observation = replace(
        BASE_OBSERVATION,
        latitude=35.6812,
        longitude=139.7671
    )

    result = visibility_service.check(
        observation
    )

    assert result.status == VisibilityStatus.OUTSIDE_COVERAGE

    assert result.inside_coverage is False

    assert result.mesh_code == "53394611"

    assert result.building_blocked is None


def test_visibility_limitations(visibility_service):

    result = visibility_service.check(
        BASE_OBSERVATION
    )

    assert result.terrain_checked is False

    assert result.full_visibility_confirmed is False


@pytest.mark.parametrize(
    "field,value",
    [
        ("latitude", 91.0),
        ("longitude", 181.0),
        ("azimuth", -1.0),
        ("azimuth", 360.0),
        ("altitude", 91.0),
        ("altitude", -91.0),
        ("elevation", float("nan")),
        ("elevation", float("inf"))
    ]
)
def test_invalid_observation(
    visibility_service,
    field,
    value
):

    observation = replace(
        BASE_OBSERVATION,
        **{field: value}
    )

    with pytest.raises(ValueError):

        visibility_service.check(
            observation
        )