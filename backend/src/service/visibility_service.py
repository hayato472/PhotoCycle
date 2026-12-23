import math

from src.algorithm.raycasting import RaycastingEngine

from src.model.visibility import (
    Observation,
    VisibilityResult,
    VisibilityStatus
)

from src.utils.coordinates import CoordinateConverter
from src.utils.coverage import MeshCoverage


class VisibilityService:

    def __init__(
        self,
        engine: RaycastingEngine
    ):

        self.engine = engine

        mesh = engine.building_mesh

        self.converter = CoordinateConverter(
            origin=mesh.origin,
            horizontal_crs=mesh.horizontal_crs
        )

        self.coverage = MeshCoverage(
            available_meshes=mesh.mesh_codes,
            missing_meshes=mesh.missing_meshes
        )

    @staticmethod
    def _validate_observation(
        observation: Observation
    ):

        values = (
            observation.latitude,
            observation.longitude,
            observation.elevation,
            observation.azimuth,
            observation.altitude
        )

        if not all(
            math.isfinite(value)
            for value in values
        ):

            raise ValueError(
                "Observation values must be finite"
            )

        if not -90 <= observation.latitude <= 90:

            raise ValueError(
                "Latitude out of range"
            )

        if not -180 <= observation.longitude <= 180:

            raise ValueError(
                "Longitude out of range"
            )

        if not 0 <= observation.azimuth < 360:

            raise ValueError(
                "Azimuth must be in [0, 360)"
            )

        if not -90 <= observation.altitude <= 90:

            raise ValueError(
                "Altitude out of range"
            )

    def check(
        self,
        observation: Observation
    ) -> VisibilityResult:

        self._validate_observation(
            observation
        )

        latitude = observation.latitude

        longitude = observation.longitude

        try:

            mesh_code = self.coverage.get_mesh_code(
                latitude,
                longitude
            )

        except ValueError:

            mesh_code = ""

        inside_coverage = (
            mesh_code in self.coverage.available_meshes
        )

        if not inside_coverage:

            return VisibilityResult(

                status=VisibilityStatus.OUTSIDE_COVERAGE,

                observation=observation,

                mesh_code=mesh_code,

                inside_coverage=False
            )

        if observation.altitude < 0:

            return VisibilityResult(

                status=VisibilityStatus.BELOW_HORIZON,

                observation=observation,

                mesh_code=mesh_code,

                inside_coverage=True
            )

        local_origin = (
            self.converter.geographic_to_local(
                latitude,
                longitude,
                observation.elevation
            )
        )

        grid_azimuth = (
            self.converter.true_to_grid_azimuth(
                latitude,
                longitude,
                observation.azimuth
            )
        )

        direction = (
            self.converter.direction_from_angles(
                latitude,
                longitude,
                observation.azimuth,
                observation.altitude
            )
        )

        hit = self.engine.cast_ray(
            origin=local_origin,
            direction=direction
        )

        common = {

            "observation": observation,

            "mesh_code": mesh_code,

            "inside_coverage": True,

            "grid_azimuth": grid_azimuth,

            "local_origin": tuple(
                float(v)
                for v in local_origin
            ),

            "direction": tuple(
                float(v)
                for v in direction
            )
        }

        if not hit.hit:

            return VisibilityResult(

                status=VisibilityStatus.CLEAR_IN_MODEL,

                **common
            )

        if hit.location is None:

            raise RuntimeError(
                "Ray hit has no location"
            )

        hit_lat, hit_lon, hit_elevation = (
            self.converter.local_to_geographic(
                hit.location
            )
        )

        return VisibilityResult(

            status=VisibilityStatus.BLOCKED,

            building_id=hit.building_id,

            building_lod=hit.lod,

            distance=hit.distance,

            hit_latitude=hit_lat,

            hit_longitude=hit_lon,

            hit_elevation=hit_elevation,

            **common
        )