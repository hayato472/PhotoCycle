import json
import shutil
import time
from pathlib import Path
from urllib.request import Request, urlopen

from config import (
    BASE_URL,
    CHECKSUM_URL,
    CHUNK_SIZE,
    DATA_PROVIDER,
    DATASET_NAME,
    DOWNLOAD_TIMEOUT,
    EPHEMERIS_PATH,
    EPHEMERIS_URL,
    EXPECTED_SIZE_BYTES,
    METADATA_PATH,
    RAW_DIR,
    SOURCE_LAST_MODIFIED,
    create_output_directories,
)

from verify_ephemeris import verify_ephemeris


def download_ephemeris() -> dict:
    # 取得済みファイルがあれば再利用
    if EPHEMERIS_PATH.is_file():
        print("Existing ephemeris found.")
        print("Verifying existing file...")

        return verify_ephemeris(EPHEMERIS_PATH)

    # ディスク容量の確認
    free_bytes = shutil.disk_usage(RAW_DIR).free

    if free_bytes < EXPECTED_SIZE_BYTES:
        raise OSError("Insufficient disk space")

    # ダウンロード中の一時ファイル
    # Skyfieldが認識できるように拡張子を.bspにする
    temporary_path = EPHEMERIS_PATH.with_suffix(
        ".part.bsp"
    )
    request = Request(
        EPHEMERIS_URL,
        headers={
            "User-Agent": "PhotoCycle/1.0",
            "Accept-Encoding": "identity",
        },
    )

    downloaded_bytes = 0
    start_time = time.perf_counter()

    print(f"Downloading: {EPHEMERIS_URL}")

    try:
        with urlopen(
            request,
            timeout=DOWNLOAD_TIMEOUT,
        ) as response:

            content_length = response.headers.get(
                "Content-Length"
            )

            if content_length is not None:
                if int(content_length) != EXPECTED_SIZE_BYTES:
                    raise ValueError(
                        "Unexpected Content-Length"
                    )

            with temporary_path.open("wb") as file:
                while chunk := response.read(CHUNK_SIZE):
                    downloaded_bytes += len(chunk)

                    if downloaded_bytes > EXPECTED_SIZE_BYTES:
                        raise ValueError(
                            "Downloaded file exceeds expected size"
                        )

                    file.write(chunk)

                    progress = (
                        downloaded_bytes
                        / EXPECTED_SIZE_BYTES
                        * 100
                    )

                    print(
                        f"\rProgress: {progress:6.2f}% "
                        f"({downloaded_bytes:,} bytes)",
                        end="",
                        flush=True,
                    )

        print()

        if downloaded_bytes != EXPECTED_SIZE_BYTES:
            raise ValueError("Incomplete download")

        # 正式な保存先へ移動する前に検証
        report = verify_ephemeris(temporary_path)

        temporary_path.replace(EPHEMERIS_PATH)

        elapsed = time.perf_counter() - start_time

        print(f"Download completed: {elapsed:.3f} s")
        print(f"Saved to: {EPHEMERIS_PATH}")

        return report

    finally:
        # 失敗時に不完全なファイルを残さない
        if temporary_path.exists():
            temporary_path.unlink()


def write_metadata(report: dict) -> None:
    metadata = {
        "dataset": DATASET_NAME,
        "provider": DATA_PROVIDER,
        "source": BASE_URL,
        "download_url": EPHEMERIS_URL,
        "checksum_url": CHECKSUM_URL,
        "source_last_modified": SOURCE_LAST_MODIFIED,
        "file": str(
            Path("data")
            / "raw"
            / "astronomy"
            / EPHEMERIS_PATH.name
        ),
        "verification": report,
    }

    temporary_path = METADATA_PATH.with_suffix(
        ".json.tmp"
    )

    try:
        temporary_path.write_text(
            json.dumps(
                metadata,
                indent=2,
                ensure_ascii=False,
            ) + "\n",
            encoding="utf-8",
        )

        temporary_path.replace(METADATA_PATH)

    finally:
        if temporary_path.exists():
            temporary_path.unlink()

    print(f"Metadata saved: {METADATA_PATH}")


def main() -> None:
    create_output_directories()

    report = download_ephemeris()

    write_metadata(report)

    print()
    print("Astronomy data preparation: SUCCESS")


if __name__ == "__main__":
    main()