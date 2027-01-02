from dataclasses import dataclass
from enum import Enum

import numpy as np

from src.algorithm.composition.angular_geometry import (
    AngularBounds,
    signed_azimuth_difference,
)


class CompositionType(str, Enum):

    TOP = "top"
    SIDE = "side"
    OVERLAP = "overlap"
    BELOW = "below"


@dataclass(frozen=True, slots=True)
class CompositionResult:

    composition_type: CompositionType

    score: float

    center_gap_deg: float

    disk_gap_deg: float

    azimuth_offset_deg: float

    altitude_deg: float

    angular_diameter_deg: float

    camera_grid_azimuth_deg: float

    camera_altitude_deg: float

    approximate: bool = True
    frame_width_deg: float = 0.0
    frame_height_deg: float = 0.0
    landmark_heading_delta_deg: float = 0.0
    landmark_pitch_deg: float = 0.0
    landmark_width_deg: float = 0.0
    landmark_height_deg: float = 0.0


def evaluate_composition(
    bounds: AngularBounds,
    celestial_grid_azimuth_deg: float,
    celestial_altitude_deg: float,
    angular_diameter_deg: float,
    sigma_deg: float = 1.5,
) -> CompositionResult:

    values = np.array([
        celestial_grid_azimuth_deg,
        celestial_altitude_deg,
        angular_diameter_deg,
        sigma_deg,
    ])

    if not np.isfinite(values).all():
        raise ValueError("Non-finite input")

    if not -90 <= celestial_altitude_deg <= 90:
        raise ValueError("Invalid altitude")

    if not 0 < angular_diameter_deg < 180:
        raise ValueError("Invalid diameter")

    if sigma_deg <= 0:
        raise ValueError("Invalid sigma")

    offset = float(
        signed_azimuth_difference(
            celestial_grid_azimuth_deg,
            bounds.center_azimuth_deg,
        )
    )

    nearest_azimuth = float(
        np.clip(
            offset,
            bounds.min_azimuth_offset_deg,
            bounds.max_azimuth_offset_deg,
        )
    )

    nearest_altitude = float(
        np.clip(
            celestial_altitude_deg,
            bounds.min_altitude_deg,
            bounds.max_altitude_deg,
        )
    )

    mean_altitude = (
        celestial_altitude_deg
        + nearest_altitude
    ) / 2.0

    horizontal_gap = (
        (offset - nearest_azimuth)
        * np.cos(np.radians(mean_altitude))
    )

    vertical_gap = (
        celestial_altitude_deg
        - nearest_altitude
    )

    center_gap = float(
        np.hypot(
            horizontal_gap,
            vertical_gap,
        )
    )

    radius = angular_diameter_deg / 2.0

    disk_gap = max(
        0.0,
        center_gap - radius,
    )

    score = float(
        np.exp(
            -0.5 * (disk_gap / sigma_deg) ** 2
        )
    )

    if center_gap <= radius:

        composition_type = (
            CompositionType.OVERLAP
        )

    elif (
        celestial_altitude_deg
        > bounds.max_altitude_deg
        and abs(vertical_gap)
        >= abs(horizontal_gap)
    ):

        composition_type = CompositionType.TOP

    elif (
        celestial_altitude_deg
        < bounds.min_altitude_deg
        and abs(vertical_gap)
        >= abs(horizontal_gap)
    ):

        composition_type = CompositionType.BELOW

    else:

        composition_type = CompositionType.SIDE

    if (
        celestial_altitude_deg < 0
        or composition_type == CompositionType.BELOW
    ):
        score = 0.0

    # Approximate camera framing center.
    frame_min_azimuth = min(
        bounds.min_azimuth_offset_deg,
        offset - radius,
    )

    frame_max_azimuth = max(
        bounds.max_azimuth_offset_deg,
        offset + radius,
    )

    frame_min_altitude = min(
        bounds.min_altitude_deg,
        celestial_altitude_deg - radius,
    )

    frame_max_altitude = max(
        bounds.max_altitude_deg,
        celestial_altitude_deg + radius,
    )

    camera_azimuth = (
        bounds.center_azimuth_deg
        + (
            frame_min_azimuth
            + frame_max_azimuth
        ) / 2.0
    ) % 360.0

    camera_altitude = float(
        np.clip(
            (
                frame_min_altitude
                + frame_max_altitude
            ) / 2.0,
            -90.0,
            90.0,
        )
    )

    return CompositionResult(
        composition_type=composition_type,
        score=score,
        center_gap_deg=center_gap,
        disk_gap_deg=disk_gap,
        azimuth_offset_deg=offset,
        altitude_deg=celestial_altitude_deg,
        angular_diameter_deg=angular_diameter_deg,
        camera_grid_azimuth_deg=camera_azimuth,
        camera_altitude_deg=camera_altitude,
        frame_width_deg=float(frame_max_azimuth - frame_min_azimuth),
        frame_height_deg=float(frame_max_altitude - frame_min_altitude),
        # Relative offsets remain valid after grid-to-true north correction.
        landmark_heading_delta_deg=float((
            bounds.min_azimuth_offset_deg + bounds.max_azimuth_offset_deg
            - frame_min_azimuth - frame_max_azimuth
        ) / 2),
        landmark_pitch_deg=float((bounds.min_altitude_deg + bounds.max_altitude_deg) / 2),
        landmark_width_deg=float(bounds.width_deg),
        landmark_height_deg=float(bounds.height_deg),
    )