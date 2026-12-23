from dataclasses import dataclass

import numpy as np
from numpy.typing import NDArray


@dataclass(frozen=True, slots=True)
class MeshOrigin:

    latitude: float

    longitude: float

    height: float

    projected_east: float

    projected_north: float


@dataclass(frozen=True, slots=True)
class BuildingMesh:

    vertices: NDArray[np.float64]

    faces: NDArray[np.int64]

    face_building_indices: NDArray[np.int32]

    face_lods: NDArray[np.uint8]

    building_ids: NDArray[np.str_]

    building_lods: NDArray[np.uint8]

    building_mesh_codes: NDArray[np.str_]

    horizontal_crs: str

    origin: MeshOrigin

    mesh_codes: tuple[str, ...]

    missing_meshes: tuple[str, ...]

    bounds_min: NDArray[np.float64]

    bounds_max: NDArray[np.float64]

    @property
    def vertex_count(self) -> int:

        return len(self.vertices)

    @property
    def face_count(self) -> int:

        return len(self.faces)

    @property
    def building_count(self) -> int:

        return len(self.building_ids)

    @property
    def lod1_count(self) -> int:

        return int(
            np.count_nonzero(
                self.building_lods == 1
            )
        )

    @property
    def lod2_count(self) -> int:

        return int(
            np.count_nonzero(
                self.building_lods == 2
            )
        )

    @property
    def array_memory_bytes(self) -> int:

        arrays = (
            self.vertices,
            self.faces,
            self.face_building_indices,
            self.face_lods,
            self.building_ids,
            self.building_lods,
            self.building_mesh_codes,
            self.bounds_min,
            self.bounds_max
        )

        return sum(
            array.nbytes
            for array in arrays
        )

    def get_face_building_id(
        self,
        face_index: int
    ) -> str:

        if not 0 <= face_index < self.face_count:

            raise IndexError(
                "Face index out of range"
            )

        building_index = (
            self.face_building_indices[
                face_index
            ]
        )

        return str(
            self.building_ids[
                building_index
            ]
        )

    def get_face_lod(
        self,
        face_index: int
    ) -> int:

        if not 0 <= face_index < self.face_count:

            raise IndexError(
                "Face index out of range"
            )

        return int(
            self.face_lods[face_index]
        )