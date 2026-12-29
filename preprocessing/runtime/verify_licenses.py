import argparse
import json
import sys

from datetime import date
from pathlib import Path

from preprocessing.runtime.manifest import (
    PACKAGE_NAME,
    ROOT_DIR,
    RUNTIME_FILES,
)


LICENSE_PATH = (
    ROOT_DIR / "data" / "metadata" / "runtime_licenses.json"
)

SCHEMA_VERSION = 1

REVIEW_STATUSES = {
    "confirmed",
    "pending",
}

DISTRIBUTION_STATUSES = {
    "allowed",
    "conditional",
    "pending",
}

DISTRIBUTION_KEYS = {
    "team": "team_distribution",
    "public": "public_distribution",
}


class LicenseValidationError(ValueError):
    """Invalid license management information."""


def require(condition, message):
    if not condition:
        raise LicenseValidationError(message)


def require_text(value, name):
    require(
        isinstance(value, str) and bool(value.strip()),
        f"Invalid or missing text: {name}",
    )


def require_status(value, allowed, name):
    require(
        isinstance(value, str) and value in allowed,
        f"Invalid status: {name}: {value}",
    )


def reject_duplicate_keys(pairs):
    result = {}

    for key, value in pairs:
        require(
            key not in result,
            f"Duplicate JSON key: {key}",
        )
        result[key] = value

    return result


def load_licenses(path=LICENSE_PATH):
    path = Path(path)

    try:
        data = json.loads(
            path.read_text(encoding="utf-8"),
            object_pairs_hook=reject_duplicate_keys,
        )
    except (OSError, UnicodeError, json.JSONDecodeError) as exc:
        raise LicenseValidationError(
            f"Unable to read license information: {exc}"
        ) from exc

    return validate_licenses(data)


def validate_licenses(data):
    require(
        isinstance(data, dict),
        "Root must be an object",
    )

    require(
        type(data.get("schema_version")) is int
        and data["schema_version"] == SCHEMA_VERSION,
        "Unsupported schema version",
    )

    require(
        data.get("package_name") == PACKAGE_NAME,
        "Package name mismatch",
    )

    reviewed_at = data.get("reviewed_at")

    require_text(reviewed_at, "reviewed_at")

    try:
        parsed_date = date.fromisoformat(reviewed_at)

        require(
            parsed_date.isoformat() == reviewed_at,
            "Invalid reviewed_at format",
        )
    except ValueError as exc:
        raise LicenseValidationError(
            "Invalid reviewed_at date"
        ) from exc

    policy = data.get("distribution_policy")

    require(
        isinstance(policy, dict),
        "Missing distribution policy",
    )

    require(
        policy.get("require_all_files_reviewed") is True,
        "All files must be reviewed",
    )

    for key in DISTRIBUTION_KEYS.values():
        require_status(
            policy.get(key),
            DISTRIBUTION_STATUSES,
            key,
        )

    sources = data.get("sources")

    require(
        isinstance(sources, dict) and bool(sources),
        "Missing sources",
    )

    for source_id, source in sources.items():
        require_text(source_id, "source_id")

        require(
            isinstance(source, dict),
            f"Invalid source: {source_id}",
        )

        for key in (
            "provider",
            "dataset",
            "attribution",
        ):
            require_text(
                source.get(key),
                f"{source_id}.{key}",
            )

        for key in (
            "license_status",
            "legal_review_status",
        ):
            require_status(
                source.get(key),
                REVIEW_STATUSES,
                f"{source_id}.{key}",
            )

        if source["license_status"] == "confirmed":
            require_text(
                source.get("license"),
                f"{source_id}.license",
            )

        pending_items = source.get("pending_items")

        require(
            isinstance(pending_items, list),
            f"Invalid pending_items: {source_id}",
        )

        for item in pending_items:
            require_text(
                item,
                f"{source_id}.pending_items",
            )

        if (
            source["license_status"] == "pending"
            or source["legal_review_status"] == "pending"
        ):
            require(
                bool(pending_items),
                f"Missing pending items: {source_id}",
            )

    files = data.get("files")

    require(
        isinstance(files, list),
        "Missing file records",
    )

    registered_paths = set()

    for record in files:
        require(
            isinstance(record, dict),
            "Invalid file record",
        )

        path = record.get("path")

        require_text(path, "file.path")

        require(
            path not in registered_paths,
            f"Duplicate file path: {path}",
        )

        registered_paths.add(path)

        source_ids = record.get("source_ids")

        require(
            isinstance(source_ids, list)
            and bool(source_ids),
            f"Missing source references: {path}",
        )

        seen_sources = set()

        for source_id in source_ids:
            require_text(
                source_id,
                f"{path}.source_ids",
            )

            require(
                source_id in sources,
                f"Unknown source: {source_id}: {path}",
            )

            require(
                source_id not in seen_sources,
                f"Duplicate source: {source_id}: {path}",
            )

            seen_sources.add(source_id)

        require_text(
            record.get("processing"),
            f"{path}.processing",
        )

        for key in DISTRIBUTION_KEYS.values():
            require_status(
                record.get(key),
                DISTRIBUTION_STATUSES,
                f"{path}.{key}",
            )

    expected_paths = set(RUNTIME_FILES)

    missing = expected_paths - registered_paths
    unexpected = registered_paths - expected_paths

    require(
        not missing,
        f"Missing files: {sorted(missing)}",
    )

    require(
        not unexpected,
        f"Unexpected files: {sorted(unexpected)}",
    )

    return data


def get_distribution_blockers(data, mode):
    validate_licenses(data)

    require(
        mode in DISTRIBUTION_KEYS,
        f"Invalid distribution mode: {mode}",
    )

    key = DISTRIBUTION_KEYS[mode]

    blockers = []

    policy_status = data["distribution_policy"][key]

    if policy_status != "allowed":
        blockers.append(
            f"Package policy: {policy_status}"
        )

    referenced_sources = set()

    for record in data["files"]:
        status = record[key]

        if status != "allowed":
            blockers.append(
                f"{record['path']}: {status}"
            )

        referenced_sources.update(
            record["source_ids"]
        )

    for source_id in sorted(referenced_sources):
        source = data["sources"][source_id]

        for status_key in (
            "license_status",
            "legal_review_status",
        ):
            if source[status_key] != "confirmed":
                blockers.append(
                    f"{source_id}.{status_key}: "
                    f"{source[status_key]}"
                )

        for item in source["pending_items"]:
            blockers.append(
                f"{source_id}: {item}"
            )

    return blockers


def main(argv=None):
    parser = argparse.ArgumentParser(
        description="Verify runtime license information."
    )

    parser.add_argument(
        "--licenses",
        type=Path,
        default=LICENSE_PATH,
    )

    parser.add_argument(
        "--mode",
        choices=("structure", "team", "public"),
        default="structure",
    )

    args = parser.parse_args(argv)

    try:
        data = load_licenses(args.licenses)

        print("=== License Structure ===")
        print("Package:", data["package_name"])
        print("Sources:", len(data["sources"]))
        print("Files:", len(data["files"]))
        print("Structure validation: PASSED")

        if args.mode == "structure":
            return 0

        blockers = get_distribution_blockers(
            data,
            args.mode,
        )

        print()
        print("=== Distribution Review ===")
        print("Mode:", args.mode)

        if blockers:
            for blocker in blockers:
                print("[PENDING]", blocker)

            print()
            print("Blockers:", len(blockers))
            print("Distribution review: NOT APPROVED")

            return 2

        print("Distribution review: APPROVED")
        print("Based on recorded project review status.")

        return 0

    except LicenseValidationError as exc:
        print(
            f"Validation failed: {exc}",
            file=sys.stderr,
        )
        return 1


if __name__ == "__main__":
    sys.exit(main())
