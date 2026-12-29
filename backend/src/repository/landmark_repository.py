
import hashlib
import json

from dataclasses import asdict
from pathlib import Path

import numpy as np

from src.model.building_mesh import BuildingMesh
from src.model.landmark import Landmark


class LandmarkRepository:

    def __init__(
        self,
        landmark_path: Path,
        metadata_path: Path,
        mesh_path: Path,
        building_mesh: BuildingMesh,
    ):

        self.landmark_path = Path(landmark_path)
        self.metadata_path = Path(metadata_path)
        self.mesh_path = Path(mesh_path)

        self.building_mesh = building_mesh

        self._landmarks = {}
        self._loaded = False

    @staticmethod
    def _sha256(path):

        with path.open("rb") as file:

            return hashlib.file_digest(
                file, "sha256"
            ).hexdigest()

    @property
    def is_loaded(self) -> bool:

        return self._loaded

    @property
    def count(self) -> int:

        return len(self._landmarks)

    def _load_plateau(self, selected):

        mesh = self.building_mesh

        indices = np.flatnonzero(
            mesh.building_ids
            == selected["building_id"]
        )

        if len(indices) != 1:
            raise ValueError(
                "PLATEAU building ID not unique"
            )

        index = int(indices[0])

        if int(mesh.building_lods[index]) != selected["lod"]:
            raise ValueError("LOD mismatch")

        original_faces = mesh.faces[
            mesh.face_building_indices == index
        ]

        vertex_indices, inverse = np.unique(
            original_faces.reshape(-1),
            return_inverse=True,
        )

        vertices = mesh.vertices[
            vertex_indices
        ].copy()

        faces = inverse.reshape(-1, 3).astype(
            np.int64
        )

        return vertices, faces

    def _load_synthetic(self, selected):

        filename = selected["mesh_file"]

        if Path(filename).name != filename:
            raise ValueError("Invalid mesh filename")

        path = self.landmark_path.parent / filename

        if self._sha256(path) != selected["mesh_sha256"]:
            raise ValueError(
                "Synthetic mesh checksum mismatch"
            )

        with np.load(
            path,
            allow_pickle=False,
        ) as mesh:

            vertices = np.asarray(
                mesh["vertices"],
                dtype=np.float64,
            ).copy()

            faces = np.asarray(
                mesh["faces"],
                dtype=np.int64,
            ).copy()

        return vertices, faces

    def load(self):

        if self._loaded:
            return

        data = json.loads(
            self.landmark_path.read_text(
                encoding="utf-8"
            )
        )

        metadata = json.loads(
            self.metadata_path.read_text(
                encoding="utf-8"
            )
        )

        if (
            self._sha256(self.landmark_path)
            != metadata["output_sha256"]
        ):
            raise ValueError(
                "Landmark checksum mismatch"
            )

        if (
            self._sha256(self.mesh_path)
            != metadata["mesh_sha256"]
        ):
            raise ValueError(
                "Building mesh checksum mismatch"
            )

        if (
            data["horizontal_crs"]
            != self.building_mesh.horizontal_crs
        ):
            raise ValueError("CRS mismatch")

        if data["origin"] != asdict(
            self.building_mesh.origin
        ):
            raise ValueError("Mesh origin mismatch")

        landmarks = {}

        for item in data["landmarks"]:

            selected = item["selected"]

            if selected is None:
                continue

            source = selected["geometry_source"]

            if source == "plateau":

                vertices, faces = (
                    self._load_plateau(selected)
                )

            elif source == "synthetic_geometry":

                vertices, faces = (
                    self._load_synthetic(selected)
                )

            else:
                raise ValueError(
                    f"Unknown geometry source: {source}"
                )

            if (
                vertices.ndim != 2
                or vertices.shape[1] != 3
                or len(vertices) == 0
                or not np.isfinite(vertices).all()
            ):
                raise ValueError("Invalid vertices")

            if (
                faces.ndim != 2
                or faces.shape[1] != 3
                or len(faces) == 0
                or faces.min() < 0
                or faces.max() >= len(vertices)
            ):
                raise ValueError("Invalid faces")

            minimum = vertices.min(axis=0)
            maximum = vertices.max(axis=0)

            if not np.allclose(
                minimum,
                selected["bounds_min"],
                atol=1e-6,
                rtol=0,
            ):
                raise ValueError("Minimum bounds mismatch")

            if not np.allclose(
                maximum,
                selected["bounds_max"],
                atol=1e-6,
                rtol=0,
            ):
                raise ValueError("Maximum bounds mismatch")

            for array in (
                vertices,
                faces,
                minimum,
                maximum,
            ):
                array.setflags(write=False)

            landmark = Landmark(
                landmark_id=item["landmark_id"],
                name=item["name"],
                osm_element=item["osm_element"],
                osm_id=item["osm_id"],
                geometry_source=source,
                match_status=item["status"],
                building_id=selected["building_id"],
                lod=selected["lod"],
                iou=selected["iou"],
                osm_coverage=selected["osm_coverage"],
                plateau_coverage=selected[
                    "plateau_coverage"
                ],
                vertices=vertices,
                faces=faces,
                bounds_min=minimum,
                bounds_max=maximum,
                geometry_verified=False,
            )

            if landmark.landmark_id in landmarks:
                raise ValueError(
                    "Duplicate landmark ID"
                )

            landmarks[landmark.landmark_id] = landmark

        if len(landmarks) != metadata["accepted_count"]:
            raise ValueError(
                "Landmark count mismatch"
            )

        self._landmarks = landmarks
        self._loaded = True

    def get_landmark(
        self,
        landmark_id: str,
    ) -> Landmark:

        if not self._loaded:
            raise RuntimeError(
                "Landmark repository not loaded"
            )

        return self._landmarks[landmark_id]

    def get_all(self) -> tuple[Landmark, ...]:

        if not self._loaded:
            raise RuntimeError(
                "Landmark repository not loaded"
            )

        return tuple(self._landmarks.values())
