from datetime import datetime, timezone
from types import SimpleNamespace
from unittest.mock import Mock

import pytest

from src.model.bikeshare import (
    BikeShareProvider,
    StationPurpose,
)
from src.repository.bikeshare_repository import (
    BikeShareRepository,
)
from src.service.bikeshare_service import (
    BikeShareCandidateNotFoundError,
    BikeShareCandidateUnavailableError,
    BikeShareService,
    BikeShareUnavailableError,
    NearbySearchResult,
)
from src.service.candidate_service import (
    CandidateService,
)


LAT = 35.45
LON = 139.63

CANDIDATE_ID = "candidate-001"

NOW = datetime(
    2026, 12, 30, 12, 0,
    tzinfo=timezone.utc,
)

HELLO = BikeShareProvider.HELLO_CYCLING


@pytest.fixture
def environment():

    repository = Mock(
        spec=BikeShareRepository,
    )

    candidate_service = Mock(
        spec=CandidateService,
    )

    candidate_service.is_ready = True

    candidate_service.get_candidate.return_value = (
        SimpleNamespace(
            candidate_id=CANDIDATE_ID,
            latitude=LAT,
            longitude=LON,
        )
    )

    service = BikeShareService(
        repository=repository,
        candidate_service=candidate_service,
        now=lambda: NOW,
    )

    nearby = NearbySearchResult(
        latitude=LAT,
        longitude=LON,
        radius_m=500,
        purpose=StationPurpose.ALL,
        limit=20,
        evaluated_at_utc=NOW,
        stations=(),
        providers=(),
    )

    service.search_nearby = Mock(
        return_value=nearby,
    )

    return (
        repository,
        candidate_service,
        service,
        nearby,
    )


def test_candidate_search(environment):

    _, candidate_service, service, nearby = environment

    result = service.search_nearby_candidate(
        CANDIDATE_ID,
    )

    assert result.candidate_id == CANDIDATE_ID
    assert result.nearby is nearby
    assert result.count == 0
    assert not result.partial
    assert not result.availability_guaranteed

    candidate_service.get_candidate.assert_called_once_with(
        CANDIDATE_ID,
    )

    service.search_nearby.assert_called_once_with(
        latitude=LAT,
        longitude=LON,
        radius_m=500.0,
        purpose=StationPurpose.ALL,
        provider=None,
        limit=20,
    )


def test_custom_parameters(environment):

    _, _, service, _ = environment

    service.search_nearby_candidate(
        CANDIDATE_ID,
        radius_m=1000,
        purpose="return",
        provider="hellocycling",
        limit=5,
    )

    service.search_nearby.assert_called_once_with(
        latitude=LAT,
        longitude=LON,
        radius_m=1000,
        purpose=StationPurpose.RETURN,
        provider=HELLO,
        limit=5,
    )


def test_candidate_not_found(environment):

    _, candidate_service, service, _ = environment

    candidate_service.get_candidate.return_value = None

    with pytest.raises(
        BikeShareCandidateNotFoundError,
    ):
        service.search_nearby_candidate(
            "missing",
        )

    service.search_nearby.assert_not_called()


def test_candidate_service_not_ready(environment):

    _, candidate_service, service, _ = environment

    candidate_service.is_ready = False

    with pytest.raises(
        BikeShareCandidateUnavailableError,
    ):
        service.search_nearby_candidate(
            CANDIDATE_ID,
        )

    candidate_service.get_candidate.assert_not_called()
    service.search_nearby.assert_not_called()


def test_candidate_service_not_configured():

    service = BikeShareService(
        repository=Mock(
            spec=BikeShareRepository,
        ),
    )

    with pytest.raises(
        BikeShareCandidateUnavailableError,
    ):
        service.search_nearby_candidate(
            CANDIDATE_ID,
        )


@pytest.mark.parametrize(
    "candidate_id",
    [
        "",
        " ",
        None,
        123,
        "a" * 129,
    ],
)
def test_invalid_candidate_id(
    environment,
    candidate_id,
):

    _, candidate_service, service, _ = environment

    with pytest.raises(ValueError):

        service.search_nearby_candidate(
            candidate_id,
        )

    candidate_service.get_candidate.assert_not_called()
    service.search_nearby.assert_not_called()


@pytest.mark.parametrize(
    "parameters",
    [
        {"radius_m": 0},
        {"radius_m": 10001},
        {"limit": 0},
        {"limit": 101},
        {"purpose": "invalid"},
        {"provider": "invalid"},
    ],
)
def test_invalid_parameters(
    environment,
    parameters,
):

    _, candidate_service, service, _ = environment

    with pytest.raises(ValueError):

        service.search_nearby_candidate(
            CANDIDATE_ID,
            **parameters,
        )

    candidate_service.get_candidate.assert_not_called()
    service.search_nearby.assert_not_called()


def test_bikeshare_unavailable(environment):

    _, _, service, _ = environment

    service.search_nearby.side_effect = (
        BikeShareUnavailableError(
            "Provider unavailable"
        )
    )

    with pytest.raises(
        BikeShareUnavailableError,
    ):
        service.search_nearby_candidate(
            CANDIDATE_ID,
        )


def test_uses_candidate_coordinates(environment):

    _, candidate_service, service, _ = environment

    candidate_service.get_candidate.return_value = (
        SimpleNamespace(
            candidate_id=CANDIDATE_ID,
            latitude=35.46,
            longitude=139.64,
        )
    )

    service.search_nearby_candidate(
        CANDIDATE_ID,
    )

    arguments = (
        service.search_nearby.call_args.kwargs
    )

    assert arguments["latitude"] == 35.46
    assert arguments["longitude"] == 139.64


def test_partial_result_is_preserved(environment):

    _, _, service, _ = environment

    nearby = Mock(
        spec=NearbySearchResult,
    )

    nearby.count = 3
    nearby.partial = True

    service.search_nearby.return_value = nearby

    result = service.search_nearby_candidate(
        CANDIDATE_ID,
    )

    assert result.count == 3
    assert result.partial is True
    assert result.availability_guaranteed is False
