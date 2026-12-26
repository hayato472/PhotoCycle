import hashlib
import json

from datetime import datetime, timezone

import numpy as np
import rasterio

from rasterio.transform import from_origin

from rasterio.warp import (
    reproject,
    Resampling,
)

from config import (
    SOURCES,
    TARGET_ZOOM,
    TILE_SIZE,
    WEB_MERCATOR_LIMIT,
    CRS,
    NODATA,
    DEM_PATH,
    SOURCE_PATH,
    METADATA_PATH,
    RAW_DIR,
)

from tile_utils import (
    tile_range,
    tile_path,
    pixel_resolution,
    decode_png,
)


def create_grid(zoom):

    x_min, y_min, x_max, y_max = tile_range(zoom)

    width = (x_max - x_min + 1) * TILE_SIZE

    height = (y_max - y_min + 1) * TILE_SIZE

    resolution = pixel_resolution(zoom)

    left = (
        -WEB_MERCATOR_LIMIT
        + x_min * TILE_SIZE * resolution
    )

    top = (
        WEB_MERCATOR_LIMIT
        - y_min * TILE_SIZE * resolution
    )

    transform = from_origin(
        left,
        top,
        resolution,
        resolution,
    )

    return (
        width,
        height,
        transform,
        x_min,
        y_min,
        x_max,
        y_max,
    )


def load_source(source, zoom, manifest):

    (
        width,
        height,
        transform,
        x_min,
        y_min,
        x_max,
        y_max,
    ) = create_grid(zoom)

    result = np.full(
        (height, width),
        NODATA,
        dtype=np.float32,
    )

    loaded = 0

    for y in range(y_min, y_max + 1):

        for x in range(x_min, x_max + 1):

            key = (source, zoom, x, y)

            record = manifest.get(key)

            if record is None:
                raise ValueError(
                    f"Missing manifest record: {key}"
                )

            if record["status"] == "not_found":
                continue

            path = tile_path(source, zoom, x, y)

            if not path.is_file():
                raise FileNotFoundError(path)

            content = path.read_bytes()

            actual_hash = hashlib.sha256(
                content
            ).hexdigest()

            if actual_hash != record["sha256"]:
                raise ValueError(
                    f"Tile checksum mismatch: {path}"
                )

            tile = decode_png(content)

            row = (y - y_min) * TILE_SIZE

            col = (x - x_min) * TILE_SIZE

            result[
                row:row + TILE_SIZE,
                col:col + TILE_SIZE,
            ] = tile

            loaded += 1

    print(
        source,
        "loaded tiles:", loaded,
        "valid pixels:",
        int(np.count_nonzero(result != NODATA)),
    )

    return result, transform


def write_raster(path, array, transform, nodata):

    path.parent.mkdir(
        parents=True,
        exist_ok=True,
    )

    with rasterio.open(
        path,
        "w",
        driver="GTiff",
        width=array.shape[1],
        height=array.shape[0],
        count=1,
        dtype=array.dtype,
        crs=CRS,
        transform=transform,
        nodata=nodata,
        compress="deflate",
        tiled=True,
    ) as dataset:

        dataset.write(array, 1)

        dataset.update_tags(
            provider="GSI Japan",
            project="PhotoCycle",
        )


def sha256(path):

    return hashlib.sha256(
        path.read_bytes()
    ).hexdigest()


def main():

    manifest_path = RAW_DIR / "download_manifest.json"

    manifest_data = json.loads(
        manifest_path.read_text(encoding="utf-8")
    )

    manifest = {
        (
            record["source"],
            record["zoom"],
            record["x"],
            record["y"],
        ): record
        for record in manifest_data["records"]
    }

    (
        width,
        height,
        transform,
        *_,
    ) = create_grid(TARGET_ZOOM)

    merged = np.full(
        (height, width),
        NODATA,
        dtype=np.float32,
    )

    source_map = np.zeros(
        (height, width),
        dtype=np.uint8,
    )

    for source, zoom, source_id in SOURCES:

        values, source_transform = load_source(
            source,
            zoom,
            manifest,
        )

        if (
            values.shape == merged.shape
            and source_transform == transform
        ):

            aligned = values

        else:

            aligned = np.full_like(
                merged,
                NODATA,
            )

            reproject(
                source=values,
                destination=aligned,
                src_transform=source_transform,
                src_crs=CRS,
                src_nodata=NODATA,
                dst_transform=transform,
                dst_crs=CRS,
                dst_nodata=NODATA,
                resampling=Resampling.nearest,
            )

        valid = (
            np.isfinite(aligned)
            & (aligned != NODATA)
        )

        fill = (source_map == 0) & valid

        merged[fill] = aligned[fill]

        source_map[fill] = source_id

        print(
            source,
            "accepted pixels:",
            int(np.count_nonzero(fill)),
        )

    valid = source_map != 0

    if not np.any(valid):
        raise RuntimeError("No valid DEM data")

    assert np.array_equal(
        merged == NODATA,
        source_map == 0,
    )

    write_raster(
        DEM_PATH,
        merged,
        transform,
        NODATA,
    )

    write_raster(
        SOURCE_PATH,
        source_map,
        transform,
        0,
    )

    total = merged.size

    valid_count = int(np.count_nonzero(valid))

    counts = {
        source: int(
            np.count_nonzero(source_map == source_id)
        )
        for source, _, source_id in SOURCES
    }

    metadata = {
        "dataset": "Yokohama merged GSI DEM",
        "provider": "Geospatial Information Authority of Japan",
        "source_documentation": (
            "https://maps.gsi.go.jp/development/demtile.html"
        ),
        "created_at_utc": datetime.now(
            timezone.utc
        ).isoformat(),
        "downloaded_at_utc": manifest_data[
            "created_at_utc"
        ],
        "horizontal_crs": CRS,
        "height_unit": "metre",
        "vertical_reference": "orthometric",
        "vertical_epoch_verified": False,
        "target_zoom": TARGET_ZOOM,
        "width": width,
        "height": height,
        "pixel_resolution_projected_m": (
            pixel_resolution(TARGET_ZOOM)
        ),
        "transform": list(transform)[:6],
        "nodata": NODATA,
        "total_pixels": total,
        "valid_pixels": valid_count,
        "nodata_pixels": total - valid_count,
        "valid_percent": 100.0 * valid_count / total,
        "min_elevation_m": float(merged[valid].min()),
        "max_elevation_m": float(merged[valid].max()),
        "mean_elevation_m": float(merged[valid].mean()),
        "source_pixel_counts": counts,
        "source_codes": {
            "0": "nodata",
            **{
                str(source_id): source
                for source, _, source_id in SOURCES
            },
        },
        "resampling": "nearest",
        "files": {
            "dem": {
                "name": DEM_PATH.name,
                "size_bytes": DEM_PATH.stat().st_size,
                "sha256": sha256(DEM_PATH),
            },
            "source": {
                "name": SOURCE_PATH.name,
                "size_bytes": SOURCE_PATH.stat().st_size,
                "sha256": sha256(SOURCE_PATH),
            },
        },
        "source_tiles": manifest_data["records"],
    }

    METADATA_PATH.parent.mkdir(
        parents=True,
        exist_ok=True,
    )

    METADATA_PATH.write_text(
        json.dumps(
            metadata,
            ensure_ascii=False,
            indent=2,
        ),
        encoding="utf-8",
    )

    print()
    print("=" * 70)
    print("DEM BUILD SUMMARY")
    print("=" * 70)
    print("Shape:", merged.shape)
    print("CRS:", CRS)
    print("Resolution:", pixel_resolution(TARGET_ZOOM))
    print("Total pixels:", total)
    print("Valid pixels:", valid_count)
    print("NoData pixels:", total - valid_count)
    print("Valid percent:", metadata["valid_percent"])
    print("Minimum elevation:", metadata["min_elevation_m"])
    print("Maximum elevation:", metadata["max_elevation_m"])
    print("Source counts:", counts)
    print("DEM:", DEM_PATH)
    print("Source raster:", SOURCE_PATH)
    print("Metadata:", METADATA_PATH)
    print("PASS: DEM build completed")


if __name__ == "__main__":
    main()
