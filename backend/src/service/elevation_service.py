import math

from numbers import Real

from src.model.elevation import (
    InterpolationMethod,
    ObserverElevationResult,
)

from src.model.vertical_datum import HeightReference

from src.repository.dem_repository import DEMRepository

from src.utils.vertical_datum import VerticalDatumConverter


DEFAULT_EYE_HEIGHT_M = 1.5

MAX_EYE_HEIGHT_M = 10.0


class ElevationService:

    def __init__(
        self,
        repository: DEMRepository,
        vertical_converter: VerticalDatumConverter,
    ):

        self.repository = repository

        self.vertical_converter = vertical_converter

    @property
    def is_ready(self):

        return self.repository.is_loaded

    @staticmethod
    def _validate_eye_height(eye_height_m):

        if (
            isinstance(eye_height_m, bool)
            or not isinstance(eye_height_m, Real)
        ):
            raise ValueError("Invalid eye height")

        value = float(eye_height_m)

        if not math.isfinite(value):
            raise ValueError("Non-finite eye height")

        if not 0 <= value <= MAX_EYE_HEIGHT_M:
            raise ValueError("Eye height outside range")

        return value

    def get_ground_elevation(
        self,
        latitude,
        longitude,
        interpolation=InterpolationMethod.BILINEAR,
    ):

        return self.repository.get_elevation(
            latitude,
            longitude,
            interpolation,
        )

    def get_ground_elevations(
        self,
        latitudes,
        longitudes,
        interpolation=InterpolationMethod.BILINEAR,
    ):

        return self.repository.get_elevations(
            latitudes,
            longitudes,
            interpolation,
        )

    def _create_observer_result(
        self,
        ground,
        eye_height_m,
    ):

        if not ground.available:

            return ObserverElevationResult(
                ground=ground,
                eye_height_m=eye_height_m,
                orthometric_height_m=None,
                ellipsoid_height_m=None,
                geoid_height_m=None,
            )

        orthometric = (
            ground.ground_elevation_m
            + eye_height_m
        )

        conversion = self.vertical_converter.convert(
            latitude=ground.latitude,
            longitude=ground.longitude,
            height_m=orthometric,
            reference=HeightReference.ORTHOMETRIC,
        )

        return ObserverElevationResult(
            ground=ground,
            eye_height_m=eye_height_m,
            orthometric_height_m=orthometric,
            ellipsoid_height_m=(
                conversion.ellipsoid_height_m
            ),
            geoid_height_m=(
                conversion.geoid_height_m
            ),
        )

    def get_observer_elevation(
        self,
        latitude,
        longitude,
        eye_height_m=DEFAULT_EYE_HEIGHT_M,
        interpolation=InterpolationMethod.BILINEAR,
    ):

        eye_height_m = self._validate_eye_height(
            eye_height_m
        )

        ground = self.get_ground_elevation(
            latitude,
            longitude,
            interpolation,
        )

        return self._create_observer_result(
            ground,
            eye_height_m,
        )

    def get_observer_elevations(
        self,
        latitudes,
        longitudes,
        eye_height_m=DEFAULT_EYE_HEIGHT_M,
        interpolation=InterpolationMethod.BILINEAR,
    ):

        eye_height_m = self._validate_eye_height(
            eye_height_m
        )

        grounds = self.get_ground_elevations(
            latitudes,
            longitudes,
            interpolation,
        )

        return [
            self._create_observer_result(
                ground,
                eye_height_m,
            )
            for ground in grounds
        ]
