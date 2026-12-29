import argparse
import hashlib
import json
import re
import stat
import zipfile

from pathlib import Path

from preprocessing.runtime.manifest import (
    PACKAGE_NAME,
    RUNTIME_FILES,
    SCHEMA_VERSION,
)


CHUNK_SIZE = 1024 * 1024

MANIFEST_NAME = "runtime_manifest.json"

MAX_MANIFEST_SIZE = 1024 * 1024

MAX_TOTAL_SIZE = 512 * 1024 * 1024


class PackageVerificationError(ValueError):
    pass


def require(condition, message):

    if not condition:
        raise PackageVerificationError(message)


def verify_package(package_path):

    package_path = Path(package_path)

    require(
        package_path.is_file(),
        f"Package not found: {package_path}",
    )

    with zipfile.ZipFile(package_path, "r") as archive:

        members = archive.infolist()

        names = [
            member.filename
            for member in members
        ]

        expected_names = set(RUNTIME_FILES) | {
            MANIFEST_NAME
        }

        # Reject duplicate entries.
        require(
            len(names) == len(set(names)),
            "Duplicate ZIP entries detected.",
        )

        # Reject unexpected or missing entries.
        missing = expected_names - set(names)
        unexpected = set(names) - expected_names

        require(
            not missing,
            f"Missing ZIP entries: {sorted(missing)}",
        )

        require(
            not unexpected,
            f"Unexpected ZIP entries: {sorted(unexpected)}",
        )

        # Reject directories and symbolic links.
        for member in members:

            mode = member.external_attr >> 16

            require(
                not member.is_dir(),
                f"Unexpected directory: {member.filename}",
            )

            require(
                not stat.S_ISLNK(mode),
                f"Symbolic link detected: {member.filename}",
            )

        total_archive_size = sum(
            member.file_size
            for member in members
        )

        require(
            total_archive_size <= MAX_TOTAL_SIZE,
            "Uncompressed archive size exceeds limit.",
        )

        manifest_info = archive.getinfo(
            MANIFEST_NAME
        )

        require(
            manifest_info.file_size <= MAX_MANIFEST_SIZE,
            "Manifest exceeds size limit.",
        )

        manifest = json.loads(
            archive.read(MANIFEST_NAME)
        )

        require(
            isinstance(manifest, dict),
            "Manifest must be a JSON object.",
        )

        require(
            type(manifest.get("schema_version")) is int
            and manifest["schema_version"] == SCHEMA_VERSION,
            "Unsupported manifest schema version.",
        )

        require(
            manifest.get("package_name") == PACKAGE_NAME,
            "Invalid package name.",
        )

        commit = manifest.get("source_git_commit")

        require(
            isinstance(commit, str)
            and re.fullmatch(
                r"[0-9a-f]{40}|[0-9a-f]{64}",
                commit,
            ) is not None,
            "Invalid source Git commit.",
        )

        records = manifest.get("files")

        require(
            isinstance(records, list),
            "Invalid manifest file list.",
        )

        require(
            type(manifest.get("file_count")) is int
            and manifest["file_count"] == len(RUNTIME_FILES),
            "Invalid manifest file count.",
        )

        require(
            len(records) == len(RUNTIME_FILES),
            "Unexpected number of file records.",
        )

        verified_paths = set()

        total_verified_size = 0

        for record in records:

            require(
                isinstance(record, dict),
                "Invalid file record.",
            )

            relative_path = record.get("path")

            require(
                isinstance(relative_path, str)
                and relative_path in RUNTIME_FILES,
                f"Unexpected runtime path: {relative_path}",
            )

            require(
                relative_path not in verified_paths,
                f"Duplicate manifest path: {relative_path}",
            )

            expected_size = record.get("size_bytes")

            expected_hash = record.get("sha256")

            require(
                type(expected_size) is int
                and expected_size > 0,
                f"Invalid size: {relative_path}",
            )

            require(
                isinstance(expected_hash, str)
                and re.fullmatch(
                    r"[0-9a-f]{64}",
                    expected_hash,
                ) is not None,
                f"Invalid SHA-256: {relative_path}",
            )

            info = archive.getinfo(relative_path)

            require(
                info.file_size == expected_size,
                f"ZIP size mismatch: {relative_path}",
            )

            digest = hashlib.sha256()

            actual_size = 0

            with archive.open(relative_path) as source:

                while chunk := source.read(CHUNK_SIZE):

                    actual_size += len(chunk)

                    require(
                        actual_size <= expected_size,
                        f"File exceeds declared size: {relative_path}",
                    )

                    digest.update(chunk)

            require(
                actual_size == expected_size,
                f"File size mismatch: {relative_path}",
            )

            require(
                digest.hexdigest() == expected_hash,
                f"SHA-256 mismatch: {relative_path}",
            )

            verified_paths.add(relative_path)

            total_verified_size += actual_size

            print(
                f"PASS: {relative_path}"
                f" ({actual_size:,} bytes)"
            )

        require(
            verified_paths == set(RUNTIME_FILES),
            "Runtime file coverage mismatch.",
        )

        require(
            type(manifest.get("total_size_bytes")) is int
            and total_verified_size == manifest["total_size_bytes"],
            "Total size mismatch.",
        )

    print("\n=== Package Verification Summary ===")

    print(f"Package: {package_path}")

    print(f"Source commit: {commit}")

    print(f"Verified files: {len(verified_paths)}")

    print(
        f"Verified size: "
        f"{total_verified_size:,} bytes"
    )

    print("PASS: All runtime files verified.")

    return manifest


def main():

    parser = argparse.ArgumentParser(
        description="Verify PhotoCycle runtime package."
    )

    parser.add_argument(
        "package",
        type=Path,
    )

    args = parser.parse_args()

    try:

        verify_package(args.package)

    except (
        PackageVerificationError,
        OSError,
        zipfile.BadZipFile,
        ValueError,
        RuntimeError,
    ) as error:

        parser.exit(
            status=1,
            message=f"FAIL: {error}\n",
        )


if __name__ == "__main__":
    main()
