import hashlib
import time

from config import (
    ARCHIVE_PATH,
    ARCHIVE_MD5,
    ARCHIVE_SIZE_BYTES
)


def verify_archive():

    start = time.perf_counter()

    if not ARCHIVE_PATH.is_file():
        raise FileNotFoundError(
            f"Archive not found: {ARCHIVE_PATH}"
        )

    actual_size = ARCHIVE_PATH.stat().st_size

    print("=== Archive verification ===")
    print("Archive:", ARCHIVE_PATH.name)
    print("Expected size:", ARCHIVE_SIZE_BYTES)
    print("Actual size:", actual_size)

    if actual_size != ARCHIVE_SIZE_BYTES:
        raise ValueError("Archive size mismatch")

    print("File size: PASS")

    md5 = hashlib.md5()

    with ARCHIVE_PATH.open("rb") as f:

        while chunk := f.read(8 * 1024 * 1024):
            md5.update(chunk)

    actual_md5 = md5.hexdigest()

    print("Expected MD5:", ARCHIVE_MD5)
    print("Actual MD5:", actual_md5)

    if actual_md5 != ARCHIVE_MD5:
        raise ValueError("Archive MD5 mismatch")

    print("MD5: PASS")

    print(
        "Elapsed seconds:",
        round(time.perf_counter() - start, 3)
    )

    print("Result: PASS")

    return actual_md5


if __name__ == "__main__":
    verify_archive()