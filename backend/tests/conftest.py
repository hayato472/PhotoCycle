import numpy as np
import pytest
import trimesh
import json

from dataclasses import asdict
from src.service.visibility_service import VisibilityService

from pyproj import Transformer

from src.model.building_mesh import (
    BuildingMesh,
    MeshOrigin
)

from src.algorithm.raycasting import (
    RaycastingEngine
)

from src.utils.coordinates import (
    CoordinateConverter
)


@pytest.fixture(scope="session")
def mesh_origin():

    latitude = 35.455
    longitude = 139.635

    transformer = Transformer.from_crs(
        "EPSG:6668",
        "EPSG:6677",
        always_xy=True
    )

    east, north = transformer.transform(
        longitude,
        latitude
    )

    return MeshOrigin(
        latitude=latitude,
        longitude=longitude,
        height=0.0,
        projected_east=east,
        projected_north=north
    )


@pytest.fixture(scope="session")
def coordinate_converter(mesh_origin):

    return CoordinateConverter(
        origin=mesh_origin,
        horizontal_crs="EPSG:6677"
    )


@pytest.fixture(scope="session")
def sample_building_mesh(mesh_origin):

    box = trimesh.creation.box(
        extents=[10.0, 10.0, 20.0]
    )

    box.apply_translation(
        [15.0, 0.0, 10.0]
    )

    vertices = np.asarray(
        box.vertices,
        dtype=np.float64
    )

    faces = np.asarray(
        box.faces,
        dtype=np.int64
    )

    face_count = len(faces)

    return BuildingMesh(

        vertices=vertices,

        faces=faces,

        face_building_indices=np.zeros(
            face_count,
            dtype=np.int32
        ),

        face_lods=np.full(
            face_count,
            2,
            dtype=np.uint8
        ),

        building_ids=np.array(
            ["test-building-001"]
        ),

        building_lods=np.array(
            [2],
            dtype=np.uint8
        ),

        building_mesh_codes=np.array(
            ["53391540"]
        ),

        horizontal_crs="EPSG:6677",

        origin=mesh_origin,

        mesh_codes=("53391540",),

        missing_meshes=("53391552",),

        bounds_min=vertices.min(axis=0),

        bounds_max=vertices.max(axis=0)
    )


@pytest.fixture(scope="session")
def raycasting_engine(sample_building_mesh):

    engine = RaycastingEngine(
        sample_building_mesh
    )

    engine.warmup()

    return engine
@pytest.fixture(scope="session")
def visibility_service(raycasting_engine):

    return VisibilityService(
        raycasting_engine
    )
@pytest.fixture
def sample_mesh_files(
    tmp_path,
    sample_building_mesh
):

    mesh = sample_building_mesh

    mesh_path = tmp_path / "test_mesh.npz"

    report_path = tmp_path / "test_report.json"

    np.savez_compressed(
        mesh_path,
        vertices=mesh.vertices,
        faces=mesh.faces,
        face_building_indices=mesh.face_building_indices,
        face_lods=mesh.face_lods,
        building_ids=mesh.building_ids,
        building_lods=mesh.building_lods,
        building_mesh_codes=mesh.building_mesh_codes
    )

    report = {
        "status": "success",

        "model_type": "regional_hybrid",

        "region": "test",

        "horizontal_crs": mesh.horizontal_crs,

        "coordinate_order": [
            "east",
            "north",
            "up"
        ],

        "coordinate_unit": "metre",

        "origin": asdict(mesh.origin),

        "mesh_codes": list(mesh.mesh_codes),

        "missing_meshes": list(mesh.missing_meshes),

        "statistics": {
            "meshes": len(mesh.mesh_codes),
            "buildings_total": mesh.building_count,
            "lod1_buildings": mesh.lod1_count,
            "lod2_buildings": mesh.lod2_count,
            "vertices": mesh.vertex_count,
            "triangles": mesh.face_count,
            "duplicate_building_ids": 0
        },

        "bounds": {
            "min": mesh.bounds_min.tolist(),
            "max": mesh.bounds_max.tolist(),
            "extent": (
                mesh.bounds_max - mesh.bounds_min
            ).tolist()
        },

        "array_memory_bytes": mesh.array_memory_bytes,

        "npz_size_bytes": mesh_path.stat().st_size,

        "elapsed_seconds": 0.0
    }

    report_path.write_text(
        json.dumps(
            report,
            indent=2
        ),
        encoding="utf-8"
    )

    return mesh_path, report_path