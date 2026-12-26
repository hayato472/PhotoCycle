"""Integrated astronomy and building visibility service."""

from datetime import datetime

import numpy as np

from src.model.astronomy import (
    CelestialBody,
    Observer,
)

from src.model.vertical_datum import (
    HeightReference,
)

from src.model.celestial_visibility import (
    CelestialObservationResult,
)

from src.algorithm.visibility.celestial_disk import (
    CelestialDisk,
)

from src.algorithm.visibility.disk_sampling import (
    DEFAULT_QUALITY,
    SamplingQuality,
    sample_disk,
)

from src.algorithm.visibility.celestial_visibility import (
    CelestialVisibilityEngine,
)

from src.algorithm.visibility.ray_coverage import (
    RayCoverageEvaluator,
)

from src.service.astronomy_service import (
    AstronomyService,
)

from src.service.visibility_service import (
    VisibilityService,
)

from src.utils.vertical_datum import (
    VerticalDatumConverter,
)

from src.utils.numeric_validation import (
    validate_real_scalar,
)


class CelestialVisibilityService:
    """Combine astronomy, vertical datum and building visibility."""

    def __init__(
        self,
        astronomy_service: AstronomyService,
        visibility_service: VisibilityService,
        vertical_converter: VerticalDatumConverter,
    ):

        self.astronomy = astronomy_service

        self.visibility = visibility_service

        self.vertical_converter = (
            vertical_converter
        )

        self.converter = (
            visibility_service.converter
        )

        self.coverage = (
            visibility_service.coverage
        )

        self.engine = CelestialVisibilityEngine(
            visibility_service.engine
        )

        self.ray_coverage = RayCoverageEvaluator(
            mesh=visibility_service.engine.building_mesh,
            converter=self.converter,
        )

    @property
    def is_ready(self) -> bool:

        return self.astronomy.is_ready

    def check(
        self,
        latitude: float,
        longitude: float,
        height_m: float,
        height_reference: HeightReference | str,
        body: CelestialBody,
        datetime_value: datetime,
        quality: SamplingQuality = DEFAULT_QUALITY,
    ) -> CelestialObservationResult:

        if not self.is_ready:
            raise RuntimeError(
                "Celestial visibility service unavailable."
            )

        latitude = validate_real_scalar(
            latitude,
            "latitude",
        )

        longitude = validate_real_scalar(
            longitude,
            "longitude",
        )

        height_m = validate_real_scalar(
            height_m,
            "height_m",
        )

        if not -90.0 <= latitude <= 90.0:
            raise ValueError(
                "Latitude out of range."
            )

        if not -180.0 <= longitude <= 180.0:
            raise ValueError(
                "Longitude out of range."
            )

        if not isinstance(body, CelestialBody):
            raise ValueError(
                "Invalid celestial body."
            )

        if not isinstance(quality, SamplingQuality):
            raise ValueError(
                "Invalid sampling quality."
            )

        if not isinstance(datetime_value, datetime):
            raise ValueError(
                "Invalid datetime."
            )

        if (
            datetime_value.tzinfo is None
            or datetime_value.utcoffset() is None
        ):
            raise ValueError(
                "Datetime must include timezone."
            )

        # Convert the observer's absolute height
        # into both vertical reference systems.
        heights = self.vertical_converter.convert(
            latitude=latitude,
            longitude=longitude,
            height_m=height_m,
            reference=height_reference,
        )

        observer = Observer(
            latitude=latitude,
            longitude=longitude,
            ellipsoid_height_m=(
                heights.ellipsoid_height_m
            ),
        )

        position = self.astronomy.get_position(
            body=body,
            observer=observer,
            datetime_value=datetime_value,
        )

        if position.refraction_applied:
            raise RuntimeError(
                "Expected geometric celestial altitude."
            )

        origin = self.converter.geographic_to_local(
            latitude,
            longitude,
            heights.orthometric_height_m,
        )

        grid_azimuth = (
            self.converter.true_to_grid_azimuth(
                latitude,
                longitude,
                position.azimuth_deg,
            )
        )

        disk = CelestialDisk(
            azimuth_deg=grid_azimuth,
            altitude_deg=position.altitude_deg,
            angular_diameter_deg=(
                position.angular_diameter_deg
            ),
        )

        samples = sample_disk(
            disk,
            quality,
        )

        try:

            mesh_code = self.coverage.get_mesh_code(
                latitude,
                longitude,
            )

        except ValueError:

            mesh_code = ""

        inside_coverage = (
            mesh_code in self.coverage.available_meshes
        )

        if inside_coverage:

            coverage_mask = (
                self.ray_coverage.evaluate(
                    origin,
                    samples.directions,
                )
            )

        else:

            coverage_mask = np.zeros(
                samples.sample_count,
                dtype=bool,
            )

        result = self.engine.evaluate_samples(
            origin=origin,
            samples=samples,
            coverage_mask=coverage_mask,
        )

        return CelestialObservationResult(
            position=position,

            height_conversion=heights,

            visibility=result,

            local_origin=tuple(
                float(value)
                for value in origin
            ),

            grid_azimuth_deg=grid_azimuth,

            mesh_code=mesh_code,

            inside_coverage=inside_coverage,

            quality=quality.value,
        )
