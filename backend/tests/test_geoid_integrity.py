"""Unit tests for geoid file and metadata integrity."""

import hashlib
import json

import pytest

from src.repository.geoid_repository import (
    GeoidRepository,
)


@pytest.fixture
def geoid_integrity_files(tmp_path, monkeypatch):
    """Create temporary files for integrity tests."""

    grid_path = tmp_path / "synthetic_geoid.tif"
    metadata_path = tmp_path / "synthetic_geoid.json"

    content = b"synthetic geoid data for integrity testing"

    grid_path.write_bytes(content)

    size_bytes = len(content)
    sha256 = hashlib.sha256(content).hexdigest()

    metadata = {
        "schema_version": 1,

        "dataset": {
            "name": "GSIGEO2011",
            "version": "2.1",
            "provider": "pytest",
        },

        "validation": {
            "passed": True,
        },

        "coordinate_reference_systems": {
            "ellipsoid": "GRS80",
            "geographic_3d": "EPSG:6667",
            "geographic_2d": "EPSG:6668",
            "vertical": "EPSG:6695",
            "compound": "EPSG:6697",
        },

        "file": {
            "filename": grid_path.name,
            "size_bytes": size_bytes,
            "sha256": sha256,
        },

        "grid": {
            "width": 1201,
            "height": 1800,
            "statistics": {
                "valid_cells": 162782,
            },
        },

        "model_accuracy": {
            "reported_standard_deviation_m": 0.018,
        },
    }

    metadata_path.write_text(
        json.dumps(metadata, indent=2),
        encoding="utf-8",
    )

    # Override expected values only during this test.
    monkeypatch.setattr(
        GeoidRepository,
        "EXPECTED_SIZE_BYTES",
        size_bytes,
    )

    monkeypatch.setattr(
        GeoidRepository,
        "EXPECTED_SHA256",
        sha256,
    )

    repository = GeoidRepository(
        grid_path=grid_path,
        metadata_path=metadata_path,
    )

    return repository, metadata, content


def write_metadata(repository, metadata):
    """Write modified metadata to the temporary file."""

    repository.metadata_path.write_text(
        json.dumps(metadata, indent=2),
        encoding="utf-8",
    )


class TestSHA256:

    def test_known_sha256(self, tmp_path):
        path = tmp_path / "known.bin"
        path.write_bytes(b"abc")

        expected = (
            "ba7816bf8f01cfea414140de5dae2223"
            "b00361a396177a9cb410ff61f20015ad"
        )

        assert (
            GeoidRepository._calculate_sha256(path)
            == expected
        )

    def test_empty_file(self, tmp_path):
        path = tmp_path / "empty.bin"
        path.write_bytes(b"")

        assert (
            GeoidRepository._calculate_sha256(path)
            == hashlib.sha256(b"").hexdigest()
        )

    def test_multiple_chunks(self, tmp_path):
        content = b"abc123" * 400000

        path = tmp_path / "large.bin"
        path.write_bytes(content)

        assert (
            GeoidRepository._calculate_sha256(path)
            == hashlib.sha256(content).hexdigest()
        )

    def test_missing_file(self, tmp_path):
        with pytest.raises(FileNotFoundError):
            GeoidRepository._calculate_sha256(
                tmp_path / "missing.bin"
            )


class TestMetadataValidation:

    def test_valid_metadata(self, geoid_integrity_files):
        repository, metadata, _ = geoid_integrity_files

        assert repository._load_metadata() == metadata

    def test_missing_metadata(self, geoid_integrity_files):
        repository, _, _ = geoid_integrity_files

        repository.metadata_path.unlink()

        with pytest.raises(FileNotFoundError):
            repository._load_metadata()

    def test_invalid_json(self, geoid_integrity_files):
        repository, _, _ = geoid_integrity_files

        repository.metadata_path.write_text(
            '{"schema_version":',
            encoding="utf-8",
        )

        with pytest.raises(json.JSONDecodeError):
            repository._load_metadata()

    def test_unsupported_schema(self, geoid_integrity_files):
        repository, metadata, _ = geoid_integrity_files

        metadata["schema_version"] = 2
        write_metadata(repository, metadata)

        with pytest.raises(
            ValueError,
            match="Unsupported geoid metadata schema",
        ):
            repository._load_metadata()

    def test_unexpected_dataset(self, geoid_integrity_files):
        repository, metadata, _ = geoid_integrity_files

        metadata["dataset"]["name"] = "JPGEO2024"
        write_metadata(repository, metadata)

        with pytest.raises(
            ValueError,
            match="Unexpected geoid dataset",
        ):
            repository._load_metadata()

    def test_unexpected_version(self, geoid_integrity_files):
        repository, metadata, _ = geoid_integrity_files

        metadata["dataset"]["version"] = "1.0"
        write_metadata(repository, metadata)

        with pytest.raises(
            ValueError,
            match="Unexpected geoid version",
        ):
            repository._load_metadata()

    @pytest.mark.parametrize(
        "value",
        [False, None, 0, 1, "true"],
    )
    def test_invalid_validation_flag(
        self,
        geoid_integrity_files,
        value,
    ):
        repository, metadata, _ = geoid_integrity_files

        metadata["validation"]["passed"] = value
        write_metadata(repository, metadata)

        with pytest.raises(
            ValueError,
            match="Geoid metadata is not validated",
        ):
            repository._load_metadata()

    @pytest.mark.parametrize(
        "key, value",
        [
            ("ellipsoid", "WGS84"),
            ("geographic_3d", "EPSG:4979"),
            ("geographic_2d", "EPSG:4326"),
            ("vertical", "EPSG:3855"),
            ("compound", "EPSG:4326"),
        ],
    )
    def test_unexpected_crs(
        self,
        geoid_integrity_files,
        key,
        value,
    ):
        repository, metadata, _ = geoid_integrity_files

        metadata["coordinate_reference_systems"][key] = value

        write_metadata(repository, metadata)

        with pytest.raises(
            ValueError,
            match="Unexpected geoid coordinate systems",
        ):
            repository._load_metadata()

    def test_missing_crs_entry(
        self,
        geoid_integrity_files,
    ):
        repository, metadata, _ = geoid_integrity_files

        del metadata["coordinate_reference_systems"]["vertical"]

        write_metadata(repository, metadata)

        with pytest.raises(
            ValueError,
            match="Unexpected geoid coordinate systems",
        ):
            repository._load_metadata()

    def test_extra_crs_entry(
        self,
        geoid_integrity_files,
    ):
        repository, metadata, _ = geoid_integrity_files

        metadata["coordinate_reference_systems"]["extra"] = "unknown"

        write_metadata(repository, metadata)

        with pytest.raises(
            ValueError,
            match="Unexpected geoid coordinate systems",
        ):
            repository._load_metadata()

    @pytest.mark.parametrize(
        "key",
        [
            "schema_version",
            "dataset",
            "validation",
            "coordinate_reference_systems",
        ],
    )
    def test_missing_required_metadata_key(
        self,
        geoid_integrity_files,
        key,
    ):
        repository, metadata, _ = geoid_integrity_files

        del metadata[key]

        write_metadata(repository, metadata)

        with pytest.raises(KeyError):
            repository._load_metadata()


class TestFileIntegrity:

    def test_valid_integrity(self, geoid_integrity_files):
        repository, metadata, _ = geoid_integrity_files

        repository._verify_integrity(metadata)

    def test_missing_grid_file(self, geoid_integrity_files):
        repository, metadata, _ = geoid_integrity_files

        repository.grid_path.unlink()

        with pytest.raises(FileNotFoundError):
            repository._verify_integrity(metadata)

    def test_filename_mismatch(self, geoid_integrity_files):
        repository, metadata, _ = geoid_integrity_files

        metadata["file"]["filename"] = "wrong.tif"

        with pytest.raises(
            ValueError,
            match="Geoid filename mismatch",
        ):
            repository._verify_integrity(metadata)

    def test_metadata_size_mismatch(
        self,
        geoid_integrity_files,
    ):
        repository, metadata, _ = geoid_integrity_files

        metadata["file"]["size_bytes"] += 1

        with pytest.raises(
            ValueError,
            match="Geoid file size mismatch",
        ):
            repository._verify_integrity(metadata)

    def test_expected_size_mismatch(
        self,
        geoid_integrity_files,
        monkeypatch,
    ):
        repository, metadata, _ = geoid_integrity_files

        monkeypatch.setattr(
            GeoidRepository,
            "EXPECTED_SIZE_BYTES",
            metadata["file"]["size_bytes"] + 1,
        )

        with pytest.raises(
            ValueError,
            match="Geoid file size mismatch",
        ):
            repository._verify_integrity(metadata)

    def test_truncated_file(self, geoid_integrity_files):
        repository, metadata, content = geoid_integrity_files

        repository.grid_path.write_bytes(content[:-1])

        with pytest.raises(
            ValueError,
            match="Geoid file size mismatch",
        ):
            repository._verify_integrity(metadata)

    def test_appended_file(self, geoid_integrity_files):
        repository, metadata, content = geoid_integrity_files

        repository.grid_path.write_bytes(content + b"x")

        with pytest.raises(
            ValueError,
            match="Geoid file size mismatch",
        ):
            repository._verify_integrity(metadata)

    def test_metadata_hash_mismatch(
        self,
        geoid_integrity_files,
    ):
        repository, metadata, _ = geoid_integrity_files

        metadata["file"]["sha256"] = "0" * 64

        with pytest.raises(
            ValueError,
            match="Geoid SHA-256 mismatch",
        ):
            repository._verify_integrity(metadata)

    def test_expected_hash_mismatch(
        self,
        geoid_integrity_files,
        monkeypatch,
    ):
        repository, metadata, _ = geoid_integrity_files

        monkeypatch.setattr(
            GeoidRepository,
            "EXPECTED_SHA256",
            "0" * 64,
        )

        with pytest.raises(
            ValueError,
            match="Geoid SHA-256 mismatch",
        ):
            repository._verify_integrity(metadata)

    def test_same_size_corruption(
        self,
        geoid_integrity_files,
    ):
        repository, metadata, content = geoid_integrity_files

        modified = bytes([content[0] ^ 1]) + content[1:]

        assert len(modified) == len(content)

        repository.grid_path.write_bytes(modified)

        with pytest.raises(
            ValueError,
            match="Geoid SHA-256 mismatch",
        ):
            repository._verify_integrity(metadata)

    def test_modified_file_and_metadata_hash(
        self,
        geoid_integrity_files,
    ):
        repository, metadata, content = geoid_integrity_files

        modified = bytes([content[0] ^ 1]) + content[1:]

        repository.grid_path.write_bytes(modified)

        metadata["file"]["sha256"] = hashlib.sha256(
            modified
        ).hexdigest()

        # The metadata now matches the modified file,
        # but the independently expected hash does not.

        with pytest.raises(
            ValueError,
            match="Geoid SHA-256 mismatch",
        ):
            repository._verify_integrity(metadata)

    def test_modified_file_and_metadata_size(
        self,
        geoid_integrity_files,
    ):
        repository, metadata, content = geoid_integrity_files

        modified = content + b"x"

        repository.grid_path.write_bytes(modified)

        metadata["file"]["size_bytes"] = len(modified)

        metadata["file"]["sha256"] = hashlib.sha256(
            modified
        ).hexdigest()

        with pytest.raises(
            ValueError,
            match="Geoid file size mismatch",
        ):
            repository._verify_integrity(metadata)


class TestLoadFailureState:

    @pytest.mark.parametrize(
        "failure",
        [
            "missing_metadata",
            "invalid_json",
            "invalid_dataset",
            "missing_grid",
            "size_mismatch",
            "hash_mismatch",
        ],
    )
    def test_load_failure_preserves_unloaded_state(
        self,
        geoid_integrity_files,
        failure,
    ):
        repository, metadata, content = geoid_integrity_files

        if failure == "missing_metadata":
            repository.metadata_path.unlink()

        elif failure == "invalid_json":
            repository.metadata_path.write_text(
                "{",
                encoding="utf-8",
            )

        elif failure == "invalid_dataset":
            metadata["dataset"]["name"] = "unknown"
            write_metadata(repository, metadata)

        elif failure == "missing_grid":
            repository.grid_path.unlink()

        elif failure == "size_mismatch":
            repository.grid_path.write_bytes(content[:-1])

        elif failure == "hash_mismatch":
            modified = bytes([content[0] ^ 1]) + content[1:]
            repository.grid_path.write_bytes(modified)

        with pytest.raises((FileNotFoundError, ValueError)):
            repository.load()

        assert repository.is_loaded is False
        assert repository._values is None
        assert repository._valid_mask is None
        assert repository._inverse_transform is None
        assert repository._info is None

        with pytest.raises(RuntimeError):
            repository.get_geoid_height(
                35.4549,
                139.6314,
            )