"""Persistent storage for reproducible framing validation."""

from contextlib import contextmanager
from pathlib import Path

import fcntl
import hashlib
import json
import os
import platform
import re
import tempfile

import numpy as np
import scipy
import shapely


SCHEMA_VERSION = 1

CASE_ID_PATTERN = re.compile(
    r"[A-Za-z0-9_.-]+"
)


def canonical_json_bytes(value):

    return json.dumps(
        value,
        ensure_ascii=False,
        sort_keys=True,
        separators=(",", ":"),
        allow_nan=False,
    ).encode("utf-8")


def hash_json(value):

    return hashlib.sha256(
        canonical_json_bytes(value)
    ).hexdigest()


def hash_file(path):

    digest = hashlib.sha256()

    with Path(path).open("rb") as stream:

        while True:

            chunk = stream.read(
                1024 * 1024
            )

            if not chunk:
                break

            digest.update(chunk)

    return digest.hexdigest()


def hash_array(array):

    array = np.asarray(array)

    if array.dtype.hasobject:

        raise ValueError(
            "Object arrays cannot be hashed"
        )

    contiguous = np.ascontiguousarray(
        array
    )

    digest = hashlib.sha256()

    digest.update(
        canonical_json_bytes({
            "dtype": contiguous.dtype.str,
            "shape": list(contiguous.shape),
        })
    )

    digest.update(b"\x00")

    digest.update(
        memoryview(contiguous).cast("B")
    )

    return digest.hexdigest()


def get_environment():

    return {
        "python": platform.python_version(),
        "numpy": np.__version__,
        "scipy": scipy.__version__,
        "shapely": shapely.__version__,
        "geos": shapely.geos_version_string,
        "system": platform.system(),
        "machine": platform.machine(),
        "release": platform.release(),
    }


def collect_source_hashes(
    repository_root,
    paths,
):

    root = Path(
        repository_root
    ).resolve()

    files = set()

    for relative in paths:

        path = (
            root / relative
        ).resolve()

        if not path.is_relative_to(root):

            raise ValueError(
                f"Path outside repository: {path}"
            )

        if path.is_file():

            files.add(path)

        elif path.is_dir():

            files.update(
                item.resolve()
                for item in path.rglob("*.py")
                if item.is_file()
            )

        else:

            raise FileNotFoundError(path)

    if not files:

        raise ValueError(
            "No source files found"
        )

    result = {}

    for path in sorted(files):

        if not path.is_relative_to(root):

            raise ValueError(
                f"Source outside repository: {path}"
            )

        result[
            path.relative_to(root).as_posix()
        ] = hash_file(path)

    return result


def read_json(path):

    def reject_constant(value):

        raise ValueError(
            f"Invalid JSON constant: {value}"
        )

    def reject_duplicates(pairs):

        result = {}

        for key, value in pairs:

            if key in result:

                raise ValueError(
                    f"Duplicate JSON key: {key}"
                )

            result[key] = value

        return result

    with Path(path).open(
        "r",
        encoding="utf-8",
    ) as stream:

        return json.load(
            stream,
            parse_constant=reject_constant,
            object_pairs_hook=reject_duplicates,
        )


def atomic_write_json(path, value):

    path = Path(path)

    path.parent.mkdir(
        parents=True,
        exist_ok=True,
    )

    payload = (
        json.dumps(
            value,
            ensure_ascii=False,
            sort_keys=True,
            indent=2,
            allow_nan=False,
        )
        + "\n"
    )

    temporary_path = None

    try:

        with tempfile.NamedTemporaryFile(
            mode="w",
            encoding="utf-8",
            dir=path.parent,
            prefix=f".{path.name}.",
            suffix=".tmp",
            delete=False,
        ) as stream:

            temporary_path = Path(
                stream.name
            )

            stream.write(payload)

            stream.flush()

            os.fsync(stream.fileno())

        os.replace(
            temporary_path,
            path,
        )

        directory_fd = os.open(
            path.parent,
            os.O_RDONLY | os.O_DIRECTORY,
        )

        try:

            os.fsync(directory_fd)

        finally:

            os.close(directory_fd)

    finally:

        if (
            temporary_path is not None
            and temporary_path.exists()
        ):

            temporary_path.unlink()


def validate_case_id(case_id):

    if (
        not isinstance(case_id, str)
        or not CASE_ID_PATTERN.fullmatch(
            case_id
        )
        or case_id in (".", "..")
    ):

        raise ValueError(
            f"Invalid case ID: {case_id!r}"
        )


class ValidationStore:

    def __init__(self, directory):

        self.directory = Path(directory)

        self.cases_directory = (
            self.directory / "cases"
        )

        self.manifest_path = (
            self.directory / "manifest.json"
        )

        self.summary_path = (
            self.directory / "summary.json"
        )

        self.manifest_hash = None

        self.expected_case_ids = None

        self._locked = False

    @contextmanager
    def locked(self):

        if self._locked:

            raise RuntimeError(
                "Store is already locked"
            )

        self.directory.mkdir(
            parents=True,
            exist_ok=True,
        )

        lock_path = (
            self.directory / ".validation.lock"
        )

        with lock_path.open("a+b") as stream:

            try:

                fcntl.flock(
                    stream.fileno(),
                    fcntl.LOCK_EX
                    | fcntl.LOCK_NB,
                )

            except BlockingIOError as exc:

                raise RuntimeError(
                    "Validation is already running"
                ) from exc

            self._locked = True

            try:

                yield self

            finally:

                self._locked = False

                fcntl.flock(
                    stream.fileno(),
                    fcntl.LOCK_UN,
                )

    def _require_lock(self):

        if not self._locked:

            raise RuntimeError(
                "Validation store must be locked"
            )

    def _require_initialized(self):

        self._require_lock()

        if self.manifest_hash is None:

            raise RuntimeError(
                "Manifest is not initialized"
            )

    def initialize(self, manifest):

        self._require_lock()

        manifest = {
            "schema_version": SCHEMA_VERSION,
            **manifest,
        }

        if manifest["schema_version"] != SCHEMA_VERSION:

            raise ValueError(
                "Invalid schema version"
            )

        case_ids = manifest["case_ids"]

        if (
            not isinstance(case_ids, list)
            or not case_ids
        ):

            raise ValueError(
                "Expected a non-empty case ID list"
            )

        for case_id in case_ids:

            validate_case_id(case_id)

        if len(set(case_ids)) != len(case_ids):

            raise ValueError(
                "Duplicate manifest case IDs"
            )

        expected_hash = hash_json(
            manifest
        )

        self.cases_directory.mkdir(
            parents=True,
            exist_ok=True,
        )

        if self.manifest_path.exists():

            existing = read_json(
                self.manifest_path
            )

            if hash_json(existing) != expected_hash:

                changed = sorted(
                    key
                    for key in (
                        set(existing)
                        | set(manifest)
                    )
                    if existing.get(key)
                    != manifest.get(key)
                )

                raise RuntimeError(
                    "Manifest mismatch. "
                    f"Changed sections: {changed}"
                )

        else:

            if (
                any(
                    self.cases_directory.glob(
                        "*.json"
                    )
                )
                or self.summary_path.exists()
            ):

                raise RuntimeError(
                    "Existing results without manifest"
                )

            atomic_write_json(
                self.manifest_path,
                manifest,
            )

        self.manifest_hash = expected_hash

        self.expected_case_ids = frozenset(
            case_ids
        )

    def case_path(self, case_id):

        self._require_initialized()

        validate_case_id(case_id)

        if case_id not in self.expected_case_ids:

            raise ValueError(
                f"Unexpected case ID: {case_id}"
            )

        return (
            self.cases_directory
            / f"{case_id}.json"
        )

    def load_case(self, case_id):

        path = self.case_path(case_id)

        if not path.exists():

            return None

        envelope = read_json(path)

        if envelope.get("case_id") != case_id:

            raise RuntimeError(
                f"Case ID mismatch: {path}"
            )

        if (
            envelope.get("manifest_hash")
            != self.manifest_hash
        ):

            raise RuntimeError(
                f"Manifest hash mismatch: {path}"
            )

        record = envelope["record"]

        if not isinstance(record, dict):

            raise RuntimeError(
                f"Invalid case record: {path}"
            )

        if (
            envelope.get("record_hash")
            != hash_json(record)
        ):

            raise RuntimeError(
                f"Record hash mismatch: {path}"
            )

        if record.get("case_id") != case_id:

            raise RuntimeError(
                f"Record case ID mismatch: {path}"
            )

        if type(record.get("passed")) is not bool:

            raise RuntimeError(
                f"Invalid case status: {path}"
            )

        return record

    def save_case(self, case_id, record):

        path = self.case_path(case_id)

        if path.exists():

            raise FileExistsError(path)

        if record.get("case_id") != case_id:

            raise ValueError(
                "Record case ID mismatch"
            )

        if type(record.get("passed")) is not bool:

            raise ValueError(
                "Record must contain boolean passed"
            )

        envelope = {
            "case_id": case_id,
            "manifest_hash": self.manifest_hash,
            "record_hash": hash_json(record),
            "record": record,
        }

        atomic_write_json(
            path,
            envelope,
        )

        if self.load_case(case_id) != record:

            raise RuntimeError(
                "Saved record verification failed"
            )

    def load_all(self):

        self._require_initialized()

        records = {}

        for path in sorted(
            self.cases_directory.glob("*.json")
        ):

            case_id = path.stem

            records[case_id] = (
                self.load_case(case_id)
            )

        return records

    def save_summary(self, summary):

        self._require_initialized()

        records = self.load_all()

        if set(records) != self.expected_case_ids:

            raise RuntimeError(
                "Cannot finalize incomplete validation"
            )

        passed_count = sum(
            record["passed"]
            for record in records.values()
        )

        payload = {
            **summary,
            "manifest_hash": self.manifest_hash,
            "expected_count": len(
                self.expected_case_ids
            ),
            "completed_count": len(records),
            "passed_count": passed_count,
            "failed_count": (
                len(records) - passed_count
            ),
            "passed": (
                passed_count == len(records)
            ),
            "record_hashes": {
                case_id: hash_json(record)
                for case_id, record
                in sorted(records.items())
            },
        }

        atomic_write_json(
            self.summary_path,
            payload,
        )

        return payload
