import math
from functools import lru_cache

import numpy as np

from numpy.typing import NDArray
from pyproj import CRS, Proj, Transformer

from src.model.building_mesh import MeshOrigin


class CoordinateConverter:

    def __init__(
        self,
        origin: MeshOrigin,
        horizontal_crs: str
    ):

        self.origin = origin

        self.horizontal_crs = CRS.from_user_input(
            horizontal_crs
        )

        self.geographic_crs = CRS.from_epsg(4326)

        self._forward = Transformer.from_crs(
            self.geographic_crs,
            self.horizontal_crs,
            always_xy=True
        )

        self._inverse = Transformer.from_crs(
            self.horizontal_crs,
            self.geographic_crs,
            always_xy=True
        )

        self._projection = Proj(
            self.horizontal_crs
        )

        self._to_projection_geographic = (
            Transformer.from_crs(
                self.geographic_crs,
                self.horizontal_crs.geodetic_crs,
                always_xy=True
            )
        )

        # Projection is fixed per converter. Keep the current candidate set
        # (about 6,700 points) without retaining other converters globally.
        self._cached_convergence = lru_cache(maxsize=8192)(self._compute_convergence)

    @staticmethod
    def _validate_geographic(
        latitude: float,
        longitude: float,
        elevation: float = 0.0
    ):

        if not all(
            math.isfinite(value)
            for value in (
                latitude,
                longitude,
                elevation
            )
        ):

            raise ValueError(
                "Coordinates must be finite"
            )

        if not -90 <= latitude <= 90:

            raise ValueError(
                "Latitude out of range"
            )

        if not -180 <= longitude <= 180:

            raise ValueError(
                "Longitude out of range"
            )

    def geographic_to_local(
        self,
        latitude: float,
        longitude: float,
        elevation: float
    ) -> NDArray[np.float64]:

        self._validate_geographic(
            latitude,
            longitude,
            elevation
        )

        east, north = self._forward.transform(
            longitude,
            latitude,
            errcheck=True
        )

        result = np.array([

            east - self.origin.projected_east,

            north - self.origin.projected_north,

            elevation - self.origin.height

        ], dtype=np.float64)

        if not np.isfinite(result).all():

            raise ValueError(
                "Invalid transformed coordinates"
            )

        return result

    def local_to_geographic(
        self,
        local_coordinates
    ) -> tuple[float, float, float]:

        coordinates = np.asarray(
            local_coordinates,
            dtype=np.float64
        )

        if coordinates.shape != (3,):

            raise ValueError(
                "Local coordinates must have shape (3,)"
            )

        if not np.isfinite(coordinates).all():

            raise ValueError(
                "Local coordinates must be finite"
            )

        east = (
            coordinates[0]
            + self.origin.projected_east
        )

        north = (
            coordinates[1]
            + self.origin.projected_north
        )

        elevation = (
            coordinates[2]
            + self.origin.height
        )

        longitude, latitude = (
            self._inverse.transform(
                east,
                north,
                errcheck=True
            )
        )

        self._validate_geographic(
            latitude,
            longitude,
            elevation
        )

        return (
            float(latitude),
            float(longitude),
            float(elevation)
        )

    def meridian_convergence(
        self,
        latitude: float,
        longitude: float
    ) -> float:

        self._validate_geographic(
            latitude,
            longitude
        )

        return self._cached_convergence(latitude, longitude)

    def _compute_convergence(self, latitude: float, longitude: float) -> float:
        longitude, latitude = (
            self._to_projection_geographic.transform(
                longitude,
                latitude,
                errcheck=True
            )
        )

        factors = self._projection.get_factors(
            longitude,
            latitude,
            radians=False,
            errcheck=True
        )

        convergence = float(
            factors.meridian_convergence
        )

        if not math.isfinite(convergence):

            raise ValueError(
                "Invalid meridian convergence"
            )

        return convergence

    def true_to_grid_azimuth(
        self,
        latitude: float,
        longitude: float,
        azimuth: float
    ) -> float:

        if not math.isfinite(azimuth):

            raise ValueError(
                "Azimuth must be finite"
            )

        convergence = self.meridian_convergence(
            latitude,
            longitude
        )

        return (
            azimuth - convergence
        ) % 360.0

    def direction_from_angles(
        self,
        latitude: float,
        longitude: float,
        azimuth: float,
        altitude: float
    ) -> NDArray[np.float64]:

        if not math.isfinite(altitude):

            raise ValueError(
                "Altitude must be finite"
            )

        if not -90 <= altitude <= 90:

            raise ValueError(
                "Altitude out of range"
            )

        grid_azimuth = self.true_to_grid_azimuth(
            latitude,
            longitude,
            azimuth
        )

        azimuth_rad = math.radians(
            grid_azimuth
        )

        altitude_rad = math.radians(
            altitude
        )

        direction = np.array([

            math.cos(altitude_rad)
            * math.sin(azimuth_rad),

            math.cos(altitude_rad)
            * math.cos(azimuth_rad),

            math.sin(altitude_rad)

        ], dtype=np.float64)

        return direction / np.linalg.norm(
            direction
        )