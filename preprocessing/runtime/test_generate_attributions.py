import copy

import pytest

from preprocessing.runtime.generate_attributions import (
    generate_attributions,
    main,
)

from preprocessing.runtime.manifest import (
    PACKAGE_NAME,
    RUNTIME_FILES,
)

from preprocessing.runtime.verify_licenses import (
    LICENSE_PATH,
    LicenseValidationError,
    load_licenses,
)


@pytest.fixture
def license_data():
    return copy.deepcopy(
        load_licenses(LICENSE_PATH)
    )


def test_document_title(license_data):
    content = generate_attributions(license_data)

    assert content.startswith(
        "# PhotoCycle Data Attribution\n"
    )

    assert PACKAGE_NAME in content


def test_distribution_status(license_data):
    content = generate_attributions(license_data)

    assert (
        "Team distribution: NOT APPROVED"
        in content
    )

    assert (
        "Public distribution: NOT APPROVED"
        in content
    )


def test_all_sources_are_included(license_data):
    content = generate_attributions(license_data)

    for source_id in license_data["sources"]:
        assert (
            f"- Source ID: {source_id}"
            in content
        )


def test_source_sections_are_unique(license_data):
    content = generate_attributions(license_data)

    for source_id in license_data["sources"]:
        assert content.count(
            f"- Source ID: {source_id}\n"
        ) == 1


def test_all_attributions_are_included(
    license_data,
):
    content = generate_attributions(license_data)

    for source in license_data["sources"].values():
        assert source["attribution"] in content


def test_all_source_urls_are_included(
    license_data,
):
    content = generate_attributions(license_data)

    for source in license_data["sources"].values():
        for key in (
            "source_url",
            "terms_url",
            "license_url",
        ):
            if source.get(key):
                assert source[key] in content


def test_all_runtime_files_are_included(
    license_data,
):
    content = generate_attributions(license_data)

    for path in RUNTIME_FILES:
        assert f"### `{path}`" in content


def test_processing_information(license_data):
    content = generate_attributions(license_data)

    for record in license_data["files"]:
        assert record["processing"] in content


def test_pending_items_are_included(license_data):
    content = generate_attributions(license_data)

    for source in license_data["sources"].values():
        for item in source["pending_items"]:
            assert item in content


def test_legal_notice(license_data):
    content = generate_attributions(license_data)

    assert (
        "It does not independently establish legal permission."
        in content
    )

    assert "required legal approvals." in content


def test_deterministic_output(license_data):
    first = generate_attributions(license_data)
    second = generate_attributions(license_data)

    assert first == second


def test_input_is_not_modified(license_data):
    original = copy.deepcopy(license_data)

    generate_attributions(license_data)

    assert license_data == original


def test_invalid_license_information(
    license_data,
):
    license_data["files"].pop()

    with pytest.raises(LicenseValidationError):
        generate_attributions(license_data)


def test_cli_generates_file(tmp_path):
    output = tmp_path / "DATA_ATTRIBUTION.md"

    result = main([
        "--output",
        str(output),
    ])

    assert result == 0
    assert output.is_file()

    expected = generate_attributions(
        load_licenses(LICENSE_PATH)
    )

    assert output.read_text(
        encoding="utf-8"
    ) == expected


def test_cli_creates_parent_directory(tmp_path):
    output = (
        tmp_path
        / "nested"
        / "directory"
        / "DATA_ATTRIBUTION.md"
    )

    result = main([
        "--output",
        str(output),
    ])

    assert result == 0
    assert output.is_file()


def test_cli_does_not_overwrite(tmp_path):
    output = tmp_path / "DATA_ATTRIBUTION.md"

    output.write_text(
        "EXISTING CONTENT",
        encoding="utf-8",
    )

    result = main([
        "--output",
        str(output),
    ])

    assert result == 1

    assert output.read_text(
        encoding="utf-8"
    ) == "EXISTING CONTENT"


def test_cli_invalid_license_path(tmp_path):
    output = tmp_path / "DATA_ATTRIBUTION.md"

    result = main([
        "--licenses",
        str(tmp_path / "missing.json"),
        "--output",
        str(output),
    ])

    assert result == 1
    assert not output.exists()
