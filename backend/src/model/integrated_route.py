
"""Immutable integrated walking and bikeshare route models."""

from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from enum import Enum
from math import isfinite

from src.model.bikeshare import NearbyStation
from src.model.routing import GeoPoint, RoadRoute, TravelMode
from src.service.bikeshare_service import ProviderDataState


class IntegratedTravelMode(str, Enum):
    WALK = "walk"
    BIKESHARE = "bikeshare"


@dataclass(frozen=True, slots=True)
class IntegratedRoute:

    mode: IntegratedTravelMode
    segments: tuple[RoadRoute, ...]
    departure_at_utc: datetime

    rental_station: NearbyStation | None = None
    return_station: NearbyStation | None = None

    rental_overhead_seconds: float = 0.0
    return_overhead_seconds: float = 0.0

    def __post_init__(self):

        mode = IntegratedTravelMode(self.mode)
        object.__setattr__(self, "mode", mode)

        segments = tuple(self.segments)
        object.__setattr__(self, "segments", segments)

        departure = self.departure_at_utc

        if (
            not isinstance(departure, datetime)
            or departure.tzinfo is None
            or departure.utcoffset() is None
        ):
            raise ValueError("Departure time must be timezone-aware")

        object.__setattr__(
            self,
            "departure_at_utc",
            departure.astimezone(timezone.utc),
        )

        for value in (
            self.rental_overhead_seconds,
            self.return_overhead_seconds,
        ):
            if (
                isinstance(value, bool)
                or not isinstance(value, (int, float))
                or not isfinite(value)
                or value < 0
            ):
                raise ValueError("Invalid overhead duration")

        expected_modes = (
            (TravelMode.WALK,)
            if mode == IntegratedTravelMode.WALK
            else (
                TravelMode.WALK,
                TravelMode.BIKE,
                TravelMode.WALK,
            )
        )

        if tuple(s.mode for s in segments) != expected_modes:
            raise ValueError("Invalid route segment sequence")

        for segment in segments:
            if (
                not isfinite(segment.estimated_duration_seconds)
                or segment.estimated_duration_seconds < 0
                or not isfinite(segment.estimated_distance_m)
                or segment.estimated_distance_m < 0
            ):
                raise ValueError("Invalid route segment")

        for first, second in zip(segments, segments[1:]):
            if first.destination != second.origin:
                raise ValueError("Route segments are disconnected")

        if mode == IntegratedTravelMode.WALK:

            if (
                self.rental_station is not None
                or self.return_station is not None
                or self.rental_overhead_seconds != 0
                or self.return_overhead_seconds != 0
            ):
                raise ValueError("Walking route cannot use stations")

            return

        if (
            self.rental_station is None
            or self.return_station is None
        ):
            raise ValueError("Bikeshare stations are required")

        rental = self.rental_station.station.information
        returned = self.return_station.station.information

        if rental.provider != returned.provider:
            raise ValueError("Cross-provider routes are unsupported")

        if rental.station_key == returned.station_key:
            raise ValueError("Rental and return stations must differ")

        if self.rental_station.availability.rentable is not True:
            raise ValueError("Rental station is unavailable")

        if self.return_station.availability.returnable is not True:
            raise ValueError("Return station is unavailable")

        rental_point = GeoPoint(
            rental.latitude,
            rental.longitude,
        )

        return_point = GeoPoint(
            returned.latitude,
            returned.longitude,
        )

        if segments[0].destination != rental_point:
            raise ValueError("Rental station location mismatch")

        if segments[1].destination != return_point:
            raise ValueError("Return station location mismatch")

    @property
    def origin(self) -> GeoPoint:
        return self.segments[0].origin

    @property
    def destination(self) -> GeoPoint:
        return self.segments[-1].destination

    @property
    def estimated_distance_m(self) -> float:
        return sum(
            segment.estimated_distance_m
            for segment in self.segments
        )

    @property
    def travel_duration_seconds(self) -> float:
        return sum(
            segment.estimated_duration_seconds
            for segment in self.segments
        )

    @property
    def overhead_duration_seconds(self) -> float:
        return (
            self.rental_overhead_seconds
            + self.return_overhead_seconds
        )

    @property
    def estimated_duration_seconds(self) -> float:
        return (
            self.travel_duration_seconds
            + self.overhead_duration_seconds
        )

    @property
    def estimated_arrival_at_utc(self) -> datetime:
        return self.departure_at_utc + timedelta(
            seconds=self.estimated_duration_seconds
        )

    @property
    def approximate(self) -> bool:
        return True

    @property
    def access_verified(self) -> bool:
        return False

    @property
    def availability_guaranteed(self) -> bool:
        return False


@dataclass(frozen=True, slots=True)
class RoutingSearchResult:

    origin: GeoPoint
    destination: GeoPoint
    departure_at_utc: datetime

    walking_route: IntegratedRoute | None
    bikeshare_routes: tuple[IntegratedRoute, ...]

    providers: tuple[ProviderDataState, ...] = ()
    bikeshare_available: bool = True

    evaluated_combinations: int = 0
    unavailable_combinations: int = 0

    @property
    def routes(self) -> tuple[IntegratedRoute, ...]:

        routes = list(self.bikeshare_routes)

        if self.walking_route is not None:
            routes.append(self.walking_route)

        return tuple(sorted(
            routes,
            key=lambda route: (
                route.estimated_duration_seconds,
                route.mode != IntegratedTravelMode.WALK,
                route.rental_station.station.station_key
                if route.rental_station is not None else "",
                route.return_station.station.station_key
                if route.return_station is not None else "",
            ),
        ))

    @property
    def best_route(self) -> IntegratedRoute | None:
        routes = self.routes
        return routes[0] if routes else None

    @property
    def partial(self) -> bool:
        return (
            not self.bikeshare_available
            or any(provider.degraded for provider in self.providers)
        )

    @property
    def approximate(self) -> bool:
        return True

    @property
    def optimality_guaranteed(self) -> bool:
        return False

    @property
    def availability_guaranteed(self) -> bool:
        return False
