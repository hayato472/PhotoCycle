from collections import Counter
import argparse
import json

import numpy as np

from config import (
    DEFAULT_MESH_CODE,
    get_output_path,
    create_output_directories
)

from transform_coordinates import transform_building
from convert_geometry import triangulate_polygon


def main():

    parser = argparse.ArgumentParser(
        description="Validate LOD2 geometry"
    )

    parser.add_argument(
        "--mesh",
        default=DEFAULT_MESH_CODE
    )

    args = parser.parse_args()
    mesh_code = args.mesh

    create_output_directories()

    input_path = get_output_path(
        mesh_code,
        "lod2.json"
    )

    lod1_path = get_output_path(
        mesh_code,
        "lod1.json"
    )

    report_path = get_output_path(
        mesh_code,
        "lod2_geometry_report.json"
    )

    with input_path.open(encoding="utf-8") as f:
        data = json.load(f)

    with lod1_path.open(encoding="utf-8") as f:
        lod1_data = json.load(f)

    if data["mesh_code"] != mesh_code:
        raise ValueError("LOD2 mesh code mismatch")

    if lod1_data["mesh_code"] != mesh_code:
        raise ValueError("LOD1 mesh code mismatch")

    total_buildings = len(lod1_data["buildings"])

    lod1_ids = {
        building["id"]
        for building in lod1_data["buildings"]
    }

    lod2_ids = [
        building["id"]
        for building in data["buildings"]
    ]

    if len(lod1_ids) != total_buildings:
        raise ValueError("Duplicate LOD1 building IDs")

    if len(set(lod2_ids)) != len(lod2_ids):
        raise ValueError("Duplicate LOD2 building IDs")

    if None in lod1_ids or None in lod2_ids:
        raise ValueError("Missing building ID")

    if not set(lod2_ids).issubset(lod1_ids):
        raise ValueError("Unmatched LOD2 building IDs")

    counts = Counter({
        "buildings_total": 0,
        "buildings_success": 0,
        "buildings_failed": 0,
        "polygons_total": 0,
        "polygons_success": 0,
        "polygons_failed": 0
    })

    errors = []
    valid_ids = []
    invalid_ids = []

    total_vertices = 0
    total_triangles = 0

    for building in data["buildings"]:

        counts["buildings_total"] += 1

        building_id = building["id"]
        building_failed = False

        counts["polygons_total"] += len(
            building["polygons"]
        )

        try:

            if not building["polygons"]:
                raise ValueError("Empty building geometry")

            transformed = transform_building(building)

        except Exception as error:

            invalid_ids.append(building_id)

            counts["buildings_failed"] += 1

            counts["polygons_failed"] += len(
                building["polygons"]
            )

            errors.append({
                "building_id": building_id,
                "stage": "coordinate_transformation",
                "error": str(error)
            })

            continue

        building_vertices = 0
        building_triangles = 0

        for index, polygon in enumerate(
            transformed["polygons"]
        ):

            try:

                vertices, faces = triangulate_polygon(
                    polygon
                )

                if len(vertices) == 0 or len(faces) == 0:
                    raise ValueError("Empty mesh")

                if not np.isfinite(vertices).all():
                    raise ValueError("Non-finite vertices")

                if faces.min() < 0:
                    raise ValueError("Negative face index")

                if faces.max() >= len(vertices):
                    raise ValueError("Invalid face index")

                counts["polygons_success"] += 1

                building_vertices += len(vertices)
                building_triangles += len(faces)

            except Exception as error:

                building_failed = True

                counts["polygons_failed"] += 1

                errors.append({
                    "building_id": building_id,
                    "polygon_index": index,
                    "stage": "triangulation",
                    "error": str(error)
                })

        if building_failed:

            counts["buildings_failed"] += 1
            invalid_ids.append(building_id)

        else:

            counts["buildings_success"] += 1
            valid_ids.append(building_id)

            total_vertices += building_vertices
            total_triangles += building_triangles

    report = {
        "mesh_code": mesh_code,
        "lod": 2,
        "statistics": dict(counts),
        "valid_building_ids": valid_ids,
        "invalid_building_ids": invalid_ids,
        "vertices": total_vertices,
        "triangles": total_triangles,
        "errors": errors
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

    print("=== LOD2 geometry validation ===")
    print("Mesh:", mesh_code)

    for key, value in counts.items():
        print(f"{key}: {value}")

    print("\n=== Valid LOD2 mesh statistics ===")
    print("Vertices:", total_vertices)
    print("Triangles:", total_triangles)

    print("\n=== Error types ===")

    error_types = Counter(
        error["error"]
        for error in errors
    )

    for error, count in error_types.most_common(10):
        print(f"{error}: {count}")

    print("\n=== Errors (first 10) ===")

    for error in errors[:10]:
        print(error)

    print("\n=== Hybrid model candidates ===")

    print("LOD2 buildings:", len(valid_ids))
    print("LOD1 buildings:", total_buildings - len(valid_ids))
    print("Total buildings:", total_buildings)

    print("\nReport:", report_path)


if __name__ == "__main__":
    main()