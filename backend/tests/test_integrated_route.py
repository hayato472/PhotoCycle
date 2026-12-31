
from dataclasses import replace
from datetime import datetime, timedelta, timezone

import pytest

from src.model.bikeshare import (
    BikeShareProvider,
    DataFreshness,
    FeedMetadata,
    NearbyStation,
    StationAvailability,
    StationInformation,
    StationSnapshot,
    StationStatus,
)
from src.model.routing import GeoPoint, RoadRoute, TravelMode
from src.model.integrated_route import (
    IntegratedTravelMode,
    IntegratedRoute,
    RoutingSearchResult,
)
from src.repository.bikeshare_feed_cache import FeedCacheState
from src.service.bikeshare_service import ProviderDataState


NOW = datetime(2026, 12, 30, 12, 0, tzinfo=timezone.utc)

HELLO = BikeShareProvider.HELLO_CYCLING
DOCOMO = BikeShareProvider.DOCOMO

A = GeoPoint(35.450, 139.630)
B = GeoPoint(35.451, 139.631)
C = GeoPoint(35.460, 139.640)
D = GeoPoint(35.461, 139.641)


def make_segment(
    mode,
    origin,
    destination,
    distance=100.0,
    duration=60.0,
):
    return RoadRoute(
        mode=mode,
        origin=origin,
        destination=destination,
        network_path=(origin, destination),
        network_distance_m=distance,
        origin_snap_distance_m=5.0,
        destination_snap_distance_m=5.0,
        estimated_duration_seconds=duration,
    )


def make_station(
    station_id,
    point,
    provider=HELLO,
    rentable=True,
    returnable=True,
):
    metadata = FeedMetadata(
        provider=provider,
        version="2.3",
        ttl_seconds=60,
        fetched_at_utc=NOW,
        feed_updated_at_utc=NOW,
    )

    information = StationInformation(
        provider=provider,
        station_id=station_id,
        name=f"Station {station_id}",
        latitude=point.latitude,
        longitude=point.longitude,
        capacity=10,
    )

    status = StationStatus(
        provider=provider,
        station_id=station_id,
        num_bikes_available=3,
        num_docks_available=5,
        is_installed=True,
        is_renting=True,
        is_returning=True,
        station_reported_at_utc=NOW,
    )

    return NearbyStation(
        station=StationSnapshot(
            information=information,
            status=status,
            information_metadata=metadata,
            status_metadata=metadata,
        ),
        availability=StationAvailability(
            freshness=DataFreshness.FRESH,
            data_age_seconds=0.0,
            rentable=rentable,
            returnable=returnable,
        ),
        distance_m=100.0,
    )


def make_walking_route(duration=600.0):
    return IntegratedRoute(
        mode=IntegratedTravelMode.WALK,
        segments=(
            make_segment(
                TravelMode.WALK,
                A,
                D,
                distance=800.0,
                duration=duration,
            ),
        ),
        departure_at_utc=NOW,
    )


def make_bikeshare_route():
    return IntegratedRoute(
        mode=IntegratedTravelMode.BIKESHARE,
        segments=(
            make_segment(
                TravelMode.WALK, A, B, 100.0, 60.0
            ),
            make_segment(
                TravelMode.BIKE, B, C, 1000.0, 240.0
            ),
            make_segment(
                TravelMode.WALK, C, D, 100.0, 60.0
            ),
        ),
        departure_at_utc=NOW,
        rental_station=make_station("rental", B),
        return_station=make_station("return", C),
        rental_overhead_seconds=60.0,
        return_overhead_seconds=60.0,
    )


def make_provider_state():
    return ProviderDataState(
        provider=HELLO,
        information_state=FeedCacheState.READY,
        status_state=FeedCacheState.READY,
        has_information=True,
        has_status=True,
        station_count=2,
        matched_count=2,
        information_only_count=0,
        status_only_count=0,
        information_updated_at_utc=NOW,
        status_updated_at_utc=NOW,
        information_cache_age_seconds=0.0,
        status_cache_age_seconds=0.0,
        information_refresh_failed=False,
        status_refresh_failed=False,
    )


def make_result(walking=None, bikes=(), **kwargs):
    return RoutingSearchResult(
        origin=A,
        destination=D,
        departure_at_utc=NOW,
        walking_route=walking,
        bikeshare_routes=bikes,
        **kwargs,
    )


def test_walking_route():
    route = make_walking_route()

    assert route.mode == IntegratedTravelMode.WALK
    assert route.origin == A
    assert route.destination == D
    assert route.rental_station is None
    assert route.return_station is None
    assert route.estimated_distance_m == pytest.approx(810.0)
    assert route.travel_duration_seconds == 600.0
    assert route.overhead_duration_seconds == 0.0
    assert route.estimated_duration_seconds == 600.0


def test_bikeshare_route():
    route = make_bikeshare_route()

    assert route.mode == IntegratedTravelMode.BIKESHARE
    assert len(route.segments) == 3
    assert route.origin == A
    assert route.destination == D

    assert route.estimated_distance_m == pytest.approx(1230.0)
    assert route.travel_duration_seconds == 360.0
    assert route.overhead_duration_seconds == 120.0
    assert route.estimated_duration_seconds == 480.0


def test_estimated_arrival():
    route = make_bikeshare_route()

    assert route.estimated_arrival_at_utc == (
        NOW + timedelta(seconds=480)
    )


def test_timezone_normalization():
    jst = timezone(timedelta(hours=9))
    departure = NOW.astimezone(jst)

    route = replace(
        make_walking_route(),
        departure_at_utc=departure,
    )

    assert route.departure_at_utc == NOW
    assert route.departure_at_utc.tzinfo == timezone.utc


def test_naive_datetime_rejected():
    with pytest.raises(ValueError):
        replace(
            make_walking_route(),
            departure_at_utc=NOW.replace(tzinfo=None),
        )


@pytest.mark.parametrize(
    "value",
    [-1.0, float("nan"), float("inf"), True, "60"],
)
def test_invalid_overhead(value):
    with pytest.raises(ValueError):
        replace(
            make_bikeshare_route(),
            rental_overhead_seconds=value,
        )


def test_empty_segments_rejected():
    with pytest.raises(ValueError):
        replace(make_walking_route(), segments=())


def test_invalid_segment_sequence():
    route = make_bikeshare_route()

    with pytest.raises(ValueError):
        replace(
            route,
            segments=tuple(reversed(route.segments)),
        )


def test_disconnected_segments():
    route = make_bikeshare_route()

    invalid_segment = replace(
        route.segments[1],
        origin=A,
    )

    with pytest.raises(ValueError):
        replace(
            route,
            segments=(
                route.segments[0],
                invalid_segment,
                route.segments[2],
            ),
        )


def test_negative_segment_duration():
    route = make_walking_route()

    with pytest.raises(ValueError):
        replace(
            route,
            segments=(
                replace(
                    route.segments[0],
                    estimated_duration_seconds=-1.0,
                ),
            ),
        )


def test_walking_route_cannot_use_station():
    with pytest.raises(ValueError):
        replace(
            make_walking_route(),
            rental_station=make_station("rental", B),
        )


def test_walking_route_cannot_have_overhead():
    with pytest.raises(ValueError):
        replace(
            make_walking_route(),
            rental_overhead_seconds=60.0,
        )


@pytest.mark.parametrize(
    "field",
    ["rental_station", "return_station"],
)
def test_missing_station(field):
    with pytest.raises(ValueError):
        replace(
            make_bikeshare_route(),
            **{field: None},
        )


def test_cross_provider_rejected():
    with pytest.raises(ValueError):
        replace(
            make_bikeshare_route(),
            return_station=make_station(
                "return", C, provider=DOCOMO
            ),
        )


def test_same_station_rejected():
    route = make_bikeshare_route()

    with pytest.raises(ValueError):
        replace(
            route,
            return_station=route.rental_station,
        )


@pytest.mark.parametrize("rentable", [False, None])
def test_unavailable_rental_station(rentable):
    with pytest.raises(ValueError):
        replace(
            make_bikeshare_route(),
            rental_station=make_station(
                "rental", B, rentable=rentable
            ),
        )


@pytest.mark.parametrize("returnable", [False, None])
def test_unavailable_return_station(returnable):
    with pytest.raises(ValueError):
        replace(
            make_bikeshare_route(),
            return_station=make_station(
                "return", C, returnable=returnable
            ),
        )


def test_station_location_mismatch():
    with pytest.raises(ValueError):
        replace(
            make_bikeshare_route(),
            rental_station=make_station("rental", A),
        )


def test_route_guarantees():
    route = make_bikeshare_route()

    assert route.approximate is True
    assert route.access_verified is False
    assert route.availability_guaranteed is False


def test_fastest_route_selected():
    walking = make_walking_route()
    bike = make_bikeshare_route()

    result = make_result(walking, (bike,))

    assert result.routes == (bike, walking)
    assert result.best_route == bike


def test_walking_preferred_on_tie():
    walking = make_walking_route(duration=480.0)
    bike = make_bikeshare_route()

    result = make_result(walking, (bike,))

    assert result.best_route == walking


def test_walking_only():
    walking = make_walking_route()
    result = make_result(walking)

    assert result.routes == (walking,)
    assert result.best_route == walking


def test_bikeshare_only():
    bike = make_bikeshare_route()
    result = make_result(bikes=(bike,))

    assert result.routes == (bike,)
    assert result.best_route == bike


def test_no_routes():
    result = make_result()

    assert result.routes == ()
    assert result.best_route is None


def test_healthy_provider():
    result = make_result(
        providers=(make_provider_state(),),
    )

    assert result.partial is False


def test_degraded_provider():
    provider = replace(
        make_provider_state(),
        has_status=False,
    )

    result = make_result(providers=(provider,))

    assert result.partial is True


def test_bikeshare_unavailable():
    result = make_result(
        walking=make_walking_route(),
        bikeshare_available=False,
    )

    assert result.partial is True
    assert result.best_route is not None


def test_search_result_guarantees():
    result = make_result()

    assert result.approximate is True
    assert result.optimality_guaranteed is False
    assert result.availability_guaranteed is False
