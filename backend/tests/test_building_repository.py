import json

import numpy as np
import pytest

from src.repository.building_repository import (
    BuildingRepository
)

from src.model.building_mesh import BuildingMesh


def update_report(report_path, updates):

    report = json.loads(
        report_path.read_text(
            encoding="utf-8"
        )
    )

    report.update(updates)

    report_path.write_text(
        json.dumps(report),
        encoding="utf-8"
    )


def read_arrays(mesh_path):

    with np.load(
        mesh_path,
        allow_pickle=False
    ) as data:

        return {
            name: data[name].copy()
            for name in data.files
        }


def test_load_valid_mesh(sample_mesh_files):

    mesh_path, report_path = sample_mesh_files

    repository = BuildingRepository(
        mesh_path,
        report_path
    )

    mesh = repository.load()

    assert isinstance(mesh, BuildingMesh)

    assert mesh.building_count == 1

    assert mesh.vertex_count == 8

    assert mesh.face_count == 12

    assert mesh.lod1_count == 0

    assert mesh.lod2_count == 1

    assert mesh.horizontal_crs == "EPSG:6677"

    assert mesh.mesh_codes == ("53391540",)

    assert mesh.missing_meshes == ("53391552",)

    assert mesh.get_face_building_id(0) == (
        "test-building-001"
    )

    assert mesh.get_face_lod(0) == 2


def test_loaded_coordinates(
    sample_mesh_files,
    sample_building_mesh
):

    mesh_path, report_path = sample_mesh_files

    mesh = BuildingRepository(
        mesh_path,
        report_path
    ).load()

    np.testing.assert_array_equal(
        mesh.vertices,
        sample_building_mesh.vertices
    )

    np.testing.assert_array_equal(
        mesh.faces,
        sample_building_mesh.faces
    )

    np.testing.assert_array_equal(
        mesh.bounds_min,
        [10.0, -5.0, 0.0]
    )

    np.testing.assert_array_equal(
        mesh.bounds_max,
        [20.0, 5.0, 20.0]
    )


def test_loaded_arrays_are_read_only(
    sample_mesh_files
):

    mesh_path, report_path = sample_mesh_files

    mesh = BuildingRepository(
        mesh_path,
        report_path
    ).load()

    arrays = [
        mesh.vertices,
        mesh.faces,
        mesh.face_building_indices,
        mesh.face_lods,
        mesh.building_ids,
        mesh.building_lods,
        mesh.building_mesh_codes,
        mesh.bounds_min,
        mesh.bounds_max
    ]

    for array in arrays:

        assert not array.flags.writeable

    with pytest.raises(ValueError):

        mesh.vertices[0, 0] = 999.0


def test_missing_mesh_file(sample_mesh_files):

    mesh_path, report_path = sample_mesh_files

    mesh_path.unlink()

    with pytest.raises(FileNotFoundError):

        BuildingRepository(
            mesh_path,
            report_path
        ).load()


def test_missing_report_file(sample_mesh_files):

    mesh_path, report_path = sample_mesh_files

    report_path.unlink()

    with pytest.raises(FileNotFoundError):

        BuildingRepository(
            mesh_path,
            report_path
        ).load()


@pytest.mark.parametrize(
    "field,value",
    [
        ("status", "failed"),
        ("model_type", "unknown"),
        ("horizontal_crs", "EPSG:4326"),
        ("coordinate_unit", "degree"),
        (
            "coordinate_order",
            ["north", "east", "up"]
        )
    ]
)
def test_invalid_report(
    sample_mesh_files,
    field,
    value
):

    mesh_path, report_path = sample_mesh_files

    update_report(
        report_path,
        {field: value}
    )

    with pytest.raises(ValueError):

        BuildingRepository(
            mesh_path,
            report_path
        ).load()


@pytest.mark.parametrize(
    "array_name",
    [
        "vertices",
        "faces",
        "face_building_indices",
        "face_lods",
        "building_ids",
        "building_lods",
        "building_mesh_codes"
    ]
)
def test_missing_required_array(
    sample_mesh_files,
    array_name
):

    mesh_path, report_path = sample_mesh_files

    arrays = read_arrays(mesh_path)

    del arrays[array_name]

    np.savez_compressed(
        mesh_path,
        **arrays
    )

    with pytest.raises(ValueError):

        BuildingRepository(
            mesh_path,
            report_path
        ).load()


def test_invalid_vertex_shape(sample_mesh_files):

    mesh_path, report_path = sample_mesh_files

    arrays = read_arrays(mesh_path)

    arrays["vertices"] = arrays["vertices"][:, :2]

    np.savez_compressed(
        mesh_path,
        **arrays
    )

    with pytest.raises(ValueError):

        BuildingRepository(
            mesh_path,
            report_path
        ).load()


def test_nonfinite_vertex(sample_mesh_files):

    mesh_path, report_path = sample_mesh_files

    arrays = read_arrays(mesh_path)

    arrays["vertices"][0, 0] = np.nan

    np.savez_compressed(
        mesh_path,
        **arrays
    )

    with pytest.raises(ValueError):

        BuildingRepository(
            mesh_path,
            report_path
        ).load()


@pytest.mark.parametrize(
    "index",
    [-1, 999]
)
def test_invalid_face_index(
    sample_mesh_files,
    index
):

    mesh_path, report_path = sample_mesh_files

    arrays = read_arrays(mesh_path)

    arrays["faces"][0, 0] = index

    np.savez_compressed(
        mesh_path,
        **arrays
    )

    with pytest.raises(ValueError):

        BuildingRepository(
            mesh_path,
            report_path
        ).load()


def test_invalid_building_index(sample_mesh_files):

    mesh_path, report_path = sample_mesh_files

    arrays = read_arrays(mesh_path)

    arrays["face_building_indices"][0] = 99

    np.savez_compressed(
        mesh_path,
        **arrays
    )

    with pytest.raises(ValueError):

        BuildingRepository(
            mesh_path,
            report_path
        ).load()


def test_invalid_lod(sample_mesh_files):

    mesh_path, report_path = sample_mesh_files

    arrays = read_arrays(mesh_path)

    arrays["face_lods"][0] = 3

    np.savez_compressed(
        mesh_path,
        **arrays
    )

    with pytest.raises(ValueError):

        BuildingRepository(
            mesh_path,
            report_path
        ).load()


def test_inconsistent_lod(sample_mesh_files):

    mesh_path, report_path = sample_mesh_files

    arrays = read_arrays(mesh_path)

    arrays["face_lods"][0] = 1

    np.savez_compressed(
        mesh_path,
        **arrays
    )

    with pytest.raises(ValueError):

        BuildingRepository(
            mesh_path,
            report_path
        ).load()


def test_invalid_building_mesh_code(
    sample_mesh_files
):

    mesh_path, report_path = sample_mesh_files

    arrays = read_arrays(mesh_path)

    arrays["building_mesh_codes"][0] = "99999999"

    np.savez_compressed(
        mesh_path,
        **arrays
    )

    with pytest.raises(ValueError):

        BuildingRepository(
            mesh_path,
            report_path
        ).load()


def test_inconsistent_statistics(sample_mesh_files):

    mesh_path, report_path = sample_mesh_files

    report = json.loads(
        report_path.read_text(
            encoding="utf-8"
        )
    )

    report["statistics"]["buildings_total"] = 999

    report_path.write_text(
        json.dumps(report),
        encoding="utf-8"
    )

    with pytest.raises(ValueError):

        BuildingRepository(
            mesh_path,
            report_path
        ).load()


def test_inconsistent_bounds(sample_mesh_files):

    mesh_path, report_path = sample_mesh_files

    report = json.loads(
        report_path.read_text(
            encoding="utf-8"
        )
    )

    report["bounds"]["max"][0] = 999.0

    report_path.write_text(
        json.dumps(report),
        encoding="utf-8"
    )

    with pytest.raises(ValueError):

        BuildingRepository(
            mesh_path,
            report_path
        ).load()