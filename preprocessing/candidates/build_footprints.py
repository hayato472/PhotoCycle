import json
import time

import geopandas as gpd
import numpy as np

from shapely.geometry import Polygon
from shapely.ops import unary_union
from shapely import make_valid

from config import (
    BUILDING_DIR,
    OUTPUT_DIR,
    RAW_OSM_DIR,
    FOOTPRINT_PATH,
    PROJECTED_CRS,
)


def polygon_parts(geometry):
    if geometry.is_empty:
        return []

    if geometry.geom_type == "Polygon":
        return [geometry]

    if hasattr(geometry, "geoms"):
        result = []

        for part in geometry.geoms:
            result.extend(polygon_parts(part))

        return result

    return []


def project_ring(ring, east, north):
    coordinates = np.asarray(
        ring,
        dtype=np.float64,
    )

    if (
        coordinates.ndim != 2
        or coordinates.shape[1] != 3
        or len(coordinates) < 3
        or not np.isfinite(coordinates).all()
    ):
        raise ValueError("Invalid polygon ring")

    return coordinates[:, :2] + np.array(
        [east, north]
    )


def project_polygon(surface, east, north):
    exterior = project_ring(
        surface["exterior"],
        east,
        north,
    )

    interiors = [
        project_ring(ring, east, north)
        for ring in surface.get("interiors", [])
    ]

    geometry = Polygon(exterior, interiors)

    if geometry.area <= 1e-6:
        return []

    if not geometry.is_valid:
        geometry = make_valid(geometry)

    return [
        part
        for part in polygon_parts(geometry)
        if part.area > 1e-6
    ]


def load_plateau():
    import shapely

    mesh_path = (
        BUILDING_DIR / "yokohama_hybrid_mesh.npz"
    )

    report_path = (
        BUILDING_DIR / "yokohama_hybrid_report.json"
    )

    report = json.loads(
        report_path.read_text(encoding="utf-8")
    )

    # Use the same projected origin as the mesh.
    # Read from the verified local LOD1 metadata.
    reference = json.loads(
        (
            BUILDING_DIR /
            "53391540_lod1_local.json"
        ).read_text(encoding="utf-8")
    )

    origin = reference["origin"]

    offset = np.array([
        origin["projected_east"],
        origin["projected_north"],
    ], dtype=np.float64)

    with np.load(mesh_path, allow_pickle=False) as mesh:
        vertices = mesh["vertices"]
        faces = mesh["faces"]
        indices = mesh["face_building_indices"]
        building_ids = mesh["building_ids"]
        mesh_codes = mesh["building_mesh_codes"]

    triangles = vertices[faces, :2]

    edge1 = triangles[:, 1] - triangles[:, 0]
    edge2 = triangles[:, 2] - triangles[:, 0]

    areas = np.abs(
        edge1[:, 0] * edge2[:, 1]
        - edge1[:, 1] * edge2[:, 0]
    ) * 0.5

    valid = areas > 1e-6

    triangles = triangles[valid] + offset
    indices = indices[valid]

    order = np.argsort(indices, kind="stable")

    triangles = triangles[order]
    indices = indices[order]

    polygons = shapely.polygons(triangles)

    counts = np.bincount(
        indices,
        minlength=len(building_ids),
    )

    offsets = np.concatenate([
        [0],
        np.cumsum(counts),
    ])

    records = []
    skipped = 0

    for i, building_id in enumerate(building_ids):

        start = offsets[i]
        end = offsets[i + 1]

        if start == end:
            skipped += 1
            continue

        footprint = shapely.union_all(
            polygons[start:end]
        )

        if not footprint.is_valid:
            footprint = make_valid(footprint)

        parts = polygon_parts(footprint)

        if not parts:
            skipped += 1
            continue

        footprint = unary_union(parts)

        if footprint.is_empty or footprint.area <= 0:
            skipped += 1
            continue

        records.append({
            "building_id": str(building_id),
            "source": "plateau",
            "mesh_code": str(mesh_codes[i]),
            "geometry": footprint,
        })

    print("PLATEAU total:", len(building_ids))
    print("PLATEAU accepted:", len(records))
    print("PLATEAU skipped:", skipped)

    return records

def load_osm():
    path = RAW_OSM_DIR / "buildings.parquet"

    gdf = gpd.read_parquet(path).to_crs(
        PROJECTED_CRS
    )

    records = []

    for index, row in gdf.iterrows():
        geometry = row.geometry

        if geometry is None or geometry.is_empty:
            continue

        if not geometry.is_valid:
            geometry = make_valid(geometry)

        parts = polygon_parts(geometry)

        if not parts:
            continue

        geometry = unary_union(parts)

        if geometry.area <= 0:
            continue

        records.append({
            "building_id": (
                f"osm:{row.get('element', 'unknown')}:"
                f"{row.get('id', index)}"
            ),
            "source": "osm",
            "mesh_code": None,
            "geometry": geometry,
        })

    print("OSM accepted:", len(records))

    return records


def main():
    started = time.perf_counter()

    OUTPUT_DIR.mkdir(
        parents=True,
        exist_ok=True,
    )

    records = load_plateau()
    records.extend(load_osm())

    gdf = gpd.GeoDataFrame(
        records,
        geometry="geometry",
        crs=PROJECTED_CRS,
    )

    assert not gdf.empty
    assert gdf.geometry.is_valid.all()
    assert (~gdf.geometry.is_empty).all()
    assert (gdf.geometry.area > 0).all()

    gdf.to_parquet(
        FOOTPRINT_PATH,
        index=False,
    )

    print("\n" + "=" * 65)
    print("BUILDING FOOTPRINT SUMMARY")
    print("=" * 65)

    print("Total:", len(gdf))
    print("Sources:")
    print(gdf["source"].value_counts())

    print("Bounds:", gdf.total_bounds.tolist())
    print("Invalid:", int((~gdf.geometry.is_valid).sum()))
    print("Output:", FOOTPRINT_PATH)

    print(
        "Size MiB:",
        round(
            FOOTPRINT_PATH.stat().st_size / 1024**2,
            3,
        ),
    )

    print(
        "Elapsed:",
        round(time.perf_counter() - started, 3),
        "seconds",
    )

    print("PASS: Building footprints generated")


if __name__ == "__main__":
    main()
