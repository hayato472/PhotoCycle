from pathlib import Path
from collections import Counter
import json

import numpy as np
import mapbox_earcut as earcut
import trimesh
from shapely.geometry import Polygon


ROOT_DIR = Path(__file__).resolve().parents[2]

DATA_DIR = ROOT_DIR / "data/processed/buildings"

MESH_CODE = "53391540"

INPUT_PATH = DATA_DIR / f"{MESH_CODE}_lod1_local.json"

OUTPUT_PATH = DATA_DIR / f"{MESH_CODE}_lod1_mesh.npz"

PLY_PATH = DATA_DIR / f"{MESH_CODE}_lod1_mesh.ply"

REPORT_PATH = DATA_DIR / f"{MESH_CODE}_mesh_report.json"


def prepare_ring(ring):

    points = np.asarray(ring, dtype=np.float64)

    if len(points) > 1 and np.allclose(
        points[0], points[-1],
        atol=1e-8, rtol=0
    ):
        points = points[:-1]

    if len(points) < 3:
        raise ValueError("Too few vertices")

    return points


def triangulate_polygon(polygon):

    exterior = prepare_ring(
        polygon["exterior"]
    )

    interiors = [
        prepare_ring(ring)
        for ring in polygon["interiors"]
    ]

    rings = [exterior, *interiors]

    vertices = np.concatenate(rings, axis=0)

    # Calculate the polygon normal.
    centered = exterior - exterior[0]

    normal = np.sum(
        np.cross(
            centered,
            np.roll(centered, -1, axis=0)
        ),
        axis=0
    )

    normal_length = np.linalg.norm(normal)

    if normal_length < 1e-10:
        raise ValueError("Degenerate polygon")

    normal /= normal_length

    # Check whether the polygon is planar.
    relative = vertices - exterior[0]

    deviation = np.abs(relative @ normal).max()

    if deviation > 0.05:
        raise ValueError("Non-planar polygon")

    # Create a local 2D basis on the polygon.
    axis = np.eye(3)[
        np.argmin(np.abs(normal))
    ]

    u = np.cross(axis, normal)
    u /= np.linalg.norm(u)

    v = np.cross(normal, u)

    projected = np.column_stack([
        relative @ u,
        relative @ v
    ])

    ring_ends = np.cumsum(
        [len(ring) for ring in rings],
        dtype=np.uint32
    )

    # Validate the projected polygon.
    projected_rings = np.split(
        projected, ring_ends[:-1]
    )

    shape = Polygon(
        projected_rings[0],
        projected_rings[1:]
    )

    if not shape.is_valid or shape.area <= 1e-10:
        raise ValueError("Invalid polygon")

    # Triangulate with Earcut.
    indices = earcut.triangulate_float64(
        projected,
        ring_ends
    )

    if len(indices) == 0:
        raise ValueError("Triangulation failed")

    faces = indices.reshape(-1, 3).astype(
        np.int64
    )

    # Remove degenerate triangles.
    triangles = vertices[faces]

    cross = np.cross(
        triangles[:, 1] - triangles[:, 0],
        triangles[:, 2] - triangles[:, 0]
    )

    valid = np.linalg.norm(
        cross, axis=1
    ) > 1e-10

    faces = faces[valid]
    cross = cross[valid]

    if len(faces) == 0:
        raise ValueError("No valid triangles")

    # Match triangle orientation to polygon normal.
    reverse = (cross @ normal) < 0

    faces[reverse] = faces[reverse][:, [0, 2, 1]]

    # Check triangulated area.
    triangles_2d = projected[faces]

    a = triangles_2d[:, 1] - triangles_2d[:, 0]
    b = triangles_2d[:, 2] - triangles_2d[:, 0]

    area = 0.5 * np.abs(
        a[:, 0] * b[:, 1] - a[:, 1] * b[:, 0]
    ).sum()

    if not np.isclose(
        area, shape.area,
        rtol=1e-6, atol=1e-8
    ):
        raise ValueError("Triangle area mismatch")

    return vertices, faces


def main():

    with INPUT_PATH.open(encoding="utf-8") as f:
        data = json.load(f)

    all_vertices = []
    all_faces = []
    face_building_indices = []

    building_ids = []
    errors = []
    counts = Counter()

    vertex_offset = 0

    for building_index, building in enumerate(
        data["buildings"]
    ):

        building_ids.append(building["id"])

        counts["buildings_total"] += 1

        success = 0
        failed = 0

        for polygon_index, polygon in enumerate(
            building["polygons"]
        ):

            counts["polygons_total"] += 1

            try:
                vertices, faces = triangulate_polygon(
                    polygon
                )

                all_vertices.append(vertices)

                all_faces.append(
                    faces + vertex_offset
                )

                face_building_indices.extend(
                    [building_index] * len(faces)
                )

                vertex_offset += len(vertices)

                counts["polygons_success"] += 1

                success += 1

            except ValueError as error:

                counts["polygons_failed"] += 1

                failed += 1

                errors.append({
                    "building_id": building["id"],
                    "polygon_index": polygon_index,
                    "error": str(error)
                })

        if success > 0:
            counts["buildings_with_mesh"] += 1

        if failed > 0:
            counts["buildings_incomplete"] += 1

        if success == 0:
            counts["buildings_without_mesh"] += 1

    if not all_vertices:
        raise RuntimeError("No mesh generated")

    vertices = np.concatenate(all_vertices)

    faces = np.concatenate(all_faces)

    mesh = trimesh.Trimesh(
        vertices=vertices,
        faces=faces,
        process=False
    )

    # Save numerical mesh data.
    np.savez_compressed(
        OUTPUT_PATH,
        vertices=vertices,
        faces=faces,
        face_building_indices=np.asarray(
            face_building_indices,
            dtype=np.int32
        ),
        building_ids=np.asarray(
            building_ids,
            dtype=str
        )
    )

    # Save a model for visualization.
    mesh.export(PLY_PATH)

    report = {
        "mesh_code": MESH_CODE,
        "lod": 1,
        "origin": data["origin"],
        "horizontal_crs": data["horizontal_crs"],
        "coordinate_order": data["coordinate_order"],
        "statistics": dict(counts),
        "vertices": len(mesh.vertices),
        "triangles": len(mesh.faces),
        "bounds": mesh.bounds.tolist(),
        "surface_area": float(mesh.area),
        "errors": errors
    }

    with REPORT_PATH.open(
        "w", encoding="utf-8"
    ) as f:
        json.dump(
            report, f,
            ensure_ascii=False,
            indent=2
        )

    print("=== Mesh conversion ===")

    for key, value in counts.items():
        print(f"{key}: {value}")

    print("\n=== Mesh statistics ===")
    print("Vertices:", len(mesh.vertices))
    print("Triangles:", len(mesh.faces))
    print("Bounds:", mesh.bounds)
    print("Surface area (m2):", mesh.area)

    print("\n=== Errors (first 10) ===")

    for error in errors[:10]:
        print(error)

    print("\nNPZ:", OUTPUT_PATH)
    print("PLY:", PLY_PATH)
    print("Report:", REPORT_PATH)


if __name__ == "__main__":
    main()