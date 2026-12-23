import hashlib
import shutil
import time
from urllib.request import Request, urlopen

from config import (
    ARCHIVE_PATH,
    ARCHIVE_DOWNLOAD_URL,
    ARCHIVE_SIZE_BYTES,
    ARCHIVE_MD5
)

from verify_archive import verify_archive


CHUNK_SIZE = 8 * 1024 * 1024


def download_archive():

    start = time.perf_counter()

    ARCHIVE_PATH.parent.mkdir(
        parents=True,
        exist_ok=True
    )

    # Reuse an existing valid archive

    if ARCHIVE_PATH.exists():

        print("Existing archive found.")

        verify_archive()

        print("Download skipped.")
        print("Result: PASS")

        return ARCHIVE_PATH

    # Temporary download file

    temporary_path = ARCHIVE_PATH.with_suffix(
        ".zip.part"
    )

    free_bytes = shutil.disk_usage(
        ARCHIVE_PATH.parent
    ).free

    if free_bytes < ARCHIVE_SIZE_BYTES:
        raise RuntimeError(
            "Insufficient disk space"
        )

    print("=== PLATEAU download ===")
    print("URL:", ARCHIVE_DOWNLOAD_URL)
    print("Destination:", ARCHIVE_PATH)

    request = Request(
        ARCHIVE_DOWNLOAD_URL,
        headers={
            "User-Agent": "PhotoCycle/1.0",
            "Accept-Encoding": "identity"
        }
    )

    downloaded = 0
    md5 = hashlib.md5()
    last_print = time.perf_counter()

    try:

        with urlopen(
            request,
            timeout=120
        ) as response:

            content_length = response.headers.get(
                "Content-Length"
            )

            if content_length is not None:

                if int(content_length) != ARCHIVE_SIZE_BYTES:
                    raise ValueError(
                        "Unexpected Content-Length"
                    )

            with temporary_path.open("wb") as f:

                while chunk := response.read(CHUNK_SIZE):

                    downloaded += len(chunk)

                    if downloaded > ARCHIVE_SIZE_BYTES:
                        raise ValueError(
                            "Downloaded file exceeds expected size"
                        )

                    f.write(chunk)
                    md5.update(chunk)

                    now = time.perf_counter()

                    if now - last_print >= 2:

                        progress = (
                            downloaded
                            / ARCHIVE_SIZE_BYTES
                            * 100
                        )

                        speed = (
                            downloaded
                            / max(now - start, 0.001)
                            / 1024**2
                        )

                        print(
                            f"{progress:6.2f}% | "
                            f"{downloaded / 1024**2:,.1f} MiB | "
                            f"{speed:.2f} MiB/s",
                            flush=True
                        )

                        last_print = now

        if downloaded != ARCHIVE_SIZE_BYTES:
            raise ValueError(
                "Downloaded file size mismatch"
            )

        actual_md5 = md5.hexdigest()

        if actual_md5 != ARCHIVE_MD5:
            raise ValueError(
                "Downloaded file MD5 mismatch"
            )

        temporary_path.replace(ARCHIVE_PATH)

    except BaseException:

        temporary_path.unlink(missing_ok=True)

        raise

    print("File size: PASS")
    print("MD5: PASS")
    print("Archive:", ARCHIVE_PATH)

    print(
        "Elapsed seconds:",
        round(time.perf_counter() - start, 3)
    )

    print("Result: PASS")

    return ARCHIVE_PATH


if __name__ == "__main__":
    download_archive()