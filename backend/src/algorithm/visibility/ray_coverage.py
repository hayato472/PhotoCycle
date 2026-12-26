"""Regional building-model coverage for celestial rays."""

import numpy as np

from shapely.geometry import Point, Polygon, LineString
from shapely.ops import unary_union
from shapely.prepared import prep

from src.utils.numeric_validation import validate_real_array


def mesh_bounds(mesh_code: str):
    """Return geographic bounds of a Japanese third-level mesh."""

    code = str(mesh_code)

    if (
        len(code) != 8
        or not code.isascii()
        or not code.isdigit()
        or int(code[4]) > 7
        or int(code[5]) > 7
    ):
        raise ValueError(
            f"Invalid third-level mesh: {code}"
        )

    south = (
        int(code[:2]) * 2.0 / 3.0
        + int(code[4]) / 12.0
        + int(code[6]) / 120.0
    )

    west = (
        100.0
        + int(code[2:4])
        + int(code[5]) / 8.0
        + int(code[7]) / 80.0
    )

    north = south + 1.0 / 120.0
    east = west + 1.0 / 80.0

    return south, west, north, east


class RayCoverageEvaluator:
    """Evaluate coverage within a regional building model."""

    BOUNDARY_MARGIN_M = 0.1

    MAX_HORIZONTAL_DISTANCE_M = 20_000.0

    def __init__(
        self,
        mesh,
        converter,
    ):

        self.converter = converter

        self.max_height = float(
            mesh.bounds_max[2]
        )

        if not np.isfinite(self.max_height):
            raise ValueError(
                "Invalid building height bound."
            )

        polygons = []

        for code in mesh.mesh_codes:

            south, west, north, east = (
                mesh_bounds(code)
            )

            corners = [
                (south, west),
                (south, east),
                (north, east),
                (north, west),
            ]

            points = []

            for latitude, longitude in corners:

                local = (
                    converter.geographic_to_local(
                        latitude,
                        longitude,
                        0.0,
                    )
                )

                points.append(
                    (float(local[0]), float(local[1]))
                )

            polygon = Polygon(points)

            if not polygon.is_valid:
                raise ValueError(
                    f"Invalid coverage polygon: {code}"
                )

            polygons.append(polygon)

        if not polygons:
            raise ValueError(
                "No available coverage meshes."
            )

        # Apply the margin after merging meshes,
        # avoiding artificial gaps at internal boundaries.
        self.region = unary_union(
            polygons
        ).buffer(
            -self.BOUNDARY_MARGIN_M
        )

        if self.region.is_empty:
            raise ValueError(
                "Coverage region is empty."
            )

        self.prepared_region = prep(
            self.region
        )

    def evaluate(
        self,
        origin,
        directions,
    ) -> np.ndarray:

        origin = validate_real_array(
            origin,
            "origin",
        )

        if origin.shape != (3,):
            raise ValueError(
                "Origin must have shape (3,)."
            )

        directions = np.asarray(
            directions,
            dtype=np.float64,
        )

        if (
            directions.ndim != 2
            or directions.shape[1] != 3
            or len(directions) == 0
            or not np.isfinite(directions).all()
        ):
            raise ValueError(
                "Invalid direction array."
            )

        if not np.allclose(
            np.linalg.norm(directions, axis=1),
            1.0,
            rtol=0.0,
            atol=1e-12,
        ):
            raise ValueError(
                "Directions must be unit vectors."
            )

        result = np.zeros(
            len(directions),
            dtype=bool,
        )

        origin_xy = (
            float(origin[0]),
            float(origin[1]),
        )

        if not self.prepared_region.covers(
            Point(origin_xy)
        ):
            return result

        height_difference = (
            self.max_height - origin[2]
        )

        upward = directions[:, 2] >= 0.0

        # Above the highest point of the loaded model.
        if height_difference > 0.0:
            pass
        elif height_difference == 0.0:
            result[directions[:, 2] > 0.0] = True
            return result
        else:
            result[upward] = True
            return result

        for index in np.flatnonzero(
            directions[:, 2] > 0.0
        ):

            direction = directions[index]

            horizontal_norm = np.hypot(
                direction[0],
                direction[1],
            )

            # A vertical ray remains at its origin.
            if horizontal_norm <= 1e-12:
                result[index] = True
                continue

            horizontal_distance = (
                height_difference
                * horizontal_norm
                / direction[2]
            )

            if (
                not np.isfinite(horizontal_distance)
                or horizontal_distance
                > self.MAX_HORIZONTAL_DISTANCE_M
            ):
                continue

            distance = (
                height_difference / direction[2]
            )

            endpoint = (
                origin[:2]
                + distance * direction[:2]
            )

            if np.array_equal(
                endpoint,
                origin[:2],
            ):
                result[index] = True
                continue

            segment = LineString(
                [
                    origin_xy,
                    (
                        float(endpoint[0]),
                        float(endpoint[1]),
                    ),
                ]
            )

            result[index] = (
                self.prepared_region.covers(
                    segment
                )
            )

        return result
