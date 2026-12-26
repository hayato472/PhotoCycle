"""Download and verify the GSIGEO2011 grid."""

import argparse
import os
import sys
import tempfile
import time

from pathlib import Path
from urllib.request import Request, urlopen

from config import (
    DATASET_NAME,
    DOWNLOAD_URL,
    GRID_PATH,
    RAW_GEOID_DIR,
    EXPECTED_SIZE_BYTES,
    DOWNLOAD_TIMEOUT_SECONDS,
    DOWNLOAD_CHUNK_SIZE,
)

from verify_geoid import verify_geoid


def download_grid(
    destination: Path,
) -> None:
    """Download the grid to a temporary file."""

    request = Request(
        DOWNLOAD_URL,
        headers={
            "User-Agent": (
                "PhotoCycle-GeoidDownloader/1.0"
            ),
        },
    )

    downloaded_bytes = 0

    with urlopen(
        request,
        timeout=DOWNLOAD_TIMEOUT_SECONDS,
    ) as response:

        content_length = response.headers.get(
            "Content-Length"
        )

        if content_length is not None:

            reported_size = int(content_length)

            if reported_size != EXPECTED_SIZE_BYTES:
                raise ValueError(
                    f"Unexpected Content-Length: "
                    f"{reported_size}"
                )

        with destination.open("wb") as file:

            while True:

                chunk = response.read(
                    DOWNLOAD_CHUNK_SIZE
                )

                if not chunk:
                    break

                downloaded_bytes += len(chunk)

                if downloaded_bytes > EXPECTED_SIZE_BYTES:
                    raise ValueError(
                        "Download exceeded expected size."
                    )

                file.write(chunk)

                progress = (
                    downloaded_bytes
                    / EXPECTED_SIZE_BYTES
                    * 100
                )

                print(
                    f"\rDownloaded: "
                    f"{downloaded_bytes:,} / "
                    f"{EXPECTED_SIZE_BYTES:,} bytes "
                    f"({progress:.1f}%)",
                    end="",
                    flush=True,
                )

    print()

    if downloaded_bytes != EXPECTED_SIZE_BYTES:
        raise ValueError(
            f"Incomplete download: "
            f"{downloaded_bytes} bytes"
        )


def prepare_grid(
    force: bool = False,
) -> Path:
    """Prepare a verified local geoid grid."""

    RAW_GEOID_DIR.mkdir(
        parents=True,
        exist_ok=True,
    )

    if GRID_PATH.exists() and not force:

        print("Existing grid found.")

        try:
            verify_geoid(GRID_PATH)

        except Exception as error:

            raise RuntimeError(
                "Existing grid failed verification. "
                "Use --force to download it again."
            ) from error

        print("Existing grid verification: PASS")
        print("Download skipped.")

        return GRID_PATH

    print(f"Dataset: {DATASET_NAME}")
    print(f"Source: {DOWNLOAD_URL}")
    print(f"Destination: {GRID_PATH}")

    start_time = time.perf_counter()

    temporary_path = None

    try:

        with tempfile.NamedTemporaryFile(
            prefix=f"{GRID_PATH.stem}.",
            suffix=".tif.part",
            dir=RAW_GEOID_DIR,
            delete=False,
        ) as temporary_file:

            temporary_path = Path(
                temporary_file.name
            )

        download_grid(temporary_path)

        print("Verifying downloaded grid...")

        verify_geoid(temporary_path)

        os.replace(
            temporary_path,
            GRID_PATH,
        )

        elapsed = (
            time.perf_counter() - start_time
        )

        print("Download verification: PASS")
        print(f"Saved: {GRID_PATH}")
        print(f"Elapsed: {elapsed:.3f} seconds")

        return GRID_PATH

    finally:

        if temporary_path is not None:
            temporary_path.unlink(
                missing_ok=True
            )


def main() -> int:

    parser = argparse.ArgumentParser(
        description=(
            "Download the GSIGEO2011 geoid grid."
        )
    )

    parser.add_argument(
        "--force",
        action="store_true",
        help=(
            "Download again even if the "
            "grid already exists."
        ),
    )

    args = parser.parse_args()

    try:

        prepare_grid(
            force=args.force,
        )

        return 0

    except Exception as error:

        print(
            f"Download failed: {error}",
            file=sys.stderr,
        )

        return 1


if __name__ == "__main__":
    sys.exit(main())