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
from time import perf_counter
from numbers import Integral

from src.model.celestial_occlusion import (
    CelestialOcclusionResult,
)

from src.algorithm.visibility.disk_grid_sampling import (
    SUPPORTED_RESOLUTIONS,
    sample_disk_grid,
)

from src.algorithm.visibility.celestial_occlusion_mask import (
    evaluate_occlusion_mask,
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

    def _prepare_observation(
        self,
        latitude,
        longitude,
        height_m,
        height_reference,
        body,
        datetime_value,
    ):
        """Prepare sampling-independent observation data."""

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

        return (
            position,
            heights,
            origin,
            grid_azimuth,
            disk,
            mesh_code,
            inside_coverage,
        )

    def _get_coverage_mask(
        self,
        origin,
        samples,
        inside_coverage,
    ):
        """Evaluate model coverage for arbitrary disk samples."""

        if inside_coverage:

            return self.ray_coverage.evaluate(
                origin,
                samples.directions,
            )

        return np.zeros(
            samples.sample_count,
            dtype=bool,
        )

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

        if not isinstance(quality, SamplingQuality):
            raise ValueError(
                "Invalid sampling quality."
            )

        (
            position,
            heights,
            origin,
            grid_azimuth,
            disk,
            mesh_code,
            inside_coverage,
        ) = self._prepare_observation(
            latitude,
            longitude,
            height_m,
            height_reference,
            body,
            datetime_value,
        )

        samples = sample_disk(
            disk,
            quality,
        )

        coverage_mask = self._get_coverage_mask(
            origin,
            samples,
            inside_coverage,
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

    def check_mask(
        self,
        latitude: float,
        longitude: float,
        height_m: float,
        height_reference: HeightReference | str,
        body: CelestialBody,
        datetime_value: datetime,
        resolution: int = 64,
        *,
        occlusion_engine: CelestialVisibilityEngine | None = None,
        terrain_repository=None,
    ) -> CelestialOcclusionResult:
        """Calculate a detailed celestial occlusion mask."""

        started = perf_counter()

        if not self.is_ready:
            raise RuntimeError(
                "Celestial visibility service unavailable."
            )

        if (
            isinstance(resolution, (bool, np.bool_))
            or not isinstance(resolution, Integral)
            or resolution not in SUPPORTED_RESOLUTIONS
        ):
            raise ValueError(
                "Unsupported mask resolution."
            )

        if (
            occlusion_engine is not None
            and not isinstance(
                occlusion_engine,
                CelestialVisibilityEngine,
            )
        ):
            raise ValueError(
                "Invalid occlusion engine."
            )

        (
            position,
            heights,
            origin,
            grid_azimuth,
            disk,
            mesh_code,
            inside_coverage,
        ) = self._prepare_observation(
            latitude,
            longitude,
            height_m,
            height_reference,
            body,
            datetime_value,
        )

        samples = sample_disk_grid(
            disk,
            int(resolution),
        )

        coverage_mask = self._get_coverage_mask(
            origin,
            samples,
            inside_coverage,
        )

        engine = (
            self.engine
            if occlusion_engine is None
            else occlusion_engine
        )

        result = evaluate_occlusion_mask(
            terrain_repository=terrain_repository,
            observer=(latitude, longitude, heights.orthometric_height_m),
            engine=engine,
            origin=origin,
            samples=samples,
            coverage_mask=coverage_mask,
        )

        building_model = (
            "plateau"
            if engine is self.engine
            else "custom"
        )

        return CelestialOcclusionResult(
            terrain_checked=terrain_repository is not None,
            position=position,
            height_conversion=heights,
            occlusion=result,
            local_origin=tuple(
                float(value)
                for value in origin
            ),
            grid_azimuth_deg=grid_azimuth,
            mesh_code=mesh_code,
            inside_coverage=inside_coverage,
            building_model=building_model,
            elapsed_ms=(
                perf_counter() - started
            ) * 1000.0,
        )



    def check_batch(
        self,
        observations,
    ):
        """Evaluate multiple independent observations."""

        if not 1 <= len(observations) <= 100:
            raise ValueError(
                "Batch size must be between 1 and 100."
            )

        return [
            self.check(**observation)
            for observation in observations
        ]

    def find_windows(
        self,
        *,
        latitude,
        longitude,
        height_m,
        height_reference,
        body,
        start,
        end,
        quality=DEFAULT_QUALITY,
        step_minutes=5,
        min_visible_fraction=0.9,
        max_unknown_fraction=0.0,
    ):
        """Find consecutive matching visibility samples."""

        from datetime import timedelta, timezone
        from numbers import Integral

        if not self.is_ready:
            raise RuntimeError(
                "Celestial visibility service unavailable."
            )

        for value in (start, end):

            if (
                not isinstance(value, datetime)
                or value.tzinfo is None
                or value.utcoffset() is None
            ):
                raise ValueError(
                    "Datetime must include timezone."
                )

        start = start.astimezone(timezone.utc)
        end = end.astimezone(timezone.utc)

        duration = end - start

        if not timedelta(0) < duration <= timedelta(
            hours=24
        ):
            raise ValueError(
                "Invalid search period."
            )

        if (
            isinstance(step_minutes, (bool, np.bool_))
            or not isinstance(step_minutes, Integral)
            or not 1 <= step_minutes <= 60
        ):
            raise ValueError(
                "Step must be between 1 and 60 minutes."
            )

        min_visible_fraction = validate_real_scalar(
            min_visible_fraction,
            "min_visible_fraction",
        )

        max_unknown_fraction = validate_real_scalar(
            max_unknown_fraction,
            "max_unknown_fraction",
        )

        if not 0.0 <= min_visible_fraction <= 1.0:
            raise ValueError(
                "Invalid visible fraction threshold."
            )

        if not 0.0 <= max_unknown_fraction <= 1.0:
            raise ValueError(
                "Invalid unknown fraction threshold."
            )

        step = timedelta(
            minutes=int(step_minutes)
        )

        evaluation_count = (
            (duration + step - timedelta(microseconds=1))
            // step
        )

        if evaluation_count > 300:
            raise ValueError(
                "Search must not exceed 300 evaluations."
            )

        results = []
        windows = []
        current = []

        def flush_window():

            if not current:
                return

            visible = [
                item.visibility.clear_fraction
                for item in current
            ]

            unknown = [
                item.visibility.unknown_fraction
                for item in current
            ]

            windows.append({
                "start_utc": (
                    current[0].position.datetime_utc
                ),
                "last_matching_sample_utc": (
                    current[-1].position.datetime_utc
                ),
                "sample_count": len(current),
                "min_visible_fraction": min(visible),
                "mean_visible_fraction": (
                    sum(visible) / len(visible)
                ),
                "max_visible_fraction": max(visible),
                "max_unknown_fraction": max(unknown),
            })

            current.clear()

        for index in range(evaluation_count):

            timestamp = start + index * step

            result = self.check(
                latitude=latitude,
                longitude=longitude,
                height_m=height_m,
                height_reference=height_reference,
                body=body,
                datetime_value=timestamp,
                quality=quality,
            )

            results.append(result)

            visibility = result.visibility

            matches = (
                result.inside_coverage
                and visibility.clear_fraction > 0.0
                and visibility.clear_fraction
                >= min_visible_fraction
                and visibility.unknown_fraction
                <= max_unknown_fraction
            )

            if matches:
                current.append(result)

            else:
                flush_window()

        flush_window()

        return {
            "body": body,
            "start_utc": start,
            "end_utc": end,
            "step_minutes": int(step_minutes),
            "evaluation_count": len(results),
            "min_visible_fraction": min_visible_fraction,
            "max_unknown_fraction": max_unknown_fraction,
            "quality": quality,
            "windows": windows,
            "samples": results,
        }
