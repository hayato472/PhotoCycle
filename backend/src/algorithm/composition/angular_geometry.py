from dataclasses import dataclass

import numpy as np
from numpy.typing import NDArray


@dataclass(frozen=True, slots=True)
class AngularBounds:

    center_azimuth_deg: float
    center_altitude_deg: float

    min_azimuth_offset_deg: float
    max_azimuth_offset_deg: float

    min_altitude_deg: float
    max_altitude_deg: float

    @property
    def width_deg(self) -> float:

        return (
            self.max_azimuth_offset_deg
            - self.min_azimuth_offset_deg
        )

    @property
    def height_deg(self) -> float:

        return (
            self.max_altitude_deg
            - self.min_altitude_deg
        )


def normalize_direction(vector):

    vector = np.asarray(
        vector,
        dtype=np.float64,
    )

    if vector.shape != (3,):
        raise ValueError("Expected a 3D vector")

    if not np.isfinite(vector).all():
        raise ValueError("Non-finite vector")

    norm = np.linalg.norm(vector)

    if norm <= 1e-12:
        raise ValueError("Zero-length vector")

    return vector / norm


def direction_to_angles(vector):

    east, north, up = normalize_direction(vector)

    azimuth = np.degrees(
        np.arctan2(east, north)
    ) % 360.0

    altitude = np.degrees(
        np.arctan2(
            up,
            np.hypot(east, north),
        )
    )

    return float(azimuth), float(altitude)


def signed_azimuth_difference(
    azimuth_deg,
    reference_deg,
):

    return (
        np.asarray(azimuth_deg)
        - reference_deg
        + 180.0
    ) % 360.0 - 180.0


def angular_distance_deg(first, second):

    u = normalize_direction(first)
    v = normalize_direction(second)

    angle = np.arctan2(
        np.linalg.norm(np.cross(u, v)),
        np.clip(np.dot(u, v), -1.0, 1.0),
    )

    return float(np.degrees(angle))


def project_vertices(
    observer,
    vertices,
):

    observer = np.asarray(
        observer,
        dtype=np.float64,
    )

    vertices = np.asarray(
        vertices,
        dtype=np.float64,
    )

    if observer.shape != (3,):
        raise ValueError("Invalid observer shape")

    if (
        vertices.ndim != 2
        or vertices.shape[1] != 3
        or len(vertices) == 0
    ):
        raise ValueError("Invalid vertex array")

    if (
        not np.isfinite(observer).all()
        or not np.isfinite(vertices).all()
    ):
        raise ValueError("Non-finite coordinates")

    vectors = vertices - observer

    distances = np.linalg.norm(
        vectors,
        axis=1,
    )

    if np.any(distances <= 1e-9):
        raise ValueError(
            "Observer coincides with a vertex"
        )

    east = vectors[:, 0]
    north = vectors[:, 1]
    up = vectors[:, 2]

    azimuths = np.degrees(
        np.arctan2(east, north)
    ) % 360.0

    altitudes = np.degrees(
        np.arctan2(
            up,
            np.hypot(east, north),
        )
    )

    return azimuths, altitudes


def calculate_angular_bounds(
    observer,
    vertices,
) -> AngularBounds:

    vertices = np.asarray(
        vertices,
        dtype=np.float64,
    )

    azimuths, altitudes = project_vertices(
        observer,
        vertices,
    )

    minimum = vertices.min(axis=0)
    maximum = vertices.max(axis=0)

    center = (minimum + maximum) / 2.0

    observer = np.asarray(
        observer,
        dtype=np.float64,
    )

    if np.all(
        (observer[:2] >= minimum[:2])
        & (observer[:2] <= maximum[:2])
    ):
        raise ValueError(
            "Observer inside horizontal bounding box"
        )

    center_azimuth, center_altitude = (
        direction_to_angles(
            center - observer
        )
    )

    offsets = signed_azimuth_difference(
        azimuths,
        center_azimuth,
    )

    return AngularBounds(
        center_azimuth_deg=center_azimuth,
        center_altitude_deg=center_altitude,
        min_azimuth_offset_deg=float(
            offsets.min()
        ),
        max_azimuth_offset_deg=float(
            offsets.max()
        ),
        min_altitude_deg=float(
            altitudes.min()
        ),
        max_altitude_deg=float(
            altitudes.max()
        ),
    )