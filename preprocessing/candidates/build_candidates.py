import sys
import json
import math
import time
import hashlib

from collections import Counter, defaultdict
from datetime import datetime, timezone

import geopandas as gpd
import numpy as np
import pandas as pd
import shapely

from shapely.geometry import Point, box
from shapely.strtree import STRtree
from pyproj import Transformer

from config import (
    ROOT_DIR,
    RAW_OSM_DIR,
    OUTPUT_DIR,
    FOOTPRINT_PATH,
    CANDIDATE_PATH,
    METADATA_PATH,
    PROJECTED_CRS,
    GEOGRAPHIC_CRS,
    SOUTH,
    NORTH,
    WEST,
    EAST,
    PATH_SPACING_M,
    AREA_SPACING_M,
    MIN_CANDIDATE_DISTANCE_M,
    BUILDING_BUFFER_M,
    WATER_BUFFER_M,
    EYE_HEIGHT_M,
    DENIED_ACCESS_VALUES,
)

sys.path.insert(0, str(ROOT_DIR / "backend"))

from src.config.settings import get_settings
from src.repository.dem_repository import DEMRepository
from src.repository.geoid_repository import GeoidRepository
from src.utils.vertical_datum import VerticalDatumConverter
from src.service.elevation_service import ElevationService


TO_PROJECTED = Transformer.from_crs(
    GEOGRAPHIC_CRS,
    PROJECTED_CRS,
    always_xy=True,
)

TO_GEOGRAPHIC = Transformer.from_crs(
    PROJECTED_CRS,
    GEOGRAPHIC_CRS,
    always_xy=True,
)

REGION = gpd.GeoSeries(
    [box(WEST, SOUTH, EAST, NORTH)],
    crs=GEOGRAPHIC_CRS,
).to_crs(PROJECTED_CRS).iloc[0]


def tag(row, key):
    value = row.get(key)

    if value is None:
        return ""

    if not isinstance(value, str):
        if pd.isna(value):
            return ""

    return str(value).strip()


def active_tag(row, key):
    return tag(row, key).lower() not in {
        "", "no", "false", "0",
    }


def exclusion_reason(row):

    access = tag(row, "access").lower()
    foot = tag(row, "foot").lower()

    if (
        access in DENIED_ACCESS_VALUES
        or foot in DENIED_ACCESS_VALUES
        or access == "destination"
    ):
        return "restricted_access"

    if tag(row, "highway") in {
        "steps", "living_street", "elevator",
    }:
        return "unsuitable_highway"

    if tag(row, "footway") == "crossing":
        return "crossing"

    if active_tag(row, "crossing"):
        return "crossing"

    for key in [
        "bridge",
        "tunnel",
        "indoor",
        "covered",
        "ford",
    ]:
        if active_tag(row, key):
            return key

    for key in ["layer", "level"]:
        if tag(row, key) not in {"", "0", "0.0"}:
            return "non_ground_level"

    if tag(row, "opening_hours") not in {
        "", "24/7",
    }:
        return "opening_hours"

    if active_tag(row, "fee"):
        return "fee"

    return None


def geometry_parts(geometry, types):
    if geometry.is_empty:
        return

    if geometry.geom_type in types:
        yield geometry

    elif hasattr(geometry, "geoms"):
        for part in geometry.geoms:
            yield from geometry_parts(part, types)


def load_osm(name):
    return gpd.read_parquet(
        RAW_OSM_DIR / f"{name}.parquet"
    ).to_crs(PROJECTED_CRS)


def sample_line(line):
    length = line.length

    if length <= 0:
        return []

    count = max(
        1,
        math.ceil(length / PATH_SPACING_M),
    )

    return [
        line.interpolate(
            (i + 0.5) * length / count
        )
        for i in range(count)
    ]


def sample_polygon(polygon):

    minx, miny, maxx, maxy = polygon.bounds

    xs = np.arange(
        math.ceil(minx / AREA_SPACING_M)
        * AREA_SPACING_M,
        maxx,
        AREA_SPACING_M,
    )

    ys = np.arange(
        math.ceil(miny / AREA_SPACING_M)
        * AREA_SPACING_M,
        maxy,
        AREA_SPACING_M,
    )

    points = []

    for x in xs:
        for y in ys:
            point = Point(x, y)

            if polygon.contains(point):
                points.append(point)

    if not points:
        points.append(
            polygon.representative_point()
        )

    return points


def make_record(row, point, category, priority):

    osm_id = (
        f"{tag(row, 'element')}:"
        f"{tag(row, 'id')}"
    )

    return {
        "osm_id": osm_id,
        "category": category,
        "priority": priority,
        "name": (
            tag(row, "name:ja")
            or tag(row, "name")
            or None
        ),
        "access_verified": False,
        "geometry": point,
    }


def generate_candidates():

    records = []
    excluded = Counter()

    for dataset in [
        "pedestrian_paths",
        "public_spaces",
        "viewpoints",
    ]:

        gdf = load_osm(dataset)

        for _, row in gdf.iterrows():

            reason = exclusion_reason(row)

            if reason:
                excluded[reason] += 1
                continue

            geometry = row.geometry

            if geometry is None or geometry.is_empty:
                continue

            if not geometry.is_valid:
                geometry = shapely.make_valid(geometry)

            geometry = geometry.intersection(REGION)

            if geometry.is_empty:
                continue

            if dataset == "pedestrian_paths":

                for line in geometry_parts(
                    geometry, {"LineString"}
                ):
                    for point in sample_line(line):
                        records.append(
                            make_record(
                                row, point, "footway", 1
                            )
                        )

                for polygon in geometry_parts(
                    geometry, {"Polygon"}
                ):
                    for point in sample_polygon(polygon):
                        records.append(
                            make_record(
                                row, point, "pedestrian_area", 2
                            )
                        )

            elif dataset == "public_spaces":

                leisure = tag(row, "leisure")

                if leisure == "garden":
                    if tag(row, "access") not in {
                        "yes", "permissive", "public",
                    }:
                        excluded["unverified_garden"] += 1
                        continue

                category = (
                    "square"
                    if tag(row, "place") == "square"
                    else leisure or "public_space"
                )

                for polygon in geometry_parts(
                    geometry, {"Polygon"}
                ):
                    for point in sample_polygon(polygon):
                        records.append(
                            make_record(
                                row, point, category, 2
                            )
                        )

            elif dataset == "viewpoints":

                if tag(row, "tourism") != "viewpoint":
                    excluded["attraction"] += 1
                    continue

                if active_tag(row, "building"):
                    excluded["viewpoint_building"] += 1
                    continue

                for point in geometry_parts(
                    geometry, {"Point"}
                ):
                    records.append(
                        make_record(
                            row, point, "viewpoint", 3
                        )
                    )

    print("Generated:", len(records))
    print("Excluded source features:", dict(excluded))

    return records, excluded


def load_obstacles():

    buildings = gpd.read_parquet(
        FOOTPRINT_PATH
    ).to_crs(PROJECTED_CRS)

    water = load_osm("water")

    restricted = []

    for dataset in [
        "public_spaces",
        "pedestrian_paths",
        "viewpoints",
    ]:
        for _, row in load_osm(dataset).iterrows():

            if exclusion_reason(row) != "restricted_access":
                continue

            geometry = row.geometry

            if geometry is None:
                continue

            geometry = shapely.make_valid(geometry)

            restricted.extend(
                geometry_parts(geometry, {"Polygon"})
            )

    return {
        "building": (
            STRtree(buildings.geometry.to_numpy()),
            BUILDING_BUFFER_M,
        ),
        "water": (
            STRtree(water.geometry.to_numpy()),
            WATER_BUFFER_M,
        ),
        "restricted_area": (
            STRtree(restricted),
            0.0,
        ),
    }


def filter_obstacles(records):

    obstacles = load_obstacles()

    points = np.asarray(
        [record["geometry"] for record in records],
        dtype=object,
    )

    keep = np.ones(len(records), dtype=bool)
    excluded = {}

    for name, (tree, distance) in obstacles.items():

        if distance > 0:
            pairs = tree.query(
                points,
                predicate="dwithin",
                distance=distance,
            )
        else:
            pairs = tree.query(
                points,
                predicate="intersects",
            )

        indices = np.unique(pairs[0])

        excluded[name] = int(
            np.count_nonzero(keep[indices])
        )

        keep[indices] = False

    result = [
        record
        for record, accepted in zip(records, keep)
        if accepted
    ]

    print("Obstacle exclusions:", excluded)
    print("After obstacle filter:", len(result))

    return result, excluded


def attach_elevations(records):

    settings = get_settings()

    dem = DEMRepository(
        settings.dem_path,
        settings.dem_source_path,
        settings.dem_metadata_path,
    )
    dem.load()

    geoid = GeoidRepository(
        settings.geoid_grid_path,
        settings.geoid_metadata_path,
    )
    geoid.load()

    service = ElevationService(
        dem,
        VerticalDatumConverter(geoid),
    )

    xs = np.array([
        record["geometry"].x
        for record in records
    ])

    ys = np.array([
        record["geometry"].y
        for record in records
    ])

    longitudes, latitudes = (
        TO_GEOGRAPHIC.transform(xs, ys)
    )

    elevations = service.get_observer_elevations(
        latitudes,
        longitudes,
        eye_height_m=EYE_HEIGHT_M,
    )

    result = []
    excluded = Counter()

    for record, elevation in zip(
        records, elevations, strict=True
    ):

        if not elevation.available:
            excluded[
                elevation.ground.status.value
            ] += 1
            continue

        record.update({
            "latitude": elevation.ground.latitude,
            "longitude": elevation.ground.longitude,
            "ground_elevation_m":
                elevation.ground.ground_elevation_m,
            "eye_height_m": EYE_HEIGHT_M,
            "orthometric_height_m":
                elevation.orthometric_height_m,
            "ellipsoid_height_m":
                elevation.ellipsoid_height_m,
            "geoid_height_m":
                elevation.geoid_height_m,
            "dem_source":
                elevation.ground.source.value,
            "elevation_verified": False,
        })

        result.append(record)

    print("Elevation exclusions:", dict(excluded))
    print("After elevation filter:", len(result))

    return result, excluded


def deduplicate(records):

    records.sort(
        key=lambda r: (
            -r["priority"],
            r["osm_id"],
            r["geometry"].x,
            r["geometry"].y,
        )
    )

    distance = MIN_CANDIDATE_DISTANCE_M
    cells = defaultdict(list)
    accepted = []

    for record in records:

        point = record["geometry"]

        ix = math.floor(point.x / distance)
        iy = math.floor(point.y / distance)

        duplicate = False

        for dx in [-1, 0, 1]:
            for dy in [-1, 0, 1]:

                for other in cells[
                    (ix + dx, iy + dy)
                ]:

                    if point.distance(other) < distance:
                        duplicate = True
                        break

                if duplicate:
                    break

            if duplicate:
                break

        if duplicate:
            continue

        cells[(ix, iy)].append(point)
        accepted.append(record)

    print(
        "Duplicate exclusions:",
        len(records) - len(accepted),
    )

    return accepted


def main():

    started = time.perf_counter()

    OUTPUT_DIR.mkdir(
        parents=True, exist_ok=True
    )

    records, source_exclusions = generate_candidates()
    generated_count = len(records)

    records, obstacle_exclusions = (
        filter_obstacles(records)
    )

    records, elevation_exclusions = (
        attach_elevations(records)
    )

    before_deduplication = len(records)

    records = deduplicate(records)

    if not records:
        raise RuntimeError(
            "No shooting candidates generated"
        )

    for record in records:

        identity = (
            f"{record['osm_id']}:"
            f"{record['latitude']:.8f}:"
            f"{record['longitude']:.8f}"
        )

        record["candidate_id"] = (
            hashlib.sha256(
                identity.encode()
            ).hexdigest()[:24]
        )

    gdf = gpd.GeoDataFrame(
        records,
        geometry="geometry",
        crs=PROJECTED_CRS,
    )

    assert gdf["candidate_id"].is_unique
    assert gdf.geometry.is_valid.all()

    for column in [
        "latitude",
        "longitude",
        "ground_elevation_m",
        "orthometric_height_m",
        "ellipsoid_height_m",
    ]:
        assert np.isfinite(gdf[column]).all()

    gdf.to_parquet(
        CANDIDATE_PATH,
        index=False,
    )

    metadata = {
        "generated_at":
            datetime.now(timezone.utc).isoformat(),
        "candidate_count": len(gdf),
        "generated_count": generated_count,
        "projected_crs": PROJECTED_CRS,
        "path_spacing_m": PATH_SPACING_M,
        "area_spacing_m": AREA_SPACING_M,
        "minimum_distance_m":
            MIN_CANDIDATE_DISTANCE_M,
        "eye_height_m": EYE_HEIGHT_M,
        "source_exclusions":
            dict(source_exclusions),
        "obstacle_exclusions":
            obstacle_exclusions,
        "elevation_exclusions":
            dict(elevation_exclusions),
        "duplicate_exclusions":
            before_deduplication - len(gdf),
        "categories": {
            str(key): int(value)
            for key, value in
            gdf["category"].value_counts().items()
        },
        "sources": [
            "OpenStreetMap",
            "PLATEAU",
            "GSI DEM",
            "GSIGEO2011",
        ],
        "access_verified": False,
        "vertical_epoch_verified": False,
        "file": CANDIDATE_PATH.name,
        "size_bytes":
            CANDIDATE_PATH.stat().st_size,
        "sha256": hashlib.sha256(
            CANDIDATE_PATH.read_bytes()
        ).hexdigest(),
    }

    METADATA_PATH.parent.mkdir(
        parents=True, exist_ok=True
    )

    METADATA_PATH.write_text(
        json.dumps(
            metadata,
            ensure_ascii=False,
            indent=2,
        ),
        encoding="utf-8",
    )

    print("\n" + "=" * 65)
    print("SHOOTING CANDIDATE SUMMARY")
    print("=" * 65)

    print("Generated:", generated_count)
    print("Accepted:", len(gdf))

    print("\nCategories:")
    print(gdf["category"].value_counts())

    print("\nDEM sources:")
    print(gdf["dem_source"].value_counts())

    print("\nElevation statistics:")
    print(
        gdf["ground_elevation_m"].describe()
    )

    print("\nOutput:", CANDIDATE_PATH)
    print("Metadata:", METADATA_PATH)

    print(
        "Elapsed:",
        round(time.perf_counter() - started, 3),
        "seconds",
    )

    print("PASS: Shooting candidates generated")


if __name__ == "__main__":
    main()
