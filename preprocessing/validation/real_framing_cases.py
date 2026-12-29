"""Generate reproducible real landmark framing cases."""

from dataclasses import dataclass

import math
import numpy as np

from src.algorithm.composition.angular_geometry import (
    direction_to_angles,
)

from src.algorithm.composition.camera_projection import (
    create_camera_frame,
    unproject_directions,
)

from src.algorithm.composition.landmark_projection_bounds import (
    calculate_landmark_projection_bounds,
)

from src.algorithm.visibility.celestial_disk import (
    CelestialDisk,
)


DISTANCES = (100.0, 300.0, 500.0, 1000.0)

OBSERVER_AZIMUTHS = tuple(
    range(0, 360, 45)
)

DIAMETERS = (0.50, 0.55, 0.57)

PLACEMENTS = (
    "center",
    "top",
    "bottom",
    "left",
    "right",
    "upper_right",
)

DEFAULT_ASPECT_RATIO = 4 / 3
DEFAULT_MARGIN_RATIO = 0.10


@dataclass(frozen=True, slots=True, eq=False)
class RealFramingCase:

    case_id: str
    landmark_id: str
    distance_m: float
    observer_azimuth_deg: float
    placement: str
    angular_diameter_deg: float

    origin: np.ndarray
    vertices: np.ndarray
    faces: np.ndarray
    disk: CelestialDisk

    image_x: float
    image_y: float

    aspect_ratio: float
    margin_ratio: float

    @property
    def scene(self):

        return (
            self.origin,
            self.vertices,
            self.faces,
            self.disk,
        )

    @property
    def options(self):

        return {
            "aspect_ratio": self.aspect_ratio,
            "margin_ratio": self.margin_ratio,
        }


def calculate_placement(bounds, placement):

    center_x = (
        bounds.min_x / 2.0
        + bounds.max_x / 2.0
    )

    center_y = (
        bounds.min_y / 2.0
        + bounds.max_y / 2.0
    )

    left = (
        bounds.min_x
        - 0.25 * bounds.width
    )

    right = (
        bounds.max_x
        + 0.25 * bounds.width
    )

    top = (
        bounds.max_y
        + 0.25 * bounds.height
    )

    bottom = (
        bounds.min_y
        - 0.25 * bounds.height
    )

    positions = {
        "center": (center_x, center_y),
        "top": (center_x, top),
        "bottom": (center_x, bottom),
        "left": (left, center_y),
        "right": (right, center_y),
        "upper_right": (right, top),
    }

    if placement not in positions:

        raise ValueError(
            f"Unknown placement: {placement}"
        )

    return positions[placement]


def generate_landmark_cases(
    landmark,
    *,
    distances=DISTANCES,
    observer_azimuths=OBSERVER_AZIMUTHS,
    diameters=DIAMETERS,
    placements=PLACEMENTS,
    aspect_ratio=DEFAULT_ASPECT_RATIO,
    margin_ratio=DEFAULT_MARGIN_RATIO,
):

    center = (
        landmark.bounds_min
        + landmark.bounds_max
    ) / 2.0

    for distance in distances:

        for observer_azimuth in observer_azimuths:

            angle = math.radians(
                observer_azimuth
            )

            origin = np.array([
                center[0]
                + distance * math.sin(angle),

                center[1]
                + distance * math.cos(angle),

                landmark.bounds_min[2] + 1.5,
            ], dtype=np.float64)

            if np.all(
                (origin[:2] >= landmark.bounds_min[:2])
                & (origin[:2] <= landmark.bounds_max[:2])
            ):

                yield {
                    "status": "inside_horizontal_bounds",
                    "landmark_id": landmark.landmark_id,
                    "distance_m": distance,
                    "observer_azimuth_deg": observer_azimuth,
                    "origin": origin.tolist(),
                }

                continue

            azimuth, altitude = direction_to_angles(
                center - origin
            )

            frame = create_camera_frame(
                origin,
                azimuth,
                altitude,
            )

            bounds = calculate_landmark_projection_bounds(
                frame,
                landmark.vertices,
                landmark.faces,
            )

            origin.setflags(write=False)

            for placement in placements:

                image_x, image_y = (
                    calculate_placement(
                        bounds,
                        placement,
                    )
                )

                direction = unproject_directions(
                    frame,
                    np.array([
                        [image_x, image_y],
                    ], dtype=np.float64),
                )[0]

                disk_azimuth, disk_altitude = (
                    direction_to_angles(direction)
                )

                for diameter in diameters:

                    disk = CelestialDisk(
                        disk_azimuth,
                        disk_altitude,
                        diameter,
                    )

                    case_id = (
                        f"{landmark.landmark_id}"
                        f"_d{distance:g}"
                        f"_a{observer_azimuth:g}"
                        f"_{placement}"
                        f"_diam{diameter:.2f}"
                    )

                    yield RealFramingCase(
                        case_id=case_id,
                        landmark_id=landmark.landmark_id,
                        distance_m=float(distance),
                        observer_azimuth_deg=float(
                            observer_azimuth
                        ),
                        placement=placement,
                        angular_diameter_deg=float(
                            diameter
                        ),
                        origin=origin,
                        vertices=landmark.vertices,
                        faces=landmark.faces,
                        disk=disk,
                        image_x=float(image_x),
                        image_y=float(image_y),
                        aspect_ratio=aspect_ratio,
                        margin_ratio=margin_ratio,
                    )
