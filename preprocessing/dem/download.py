import hashlib
import json
import time

from datetime import datetime, timezone

import httpx

from config import (
    BASE_URL,
    RAW_DIR,
    SOURCES,
    REQUEST_TIMEOUT,
    REQUEST_INTERVAL,
    MAX_RETRIES,
)

from tile_utils import (
    enumerate_tiles,
    tile_path,
    decode_png,
)


def download_tile(client, source, zoom, x, y):

    path = tile_path(source, zoom, x, y)

    url = (
        f"{BASE_URL}/{source}_png/"
        f"{zoom}/{x}/{y}.png"
    )

    record = {
        "source": source,
        "zoom": zoom,
        "x": x,
        "y": y,
        "url": url,
    }

    if path.is_file():

        content = path.read_bytes()

        try:
            decode_png(content)

            return {
                **record,
                "status": "cached",
                "size_bytes": len(content),
                "sha256": hashlib.sha256(
                    content
                ).hexdigest(),
            }

        except Exception:
            print("Invalid cached tile:", path)

    for attempt in range(MAX_RETRIES):

        try:

            response = client.get(url)

            time.sleep(REQUEST_INTERVAL)

            if response.status_code == 404:

                return {
                    **record,
                    "status": "not_found",
                }

            response.raise_for_status()

            content = response.content

            decode_png(content)

            path.parent.mkdir(
                parents=True,
                exist_ok=True,
            )

            temporary = path.with_suffix(".png.part")

            temporary.write_bytes(content)

            temporary.replace(path)

            return {
                **record,
                "status": "downloaded",
                "size_bytes": len(content),
                "sha256": hashlib.sha256(
                    content
                ).hexdigest(),
            }

        except Exception as exc:

            if attempt + 1 == MAX_RETRIES:

                raise RuntimeError(
                    f"Download failed: {url}"
                ) from exc

            time.sleep(2 ** attempt)

    raise RuntimeError("Unexpected download failure")


def main():

    RAW_DIR.mkdir(
        parents=True,
        exist_ok=True,
    )

    records = []

    started = time.perf_counter()

    with httpx.Client(
        timeout=REQUEST_TIMEOUT,
        follow_redirects=True,
        headers={
            "User-Agent": "PhotoCycle DEM downloader"
        },
    ) as client:

        for source, zoom, source_id in SOURCES:

            tiles = enumerate_tiles(zoom)

            print()
            print("=" * 70)
            print(
                source,
                "zoom:", zoom,
                "tiles:", len(tiles),
            )
            print("=" * 70)

            for index, (x, y) in enumerate(
                tiles, start=1
            ):

                record = download_tile(
                    client,
                    source,
                    zoom,
                    x,
                    y,
                )

                records.append(record)

                print(
                    f"[{index}/{len(tiles)}] "
                    f"{x}/{y}: "
                    f"{record['status']}",
                    flush=True,
                )

    summary = {
        status: sum(
            record["status"] == status
            for record in records
        )
        for status in (
            "downloaded",
            "cached",
            "not_found",
        )
    }

    manifest = {
        "created_at_utc": datetime.now(
            timezone.utc
        ).isoformat(),
        "provider": "Geospatial Information Authority of Japan",
        "records": records,
        "summary": summary,
    }

    manifest_path = RAW_DIR / "download_manifest.json"

    manifest_path.write_text(
        json.dumps(
            manifest,
            ensure_ascii=False,
            indent=2,
        ),
        encoding="utf-8",
    )

    print()
    print("Summary:", summary)
    print("Total requests/tiles:", len(records))

    print(
        "Total PNG size:",
        round(
            sum(
                r.get("size_bytes", 0)
                for r in records
            ) / 1024 / 1024,
            3,
        ),
        "MiB",
    )

    print(
        "Elapsed:",
        round(time.perf_counter() - started, 2),
        "seconds",
    )

    print("Manifest:", manifest_path)
    print("PASS: DEM download completed")


if __name__ == "__main__":
    main()
