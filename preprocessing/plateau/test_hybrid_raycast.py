from pathlib import Path
from time import perf_counter

import numpy as np
import trimesh

from trimesh.ray.ray_pyembree import RayMeshIntersector


ROOT_DIR = Path(__file__).resolve().parents[2]

MESH_PATH = (
    ROOT_DIR
    / "data/processed/buildings"
    / "53391540_hybrid_mesh.npz"
)

LANDMARK_ID = (
    "bldg_69a627f6-25ba-4713-9051-02756aad1fcc"
)


def main():

    with np.load(MESH_PATH, allow_pickle=False) as data:

        vertices = data["vertices"]
        faces = data["faces"]

        building_ids = data["building_ids"]
        building_lods = data["building_lods"]

        face_building_indices = data[
            "face_building_indices"
        ]

        face_lods = data["face_lods"]

    # Validate mesh metadata.

    assert np.isfinite(vertices).all()

    assert faces.min() >= 0
    assert faces.max() < len(vertices)

    assert len(faces) == len(face_lods)
    assert len(faces) == len(face_building_indices)

    assert len(building_ids) == len(building_lods)

    assert len(set(building_ids)) == len(building_ids)

    assert face_building_indices.min() >= 0

    assert face_building_indices.max() < len(building_ids)

    assert np.array_equal(
        face_lods,
        building_lods[face_building_indices]
    )

    assert len(building_ids) == 601

    assert np.count_nonzero(building_lods == 1) == 449
    assert np.count_nonzero(building_lods == 2) == 152

    assert len(np.unique(face_building_indices)) == 601

    print("=== Metadata validation ===")
    print("Result: PASS")

    mesh = trimesh.Trimesh(
        vertices=vertices,
        faces=faces,
        process=False
    )

    intersector = RayMeshIntersector(mesh)

    # Locate Landmark Tower.

    landmark_indices = np.flatnonzero(
        building_ids == LANDMARK_ID
    )

    assert len(landmark_indices) == 1

    landmark_index = landmark_indices[0]

    assert building_lods[landmark_index] == 2

    landmark_faces = np.flatnonzero(
        face_building_indices == landmark_index
    )

    triangles = vertices[faces[landmark_faces]]

    normals = np.cross(
        triangles[:, 1] - triangles[:, 0],
        triangles[:, 2] - triangles[:, 0]
    )

    # Select a triangle with a nonzero horizontal area.

    candidates = np.flatnonzero(
        np.abs(normals[:, 2]) > 1e-8
    )

    assert len(candidates) > 0

    highest = candidates[
        np.argmax(
            triangles[candidates, :, 2].mean(axis=1)
        )
    ]

    center = triangles[highest].mean(axis=0)

    origin = np.array([
        center[0],
        center[1],
        mesh.bounds[1, 2] + 100.0
    ])

    direction = np.array([0.0, 0.0, -1.0])

    start = perf_counter()

    locations, ray_indices, triangle_indices = (
        intersector.intersects_location(
            ray_origins=[origin],
            ray_directions=[direction],
            multiple_hits=False
        )
    )

    elapsed = (perf_counter() - start) * 1000

    assert len(locations) == 1

    hit_triangle = triangle_indices[0]

    hit_building_index = face_building_indices[
        hit_triangle
    ]

    hit_building_id = building_ids[
        hit_building_index
    ]

    hit_lod = face_lods[hit_triangle]

    distance = np.linalg.norm(
        locations[0] - origin
    )

    print("\n=== Landmark Tower ray test ===")

    print("Ray origin:", origin)
    print("Ray direction:", direction)
    print("Hit location:", locations[0])
    print("Building ID:", hit_building_id)
    print("LOD:", hit_lod)
    print("Distance (m):", distance)
    print("First query (ms):", elapsed)

    assert hit_building_id == LANDMARK_ID
    assert hit_lod == 2

    print("Result: PASS")

    # Benchmark warmed-up ray casting.

    rng = np.random.default_rng(42)

    ray_count = 10000

    bounds = mesh.bounds

    origins = np.column_stack([
        rng.uniform(
            bounds[0, 0],
            bounds[1, 0],
            ray_count
        ),

        rng.uniform(
            bounds[0, 1],
            bounds[1, 1],
            ray_count
        ),

        np.full(
            ray_count,
            bounds[1, 2] + 100
        )
    ])

    directions = np.tile(
        [0.0, 0.0, -1.0],
        (ray_count, 1)
    )

    times = []

    for _ in range(5):

        start = perf_counter()

        hits = intersector.intersects_any(
            origins,
            directions
        )

        times.append(
            perf_counter() - start
        )

    median_time = float(np.median(times))

    print("\n=== Hybrid ray casting benchmark ===")

    print("Rays:", ray_count)
    print("Hits:", np.count_nonzero(hits))
    print("Trials:", len(times))
    print("Median elapsed (ms):", median_time * 1000)
    print("Rays per second:", ray_count / median_time)

    print("\nOverall result: PASS")


if __name__ == "__main__":
    main()