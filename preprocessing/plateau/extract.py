import json
import time

from pathlib import PurePosixPath
from zipfile import ZipFile
from shutil import copyfileobj

from config import (
    ARCHIVE_PATH,
    EXTRACTED_DIR,
    METADATA_DIR,
    DATASET_ID,
    DATASET_YEAR,
    DATASET_SOURCE_URL,
    DATASET_SPECIFICATION_VERSION,
    TARGET_MESH_CODES,
    EXPECTED_MISSING_MESH_CODES
)

from verify_archive import verify_archive


METADATA_PATH = METADATA_DIR / "plateau.json"


def extract_buildings():

    start = time.perf_counter()

    print("=== PLATEAU building extraction ===")

    # Verify the source archive

    actual_md5 = verify_archive()

    EXTRACTED_DIR.mkdir(
        parents=True,
        exist_ok=True
    )

    METADATA_DIR.mkdir(
        parents=True,
        exist_ok=True
    )

    target_meshes = set(TARGET_MESH_CODES)

    expected_missing = set(
        EXPECTED_MISSING_MESH_CODES
    )

    found_meshes = set()

    extracted_files = []

    total_size = 0

    with ZipFile(ARCHIVE_PATH) as archive:

        selected_files = {}

        # Inspect archive before extraction

        for info in archive.infolist():

            path = PurePosixPath(info.filename)

            if info.is_dir():
                continue

            if "bldg" not in path.parts:
                continue

            if path.suffix != ".gml":
                continue

            mesh_code = path.name.split("_")[0]

            if mesh_code not in target_meshes:
                continue

            expected_name = (
                f"{mesh_code}_bldg_6697_op.gml"
            )

            if path.name != expected_name:
                raise ValueError(
                    f"Unexpected filename: {path.name}"
                )

            if mesh_code in selected_files:
                raise ValueError(
                    f"Duplicate mesh: {mesh_code}"
                )

            selected_files[mesh_code] = info

        found_meshes = set(selected_files)

        missing_meshes = (
            target_meshes - found_meshes
        )

        if missing_meshes != expected_missing:

            raise ValueError(
                "Unexpected mesh inventory: "
                f"{sorted(missing_meshes)}"
            )

        print("Mesh inventory: PASS")

        # Extract selected files

        for mesh_code in sorted(selected_files):

            info = selected_files[mesh_code]

            filename = PurePosixPath(
                info.filename
            ).name

            destination = EXTRACTED_DIR / filename

            temporary_path = destination.with_suffix(
                ".gml.part"
            )

            print(
                f"Extracting: {filename}",
                flush=True
            )

            try:

                with archive.open(info) as source:

                    with temporary_path.open("wb") as target:

                        copyfileobj(
                            source,
                            target,
                            length=8 * 1024 * 1024
                        )

                if (
                    temporary_path.stat().st_size
                    != info.file_size
                ):

                    raise ValueError(
                        f"File size mismatch: {filename}"
                    )

                temporary_path.replace(destination)

            except BaseException:

                temporary_path.unlink(missing_ok=True)

                raise

            total_size += info.file_size

            extracted_files.append({
                "mesh_code": mesh_code,
                "filename": filename,
                "size_bytes": info.file_size
            })

    metadata = {

        "dataset": "PLATEAU Yokohama",

        "dataset_id": DATASET_ID,

        "year": DATASET_YEAR,

        "specification_version":
            DATASET_SPECIFICATION_VERSION,

        "source": DATASET_SOURCE_URL,

        "archive": ARCHIVE_PATH.name,

        "archive_md5": actual_md5,

        "target_meshes": sorted(target_meshes),

        "found_meshes": sorted(found_meshes),

        "missing_meshes": sorted(missing_meshes),

        "extracted_files": extracted_files,

        "total_size_bytes": total_size
    }

    temporary_metadata = METADATA_PATH.with_suffix(
        ".json.tmp"
    )

    with temporary_metadata.open(
        "w",
        encoding="utf-8"
    ) as f:

        json.dump(
            metadata,
            f,
            ensure_ascii=False,
            indent=2
        )

    temporary_metadata.replace(METADATA_PATH)

    print("\n=== Extraction completed ===")

    print("Extracted files:", len(extracted_files))

    print("Found meshes:", len(found_meshes))

    print("Missing meshes:", sorted(missing_meshes))

    print(
        "Total size (MiB):",
        round(total_size / 1024**2, 2)
    )

    print(
        "Elapsed seconds:",
        round(time.perf_counter() - start, 3)
    )

    print("Output:", EXTRACTED_DIR)

    print("Metadata:", METADATA_PATH)

    print("Result: PASS")


if __name__ == "__main__":
    extract_buildings()