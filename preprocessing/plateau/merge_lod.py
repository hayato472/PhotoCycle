from collections import Counter
import argparse
import json

import numpy as np
import trimesh

from config import (
    DEFAULT_MESH_CODE,
    SOURCE_CRS,
    TARGET_HORIZONTAL_CRS,
    ORIGIN_LATITUDE,
    ORIGIN_LONGITUDE,
    ORIGIN_HEIGHT,
    get_output_path,
    create_output_directories
)

from transform_coordinates import (
    transform_building,
    origin_x,
    origin_y
)

from convert_geometry import triangulate_polygon


def load_json(path):

    with path.open(encoding="utf-8") as f:
        return json.load(f)


def create_building_mesh(building):

    transformed = transform_building(building)

    vertices_list = []
    faces_list = []

    vertex_offset = 0

    for polygon in transformed["polygons"]:

        vertices, faces = triangulate_polygon(
            polygon
        )

        if len(vertices) == 0 or len(faces) == 0:
            raise ValueError("Empty polygon mesh")

        if not np.isfinite(vertices).all():
            raise ValueError("Non-finite vertices")

        if faces.min() < 0 or faces.max() >= len(vertices):
            raise ValueError("Invalid face index")

        vertices_list.append(vertices)

        faces_list.append(
            faces + vertex_offset
        )

        vertex_offset += len(vertices)

    if not vertices_list:
        raise ValueError("Empty building mesh")

    return (
        np.concatenate(vertices_list, axis=0),
        np.concatenate(faces_list, axis=0)
    )


def main():

    parser = argparse.ArgumentParser(
        description="Generate hybrid PLATEAU mesh"
    )

    parser.add_argument(
        "--mesh",
        default=DEFAULT_MESH_CODE
    )

    args = parser.parse_args()
    mesh_code = args.mesh

    create_output_directories()

    lod1_path = get_output_path(
        mesh_code, "lod1.json"
    )

    lod2_path = get_output_path(
        mesh_code, "lod2.json"
    )

    validation_path = get_output_path(
        mesh_code, "lod2_geometry_report.json"
    )

    parts_path = get_output_path(
        mesh_code, "building_parts_report.json"
    )

    npz_path = get_output_path(
        mesh_code, "hybrid_mesh.npz"
    )

    ply_path = get_output_path(
        mesh_code, "hybrid_mesh.ply"
    )

    report_path = get_output_path(
        mesh_code, "hybrid_report.json"
    )

    lod1 = load_json(lod1_path)
    lod2 = load_json(lod2_path)

    validation = load_json(validation_path)
    parts_validation = load_json(parts_path)

    # Validate input mesh codes

    for data in (
        lod1,
        lod2,
        validation,
        parts_validation
    ):

        if data["mesh_code"] != mesh_code:
            raise ValueError("Mesh code mismatch")

    # Validate coordinate systems

    for data in (lod1, lod2):

        source_crs = data.get(
            "source_crs",
            data.get("crs")
        )

        if source_crs != SOURCE_CRS:
            raise ValueError("Unexpected source CRS")

        if data["coordinate_order"] != [
            "latitude", "longitude", "height"
        ]:
            raise ValueError("Unexpected coordinate order")

    # Validate building IDs

    lod1_ids = [
        b["id"] for b in lod1["buildings"]
    ]

    lod2_ids = [
        b["id"] for b in lod2["buildings"]
    ]

    if None in lod1_ids or None in lod2_ids:
        raise ValueError("Missing building ID")

    if len(set(lod1_ids)) != len(lod1_ids):
        raise ValueError("Duplicate LOD1 building IDs")

    if len(set(lod2_ids)) != len(lod2_ids):
        raise ValueError("Duplicate LOD2 building IDs")

    if not set(lod2_ids).issubset(lod1_ids):
        raise ValueError("Unmatched LOD2 building IDs")

    # Prevent silent omission of buildings

    source_building_count = parts_validation[
        "statistics"
    ]["buildings_total"]

    if len(lod1_ids) != source_building_count:

        raise ValueError(
            "LOD1 building coverage mismatch: "
            f"source={source_building_count}, "
            f"parsed={len(lod1_ids)}"
        )

    if lod1.get("errors"):
        raise ValueError("LOD1 parse errors detected")

    lod2_index = {
        b["id"]: b
        for b in lod2["buildings"]
    }

    valid_lod2_ids = set(
        validation["valid_building_ids"]
    )

    invalid_lod2_ids = set(
        validation["invalid_building_ids"]
    )

    unsafe_lod2_ids = set(
        parts_validation["unsafe_lod2_building_ids"]
    )

    if valid_lod2_ids & invalid_lod2_ids:
        raise ValueError("Conflicting LOD2 validation")

    if valid_lod2_ids | invalid_lod2_ids != set(lod2_ids):
        raise ValueError("Incomplete LOD2 validation")

    # Record LOD2 parsing failures

    lod2_parse_failed_ids = {
        error.get("id")
        for error in lod2.get("errors", [])
        if error.get("id") is not None
    }

    eligible_lod2_ids = (
        valid_lod2_ids - unsafe_lod2_ids
    )

    vertices_list = []
    faces_list = []

    face_building_indices = []
    face_lods = []

    building_ids = []
    building_lods = []

    counts = Counter({
        "buildings_total": 0,
        "lod1_buildings": 0,
        "lod2_buildings": 0,
        "lod1_polygons": 0,
        "lod2_polygons": 0,
        "lod1_triangles": 0,
        "lod2_triangles": 0,
        "lod2_unavailable": 0,
        "lod2_parse_fallbacks": 0,
        "lod2_geometry_fallbacks": 0,
        "lod2_parts_fallbacks": 0,
        "lod2_runtime_fallbacks": 0,
        "lod2_fallbacks": 0
    })

    fallback_errors = []

    vertex_offset = 0

    for lod1_building in lod1["buildings"]:

        building_id = lod1_building["id"]

        selected = lod1_building

        # Select LOD

        if building_id in eligible_lod2_ids:

            selected = lod2_index[building_id]

        elif building_id in lod2_parse_failed_ids:

            counts["lod2_parse_fallbacks"] += 1
            counts["lod2_fallbacks"] += 1

            fallback_errors.append({
                "building_id": building_id,
                "reason": "lod2_parse_error"
            })

        elif building_id in invalid_lod2_ids:

            counts["lod2_geometry_fallbacks"] += 1
            counts["lod2_fallbacks"] += 1

            fallback_errors.append({
                "building_id": building_id,
                "reason": "invalid_lod2_geometry"
            })

        elif (
            building_id in unsafe_lod2_ids
            and building_id in lod2_index
        ):

            counts["lod2_parts_fallbacks"] += 1
            counts["lod2_fallbacks"] += 1

            fallback_errors.append({
                "building_id": building_id,
                "reason": "unsafe_building_parts"
            })

        else:

            counts["lod2_unavailable"] += 1

        # Generate building mesh

        try:

            vertices, faces = create_building_mesh(
                selected
            )

        except ValueError as error:

            if selected["lod"] != 2:

                raise ValueError(
                    f"LOD1 mesh failed: {building_id}: {error}"
                ) from error

            fallback_errors.append({
                "building_id": building_id,
                "reason": "lod2_runtime_error",
                "error": str(error)
            })

            counts["lod2_runtime_fallbacks"] += 1
            counts["lod2_fallbacks"] += 1

            selected = lod1_building

            try:

                vertices, faces = create_building_mesh(
                    selected
                )

            except ValueError as fallback_error:

                raise ValueError(
                    f"LOD1 fallback failed: {building_id}: "
                    f"{fallback_error}"
                ) from fallback_error

        lod = selected["lod"]

        building_index = len(building_ids)

        building_ids.append(building_id)
        building_lods.append(lod)

        vertices_list.append(vertices)

        faces_list.append(
            faces + vertex_offset
        )

        face_building_indices.extend(
            [building_index] * len(faces)
        )

        face_lods.extend(
            [lod] * len(faces)
        )

        vertex_offset += len(vertices)

        counts["buildings_total"] += 1
        counts[f"lod{lod}_buildings"] += 1

        counts[f"lod{lod}_polygons"] += len(
            selected["polygons"]
        )

        counts[f"lod{lod}_triangles"] += len(
            faces
        )

    # Support empty meshes

    if vertices_list:

        vertices = np.concatenate(
            vertices_list, axis=0
        )

        faces = np.concatenate(
            faces_list, axis=0
        )

    else:

        vertices = np.empty(
            (0, 3), dtype=np.float64
        )

        faces = np.empty(
            (0, 3), dtype=np.int64
        )

    mesh = trimesh.Trimesh(
        vertices=vertices,
        faces=faces,
        process=False
    )

    if counts["buildings_total"] != source_building_count:
        raise ValueError("Building coverage mismatch")

    # Save NPZ

    np.savez_compressed(
        npz_path,

        vertices=vertices,

        faces=faces,

        face_building_indices=np.asarray(
            face_building_indices,
            dtype=np.int32
        ),

        face_lods=np.asarray(
            face_lods,
            dtype=np.uint8
        ),

        building_ids=np.asarray(
            building_ids,
            dtype=str
        ),

        building_lods=np.asarray(
            building_lods,
            dtype=np.uint8
        )
    )

    # Save PLY

    if len(faces) > 0:
        mesh.export(ply_path)

    elif ply_path.exists():
        ply_path.unlink()

    # Save report

    report = {
        "mesh_code": mesh_code,
        "model_type": "hybrid",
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

        "statistics": dict(counts),

        "vertices": len(vertices),

        "triangles": len(faces),

        "bounds": (
            mesh.bounds.tolist()
            if len(faces) > 0
            else None
        ),

        "surface_area": (
            float(mesh.area)
            if len(faces) > 0
            else 0.0
        ),

        "fallback_errors": fallback_errors
    }

    with report_path.open(
        "w", encoding="utf-8"
    ) as f:

        json.dump(
            report,
            f,
            ensure_ascii=False,
            indent=2
        )

    print("=== Hybrid mesh generation ===")
    print("Mesh:", mesh_code)

    for key, value in counts.items():
        print(f"{key}: {value}")

    print("\n=== Mesh statistics ===")

    print("Vertices:", len(vertices))
    print("Triangles:", len(faces))
    print("Bounds:", report["bounds"])
    print("Surface area (m2):", report["surface_area"])

    print("\n=== Fallback errors ===")

    for error in fallback_errors[:10]:
        print(error)

    print("\nNPZ:", npz_path)

    if len(faces) > 0:
        print("PLY:", ply_path)

    print("Report:", report_path)


if __name__ == "__main__":
    main()