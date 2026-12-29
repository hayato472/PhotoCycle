import hashlib
import importlib
import json
import zipfile

from datetime import datetime, timezone
from pathlib import Path
from unittest.mock import patch

import pytest

from preprocessing.runtime.manifest import (
    PACKAGE_NAME,
    RUNTIME_FILES,
    SCHEMA_VERSION,
)

from preprocessing.runtime.install_package import (
    install_package,
    PackageInstallationError,
)

from preprocessing.runtime.verify_package import (
    PackageVerificationError,
)


installer = importlib.import_module(
    "preprocessing.runtime.install_package"
)


def create_test_package(path):

    records = []
    contents = {}

    with zipfile.ZipFile(
        path,
        "w",
        compression=zipfile.ZIP_DEFLATED,
    ) as archive:

        for index, relative_path in enumerate(
            RUNTIME_FILES
        ):

            content = (
                f"PhotoCycle test data {index}\n"
                f"{relative_path}\n"
            ).encode("utf-8")

            contents[relative_path] = content

            records.append({
                "path": relative_path,
                "size_bytes": len(content),
                "sha256": hashlib.sha256(
                    content
                ).hexdigest(),
            })

            archive.writestr(
                relative_path,
                content,
            )

        manifest = {
            "schema_version": SCHEMA_VERSION,
            "package_name": PACKAGE_NAME,
            "created_at_utc": datetime.now(
                timezone.utc
            ).isoformat(),
            "source_git_commit": "0" * 40,
            "file_count": len(records),
            "total_size_bytes": sum(
                record["size_bytes"]
                for record in records
            ),
            "files": records,
        }

        archive.writestr(
            "runtime_manifest.json",
            json.dumps(manifest),
        )

    return contents


@pytest.fixture
def environment(tmp_path):

    root = tmp_path / "installation"

    root.mkdir()

    package = tmp_path / "runtime.zip"

    contents = create_test_package(package)

    return root, package, contents


def write_file(root, relative_path, content):

    path = root / relative_path

    path.parent.mkdir(
        parents=True,
        exist_ok=True,
    )

    path.write_bytes(content)

    return path


def installed_files(root):

    return {
        path.relative_to(root).as_posix()
        for path in root.rglob("*")
        if path.is_file()
        and not path.is_symlink()
    }


def assert_all_files(root, contents):

    for relative_path, content in contents.items():

        path = root / relative_path

        assert path.is_file()

        assert not path.is_symlink()

        assert path.read_bytes() == content


def assert_no_staging_directory(root):

    assert not list(
        root.glob(".photocycle-install-*")
    )


# I01: Fresh installation.

def test_fresh_installation(environment):

    root, package, contents = environment

    result = install_package(
        package,
        root=root,
    )

    assert result["installed_count"] == 15

    assert result["skipped_count"] == 0

    assert installed_files(root) == set(
        RUNTIME_FILES
    )

    assert_all_files(root, contents)

    assert_no_staging_directory(root)


# I02: Reinstallation.

def test_reinstallation(environment):

    root, package, contents = environment

    install_package(
        package,
        root=root,
    )

    before = {
        name: (
            (root / name).stat().st_ino,
            (root / name).stat().st_mtime_ns,
        )
        for name in RUNTIME_FILES
    }

    result = install_package(
        package,
        root=root,
    )

    after = {
        name: (
            (root / name).stat().st_ino,
            (root / name).stat().st_mtime_ns,
        )
        for name in RUNTIME_FILES
    }

    assert result["installed_count"] == 0

    assert result["skipped_count"] == 15

    assert before == after

    assert_all_files(root, contents)


# I03: Dry run.

def test_dry_run(environment):

    root, package, _ = environment

    result = install_package(
        package,
        root=root,
        dry_run=True,
    )

    assert result["dry_run"] is True

    assert result["planned_install_count"] == 15

    assert result["installed_count"] == 0

    assert list(root.iterdir()) == []


# I04: Partial installation.

def test_partial_installation(environment):

    root, package, contents = environment

    existing = RUNTIME_FILES[:5]

    for name in existing:

        write_file(
            root,
            name,
            contents[name],
        )

    before = {
        name: (root / name).stat().st_ino
        for name in existing
    }

    result = install_package(
        package,
        root=root,
    )

    assert result["installed_count"] == 10

    assert result["skipped_count"] == 5

    for name in existing:

        assert (
            root / name
        ).stat().st_ino == before[name]

    assert_all_files(root, contents)


# I05: Conflicting existing file.

def test_conflicting_file(environment):

    root, package, _ = environment

    name = RUNTIME_FILES[-1]

    original = b"Existing user data"

    path = write_file(
        root,
        name,
        original,
    )

    with pytest.raises(
        PackageInstallationError,
        match="Conflicting existing files",
    ):

        install_package(
            package,
            root=root,
        )

    assert path.read_bytes() == original

    assert installed_files(root) == {name}

    assert_no_staging_directory(root)


# I06: Directory at file destination.

def test_directory_at_file_destination(
    environment,
):

    root, package, _ = environment

    path = root / RUNTIME_FILES[-1]

    path.mkdir(
        parents=True,
    )

    with pytest.raises(
        PackageInstallationError,
        match="Conflicting existing files",
    ):

        install_package(
            package,
            root=root,
        )

    assert path.is_dir()

    assert installed_files(root) == set()


# I07: Parent directory conflict.

def test_parent_directory_conflict(environment):

    root, package, _ = environment

    path = root / "data"

    path.write_bytes(b"Existing file")

    with pytest.raises(
        PackageInstallationError,
        match="Invalid parent directory",
    ):

        install_package(
            package,
            root=root,
        )

    assert path.read_bytes() == b"Existing file"

    assert installed_files(root) == {"data"}


# I08: Symbolic link at file destination.

def test_file_symbolic_link(
    environment,
    tmp_path,
):

    root, package, _ = environment

    outside = tmp_path / "outside.txt"

    outside.write_bytes(b"External data")

    path = root / RUNTIME_FILES[-1]

    path.parent.mkdir(
        parents=True,
    )

    path.symlink_to(outside)

    with pytest.raises(
        PackageInstallationError,
        match="Symbolic link detected",
    ):

        install_package(
            package,
            root=root,
        )

    assert path.is_symlink()

    assert outside.read_bytes() == b"External data"

    assert installed_files(root) == set()


# I09: Symbolic link at parent directory.

def test_directory_symbolic_link(
    environment,
    tmp_path,
):

    root, package, _ = environment

    outside = tmp_path / "outside"

    outside.mkdir()

    path = root / "data"

    path.symlink_to(
        outside,
        target_is_directory=True,
    )

    with pytest.raises(
        PackageInstallationError,
        match="Symbolic link detected",
    ):

        install_package(
            package,
            root=root,
        )

    assert path.is_symlink()

    assert list(outside.iterdir()) == []


# I10: Invalid ZIP.

def test_corrupted_zip(environment):

    root, package, _ = environment

    package.write_bytes(
        b"Not a valid ZIP archive"
    )

    with pytest.raises(zipfile.BadZipFile):

        install_package(
            package,
            root=root,
        )

    assert list(root.iterdir()) == []


# I11: Missing package.

def test_missing_package(environment):

    root, package, _ = environment

    package.unlink()

    with pytest.raises(
        PackageVerificationError,
        match="Package not found",
    ):

        install_package(
            package,
            root=root,
        )

    assert list(root.iterdir()) == []


# I12: Missing installation root.

def test_missing_installation_root(environment):

    root, package, _ = environment

    missing_root = root / "missing"

    with pytest.raises(
        PackageInstallationError,
        match="Installation root does not exist",
    ):

        install_package(
            package,
            root=missing_root,
        )

    assert not missing_root.exists()


# I13: Rollback after a publishing error.

def test_installation_rollback(environment):

    root, package, _ = environment

    original_link = installer.os.link

    call_count = 0

    def failing_link(source, destination):

        nonlocal call_count

        call_count += 1

        if call_count == 4:

            raise OSError(
                "Simulated publishing failure"
            )

        return original_link(
            source,
            destination,
        )

    with patch.object(
        installer.os,
        "link",
        side_effect=failing_link,
    ):

        with pytest.raises(
            OSError,
            match="Simulated publishing failure",
        ):

            install_package(
                package,
                root=root,
            )

    assert call_count == 4

    assert installed_files(root) == set()

    assert_no_staging_directory(root)


# I14: Rollback after final verification failure.

def test_verification_rollback(environment):

    root, package, _ = environment

    with patch.object(
        installer,
        "verify_installed_files",
        side_effect=PackageInstallationError(
            "Simulated verification failure"
        ),
    ):

        with pytest.raises(
            PackageInstallationError,
            match="Simulated verification failure",
        ):

            install_package(
                package,
                root=root,
            )

    assert installed_files(root) == set()

    assert_no_staging_directory(root)


# I15: Preserve existing files during rollback.

def test_rollback_preserves_existing_files(
    environment,
):

    root, package, contents = environment

    existing = RUNTIME_FILES[:3]

    for name in existing:

        write_file(
            root,
            name,
            contents[name],
        )

    before = {
        name: (root / name).stat().st_ino
        for name in existing
    }

    with patch.object(
        installer,
        "verify_installed_files",
        side_effect=PackageInstallationError(
            "Simulated verification failure"
        ),
    ):

        with pytest.raises(
            PackageInstallationError,
            match="Simulated verification failure",
        ):

            install_package(
                package,
                root=root,
            )

    assert installed_files(root) == set(existing)

    for name in existing:

        assert (
            root / name
        ).read_bytes() == contents[name]

        assert (
            root / name
        ).stat().st_ino == before[name]

    assert_no_staging_directory(root)


# I16: Preserve unrelated files.

def test_preserve_unrelated_files(environment):

    root, package, contents = environment

    relative_path = "data/user_notes.txt"

    original = b"Unrelated user data"

    path = write_file(
        root,
        relative_path,
        original,
    )

    result = install_package(
        package,
        root=root,
    )

    assert result["installed_count"] == 15

    assert path.read_bytes() == original

    assert installed_files(root) == (
        set(RUNTIME_FILES) | {relative_path}
    )

    assert_all_files(root, contents)
