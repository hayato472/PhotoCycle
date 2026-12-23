import json
import resource
import time

import numpy as np
import trimesh

from trimesh.ray.ray_pyembree import RayMeshIntersector
from config import PROCESSED_DIR


NPZ_PATH = PROCESSED_DIR / "yokohama_hybrid_mesh.npz"

REPORT_PATH = PROCESSED_DIR / "region_raycast_report.json"

LANDMARK_ID = "bldg_69a627f6-25ba-4713-9051-02756aad1fcc"


def require(condition, message):
    if not condition:
        raise ValueError(message)


def peak_memory_mib():
    return resource.getrusage(
        resource.RUSAGE_SELF
    ).ru_maxrss / 1024


def normalize(vector):
    vector = np.asarray(vector, dtype=np.float64)
    return vector / np.linalg.norm(vector)


def benchmark(intersector, origins, directions, repeats=5):

    times = []
    expected_hits = None

    for _ in range(repeats):

        start = time.perf_counter()

        hits = intersector.intersects_any(
            origins,
            directions
        )

        times.append(time.perf_counter() - start)

        if expected_hits is None:
            expected_hits = hits.copy()
        else:
            require(
                np.array_equal(hits, expected_hits),
                "Inconsistent raycast results"
            )

    median = float(np.median(times))

    return {
        "rays": len(origins),
        "hits": int(np.count_nonzero(expected_hits)),
        "repeats": repeats,
        "median_ms": median * 1000,
        "rays_per_second": len(origins) / median
    }


def main():

    total_start = time.perf_counter()

    print("=== Regional raycasting test ===", flush=True)

    # Load regional mesh

    load_start = time.perf_counter()

    with np.load(NPZ_PATH, allow_pickle=False) as data:

        vertices = data["vertices"]
        faces = data["faces"]

        face_building_indices = data[
            "face_building_indices"
        ]

        face_lods = data["face_lods"]
        building_ids = data["building_ids"]
        building_lods = data["building_lods"]

        building_mesh_codes = data[
            "building_mesh_codes"
        ]

    load_ms = (time.perf_counter() - load_start) * 1000

    print("Buildings:", len(building_ids))
    print("Vertices:", len(vertices))
    print("Triangles:", len(faces))
    print("NPZ loading (ms):", load_ms)

    # Validate metadata

    require(
        np.isfinite(vertices).all(),
        "Non-finite vertices"
    )

    require(
        faces.min() >= 0
        and faces.max() < len(vertices),
        "Invalid face indices"
    )

    require(
        len(face_building_indices)
        == len(face_lods)
        == len(faces),
        "Invalid face metadata"
    )

    require(
        len(building_ids)
        == len(building_lods)
        == len(building_mesh_codes),
        "Invalid building metadata"
    )

    require(
        face_building_indices.min() >= 0
        and face_building_indices.max()
        < len(building_ids),
        "Invalid building indices"
    )

    require(
        len(set(building_ids.tolist()))
        == len(building_ids),
        "Duplicate building IDs"
    )

    require(
        np.array_equal(
            face_lods,
            building_lods[face_building_indices]
        ),
        "LOD mismatch"
    )

    print("Metadata validation: PASS")

    # Create Trimesh and Embree intersector

    setup_start = time.perf_counter()

    mesh = trimesh.Trimesh(
        vertices=vertices,
        faces=faces,
        process=False
    )

    intersector = RayMeshIntersector(mesh)

    setup_ms = (
        time.perf_counter() - setup_start
    ) * 1000

    print("Mesh setup (ms):", setup_ms)

    # Find Landmark Tower

    landmark_indices = np.flatnonzero(
        building_ids == LANDMARK_ID
    )

    require(
        len(landmark_indices) == 1,
        "Landmark Tower not found"
    )

    landmark_index = int(landmark_indices[0])

    require(
        building_lods[landmark_index] == 2,
        "Unexpected Landmark Tower LOD"
    )

    landmark_faces = faces[
        face_building_indices == landmark_index
    ]

    landmark_triangles = vertices[landmark_faces]

    normals = np.cross(
        landmark_triangles[:, 1]
        - landmark_triangles[:, 0],

        landmark_triangles[:, 2]
        - landmark_triangles[:, 0]
    )

    candidates = np.flatnonzero(
        np.abs(normals[:, 2]) > 1e-8
    )

    require(
        len(candidates) > 0,
        "No roof candidates"
    )

    centers = landmark_triangles.mean(axis=1)

    selected = candidates[
        np.argmax(centers[candidates, 2])
    ]

    target = centers[selected]

    bounds_min = vertices.min(axis=0)
    bounds_max = vertices.max(axis=0)

    # Vertical ray

    vertical_origin = np.array([
        target[0],
        target[1],
        bounds_max[2] + 100
    ])

    vertical_direction = np.array([
        0.0, 0.0, -1.0
    ])

    first_start = time.perf_counter()

    locations, _, triangle_indices = (
        intersector.intersects_location(
            vertical_origin.reshape(1, 3),
            vertical_direction.reshape(1, 3),
            multiple_hits=False
        )
    )

    first_query_ms = (
        time.perf_counter() - first_start
    ) * 1000

    require(
        len(locations) == 1,
        "Vertical ray missed"
    )

    hit_building = int(
        face_building_indices[triangle_indices[0]]
    )

    require(
        building_ids[hit_building] == LANDMARK_ID,
        "Unexpected vertical ray hit"
    )

    vertical_distance = float(
        np.linalg.norm(
            locations[0] - vertical_origin
        )
    )

    print("\n=== Vertical ray ===")
    print("Origin:", vertical_origin)
    print("Hit:", locations[0])
    print("Building:", building_ids[hit_building])
    print("Distance (m):", vertical_distance)
    print("First query (ms):", first_query_ms)
    print("Vertical ray: PASS")

    # Oblique ray

    oblique_origin = target + np.array([
        20.0, -20.0, 100.0
    ])

    oblique_direction = normalize(
        target - oblique_origin
    )

    locations, _, triangle_indices = (
        intersector.intersects_location(
            oblique_origin.reshape(1, 3),
            oblique_direction.reshape(1, 3),
            multiple_hits=False
        )
    )

    require(
        len(locations) == 1,
        "Oblique ray missed"
    )

    hit_building = int(
        face_building_indices[triangle_indices[0]]
    )

    require(
        building_ids[hit_building] == LANDMARK_ID,
        "Unexpected oblique ray hit"
    )

    print("\n=== Oblique ray ===")
    print("Origin:", oblique_origin)
    print("Direction:", oblique_direction)
    print("Hit:", locations[0])
    print("Building:", building_ids[hit_building])
    print("Oblique ray: PASS")

    # Miss ray

    miss_origin = bounds_max + 100

    miss = intersector.intersects_any(
        miss_origin.reshape(1, 3),
        np.array([[0.0, 0.0, -1.0]])
    )

    require(
        not bool(miss[0]),
        "Unexpected intersection"
    )

    print("\nMiss ray: PASS")

    # Performance benchmarks

    rng = np.random.default_rng(42)

    results = []

    print("\n=== Vertical ray benchmark ===")

    for count in (100, 1000, 10000):

        origins = np.column_stack([

            rng.uniform(
                bounds_min[0],
                bounds_max[0],
                count
            ),

            rng.uniform(
                bounds_min[1],
                bounds_max[1],
                count
            ),

            np.full(count, bounds_max[2] + 100)
        ])

        directions = np.tile(
            [0.0, 0.0, -1.0],
            (count, 1)
        )

        result = benchmark(
            intersector,
            origins,
            directions
        )

        result["type"] = "vertical"

        results.append(result)

        print(result, flush=True)

    # Simulated sunlight benchmark

    print("\n=== Oblique ray benchmark ===")

    count = 10000

    origins = np.column_stack([

        rng.uniform(
            bounds_min[0],
            bounds_max[0],
            count
        ),

        rng.uniform(
            bounds_min[1],
            bounds_max[1],
            count
        ),

        np.full(count, 5.0)
    ])

    for elevation_deg in (5, 15, 30, 60):

        elevation = np.deg2rad(elevation_deg)

        direction = [
            np.cos(elevation),
            0.0,
            np.sin(elevation)
        ]

        directions = np.tile(
            direction,
            (count, 1)
        )

        result = benchmark(
            intersector,
            origins,
            directions
        )

        result["type"] = "oblique"
        result["elevation_deg"] = elevation_deg

        results.append(result)

        print(result, flush=True)

    # Save results

    memory = peak_memory_mib()

    report = {
        "status": "success",
        "buildings": len(building_ids),
        "vertices": len(vertices),
        "triangles": len(faces),
        "npz_load_ms": load_ms,
        "mesh_setup_ms": setup_ms,
        "first_query_ms": first_query_ms,
        "vertical_ray": "PASS",
        "oblique_ray": "PASS",
        "miss_ray": "PASS",
        "vertical_hit_distance_m": vertical_distance,
        "benchmarks": results,
        "peak_memory_mib": memory,
        "elapsed_seconds": (
            time.perf_counter() - total_start
        )
    }

    temporary_report = REPORT_PATH.with_suffix(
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

    temporary_report.replace(REPORT_PATH)

    print("\n=== Resource usage ===")
    print("Peak memory (MiB):", memory)
    print("Total elapsed seconds:", report["elapsed_seconds"])
    print("Report:", REPORT_PATH)
    print("\nResult: PASS")


if __name__ == "__main__":
    main()