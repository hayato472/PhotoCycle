import argparse
import hashlib
import json
import subprocess
import zipfile

from datetime import datetime, timezone
from pathlib import Path
from tempfile import TemporaryDirectory

from preprocessing.runtime.manifest import (
    PACKAGE_NAME,
    ROOT_DIR,
    RUNTIME_FILES,
    SCHEMA_VERSION,
)


CHUNK_SIZE = 1024 * 1024


def calculate_sha256(path):

    digest = hashlib.sha256()

    with path.open("rb") as file:

        while chunk := file.read(CHUNK_SIZE):
            digest.update(chunk)

    return digest.hexdigest()


def get_git_commit(root):

    result = subprocess.run(
        ["git", "rev-parse", "HEAD"],
        cwd=root,
        capture_output=True,
        text=True,
        check=True,
    )

    return result.stdout.strip()


def collect_files(root):

    records = []
    missing = []

    for relative_path in RUNTIME_FILES:

        path = root / relative_path

        if not path.is_file():
            missing.append(relative_path)
            continue

        if not path.resolve().is_relative_to(root.resolve()):
            raise ValueError(
                f"File outside repository: {relative_path}"
            )

        size = path.stat().st_size

        if size <= 0:
            raise ValueError(
                f"Empty runtime file: {relative_path}"
            )

        records.append({
            "path": relative_path,
            "size_bytes": size,
            "sha256": calculate_sha256(path),
        })

    if missing:

        raise FileNotFoundError(
            "Missing runtime files:\n"
            + "\n".join(missing)
        )

    return records


def build_package(root, output):

    root = root.resolve()
    output = output.resolve()

    if output.exists():
        raise FileExistsError(output)

    records = collect_files(root)

    total_size = sum(
        record["size_bytes"]
        for record in records
    )

    manifest = {
        "schema_version": SCHEMA_VERSION,
        "package_name": PACKAGE_NAME,
        "created_at_utc": datetime.now(
            timezone.utc
        ).isoformat(),
        "source_git_commit": get_git_commit(root),
        "file_count": len(records),
        "total_size_bytes": total_size,
        "files": records,
    }

    output.parent.mkdir(
        parents=True,
        exist_ok=True,
    )

    with TemporaryDirectory(
        dir=output.parent
    ) as temp_dir:

        temporary_zip = (
            Path(temp_dir) / output.name
        )

        with zipfile.ZipFile(
            temporary_zip,
            mode="w",
            compression=zipfile.ZIP_DEFLATED,
            compresslevel=6,
        ) as archive:

            for record in records:

                relative_path = record["path"]

                digest = hashlib.sha256()
                size = 0

                with (
                    (root / relative_path).open("rb") as source,
                    archive.open(relative_path, "w") as target,
                ):
                    while chunk := source.read(CHUNK_SIZE):
                        target.write(chunk)
                        digest.update(chunk)
                        size += len(chunk)

                if (
                    size != record["size_bytes"]
                    or digest.hexdigest() != record["sha256"]
                ):
                    raise RuntimeError(
                        f"File changed during packaging: {relative_path}"
                    )

                print(
                    f"Added: {relative_path}"
                    f" ({size:,} bytes)"
                )

            archive.writestr(
                "runtime_manifest.json",
                json.dumps(
                    manifest,
                    ensure_ascii=False,
                    indent=2,
                ) + "\n",
            )

        with zipfile.ZipFile(
            temporary_zip,
            mode="r",
        ) as archive:

            corrupted = archive.testzip()

            if corrupted is not None:
                raise RuntimeError(
                    f"Corrupted ZIP member: {corrupted}"
                )

        temporary_zip.rename(output)

    archive_size = output.stat().st_size

    print("\n=== Runtime Package Summary ===")
    print(f"Output: {output}")
    print(f"Files: {len(records)}")
    print(f"Original size: {total_size:,} bytes")
    print(f"ZIP size: {archive_size:,} bytes")
    print(f"ZIP SHA-256: {calculate_sha256(output)}")
    print(
        f"Compression ratio: "
        f"{archive_size / total_size:.4f}"
    )
    print("PASS: Package created successfully.")

    return manifest


def main():

    parser = argparse.ArgumentParser(
        description="Build PhotoCycle runtime data package."
    )

    parser.add_argument(
        "--output",
        type=Path,
        default=Path("/tmp") / f"{PACKAGE_NAME}.zip",
    )

    args = parser.parse_args()

    build_package(
        root=ROOT_DIR,
        output=args.output,
    )


if __name__ == "__main__":
    main()
