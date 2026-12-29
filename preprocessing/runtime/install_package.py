import argparse
import hashlib
import json
import os
import shutil
import zipfile

from pathlib import Path
from tempfile import TemporaryDirectory

from preprocessing.runtime.manifest import (
    ROOT_DIR,
    RUNTIME_FILES,
)

from preprocessing.runtime.verify_package import (
    verify_package,
    PackageVerificationError,
)


CHUNK_SIZE = 1024 * 1024


class PackageInstallationError(RuntimeError):
    pass


def calculate_sha256(path):

    digest = hashlib.sha256()

    with path.open("rb") as source:

        while chunk := source.read(CHUNK_SIZE):
            digest.update(chunk)

    return digest.hexdigest()


def validate_destination(root, relative_path):

    destination = root / relative_path

    current = root

    for part in Path(relative_path).parts:

        current = current / part

        if current.is_symlink():

            raise PackageInstallationError(
                f"Symbolic link detected: {current}"
            )

        if (
            current != destination
            and current.exists()
            and not current.is_dir()
        ):

            raise PackageInstallationError(
                f"Invalid parent directory: {current}"
            )

    if not destination.resolve().is_relative_to(root):

        raise PackageInstallationError(
            f"Destination outside installation root: "
            f"{relative_path}"
        )

    return destination


def matches_record(path, record):

    return (
        path.is_file()
        and not path.is_symlink()
        and path.stat().st_size == record["size_bytes"]
        and calculate_sha256(path) == record["sha256"]
    )


def create_installation_plan(root, manifest):

    install_records = []
    skipped_records = []
    conflicts = []

    for record in manifest["files"]:

        relative_path = record["path"]

        destination = validate_destination(
            root,
            relative_path,
        )

        if not destination.exists():

            install_records.append(record)

        elif matches_record(destination, record):

            skipped_records.append(record)

        else:

            conflicts.append(relative_path)

    if conflicts:

        raise PackageInstallationError(
            "Conflicting existing files:\n"
            + "\n".join(conflicts)
            + "\nNo existing data was overwritten."
        )

    return install_records, skipped_records


def stage_package(package_path, staging_root, manifest):

    with zipfile.ZipFile(package_path, "r") as archive:

        for record in manifest["files"]:

            relative_path = record["path"]

            destination = staging_root / relative_path

            destination.parent.mkdir(
                parents=True,
                exist_ok=True,
            )

            digest = hashlib.sha256()

            size = 0

            with (
                archive.open(relative_path) as source,
                destination.open("xb") as target,
            ):

                while chunk := source.read(CHUNK_SIZE):

                    size += len(chunk)

                    if size > record["size_bytes"]:

                        raise PackageInstallationError(
                            f"Unexpected file size: "
                            f"{relative_path}"
                        )

                    target.write(chunk)
                    digest.update(chunk)

            if (
                size != record["size_bytes"]
                or digest.hexdigest() != record["sha256"]
            ):

                raise PackageInstallationError(
                    f"Staged file verification failed: "
                    f"{relative_path}"
                )


def verify_installed_files(root, manifest):

    for record in manifest["files"]:

        relative_path = record["path"]

        destination = validate_destination(
            root,
            relative_path,
        )

        if not matches_record(destination, record):

            raise PackageInstallationError(
                f"Installed file verification failed: "
                f"{relative_path}"
            )

        print(f"VERIFIED: {relative_path}")


def install_package(
    package_path,
    root=ROOT_DIR,
    *,
    dry_run=False,
):

    package_path = Path(package_path).resolve()
    root = Path(root).resolve()

    if not root.is_dir():

        raise PackageInstallationError(
            f"Installation root does not exist: {root}"
        )

    manifest = verify_package(package_path)

    install_records, skipped_records = (
        create_installation_plan(root, manifest)
    )

    print("\n=== Installation Plan ===")
    print(f"Package: {package_path}")
    print(f"Installation root: {root}")
    print(f"New files: {len(install_records)}")
    print(f"Identical files: {len(skipped_records)}")

    for record in install_records:

        print(f"INSTALL: {record['path']}")

    for record in skipped_records:

        print(f"SKIP: {record['path']}")

    summary = {
        "package_name": manifest["package_name"],
        "source_git_commit": manifest["source_git_commit"],
        "installed_count": 0,
        "planned_install_count": len(install_records),
        "skipped_count": len(skipped_records),
        "dry_run": dry_run,
    }

    if dry_run:

        print("\nPASS: Dry run completed.")
        print("No files were installed.")

        return summary

    created_files = []

    with TemporaryDirectory(
        prefix=".photocycle-install-",
        dir=root,
    ) as temporary_directory:

        staging_root = Path(temporary_directory)

        stage_package(
            package_path,
            staging_root,
            manifest,
        )

        try:

            for record in install_records:

                relative_path = record["path"]

                destination = validate_destination(
                    root,
                    relative_path,
                )

                destination.parent.mkdir(
                    parents=True,
                    exist_ok=True,
                )

                destination = validate_destination(
                    root,
                    relative_path,
                )

                source = staging_root / relative_path

                # Publish the verified file without
                # overwriting an existing destination.
                os.link(source, destination)

                created_files.append(destination)

                print(f"INSTALLED: {relative_path}")

            verify_installed_files(
                root,
                manifest,
            )

        except BaseException:

            print("\nInstallation failed. Rolling back.")

            for destination in reversed(created_files):

                try:

                    relative_path = destination.relative_to(root)
                    source = staging_root / relative_path

                    if (
                        not destination.is_symlink()
                        and destination.exists()
                        and os.path.samefile(source, destination)
                    ):

                        destination.unlink()

                except OSError as error:

                    print(
                        f"WARNING: Rollback failed: "
                        f"{destination}: {error}"
                    )

            raise

    summary["installed_count"] = len(created_files)

    print("\n=== Installation Summary ===")

    print(
        json.dumps(
            summary,
            ensure_ascii=False,
            indent=2,
        )
    )

    print("PASS: Runtime package installed successfully.")

    return summary


def main():

    parser = argparse.ArgumentParser(
        description="Install PhotoCycle runtime data."
    )

    parser.add_argument(
        "package",
        type=Path,
    )

    parser.add_argument(
        "--root",
        type=Path,
        default=ROOT_DIR,
        help="Installation root directory.",
    )

    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Check installation without writing files.",
    )

    args = parser.parse_args()

    try:

        install_package(
            package_path=args.package,
            root=args.root,
            dry_run=args.dry_run,
        )

    except (
        PackageVerificationError,
        PackageInstallationError,
        OSError,
        ValueError,
        zipfile.BadZipFile,
        RuntimeError,
    ) as error:

        parser.exit(
            status=1,
            message=f"FAIL: {error}\n",
        )


if __name__ == "__main__":
    main()
