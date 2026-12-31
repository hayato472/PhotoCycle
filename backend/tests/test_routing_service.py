
"""Tests for integrated routing and shared GBFS snapshots."""

from datetime import timedelta
from unittest.mock import Mock

import pytest

from src.algorithm.routing.road_network import RouteNotFoundError
from src.model.bikeshare import StationPurpose
from src.model.integrated_route import IntegratedTravelMode
from src.model.routing import GeoPoint, RoadRoute, TravelMode
from src.repository.bikeshare_repository import BikeShareRepository
from src.service.bikeshare_service import (
    BikeShareService,
    BikeShareUnavailableError,
)
from src.service.routing_service import RoutingService

from test_bikeshare_service import (
    HELLO,
    DOCOMO,
    NOW,
    FakeClock,
    FakeClient,
    add_station,
)


ORIGIN = GeoPoint(35.45, 139.63)
DESTINATION = GeoPoint(35.46, 139.64)

RENTAL = GeoPoint(35.4501, 139.6301)
RETURN = GeoPoint(35.4599, 139.6399)


class FakeRoadNetwork:

    def __init__(self, mode, default_duration):

        self.mode = mode
        self.default_duration = default_duration

        self.durations = {}
        self.unavailable = set()
        self.calls = []

    def route(self, origin, destination):

        key = (origin, destination)
        self.calls.append(key)

        if key in self.unavailable:
            raise RouteNotFoundError("No connected road route")

        duration = self.durations.get(
            key,
            self.default_duration,
        )

        speed = (
            4.8 / 3.6
            if self.mode == TravelMode.WALK
            else 15.0 / 3.6
        )

        return RoadRoute(
            mode=self.mode,
            origin=origin,
            destination=destination,
            network_path=(origin, destination),
            network_distance_m=duration * speed,
            origin_snap_distance_m=0.0,
            destination_snap_distance_m=0.0,
            estimated_duration_seconds=duration,
        )


@pytest.fixture
def env():

    clock = FakeClock()
    client = FakeClient(clock)

    repository = BikeShareRepository(
        client=client,
        clock=clock,
    )

    bikeshare = BikeShareService(
        repository=repository,
        now=clock.now,
    )

    walking = FakeRoadNetwork(
        TravelMode.WALK,
        60.0,
    )

    walking.durations[
        (ORIGIN, DESTINATION)
    ] = 1800.0

    cycling = FakeRoadNetwork(
        TravelMode.BIKE,
        300.0,
    )

    routing = RoutingService(
        walking_network=walking,
        cycling_network=cycling,
        bikeshare_service=bikeshare,
    )

    return clock, client, bikeshare, walking, cycling, routing


def add_pair(client, provider=HELLO, prefix=""):

    add_station(
        client,
        provider,
        prefix + "rental",
        latitude=RENTAL.latitude,
        longitude=RENTAL.longitude,
        bikes=5,
        docks=0,
    )

    add_station(
        client,
        provider,
        prefix + "return",
        latitude=RETURN.latitude,
        longitude=RETURN.longitude,
        bikes=0,
        docks=5,
    )


def search(routing, **kwargs):

    return routing.search(
        ORIGIN,
        DESTINATION,
        NOW,
        **kwargs,
    )


# --------------------------------------------------
# Basic route search
# --------------------------------------------------

def test_walking_only(env):

    _, client, _, walking, _, _ = env

    routing = RoutingService(
        walking_network=walking,
        cycling_network=None,
        bikeshare_service=None,
    )

    result = search(routing)

    assert result.walking_route is not None
    assert result.bikeshare_routes == ()
    assert result.best_route.mode == IntegratedTravelMode.WALK
    assert result.best_route.estimated_duration_seconds == 1800
    assert result.bikeshare_available is False
    assert sum(client.information_calls.values()) == 0
    assert sum(client.status_calls.values()) == 0


def test_integrated_bikeshare_route(env):

    _, client, _, _, _, routing = env

    add_pair(client)

    result = search(routing)

    assert len(result.bikeshare_routes) == 1

    route = result.bikeshare_routes[0]

    assert route.mode == IntegratedTravelMode.BIKESHARE

    assert tuple(s.mode for s in route.segments) == (
        TravelMode.WALK,
        TravelMode.BIKE,
        TravelMode.WALK,
    )

    assert route.origin == ORIGIN
    assert route.destination == DESTINATION

    assert route.segments[0].destination == RENTAL
    assert route.segments[1].destination == RETURN

    assert result.evaluated_combinations == 1
    assert result.unavailable_combinations == 0


def test_bikeshare_faster_than_walking(env):

    _, client, _, _, _, routing = env

    add_pair(client)

    result = search(routing)

    assert result.best_route.mode == IntegratedTravelMode.BIKESHARE
    assert result.best_route.estimated_duration_seconds == 540


def test_walking_faster_than_bikeshare(env):

    _, client, _, walking, _, routing = env

    add_pair(client)

    walking.durations[(ORIGIN, DESTINATION)] = 100.0

    result = search(routing)

    assert result.best_route.mode == IntegratedTravelMode.WALK


def test_walking_preferred_on_equal_duration(env):

    _, client, _, walking, _, routing = env

    add_pair(client)

    walking.durations[(ORIGIN, DESTINATION)] = 540.0

    result = search(routing)

    assert result.best_route.mode == IntegratedTravelMode.WALK


def test_overhead_and_arrival_time(env):

    _, client, _, _, _, routing = env

    add_pair(client)

    result = search(
        routing,
        rental_overhead_seconds=90,
        return_overhead_seconds=30,
    )

    route = result.bikeshare_routes[0]

    assert route.travel_duration_seconds == 420
    assert route.overhead_duration_seconds == 120
    assert route.estimated_duration_seconds == 540

    assert route.estimated_arrival_at_utc == (
        NOW + timedelta(seconds=540)
    )


# --------------------------------------------------
# Station eligibility
# --------------------------------------------------

def test_cross_provider_pairs_excluded(env):

    _, client, _, _, _, routing = env

    add_station(
        client,
        HELLO,
        "rental",
        latitude=RENTAL.latitude,
        longitude=RENTAL.longitude,
        bikes=5,
        docks=0,
    )

    add_station(
        client,
        DOCOMO,
        "return",
        latitude=RETURN.latitude,
        longitude=RETURN.longitude,
        bikes=0,
        docks=5,
    )

    result = search(routing)

    assert result.bikeshare_routes == ()
    assert result.evaluated_combinations == 0


@pytest.mark.parametrize("bikes", [0, None])
def test_unavailable_rental_excluded(env, bikes):

    _, client, _, _, _, routing = env

    add_station(
        client,
        HELLO,
        "rental",
        latitude=RENTAL.latitude,
        longitude=RENTAL.longitude,
        bikes=bikes,
        docks=0,
    )

    add_station(
        client,
        HELLO,
        "return",
        latitude=RETURN.latitude,
        longitude=RETURN.longitude,
        bikes=0,
        docks=5,
    )

    result = search(routing)

    assert result.bikeshare_routes == ()


@pytest.mark.parametrize("docks", [0, None])
def test_unavailable_return_excluded(env, docks):

    _, client, _, _, _, routing = env

    add_station(
        client,
        HELLO,
        "rental",
        latitude=RENTAL.latitude,
        longitude=RENTAL.longitude,
        bikes=5,
        docks=0,
    )

    add_station(
        client,
        HELLO,
        "return",
        latitude=RETURN.latitude,
        longitude=RETURN.longitude,
        bikes=0,
        docks=docks,
    )

    result = search(routing)

    assert result.bikeshare_routes == ()


def test_stale_station_excluded(env):

    _, client, _, _, _, routing = env

    add_station(
        client,
        HELLO,
        "rental",
        latitude=RENTAL.latitude,
        longitude=RENTAL.longitude,
        bikes=5,
        docks=0,
        age_seconds=300,
    )

    add_station(
        client,
        HELLO,
        "return",
        latitude=RETURN.latitude,
        longitude=RETURN.longitude,
        bikes=0,
        docks=5,
    )

    result = search(routing)

    assert result.bikeshare_routes == ()


def test_same_station_excluded(env):

    _, client, _, _, _, routing = env

    add_station(
        client,
        HELLO,
        "shared",
        latitude=ORIGIN.latitude,
        longitude=ORIGIN.longitude,
    )

    result = routing.search(
        ORIGIN,
        ORIGIN,
        NOW,
    )

    assert result.bikeshare_routes == ()
    assert result.evaluated_combinations == 0


# --------------------------------------------------
# Road network failures
# --------------------------------------------------

@pytest.mark.parametrize(
    "segment",
    ["first", "middle", "last"],
)
def test_unavailable_segment(env, segment):

    _, client, _, walking, cycling, routing = env

    add_pair(client)

    if segment == "first":
        walking.unavailable.add((ORIGIN, RENTAL))

    elif segment == "middle":
        cycling.unavailable.add((RENTAL, RETURN))

    else:
        walking.unavailable.add((RETURN, DESTINATION))

    result = search(routing)

    assert result.walking_route is not None
    assert result.bikeshare_routes == ()
    assert result.evaluated_combinations == 1
    assert result.unavailable_combinations == 1


def test_direct_walk_unavailable(env):

    _, client, _, walking, _, routing = env

    add_pair(client)

    walking.unavailable.add(
        (ORIGIN, DESTINATION)
    )

    result = search(routing)

    assert result.walking_route is None
    assert len(result.bikeshare_routes) == 1
    assert result.best_route.mode == IntegratedTravelMode.BIKESHARE


def test_no_routes_available(env):

    _, client, _, walking, cycling, routing = env

    add_pair(client)

    walking.unavailable.add(
        (ORIGIN, DESTINATION)
    )

    cycling.unavailable.add(
        (RENTAL, RETURN)
    )

    result = search(routing)

    assert result.routes == ()
    assert result.best_route is None


# --------------------------------------------------
# Provider failures
# --------------------------------------------------

def test_partial_provider_failure(env):

    _, client, _, _, _, routing = env

    add_pair(client, HELLO)

    client.fail_information.add(DOCOMO)

    result = search(routing)

    assert result.walking_route is not None
    assert len(result.bikeshare_routes) == 1
    assert result.partial is True


def test_total_provider_failure(env):

    _, client, _, _, _, routing = env

    client.fail_information.update(
        (HELLO, DOCOMO)
    )

    result = search(routing)

    assert result.walking_route is not None
    assert result.bikeshare_routes == ()
    assert result.bikeshare_available is False
    assert result.partial is True


def test_status_failure(env):

    _, client, _, _, _, routing = env

    add_pair(client)

    client.fail_status.add(HELLO)

    result = search(routing)

    assert result.bikeshare_routes == ()
    assert result.partial is True


# --------------------------------------------------
# Input validation
# --------------------------------------------------

@pytest.mark.parametrize(
    "kwargs",
    [
        {"station_radius_m": 0},
        {"station_radius_m": 10001},
        {"station_radius_m": float("nan")},
        {"station_limit": 0},
        {"station_limit": 11},
        {"station_limit": True},
        {"route_limit": 0},
        {"route_limit": 101},
        {"rental_overhead_seconds": -1},
        {"rental_overhead_seconds": float("inf")},
        {"return_overhead_seconds": True},
        {"return_overhead_seconds": 3601},
    ],
)
def test_invalid_parameters(env, kwargs):

    _, client, _, walking, cycling, routing = env

    with pytest.raises(ValueError):
        search(routing, **kwargs)

    assert walking.calls == []
    assert cycling.calls == []
    assert sum(client.information_calls.values()) == 0
    assert sum(client.status_calls.values()) == 0


def test_naive_departure_rejected(env):

    _, client, _, walking, _, routing = env

    with pytest.raises(ValueError):
        routing.search(
            ORIGIN,
            DESTINATION,
            NOW.replace(tzinfo=None),
        )

    assert walking.calls == []
    assert sum(client.information_calls.values()) == 0


# --------------------------------------------------
# Route ranking and caching
# --------------------------------------------------

def test_route_limit_and_stable_order(env):

    _, client, _, _, _, routing = env

    add_pair(client, HELLO, "b-")
    add_pair(client, HELLO, "a-")

    result = search(
        routing,
        route_limit=2,
    )

    assert result.evaluated_combinations == 4
    assert len(result.bikeshare_routes) == 2

    keys = [
        (
            route.rental_station.station.station_key,
            route.return_station.station.station_key,
        )
        for route in result.bikeshare_routes
    ]

    assert keys == sorted(keys)


def test_duplicate_road_calculations_suppressed(env):

    _, client, _, walking, cycling, routing = env

    add_pair(client, HELLO)
    add_pair(client, DOCOMO)

    result = search(routing)

    assert len(result.bikeshare_routes) == 2

    assert walking.calls.count(
        (ORIGIN, DESTINATION)
    ) == 1

    assert walking.calls.count(
        (ORIGIN, RENTAL)
    ) == 1

    assert walking.calls.count(
        (RETURN, DESTINATION)
    ) == 1

    assert cycling.calls.count(
        (RENTAL, RETURN)
    ) == 1


def test_failed_route_calculation_cached(env):

    _, client, _, _, cycling, routing = env

    add_pair(client, HELLO)
    add_pair(client, DOCOMO)

    cycling.unavailable.add(
        (RENTAL, RETURN)
    )

    result = search(routing)

    assert result.evaluated_combinations == 2
    assert result.unavailable_combinations == 2

    assert cycling.calls.count(
        (RENTAL, RETURN)
    ) == 1


def test_repeat_results_identical(env):

    _, client, _, _, _, routing = env

    add_pair(client, HELLO)
    add_pair(client, DOCOMO)

    first = search(routing)
    second = search(routing)

    assert first == second

    assert sum(client.information_calls.values()) == 2
    assert sum(client.status_calls.values()) == 2


# --------------------------------------------------
# Shared GBFS snapshot
# --------------------------------------------------

def test_shared_snapshot_acquired_once(env, monkeypatch):

    _, client, bikeshare, _, _, _ = env

    add_pair(client)

    snapshot_spy = Mock(
        wraps=bikeshare._get_indexed_snapshot,
    )

    time_spy = Mock(
        wraps=bikeshare._current_time,
    )

    monkeypatch.setattr(
        bikeshare,
        "_get_indexed_snapshot",
        snapshot_spy,
    )

    monkeypatch.setattr(
        bikeshare,
        "_current_time",
        time_spy,
    )

    rentals, returns = bikeshare.search_route_stations(
        ORIGIN.latitude,
        ORIGIN.longitude,
        DESTINATION.latitude,
        DESTINATION.longitude,
        HELLO,
    )

    snapshot_spy.assert_called_once_with(HELLO)
    time_spy.assert_called_once_with()

    assert rentals.evaluated_at_utc == returns.evaluated_at_utc
    assert rentals.providers is returns.providers

    assert rentals.purpose == StationPurpose.RENT
    assert returns.purpose == StationPurpose.RETURN

    assert rentals.count == 1
    assert returns.count == 1

    assert client.information_calls[HELLO] == 1
    assert client.status_calls[HELLO] == 1


def test_shared_snapshot_matches_individual_searches(env):

    _, client, bikeshare, _, _, _ = env

    add_pair(client)

    rentals, returns = bikeshare.search_route_stations(
        ORIGIN.latitude,
        ORIGIN.longitude,
        DESTINATION.latitude,
        DESTINATION.longitude,
        HELLO,
    )

    expected_rentals = bikeshare.search_nearby(
        ORIGIN.latitude,
        ORIGIN.longitude,
        purpose=StationPurpose.RENT,
        provider=HELLO,
    )

    expected_returns = bikeshare.search_nearby(
        DESTINATION.latitude,
        DESTINATION.longitude,
        purpose=StationPurpose.RETURN,
        provider=HELLO,
    )

    assert rentals.stations == expected_rentals.stations
    assert returns.stations == expected_returns.stations


def test_shared_snapshot_unavailable(env):

    _, client, bikeshare, _, _, _ = env

    client.fail_information.add(HELLO)

    with pytest.raises(BikeShareUnavailableError):

        bikeshare.search_route_stations(
            ORIGIN.latitude,
            ORIGIN.longitude,
            DESTINATION.latitude,
            DESTINATION.longitude,
            HELLO,
        )


def test_shared_snapshot_validates_before_fetch(env):

    _, client, bikeshare, _, _, _ = env

    with pytest.raises(ValueError):

        bikeshare.search_route_stations(
            ORIGIN.latitude,
            ORIGIN.longitude,
            100.0,
            DESTINATION.longitude,
            HELLO,
        )

    assert sum(client.information_calls.values()) == 0
    assert sum(client.status_calls.values()) == 0


def test_routing_uses_one_shared_search_per_provider(
    env,
    monkeypatch,
):

    _, client, bikeshare, _, _, routing = env

    add_pair(client, HELLO)
    add_pair(client, DOCOMO)

    spy = Mock(
        wraps=bikeshare.search_route_stations,
    )

    monkeypatch.setattr(
        bikeshare,
        "search_route_stations",
        spy,
    )

    result = search(routing)

    assert len(result.bikeshare_routes) == 2
    assert spy.call_count == 2

    assert {
        call.kwargs["provider"]
        for call in spy.call_args_list
    } == {HELLO, DOCOMO}


def test_result_guarantees(env):

    _, client, _, _, _, routing = env

    add_pair(client)

    result = search(routing)

    assert result.approximate is True
    assert result.optimality_guaranteed is False
    assert result.availability_guaranteed is False

    for route in result.routes:

        assert route.approximate is True
        assert route.access_verified is False
        assert route.availability_guaranteed is False
