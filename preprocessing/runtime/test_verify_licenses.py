import copy
import json

import pytest

from preprocessing.runtime.manifest import (
    PACKAGE_NAME,
    RUNTIME_FILES,
)

from preprocessing.runtime.verify_licenses import (
    LICENSE_PATH,
    LicenseValidationError,
    get_distribution_blockers,
    load_licenses,
    main,
    validate_licenses,
)


@pytest.fixture
def license_data():
    return copy.deepcopy(
        load_licenses(LICENSE_PATH)
    )


@pytest.fixture
def approved_data(license_data):
    data = copy.deepcopy(license_data)

    for key in (
        "team_distribution",
        "public_distribution",
    ):
        data["distribution_policy"][key] = "allowed"

        for record in data["files"]:
            record[key] = "allowed"

    for source in data["sources"].values():
        source["license_status"] = "confirmed"
        source["legal_review_status"] = "confirmed"
        source["pending_items"] = []

        if not source.get("license"):
            source["license"] = "TEST-LICENSE"

    return data


def test_valid_license_information(license_data):
    result = validate_licenses(license_data)

    assert result["package_name"] == PACKAGE_NAME

    assert {
        record["path"]
        for record in result["files"]
    } == set(RUNTIME_FILES)


def test_invalid_root():
    with pytest.raises(LicenseValidationError):
        validate_licenses([])


@pytest.mark.parametrize(
    "version",
    [0, 2, True, "1", None],
)
def test_invalid_schema_version(
    license_data,
    version,
):
    license_data["schema_version"] = version

    with pytest.raises(LicenseValidationError):
        validate_licenses(license_data)


def test_invalid_package_name(license_data):
    license_data["package_name"] = "unknown-package"

    with pytest.raises(LicenseValidationError):
        validate_licenses(license_data)


@pytest.mark.parametrize(
    "value",
    [
        "",
        "2026-02-30",
        "20261230",
        "invalid",
        None,
    ],
)
def test_invalid_review_date(
    license_data,
    value,
):
    license_data["reviewed_at"] = value

    with pytest.raises(LicenseValidationError):
        validate_licenses(license_data)


def test_missing_distribution_policy(license_data):
    del license_data["distribution_policy"]

    with pytest.raises(LicenseValidationError):
        validate_licenses(license_data)


def test_review_requirement_disabled(license_data):
    license_data["distribution_policy"][
        "require_all_files_reviewed"
    ] = False

    with pytest.raises(LicenseValidationError):
        validate_licenses(license_data)


def test_invalid_package_status(license_data):
    license_data["distribution_policy"][
        "team_distribution"
    ] = "unknown"

    with pytest.raises(LicenseValidationError):
        validate_licenses(license_data)


def test_missing_sources(license_data):
    license_data["sources"] = {}

    with pytest.raises(LicenseValidationError):
        validate_licenses(license_data)


@pytest.mark.parametrize(
    "key",
    ["provider", "dataset", "attribution"],
)
def test_missing_source_text(
    license_data,
    key,
):
    del license_data["sources"]["plateau"][key]

    with pytest.raises(LicenseValidationError):
        validate_licenses(license_data)


def test_invalid_license_status(license_data):
    license_data["sources"]["plateau"][
        "license_status"
    ] = "unknown"

    with pytest.raises(LicenseValidationError):
        validate_licenses(license_data)


def test_invalid_legal_status(license_data):
    license_data["sources"]["plateau"][
        "legal_review_status"
    ] = "unknown"

    with pytest.raises(LicenseValidationError):
        validate_licenses(license_data)


def test_confirmed_license_without_name(
    license_data,
):
    source = license_data["sources"]["plateau"]

    source["license_status"] = "confirmed"
    source["license"] = None

    with pytest.raises(LicenseValidationError):
        validate_licenses(license_data)


def test_pending_without_pending_items(
    license_data,
):
    source = license_data["sources"]["plateau"]

    source["legal_review_status"] = "pending"
    source["pending_items"] = []

    with pytest.raises(LicenseValidationError):
        validate_licenses(license_data)


def test_invalid_pending_items(license_data):
    license_data["sources"]["plateau"][
        "pending_items"
    ] = "invalid"

    with pytest.raises(LicenseValidationError):
        validate_licenses(license_data)


def test_empty_pending_item(license_data):
    license_data["sources"]["plateau"][
        "pending_items"
    ] = [""]

    with pytest.raises(LicenseValidationError):
        validate_licenses(license_data)


def test_missing_runtime_file(license_data):
    license_data["files"].pop()

    with pytest.raises(
        LicenseValidationError,
        match="Missing files",
    ):
        validate_licenses(license_data)


def test_duplicate_runtime_file(license_data):
    license_data["files"].append(
        copy.deepcopy(
            license_data["files"][0]
        )
    )

    with pytest.raises(
        LicenseValidationError,
        match="Duplicate file path",
    ):
        validate_licenses(license_data)


def test_unexpected_runtime_file(license_data):
    record = copy.deepcopy(
        license_data["files"][0]
    )

    record["path"] = "data/unexpected.dat"

    license_data["files"].append(record)

    with pytest.raises(
        LicenseValidationError,
        match="Unexpected files",
    ):
        validate_licenses(license_data)


def test_unknown_source_reference(license_data):
    license_data["files"][0][
        "source_ids"
    ] = ["unknown-source"]

    with pytest.raises(
        LicenseValidationError,
        match="Unknown source",
    ):
        validate_licenses(license_data)


def test_empty_source_references(license_data):
    license_data["files"][0]["source_ids"] = []

    with pytest.raises(LicenseValidationError):
        validate_licenses(license_data)


def test_duplicate_source_reference(license_data):
    license_data["files"][0][
        "source_ids"
    ] = ["plateau", "plateau"]

    with pytest.raises(
        LicenseValidationError,
        match="Duplicate source",
    ):
        validate_licenses(license_data)


def test_missing_processing_information(
    license_data,
):
    del license_data["files"][0]["processing"]

    with pytest.raises(LicenseValidationError):
        validate_licenses(license_data)


def test_invalid_file_distribution_status(
    license_data,
):
    license_data["files"][0][
        "team_distribution"
    ] = "invalid"

    with pytest.raises(LicenseValidationError):
        validate_licenses(license_data)


def test_invalid_json(tmp_path):
    path = tmp_path / "invalid.json"

    path.write_text(
        "{invalid json",
        encoding="utf-8",
    )

    with pytest.raises(LicenseValidationError):
        load_licenses(path)


def test_duplicate_json_key(tmp_path):
    path = tmp_path / "duplicate.json"

    path.write_text(
        '{"schema_version": 1, "schema_version": 2}',
        encoding="utf-8",
    )

    with pytest.raises(
        LicenseValidationError,
        match="Duplicate JSON key",
    ):
        load_licenses(path)


def test_missing_license_file(tmp_path):
    with pytest.raises(LicenseValidationError):
        load_licenses(
            tmp_path / "missing.json"
        )


@pytest.mark.parametrize(
    "mode",
    ["team", "public"],
)
def test_current_distribution_pending(
    license_data,
    mode,
):
    blockers = get_distribution_blockers(
        license_data,
        mode,
    )

    assert blockers
    assert "Package policy: pending" in blockers


@pytest.mark.parametrize(
    "mode",
    ["team", "public"],
)
def test_fully_approved_distribution(
    approved_data,
    mode,
):
    assert get_distribution_blockers(
        approved_data,
        mode,
    ) == []


def test_conditional_package_blocks_distribution(
    approved_data,
):
    approved_data["distribution_policy"][
        "team_distribution"
    ] = "conditional"

    blockers = get_distribution_blockers(
        approved_data,
        "team",
    )

    assert "Package policy: conditional" in blockers


def test_conditional_file_blocks_distribution(
    approved_data,
):
    record = approved_data["files"][0]

    record["team_distribution"] = "conditional"

    blockers = get_distribution_blockers(
        approved_data,
        "team",
    )

    assert (
        f"{record['path']}: conditional"
        in blockers
    )


def test_pending_source_blocks_distribution(
    approved_data,
):
    source = approved_data["sources"]["plateau"]

    source["legal_review_status"] = "pending"
    source["pending_items"] = ["TEST REVIEW"]

    blockers = get_distribution_blockers(
        approved_data,
        "team",
    )

    assert (
        "plateau.legal_review_status: pending"
        in blockers
    )

    assert "plateau: TEST REVIEW" in blockers


def test_remaining_pending_item_blocks_distribution(
    approved_data,
):
    approved_data["sources"]["plateau"][
        "pending_items"
    ] = ["TEST REVIEW"]

    blockers = get_distribution_blockers(
        approved_data,
        "public",
    )

    assert "plateau: TEST REVIEW" in blockers


def test_team_and_public_are_separate(
    approved_data,
):
    approved_data["distribution_policy"][
        "public_distribution"
    ] = "pending"

    assert get_distribution_blockers(
        approved_data,
        "team",
    ) == []

    assert get_distribution_blockers(
        approved_data,
        "public",
    )


def test_invalid_distribution_mode(license_data):
    with pytest.raises(LicenseValidationError):
        get_distribution_blockers(
            license_data,
            "unknown",
        )


def test_cli_structure(capsys):
    result = main([
        "--mode",
        "structure",
    ])

    captured = capsys.readouterr()

    assert result == 0

    assert (
        "Structure validation: PASSED"
        in captured.out
    )


@pytest.mark.parametrize(
    "mode",
    ["team", "public"],
)
def test_cli_pending(mode, capsys):
    result = main([
        "--mode",
        mode,
    ])

    captured = capsys.readouterr()

    assert result == 2

    assert (
        "Distribution review: NOT APPROVED"
        in captured.out
    )


def test_cli_approved(
    approved_data,
    tmp_path,
    capsys,
):
    path = tmp_path / "approved.json"

    path.write_text(
        json.dumps(
            approved_data,
            ensure_ascii=False,
        ),
        encoding="utf-8",
    )

    result = main([
        "--licenses",
        str(path),
        "--mode",
        "team",
    ])

    captured = capsys.readouterr()

    assert result == 0

    assert (
        "Distribution review: APPROVED"
        in captured.out
    )


def test_cli_invalid_file(tmp_path, capsys):
    result = main([
        "--licenses",
        str(tmp_path / "missing.json"),
    ])

    captured = capsys.readouterr()

    assert result == 1

    assert "Validation failed:" in captured.err
