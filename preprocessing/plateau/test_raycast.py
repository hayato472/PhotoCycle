from pathlib import Path
from time import perf_counter

import numpy as np
import trimesh

from trimesh.ray.ray_pyembree import (
    RayMeshIntersector
)


ROOT_DIR = Path(__file__).resolve().parents[2]

MESH_PATH = (
    ROOT_DIR
    / "data/processed/buildings"
    / "53391540_lod1_mesh.npz"
)


def test_simple_box():

    print("=== Simple box test ===")

    box = trimesh.creation.box(
        extents=[10, 10, 10]
    )

    intersector = RayMeshIntersector(box)

    origins = np.array([
        [-20, 0, 0],
        [-20, 0, 20],
        [-20, 0, 0]
    ], dtype=np.float64)

    directions = np.array([
        [1, 0, 0],
        [1, 0, 0],
        [-1, 0, 0]
    ], dtype=np.float64)

    hits = intersector.intersects_any(
        origins,
        directions
    )

    expected = np.array([
        True, False, False
    ])

    print("Expected:", expected)
    print("Actual:  ", hits)

    assert np.array_equal(hits, expected)

    print("Result: PASS")


def test_plateau_mesh():

    print("\n=== PLATEAU mesh test ===")

    with np.load(MESH_PATH, allow_pickle=False) as data:

        vertices = data["vertices"]
        faces = data["faces"]

        face_building_indices = data[
            "face_building_indices"
        ]

        building_ids = data["building_ids"]

    mesh = trimesh.Trimesh(
        vertices=vertices,
        faces=faces,
        process=False
    )

    intersector = RayMeshIntersector(mesh)

    # Select the highest triangle.
    triangles = mesh.triangles

    triangle_index = np.argmax(
        triangles[:, :, 2].mean(axis=1)
    )

    center = triangles[
        triangle_index
    ].mean(axis=0)

    # Cast a ray toward the selected triangle.
    origin = center + np.array([
        0.0, 0.0, 100.0
    ])

    direction = center - origin

    direction /= np.linalg.norm(direction)

    origins = np.array([origin])
    directions = np.array([direction])

    start = perf_counter()

    locations, ray_indices, triangle_indices = (
        intersector.intersects_location(
            origins,
            directions,
            multiple_hits=False
        )
    )

    elapsed = perf_counter() - start

    print("Vertices:", len(vertices))
    print("Triangles:", len(faces))
    print("Ray origin:", origin)
    print("Ray direction:", direction)
    print("Hits:", len(locations))

    if len(locations) == 0:
        raise RuntimeError("Expected intersection")

    for location, index in zip(
        locations, triangle_indices
    ):

        building_index = face_building_indices[
            index
        ]

        building_id = building_ids[
            building_index
        ]

        distance = np.linalg.norm(
            location - origin
        )

        print("Hit location:", location)
        print("Building ID:", building_id)
        print("Distance (m):", distance)

    print("First query (ms):", elapsed * 1000)
    print("Result: PASS")


def benchmark():

    print("\n=== Ray casting benchmark ===")

    with np.load(MESH_PATH, allow_pickle=False) as data:

        mesh = trimesh.Trimesh(
            vertices=data["vertices"],
            faces=data["faces"],
            process=False
        )

    intersector = RayMeshIntersector(mesh)

    ray_count = 10000

    rng = np.random.default_rng(42)

    origins = np.column_stack([
        rng.uniform(
            mesh.bounds[0, 0],
            mesh.bounds[1, 0],
            ray_count
        ),

        rng.uniform(
            mesh.bounds[0, 1],
            mesh.bounds[1, 1],
            ray_count
        ),

        np.full(
            ray_count,
            mesh.bounds[1, 2] + 100
        )
    ])

    directions = np.tile(
        [0.0, 0.0, -1.0],
        (ray_count, 1)
    )

    # Warm up the acceleration structure.
    intersector.intersects_any(
        origins[:1],
        directions[:1]
    )

    start = perf_counter()

    hits = intersector.intersects_any(
        origins,
        directions
    )

    elapsed = perf_counter() - start

    print("Rays:", ray_count)
    print("Hits:", np.count_nonzero(hits))
    print("Elapsed (ms):", elapsed * 1000)
    print("Rays per second:", ray_count / elapsed)


if __name__ == "__main__":

    test_simple_box()
    test_plateau_mesh()
    benchmark()