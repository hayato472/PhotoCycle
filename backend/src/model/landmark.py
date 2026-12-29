
from dataclasses import dataclass

import numpy as np
from numpy.typing import NDArray


@dataclass(frozen=True, slots=True)
class Landmark:

    landmark_id: str
    name: str

    osm_element: str
    osm_id: int

    geometry_source: str
    match_status: str

    building_id: str | None
    lod: int | None

    iou: float | None
    osm_coverage: float | None
    plateau_coverage: float | None

    vertices: NDArray[np.float64]
    faces: NDArray[np.int64]

    bounds_min: NDArray[np.float64]
    bounds_max: NDArray[np.float64]

    geometry_verified: bool = False

    @property
    def center(self):

        return (
            self.bounds_min + self.bounds_max
        ) / 2.0

    @property
    def height_m(self) -> float:

        return float(
            self.bounds_max[2]
            - self.bounds_min[2]
        )

    @property
    def top_elevation_m(self) -> float:

        return float(self.bounds_max[2])

    @property
    def vertex_count(self) -> int:

        return len(self.vertices)

    @property
    def face_count(self) -> int:

        return len(self.faces)

    @property
    def is_synthetic(self) -> bool:

        return (
            self.geometry_source
            == "synthetic_geometry"
        )
