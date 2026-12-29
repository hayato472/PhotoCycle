import json
import tempfile
import warnings
import zipfile

from pathlib import Path

from preprocessing.runtime.manifest import RUNTIME_FILES

from preprocessing.runtime.verify_package import (
    PackageVerificationError,
    verify_package,
)


SOURCE = Path(
    "/tmp/photocycle-runtime-yokohama-v1.zip"
)

TARGET = RUNTIME_FILES[0]


def create_test_package(destination, mode):

    with (
        zipfile.ZipFile(SOURCE, "r") as original,
        zipfile.ZipFile(
            destination,
            "w",
            compression=zipfile.ZIP_DEFLATED,
        ) as modified,
    ):

        for info in original.infolist():

            name = info.filename

            if mode == "missing" and name == TARGET:
                continue

            data = original.read(name)

            if mode == "corrupted" and name == TARGET:

                data = bytes(
                    [data[0] ^ 1]
                ) + data[1:]

            if (
                mode == "invalid_manifest"
                and name == "runtime_manifest.json"
            ):

                manifest = json.loads(data)

                manifest["file_count"] = 999

                data = json.dumps(
                    manifest
                ).encode("utf-8")

            modified.writestr(name, data)

        if mode == "unexpected":

            modified.writestr(
                "unexpected.txt",
                "unexpected data",
            )

        if mode == "duplicate":

            with warnings.catch_warnings():

                warnings.simplefilter("ignore", UserWarning)

                modified.writestr(
                    TARGET,
                    original.read(TARGET),
                )


def main():

    if not SOURCE.is_file():
        raise FileNotFoundError(SOURCE)

    cases = {
        "missing": "Missing ZIP entries",
        "corrupted": "SHA-256 mismatch",
        "unexpected": "Unexpected ZIP entries",
        "duplicate": "Duplicate ZIP entries",
        "invalid_manifest": "Invalid manifest file count",
    }

    passed = 0

    with tempfile.TemporaryDirectory() as directory:

        for mode, expected_error in cases.items():

            print(f"\n=== Testing: {mode} ===")

            destination = (
                Path(directory) / f"{mode}.zip"
            )

            create_test_package(
                destination,
                mode,
            )

            try:

                verify_package(destination)

            except PackageVerificationError as error:

                if expected_error not in str(error):

                    raise AssertionError(
                        f"Unexpected error: {error}"
                    ) from error

                print(
                    f"PASS: Rejected {mode}: {error}"
                )

                passed += 1

            else:

                raise AssertionError(
                    f"Invalid package accepted: {mode}"
                )

    print("\n=== Negative Test Summary ===")

    print(f"Passed: {passed}/{len(cases)}")

    print("PASS: All invalid packages rejected.")


if __name__ == "__main__":
    main()
