import json
import time

import numpy as np

from config import (
    PROCESSED_DIR,
    TARGET_HORIZONTAL_CRS,
    ORIGIN_LATITUDE,
    ORIGIN_LONGITUDE,
    ORIGIN_HEIGHT,
    get_available_mesh_codes,
    get_missing_mesh_codes,
    get_output_path,
    create_output_directories
)

from transform_coordinates import origin_x, origin_y

from validate_all_meshes import (
    validate_mesh,
    require
)


def load_json(path):

    with path.open(encoding="utf-8") as f:
        return json.load(f)


def main():

    start = time.perf_counter()

    create_output_directories()

    validation_path = (
        PROCESSED_DIR
        / "region_validation_report.json"
    )

    output_path = (
        PROCESSED_DIR
        / "yokohama_hybrid_mesh.npz"
    )

    report_path = (
        PROCESSED_DIR
        / "yokohama_hybrid_report.json"
    )

    validation = load_json(validation_path)

    require(
        validation["status"] == "success",
        "Region validation was not successful"
    )

    require(
        validation["duplicate_building_ids"] == 0,
        "Duplicate building IDs detected"
    )

    mesh_codes = validation["available_meshes"]

    require(
        mesh_codes == get_available_mesh_codes(),
        "Available mesh inventory changed"
    )

    require(
        validation["missing_meshes"]
        == get_missing_mesh_codes(),
        "Missing mesh inventory changed"
    )

    stats = validation["statistics"]

    total_vertices = stats["vertices"]
    total_faces = stats["triangles"]
    total_buildings = stats["buildings"]

    print("=== Region mesh integration ===")
    print("Meshes:", len(mesh_codes))
    print("Buildings:", total_buildings)
    print("Vertices:", total_vertices)
    print("Triangles:", total_faces)

    # Determine the required building ID length

    max_id_length = 1

    for mesh_code in mesh_codes:

        path = get_output_path(
            mesh_code, "hybrid_mesh.npz"
        )

        with np.load(
            path, allow_pickle=False
        ) as data:

            ids = data["building_ids"]

            if len(ids):

                max_id_length = max(
                    max_id_length,
                    max(len(bid) for bid in ids)
                )

    # Preallocate regional arrays

    vertices = np.empty(
        (total_vertices, 3),
        dtype=np.float64
    )

    faces = np.empty(
        (total_faces, 3),
        dtype=np.int64
    )

    face_building_indices = np.empty(
        total_faces,
        dtype=np.int32
    )

    face_lods = np.empty(
        total_faces,
        dtype=np.uint8
    )

    building_ids = np.empty(
        total_buildings,
        dtype=f"U{max_id_length}"
    )

    building_lods = np.empty(
        total_buildings,
        dtype=np.uint8
    )

    building_mesh_codes = np.empty(
        total_buildings,
        dtype="U8"
    )

    vertex_offset = 0
    face_offset = 0
    building_offset = 0

    mesh_records = []

    # Integrate individual meshes

    for index, mesh_code in enumerate(
        mesh_codes, start=1
    ):

        print(
            f"[{index}/{len(mesh_codes)}] "
            f"Integrating {mesh_code}",
            flush=True
        )

        result, _ = validate_mesh(mesh_code)

        path = get_output_path(
            mesh_code, "hybrid_mesh.npz"
        )

        with np.load(
            path, allow_pickle=False
        ) as data:

            local_vertices = data["vertices"]
            local_faces = data["faces"]

            local_building_ids = data[
                "building_ids"
            ]

            vertex_count = len(local_vertices)
            face_count = len(local_faces)
            building_count = len(local_building_ids)

            vertex_end = vertex_offset + vertex_count
            face_end = face_offset + face_count
            building_end = building_offset + building_count

            require(
                vertex_end <= total_vertices,
                "Vertex allocation overflow"
            )

            require(
                face_end <= total_faces,
                "Face allocation overflow"
            )

            require(
                building_end <= total_buildings,
                "Building allocation overflow"
            )

            require(
                all(
                    len(bid) <= max_id_length
                    for bid in local_building_ids
                ),
                "Building ID length changed"
            )

            # Copy coordinates without translation

            vertices[
                vertex_offset:vertex_end
            ] = local_vertices

            # Adjust vertex indices

            faces[
                face_offset:face_end
            ] = local_faces + vertex_offset

            # Adjust building indices

            face_building_indices[
                face_offset:face_end
            ] = (
                data["face_building_indices"]
                + building_offset
            )

            face_lods[
                face_offset:face_end
            ] = data["face_lods"]

            building_ids[
                building_offset:building_end
            ] = local_building_ids

            building_lods[
                building_offset:building_end
            ] = data["building_lods"]

            building_mesh_codes[
                building_offset:building_end
            ] = mesh_code

            mesh_records.append({
                "mesh_code": mesh_code,
                "vertices": vertex_count,
                "triangles": face_count,
                "buildings": building_count,
                "vertex_offset": vertex_offset,
                "face_offset": face_offset,
                "building_offset": building_offset
            })

            vertex_offset = vertex_end
            face_offset = face_end
            building_offset = building_end

    # Validate integrated array lengths

    require(
        vertex_offset == total_vertices,
        "Integrated vertex count mismatch"
    )

    require(
        face_offset == total_faces,
        "Integrated face count mismatch"
    )

    require(
        building_offset == total_buildings,
        "Integrated building count mismatch"
    )

    require(
        total_vertices > 0
        and total_faces > 0
        and total_buildings > 0,
        "Empty regional mesh"
    )

    # Validate integrated geometry

    require(
        np.isfinite(vertices).all(),
        "Non-finite regional vertices"
    )

    require(
        faces.min() >= 0,
        "Negative regional face index"
    )

    require(
        faces.max() < total_vertices,
        "Regional face index out of range"
    )

    require(
        face_building_indices.min() >= 0,
        "Negative regional building index"
    )

    require(
        face_building_indices.max()
        < total_buildings,
        "Regional building index out of range"
    )

    require(
        len(set(building_ids.tolist()))
        == total_buildings,
        "Duplicate regional building IDs"
    )

    require(
        np.array_equal(
            face_lods,
            building_lods[face_building_indices]
        ),
        "Regional LOD mismatch"
    )

    face_counts = np.bincount(
        face_building_indices,
        minlength=total_buildings
    )

    require(
        np.all(face_counts > 0),
        "Regional building without faces"
    )

    lod1_count = int(
        np.count_nonzero(building_lods == 1)
    )

    lod2_count = int(
        np.count_nonzero(building_lods == 2)
    )

    require(
        lod1_count == stats["lod1_buildings"],
        "Regional LOD1 count mismatch"
    )

    require(
        lod2_count == stats["lod2_buildings"],
        "Regional LOD2 count mismatch"
    )

    # Validate regional bounds

    minimum = vertices.min(axis=0)
    maximum = vertices.max(axis=0)

    expected_bounds = validation["region_bounds"]

    require(
        np.allclose(
            minimum,
            expected_bounds["min"],
            rtol=0,
            atol=1e-6
        ),
        "Regional minimum bounds mismatch"
    )

    require(
        np.allclose(
            maximum,
            expected_bounds["max"],
            rtol=0,
            atol=1e-6
        ),
        "Regional maximum bounds mismatch"
    )

    # Save regional NPZ

    print("\nSaving regional NPZ...", flush=True)

    temporary_path = output_path.with_name(
        output_path.stem + ".tmp.npz"
    )

    np.savez_compressed(
        temporary_path,

        vertices=vertices,

        faces=faces,

        face_building_indices=face_building_indices,

        face_lods=face_lods,

        building_ids=building_ids,

        building_lods=building_lods,

        building_mesh_codes=building_mesh_codes
    )

    temporary_path.replace(output_path)

    arrays = (
        vertices,
        faces,
        face_building_indices,
        face_lods,
        building_ids,
        building_lods,
        building_mesh_codes
    )

    array_memory_bytes = sum(
        array.nbytes for array in arrays
    )

    elapsed = time.perf_counter() - start

    # Save regional report

    report = {
        "status": "success",
        "model_type": "regional_hybrid",
        "region": "yokohama",
        "horizontal_crs": TARGET_HORIZONTAL_CRS,
        "coordinate_order": ["east", "north", "up"],
        "coordinate_unit": "metre",

        "origin": {
            "latitude": ORIGIN_LATITUDE,
            "longitude": ORIGIN_LONGITUDE,
            "height": ORIGIN_HEIGHT,
            "projected_east": origin_x,
            "projected_north": origin_y
        },

        "mesh_codes": mesh_codes,

        "missing_meshes": validation["missing_meshes"],

        "statistics": {
            "meshes": len(mesh_codes),
            "buildings_total": total_buildings,
            "lod1_buildings": lod1_count,
            "lod2_buildings": lod2_count,
            "vertices": total_vertices,
            "triangles": total_faces,
            "duplicate_building_ids": 0
        },

        "bounds": {
            "min": minimum.tolist(),
            "max": maximum.tolist(),
            "extent": (maximum - minimum).tolist()
        },

        "array_memory_bytes": array_memory_bytes,

        "npz_size_bytes": output_path.stat().st_size,

        "elapsed_seconds": round(elapsed, 3),

        "mesh_records": mesh_records
    }

    temporary_report = report_path.with_suffix(
        ".json.tmp"
    )

    with temporary_report.open(
        "w", encoding="utf-8"
    ) as f:

        json.dump(
            report,
            f,
            ensure_ascii=False,
            indent=2
        )

    temporary_report.replace(report_path)

    print("\n=== Regional mesh statistics ===")

    for key, value in report["statistics"].items():
        print(f"{key}: {value}")

    print("\n=== Regional bounds ===")
    print("Minimum:", minimum)
    print("Maximum:", maximum)
    print("Extent:", maximum - minimum)

    print("\n=== Memory and storage ===")

    print(
        "Array memory (MiB):",
        round(array_memory_bytes / 1024**2, 2)
    )

    print(
        "NPZ size (MiB):",
        round(output_path.stat().st_size / 1024**2, 2)
    )

    print(
        "Elapsed seconds:",
        round(elapsed, 3)
    )

    print("\nNPZ:", output_path)
    print("Report:", report_path)

    print("\nResult: PASS")


if __name__ == "__main__":
    main()