
from pathlib import Path
import hashlib
import json

import numpy as np
import trimesh


ROOT_DIR = Path(__file__).resolve().parents[2]

OUTPUT_DIR = (
    ROOT_DIR / "data/processed/landmarks"
)

METADATA_DIR = ROOT_DIR / "data/metadata"

MESH_PATH = OUTPUT_DIR / "cosmo_clock_21.npz"

PLY_PATH = OUTPUT_DIR / "cosmo_clock_21.ply"

METADATA_PATH = METADATA_DIR / "cosmo_clock_21.json"


# --------------------------------------------------
# Geometry parameters
# --------------------------------------------------

CENTER_EAST = 160.49561685
CENTER_NORTH = 41.20414792

GROUND_ELEVATION = 3.473868237876795

TOTAL_HEIGHT = 112.5
WHEEL_DIAMETER = 100.0
GONDOLA_COUNT = 60

WHEEL_AZIMUTH_DEG = 5.175000713376676

WHEEL_RADIUS = WHEEL_DIAMETER / 2

WHEEL_WIDTH = 4.0
RING_RADIUS = 0.35
SPOKE_RADIUS = 0.15
SUPPORT_RADIUS = 1.0

GONDOLA_WIDTH = 2.4
GONDOLA_DEPTH = 2.0
GONDOLA_HEIGHT = 2.4

RING_SEGMENTS = 180
SPOKE_COUNT = 30

# Allow space above the wheel for gondolas.
TOP_CLEARANCE = max(
    RING_RADIUS,
    GONDOLA_HEIGHT / 2,
)

HUB_HEIGHT = (
    TOTAL_HEIGHT
    - WHEEL_RADIUS
    - TOP_CLEARANCE
)


# --------------------------------------------------
# Mesh utilities
# --------------------------------------------------

def cylinder_between(start, end, radius, sections=8):

    start = np.asarray(start, dtype=float)
    end = np.asarray(end, dtype=float)

    direction = end - start
    length = np.linalg.norm(direction)

    if length <= 1e-9:
        raise ValueError("Invalid cylinder length")

    transform = trimesh.geometry.align_vectors(
        [0.0, 0.0, 1.0],
        direction / length,
    )

    transform[:3, 3] = (start + end) / 2

    return trimesh.creation.cylinder(
        radius=radius,
        height=length,
        sections=sections,
        transform=transform,
    )


def wheel_point(angle, depth=0.0):

    return np.array([
        WHEEL_RADIUS * np.cos(angle),
        depth,
        HUB_HEIGHT + WHEEL_RADIUS * np.sin(angle),
    ])


# --------------------------------------------------
# Wheel construction
# --------------------------------------------------

def build_wheel():

    parts = []

    depths = (
        -WHEEL_WIDTH / 2,
        WHEEL_WIDTH / 2,
    )

    angles = np.linspace(
        0,
        2 * np.pi,
        RING_SEGMENTS,
        endpoint=False,
    )

    # Outer rings

    for depth in depths:

        for index, angle in enumerate(angles):

            next_angle = angles[
                (index + 1) % RING_SEGMENTS
            ]

            parts.append(
                cylinder_between(
                    wheel_point(angle, depth),
                    wheel_point(next_angle, depth),
                    RING_RADIUS,
                )
            )

    # Radial spokes

    spoke_angles = np.linspace(
        0,
        2 * np.pi,
        SPOKE_COUNT,
        endpoint=False,
    )

    for depth in depths:

        hub = np.array([
            0.0,
            depth,
            HUB_HEIGHT,
        ])

        for angle in spoke_angles:

            parts.append(
                cylinder_between(
                    hub,
                    wheel_point(angle, depth),
                    SPOKE_RADIUS,
                )
            )

    # Cross connections

    for angle in spoke_angles:

        parts.append(
            cylinder_between(
                wheel_point(angle, depths[0]),
                wheel_point(angle, depths[1]),
                0.2,
            )
        )

    # Central axle

    parts.append(
        cylinder_between(
            [0, -5, HUB_HEIGHT],
            [0, 5, HUB_HEIGHT],
            1.8,
            sections=24,
        )
    )

    # Supporting columns

    for side in (-1, 1):

        for direction in (-1, 1):

            parts.append(
                cylinder_between(
                    [
                        direction * 22.0,
                        side * 8.0,
                        0.0,
                    ],
                    [
                        0.0,
                        side * 4.0,
                        HUB_HEIGHT,
                    ],
                    SUPPORT_RADIUS,
                    sections=12,
                )
            )

    # Gondolas

    gondola_angles = np.linspace(
        0,
        2 * np.pi,
        GONDOLA_COUNT,
        endpoint=False,
    )

    for angle in gondola_angles:

        gondola = trimesh.creation.box(
            extents=[
                GONDOLA_WIDTH,
                GONDOLA_DEPTH,
                GONDOLA_HEIGHT,
            ]
        )

        gondola.apply_translation(
            wheel_point(angle)
        )

        parts.append(gondola)

    mesh = trimesh.util.concatenate(parts)

    return mesh, len(parts)


# --------------------------------------------------
# Local coordinate transformation
# --------------------------------------------------

def transform_to_plateau(mesh):

    angle = np.radians(WHEEL_AZIMUTH_DEG)

    # X: direction along the wheel plane
    # Y: direction along the rotation axis
    # Z: upward

    transform = np.array([
        [
            np.sin(angle),
            -np.cos(angle),
            0,
            CENTER_EAST,
        ],
        [
            np.cos(angle),
            np.sin(angle),
            0,
            CENTER_NORTH,
        ],
        [
            0,
            0,
            1,
            GROUND_ELEVATION,
        ],
        [0, 0, 0, 1],
    ])

    mesh.apply_transform(transform)

    return mesh


# --------------------------------------------------
# Validation
# --------------------------------------------------

def validate_mesh(mesh):

    vertices = np.asarray(mesh.vertices)
    faces = np.asarray(mesh.faces)

    assert len(vertices) > 0
    assert len(faces) > 0

    assert np.isfinite(vertices).all()

    assert faces.min() >= 0
    assert faces.max() < len(vertices)

    assert np.all(mesh.area_faces > 0)

    expected_top = (
        GROUND_ELEVATION + TOTAL_HEIGHT
    )

    actual_top = vertices[:, 2].max()

    assert abs(actual_top - expected_top) < 0.05

    print("Mesh validation: PASS")


# --------------------------------------------------
# Export
# --------------------------------------------------

def main():

    OUTPUT_DIR.mkdir(
        parents=True,
        exist_ok=True,
    )

    METADATA_DIR.mkdir(
        parents=True,
        exist_ok=True,
    )

    mesh, part_count = build_wheel()

    mesh = transform_to_plateau(mesh)

    validate_mesh(mesh)

    vertices = np.asarray(
        mesh.vertices,
        dtype=np.float64,
    )

    faces = np.asarray(
        mesh.faces,
        dtype=np.int64,
    )

    np.savez_compressed(
        MESH_PATH,
        vertices=vertices,
        faces=faces,
    )

    mesh.export(PLY_PATH)

    metadata = {
        "landmark_id": "cosmo_clock_21",
        "name": "コスモクロック21",
        "geometry_source": "synthetic_geometry",
        "geometry_verified": False,
        "approximate": True,
        "horizontal_crs": "EPSG:6677",
        "coordinate_system": "local_projected",
        "coordinate_order": [
            "east",
            "north",
            "up",
        ],
        "coordinate_unit": "metre",
        "origin": {
            "latitude": 35.455,
            "longitude": 139.635,
            "height": 0.0,
            "projected_east": -18002.90458577823,
            "projected_north": -60445.78687835284,
        },
        "position": {
            "latitude": 35.45537430629613,
            "longitude": 139.63676722592388,
            "local_east_m": CENTER_EAST,
            "local_north_m": CENTER_NORTH,
            "ground_elevation_m": GROUND_ELEVATION,
        },
        "parameters": {
            "total_height_m": TOTAL_HEIGHT,
            "wheel_diameter_m": WHEEL_DIAMETER,
            "wheel_width_m": WHEEL_WIDTH,
            "wheel_grid_azimuth_deg": WHEEL_AZIMUTH_DEG,
            "hub_height_m": HUB_HEIGHT,
            "gondola_count": GONDOLA_COUNT,
            "spoke_count_per_ring": SPOKE_COUNT,
        },
        "statistics": {
            "parts": part_count,
            "vertices": len(vertices),
            "triangles": len(faces),
            "bounds_min": vertices.min(axis=0).tolist(),
            "bounds_max": vertices.max(axis=0).tolist(),
        },
        "sources": {
            "position": "OpenStreetMap way 363854124",
            "orientation": "OSM minimum rotated rectangle",
            "elevation": "GSI DEM5A median of 9 samples",
            "dimensions": "provisional parameters",
            "osm_height_m": 112.0,
        },
        "limitations": {
            "dimensions_verified": False,
            "orientation_verified": False,
            "vertical_epoch_verified": False,
            "gondola_positions_verified": False,
            "structural_dimensions_verified": False,
        },
        "file": {
            "name": MESH_PATH.name,
            "size_bytes": MESH_PATH.stat().st_size,
            "sha256": hashlib.sha256(
                MESH_PATH.read_bytes()
            ).hexdigest(),
        },
    }

    METADATA_PATH.write_text(
        json.dumps(
            metadata,
            ensure_ascii=False,
            indent=2,
        ) + "\n",
        encoding="utf-8",
    )

    print("\n=== Cosmo Clock 21 ===")

    print("Parts:", part_count)
    print("Vertices:", len(vertices))
    print("Triangles:", len(faces))

    print("Bounds min:", vertices.min(axis=0))
    print("Bounds max:", vertices.max(axis=0))

    print("Ground elevation:", GROUND_ELEVATION)
    print("Hub height:", HUB_HEIGHT)
    print("Top elevation:", vertices[:, 2].max())

    print("NPZ:", MESH_PATH)
    print("PLY:", PLY_PATH)
    print("Metadata:", METADATA_PATH)

    print("\nPASS: Cosmo Clock generation")


if __name__ == "__main__":
    main()
