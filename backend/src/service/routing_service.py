
"""Integrated walking and bikeshare route search."""

from datetime import datetime, timezone
from contextlib import contextmanager
from contextvars import ContextVar
from functools import lru_cache
from math import isfinite

from src.algorithm.bikeshare.nearby_stations import validate_radius
from src.algorithm.bikeshare.station_filter import validate_limit
from src.algorithm.routing.road_network import (
    RoadNetwork,
    RouteNotFoundError,
)
from src.model.bikeshare import NearbyStation
from src.algorithm.routing.routing_trees import reuse_trees
from src.model.integrated_route import (
    IntegratedRoute,
    IntegratedTravelMode,
    RoutingSearchResult,
)
from src.model.routing import GeoPoint, TravelMode
from src.service.bikeshare_service import (
    BikeShareService,
    BikeShareUnavailableError,
)


DEFAULT_STATION_RADIUS_M = 500.0
DEFAULT_STATION_LIMIT = 5
MAX_STATION_LIMIT = 10
DEFAULT_ROUTE_LIMIT = 5

DEFAULT_RENTAL_OVERHEAD_SECONDS = 60.0
DEFAULT_RETURN_OVERHEAD_SECONDS = 60.0


def _station_point(station: NearbyStation) -> GeoPoint:
    information = station.station.information

    return GeoPoint(
        information.latitude,
        information.longitude,
    )


def _validate_overhead(value: float) -> None:
    if (
        isinstance(value, bool)
        or not isinstance(value, (int, float))
        or not isfinite(value)
        or not 0 <= value <= 3600
    ):
        raise ValueError("Invalid overhead duration")




_plan_routes = ContextVar("plan_routes", default=None)


@contextmanager
def reuse_plan_routes():
    """Share only static road segments between destinations of one plan."""
    @lru_cache(maxsize=256)
    def segment(network, start, end):
        try:
            return network.route(start, end)
        except RouteNotFoundError:
            return None

    token = _plan_routes.set(segment)
    try:
        # Multiple destinations reuse the same walk and cycle sources.
        with reuse_trees(maxsize=32, alternative_maxsize=10):
            yield
    finally:
        _plan_routes.reset(token)
        segment.cache_clear()


class RoutingService:

    def __init__(
        self,
        walking_network: RoadNetwork,
        cycling_network: RoadNetwork | None,
        bikeshare_service: BikeShareService | None,
    ):

        if walking_network.mode != TravelMode.WALK:
            raise ValueError("Walking network is required")

        if (
            cycling_network is not None
            and cycling_network.mode != TravelMode.BIKE
        ):
            raise ValueError("Invalid cycling network")

        self.walking_network = walking_network
        self.cycling_network = cycling_network
        self.bikeshare_service = bikeshare_service

    @staticmethod
    def _try_route(network, origin, destination):
        segment = _plan_routes.get()
        if segment is not None:
            return segment(network, origin, destination)

        try:
            return network.route(origin, destination)

        except RouteNotFoundError:
            return None

    @reuse_trees()
    def search(
        self,
        origin: GeoPoint,
        destination: GeoPoint,
        departure_at_utc: datetime,
        *,
        station_radius_m: float = DEFAULT_STATION_RADIUS_M,
        station_limit: int = DEFAULT_STATION_LIMIT,
        route_limit: int = DEFAULT_ROUTE_LIMIT,
        rental_overhead_seconds: float = (
            DEFAULT_RENTAL_OVERHEAD_SECONDS
        ),
        return_overhead_seconds: float = (
            DEFAULT_RETURN_OVERHEAD_SECONDS
        ),
    ) -> RoutingSearchResult:

        # Validate before routing or accessing GBFS.
        if not isinstance(origin, GeoPoint):
            raise ValueError("Invalid origin")

        if not isinstance(destination, GeoPoint):
            raise ValueError("Invalid destination")

        if (
            not isinstance(departure_at_utc, datetime)
            or departure_at_utc.tzinfo is None
            or departure_at_utc.utcoffset() is None
        ):
            raise ValueError("Departure time must be timezone-aware")

        departure = departure_at_utc.astimezone(timezone.utc)

        validate_radius(station_radius_m)
        validate_limit(station_limit)
        validate_limit(route_limit)

        if station_limit > MAX_STATION_LIMIT:
            raise ValueError("Too many station candidates")

        _validate_overhead(rental_overhead_seconds)
        _validate_overhead(return_overhead_seconds)

        # All caches are local to this search.
        walking_cache = {}
        cycling_cache = {}

        def walk(start, end):

            key = (start, end)

            if key not in walking_cache:
                walking_cache[key] = self._try_route(
                    self.walking_network,
                    start,
                    end,
                )

            return walking_cache[key]

        def cycle(start, end):

            key = (start, end)

            if key not in cycling_cache:
                cycling_cache[key] = self._try_route(
                    self.cycling_network,
                    start,
                    end,
                )

            return cycling_cache[key]

        # Direct walking route.
        direct = walk(origin, destination)

        walking_route = (
            IntegratedRoute(
                mode=IntegratedTravelMode.WALK,
                segments=(direct,),
                departure_at_utc=departure,
            )
            if direct is not None
            else None
        )

        if (
            self.cycling_network is None
            or self.bikeshare_service is None
        ):
            return RoutingSearchResult(
                origin=origin,
                destination=destination,
                departure_at_utc=departure,
                walking_route=walking_route,
                bikeshare_routes=(),
                bikeshare_available=False,
            )

        routes = []
        provider_states = {}

        evaluated = 0
        unavailable = 0
        successful_provider_searches = 0
        provider_search_failed = False

        for provider in self.bikeshare_service.get_providers():

            try:
                rentals, returns = (
                    self.bikeshare_service.search_route_stations(
                        origin_latitude=origin.latitude,
                        origin_longitude=origin.longitude,
                        destination_latitude=destination.latitude,
                        destination_longitude=destination.longitude,
                        provider=provider,
                        radius_m=station_radius_m,
                        limit=station_limit,
                    )
                )

                for state in rentals.providers:
                    provider_states[state.provider] = state

            except BikeShareUnavailableError:

                provider_search_failed = True

                for state in self.bikeshare_service.get_status():
                    if state.provider == provider:
                        provider_states[provider] = state

                continue

            successful_provider_searches += 1

            for rental in rentals.stations:

                if rental.availability.rentable is not True:
                    continue

                rental_info = rental.station.information

                if rental_info.provider != provider:
                    continue

                rental_point = _station_point(rental)

                first = walk(origin, rental_point)

                for returned in returns.stations:

                    if returned.availability.returnable is not True:
                        continue

                    return_info = returned.station.information

                    if return_info.provider != provider:
                        continue

                    if rental_info.station_key == return_info.station_key:
                        continue

                    evaluated += 1

                    if first is None:
                        unavailable += 1
                        continue

                    return_point = _station_point(returned)

                    last = walk(return_point, destination)

                    if last is None:
                        unavailable += 1
                        continue

                    middle = cycle(rental_point, return_point)

                    if middle is None:
                        unavailable += 1
                        continue

                    routes.append(
                        IntegratedRoute(
                            mode=IntegratedTravelMode.BIKESHARE,
                            segments=(first, middle, last),
                            departure_at_utc=departure,
                            rental_station=rental,
                            return_station=returned,
                            rental_overhead_seconds=(
                                rental_overhead_seconds
                            ),
                            return_overhead_seconds=(
                                return_overhead_seconds
                            ),
                        )
                    )

        routes.sort(
            key=lambda route: (
                route.estimated_duration_seconds,
                route.rental_station.station.station_key,
                route.return_station.station.station_key,
            )
        )

        return RoutingSearchResult(
            origin=origin,
            destination=destination,
            departure_at_utc=departure,
            walking_route=walking_route,
            bikeshare_routes=tuple(routes[:route_limit]),
            providers=tuple(provider_states.values()),
            bikeshare_available=(
                successful_provider_searches > 0
                and not provider_search_failed
            ),
            evaluated_combinations=evaluated,
            unavailable_combinations=unavailable,
        )
