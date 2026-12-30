"""Spatial index for nationwide bikeshare station search."""

from dataclasses import dataclass
from numbers import Real
from typing import Iterable

import numpy as np
from scipy.spatial import cKDTree

from src.algorithm.bikeshare.coordinates import (
    geographic_to_ecef,
    geographic_to_ecef_batch,
    geodesic_distances,
    validate_coordinates,
)
from src.model.bikeshare import StationInformation


MAX_RADIUS_M = 10000.0
BOUNDARY_TOLERANCE_M = 1e-6


@dataclass(frozen=True, slots=True)
class StationDistance:
    information: StationInformation
    distance_m: float

    @property
    def station_key(self) -> str:
        return self.information.station_key


def validate_radius(radius_m: float) -> None:

    if (
        isinstance(radius_m, (bool, np.bool_))
        or not isinstance(radius_m, Real)
        or not np.isfinite(radius_m)
        or not 0 < radius_m <= MAX_RADIUS_M
    ):
        raise ValueError("Invalid search radius")


class StationSpatialIndex:
    """Read-only spatial index of station information."""

    def __init__(
        self,
        stations: Iterable[StationInformation],
    ):

        self._stations = tuple(stations)

        keys = {
            station.station_key
            for station in self._stations
        }

        if len(keys) != len(self._stations):
            raise ValueError("Duplicate station keys")

        self._latitudes = np.array(
            [
                station.latitude
                for station in self._stations
            ],
            dtype=np.float64,
        )

        self._longitudes = np.array(
            [
                station.longitude
                for station in self._stations
            ],
            dtype=np.float64,
        )

        coordinates = geographic_to_ecef_batch(
            self._latitudes,
            self._longitudes,
        )

        self._tree = (
            cKDTree(
                coordinates,
                copy_data=True,
            )
            if self._stations
            else None
        )

        self._latitudes.setflags(write=False)
        self._longitudes.setflags(write=False)

        if self._tree is not None:
            self._tree.data.setflags(write=False)

    @property
    def station_count(self) -> int:
        return len(self._stations)

    def search_nearby(
        self,
        latitude: float,
        longitude: float,
        radius_m: float = 500.0,
    ) -> tuple[StationDistance, ...]:

        validate_coordinates(
            latitude,
            longitude,
        )

        validate_radius(radius_m)

        if self._tree is None:
            return ()

        origin = geographic_to_ecef(
            latitude,
            longitude,
        )

        candidate_indices = self._tree.query_ball_point(
            origin,
            r=float(radius_m) + BOUNDARY_TOLERANCE_M,
        )

        if not candidate_indices:
            return ()

        indices = np.asarray(
            candidate_indices,
            dtype=np.intp,
        )

        distances = geodesic_distances(
            latitude,
            longitude,
            self._latitudes[indices],
            self._longitudes[indices],
        )

        results = [
            StationDistance(
                information=self._stations[int(index)],
                distance_m=float(distance),
            )
            for index, distance in zip(
                indices,
                distances,
            )
            if distance <= radius_m + BOUNDARY_TOLERANCE_M
        ]

        results.sort(
            key=lambda result: (
                result.distance_m,
                result.station_key,
            )
        )

        return tuple(results)
