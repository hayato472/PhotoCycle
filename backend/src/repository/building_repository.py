import json
import time

from pathlib import Path

import numpy as np

from src.model.building_mesh import (
    BuildingMesh,
    MeshOrigin
)


class BuildingRepository:

    REQUIRED_ARRAYS = (
        "vertices",
        "faces",
        "face_building_indices",
        "face_lods",
        "building_ids",
        "building_lods",
        "building_mesh_codes"
    )

    def __init__(
        self,
        mesh_path: Path,
        report_path: Path
    ):

        self.mesh_path = mesh_path

        self.report_path = report_path

    def load(self) -> BuildingMesh:

        start = time.perf_counter()

        if not self.mesh_path.is_file():

            raise FileNotFoundError(
                f"Building mesh not found: "
                f"{self.mesh_path}"
            )

        if not self.report_path.is_file():

            raise FileNotFoundError(
                f"Building report not found: "
                f"{self.report_path}"
            )

        with self.report_path.open(
            "r",
            encoding="utf-8"
        ) as f:

            report = json.load(f)

        self._validate_report(report)

        with np.load(
            self.mesh_path,
            allow_pickle=False
        ) as data:

            missing = (
                set(self.REQUIRED_ARRAYS)
                - set(data.files)
            )

            if missing:

                raise ValueError(
                    f"Missing arrays: {sorted(missing)}"
                )

            arrays = {
                name: data[name]
                for name in self.REQUIRED_ARRAYS
            }

        origin = MeshOrigin(
            **report["origin"]
        )

        mesh = BuildingMesh(

            vertices=arrays["vertices"],

            faces=arrays["faces"],

            face_building_indices=(
                arrays["face_building_indices"]
            ),

            face_lods=arrays["face_lods"],

            building_ids=arrays["building_ids"],

            building_lods=arrays["building_lods"],

            building_mesh_codes=(
                arrays["building_mesh_codes"]
            ),

            horizontal_crs=(
                report["horizontal_crs"]
            ),

            origin=origin,

            mesh_codes=tuple(
                report["mesh_codes"]
            ),

            missing_meshes=tuple(
                report["missing_meshes"]
            ),

            bounds_min=np.asarray(
                report["bounds"]["min"],
                dtype=np.float64
            ),

            bounds_max=np.asarray(
                report["bounds"]["max"],
                dtype=np.float64
            )
        )

        self._validate_mesh(
            mesh,
            report
        )

        for array in arrays.values():

            array.setflags(write=False)

        mesh.bounds_min.setflags(write=False)

        mesh.bounds_max.setflags(write=False)

        print("=== Building mesh loaded ===")

        print("Buildings:", mesh.building_count)

        print("Vertices:", mesh.vertex_count)

        print("Triangles:", mesh.face_count)

        print(
            "Array memory (MiB):",
            round(
                mesh.array_memory_bytes / 1024**2,
                2
            )
        )

        print(
            "Load seconds:",
            round(
                time.perf_counter() - start,
                3
            )
        )

        return mesh

    @staticmethod
    def _validate_report(report: dict):

        if report.get("status") != "success":

            raise ValueError(
                "Building report is not successful"
            )

        if (
            report.get("model_type")
            != "regional_hybrid"
        ):

            raise ValueError(
                "Unexpected model type"
            )

        if report.get("horizontal_crs") != "EPSG:6677":

            raise ValueError(
                "Unexpected horizontal CRS"
            )

        if report.get("coordinate_order") != [
            "east", "north", "up"
        ]:

            raise ValueError(
                "Unexpected coordinate order"
            )

        if report.get("coordinate_unit") != "metre":

            raise ValueError(
                "Unexpected coordinate unit"
            )

    @staticmethod
    def _validate_mesh(
        mesh: BuildingMesh,
        report: dict
    ):

        vertices = mesh.vertices

        faces = mesh.faces

        if (
            vertices.ndim != 2
            or vertices.shape[1] != 3
            or len(vertices) == 0
        ):

            raise ValueError(
                "Invalid vertices shape"
            )

        if vertices.dtype != np.float64:

            raise ValueError(
                "Invalid vertices dtype"
            )

        if not np.isfinite(vertices).all():

            raise ValueError(
                "Non-finite vertex coordinates"
            )

        if (
            faces.ndim != 2
            or faces.shape[1] != 3
            or len(faces) == 0
        ):

            raise ValueError(
                "Invalid faces shape"
            )

        if faces.dtype != np.int64:

            raise ValueError(
                "Invalid faces dtype"
            )

        if (
            faces.min() < 0
            or faces.max() >= len(vertices)
        ):

            raise ValueError(
                "Face vertex index out of range"
            )

        building_count = mesh.building_count

        face_count = mesh.face_count

        if building_count == 0:

            raise ValueError(
                "No buildings found"
            )

        if (
            mesh.building_ids.ndim != 1
            or mesh.building_ids.dtype.kind != "U"
        ):

            raise ValueError(
                "Invalid building IDs"
            )

        if np.any(
            (mesh.building_ids == "")
            | (mesh.building_ids == "None")
        ):

            raise ValueError(
                "Empty or invalid building ID"
            )

        if (
            len(np.unique(mesh.building_ids))
            != building_count
        ):

            raise ValueError(
                "Duplicate building IDs"
            )

        if (
            mesh.face_building_indices.shape
            != (face_count,)
        ):

            raise ValueError(
                "Invalid face-building mapping shape"
            )

        if (
            mesh.face_building_indices.dtype
            != np.int32
        ):

            raise ValueError(
                "Invalid face-building mapping dtype"
            )

        if (
            mesh.face_building_indices.min() < 0
            or mesh.face_building_indices.max()
            >= building_count
        ):

            raise ValueError(
                "Building index out of range"
            )

        if mesh.face_lods.shape != (face_count,):

            raise ValueError(
                "Invalid face LOD shape"
            )

        if mesh.building_lods.shape != (
            building_count,
        ):

            raise ValueError(
                "Invalid building LOD shape"
            )

        if (
            mesh.face_lods.dtype != np.uint8
            or mesh.building_lods.dtype != np.uint8
        ):

            raise ValueError(
                "Invalid LOD dtype"
            )

        if not np.isin(
            mesh.building_lods,
            [1, 2]
        ).all():

            raise ValueError(
                "Invalid building LOD"
            )

        expected_face_lods = (
            mesh.building_lods[
                mesh.face_building_indices
            ]
        )

        if not np.array_equal(
            mesh.face_lods,
            expected_face_lods
        ):

            raise ValueError(
                "Face and building LOD mismatch"
            )

        if np.any(
            np.bincount(
                mesh.face_building_indices,
                minlength=building_count
            ) == 0
        ):

            raise ValueError(
                "Building without faces"
            )

        if mesh.building_mesh_codes.shape != (
            building_count,
        ):

            raise ValueError(
                "Invalid building mesh codes shape"
            )

        if not np.isin(
            mesh.building_mesh_codes,
            mesh.mesh_codes
        ).all():

            raise ValueError(
                "Unknown building mesh code"
            )

        if (
            mesh.bounds_min.shape != (3,)
            or mesh.bounds_max.shape != (3,)
        ):

            raise ValueError(
                "Invalid bounds shape"
            )

        if not np.allclose(
            vertices.min(axis=0),
            mesh.bounds_min,
            atol=1e-6,
            rtol=0
        ):

            raise ValueError(
                "Minimum bounds mismatch"
            )

        if not np.allclose(
            vertices.max(axis=0),
            mesh.bounds_max,
            atol=1e-6,
            rtol=0
        ):

            raise ValueError(
                "Maximum bounds mismatch"
            )

        statistics = report["statistics"]

        expected_counts = {

            "buildings_total":
                mesh.building_count,

            "vertices":
                mesh.vertex_count,

            "triangles":
                mesh.face_count,

            "lod1_buildings":
                mesh.lod1_count,

            "lod2_buildings":
                mesh.lod2_count
        }

        for key, actual in expected_counts.items():

            if statistics.get(key) != actual:

                raise ValueError(
                    f"Statistics mismatch: {key}"
                )