from dataclasses import dataclass

import numpy as np
from numpy.typing import NDArray


@dataclass(frozen=True, slots=True)
class CameraFrame:

    origin: NDArray[np.float64]

    right: NDArray[np.float64]
    up: NDArray[np.float64]
    forward: NDArray[np.float64]

    grid_azimuth_deg: float
    altitude_deg: float


def _readonly(array):

    result = np.array(
        array,
        dtype=np.float64,
        copy=True,
    )

    result.setflags(write=False)

    return result


def create_camera_frame(
    origin,
    grid_azimuth_deg: float,
    altitude_deg: float,
) -> CameraFrame:

    origin = np.asarray(
        origin,
        dtype=np.float64,
    )

    if (
        origin.shape != (3,)
        or not np.isfinite(origin).all()
    ):
        raise ValueError("Invalid camera origin")

    if not np.isfinite([
        grid_azimuth_deg,
        altitude_deg,
    ]).all():
        raise ValueError("Invalid camera angles")

    if not -90.0 <= altitude_deg <= 90.0:
        raise ValueError("Invalid camera altitude")

    grid_azimuth_deg = float(
        grid_azimuth_deg % 360.0
    )

    altitude_deg = float(altitude_deg)

    azimuth = np.radians(grid_azimuth_deg)
    altitude = np.radians(altitude_deg)

    sin_a = np.sin(azimuth)
    cos_a = np.cos(azimuth)

    sin_h = np.sin(altitude)
    cos_h = np.cos(altitude)

    forward = np.array([
        cos_h * sin_a,
        cos_h * cos_a,
        sin_h,
    ])

    right = np.array([
        cos_a,
        -sin_a,
        0.0,
    ])

    up = np.array([
        -sin_h * sin_a,
        -sin_h * cos_a,
        cos_h,
    ])

    return CameraFrame(
        origin=_readonly(origin),
        right=_readonly(right),
        up=_readonly(up),
        forward=_readonly(forward),
        grid_azimuth_deg=grid_azimuth_deg,
        altitude_deg=altitude_deg,
    )


def world_to_camera(
    frame: CameraFrame,
    points,
) -> NDArray[np.float64]:

    points = np.asarray(
        points,
        dtype=np.float64,
    )

    if (
        points.ndim != 2
        or points.shape[1] != 3
    ):
        raise ValueError("Expected an Nx3 array")

    if not np.isfinite(points).all():
        raise ValueError("Non-finite world coordinates")

    vectors = points - frame.origin

    basis = np.column_stack((
        frame.right,
        frame.up,
        frame.forward,
    ))

    return vectors @ basis


def project_camera_coordinates(
    coordinates,
    near_plane: float = 1e-6,
) -> NDArray[np.float64]:

    coordinates = np.asarray(
        coordinates,
        dtype=np.float64,
    )

    if (
        coordinates.ndim != 2
        or coordinates.shape[1] != 3
    ):
        raise ValueError("Expected an Nx3 array")

    if not np.isfinite(coordinates).all():
        raise ValueError("Non-finite camera coordinates")

    if (
        not np.isfinite(near_plane)
        or near_plane <= 0.0
    ):
        raise ValueError("Invalid near plane")

    depth = coordinates[:, 2]

    if np.any(depth < near_plane):
        raise ValueError(
            "Points outside the forward projection domain"
        )

    return (
        coordinates[:, :2]
        / depth[:, None]
    )


def project_world_points(
    frame: CameraFrame,
    points,
    near_plane: float = 1e-6,
) -> NDArray[np.float64]:

    coordinates = world_to_camera(
        frame,
        points,
    )

    return project_camera_coordinates(
        coordinates,
        near_plane=near_plane,
    )


def project_directions(
    frame: CameraFrame,
    directions,
) -> NDArray[np.float64]:

    directions = np.asarray(
        directions,
        dtype=np.float64,
    )

    if (
        directions.ndim != 2
        or directions.shape[1] != 3
    ):
        raise ValueError("Expected an Nx3 array")

    if not np.isfinite(directions).all():
        raise ValueError("Non-finite directions")

    norms = np.linalg.norm(
        directions,
        axis=1,
    )

    if np.any(
        ~np.isfinite(norms)
        | (norms <= 1e-12)
    ):
        raise ValueError("Invalid direction vectors")

    unit_directions = (
        directions / norms[:, None]
    )

    basis = np.column_stack((
        frame.right,
        frame.up,
        frame.forward,
    ))

    coordinates = unit_directions @ basis

    return project_camera_coordinates(
        coordinates,
        near_plane=1e-12,
    )


def unproject_directions(
    frame: CameraFrame,
    image_points,
) -> NDArray[np.float64]:

    image_points = np.asarray(
        image_points,
        dtype=np.float64,
    )

    if (
        image_points.ndim != 2
        or image_points.shape[1] != 2
    ):
        raise ValueError("Expected an Nx2 array")

    if not np.isfinite(image_points).all():
        raise ValueError("Non-finite image coordinates")

    directions = (
        frame.forward[None, :]
        + image_points[:, 0, None]
        * frame.right[None, :]
        + image_points[:, 1, None]
        * frame.up[None, :]
    )

    norms = np.linalg.norm(
        directions,
        axis=1,
    )

    if np.any(
        ~np.isfinite(norms)
        | (norms <= 1e-12)
    ):
        raise ValueError("Invalid projected directions")

    return directions / norms[:, None]