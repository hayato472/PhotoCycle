import json
from pathlib import Path, PurePosixPath
from zipfile import ZipFile
from shutil import copyfileobj


ROOT_DIR = Path(__file__).resolve().parents[2]

ZIP_PATH = (
    ROOT_DIR
    / "data/raw/plateau"
    / "14100_yokohama-shi_city_2024_citygml_2_op.zip"
)

OUTPUT_DIR = ROOT_DIR / "data/raw/plateau/extracted"

METADATA_PATH = ROOT_DIR / "data/metadata/plateau.json"

TARGET_MESHES = {
    "53391429", "53391439", "53391449",
    "53391459", "53391469",
    "53391520", "53391521", "53391522",
    "53391530", "53391531", "53391532",
    "53391540", "53391541", "53391542",
    "53391550", "53391551", "53391552",
    "53391560", "53391561", "53391562"
}


def extract_buildings():
    output_dir = OUTPUT_DIR / "bldg"
    output_dir.mkdir(parents=True, exist_ok=True)

    found_meshes = set()
    extracted_files = []
    total_size = 0

    with ZipFile(ZIP_PATH) as archive:
        for info in archive.infolist():
            path = PurePosixPath(info.filename)

            if "bldg" not in path.parts:
                continue

            if path.suffix != ".gml":
                continue

            mesh_code = path.name.split("_")[0]

            if mesh_code not in TARGET_MESHES:
                continue

            destination = output_dir / path.name

            print(f"Extracting: {path.name}")

            with archive.open(info) as source:
                with destination.open("wb") as target:
                    copyfileobj(source, target)

            found_meshes.add(mesh_code)
            total_size += info.file_size

            extracted_files.append({
                "mesh_code": mesh_code,
                "filename": path.name,
                "size_bytes": info.file_size
            })

    missing_meshes = TARGET_MESHES - found_meshes

    metadata = {
        "dataset": "PLATEAU Yokohama",
        "dataset_id": "plateau-14100-yokohama-shi-2024",
        "year": 2024,
        "specification_version": 4,
        "source": "https://www.geospatial.jp/ckan/dataset/plateau-14100-yokohama-shi-2024",
        "archive": ZIP_PATH.name,
        "archive_md5": "2c99b5e91db110c36a65160a9b12735a",
        "target_meshes": sorted(TARGET_MESHES),
        "found_meshes": sorted(found_meshes),
        "missing_meshes": sorted(missing_meshes),
        "extracted_files": extracted_files,
        "total_size_bytes": total_size
    }

    METADATA_PATH.parent.mkdir(
        parents=True, exist_ok=True
    )

    with METADATA_PATH.open("w", encoding="utf-8") as f:
        json.dump(
            metadata,
            f,
            ensure_ascii=False,
            indent=2
        )

    print("\n=== Extraction completed ===")
    print("Extracted files:", len(extracted_files))
    print("Found meshes:", len(found_meshes))
    print("Missing meshes:", sorted(missing_meshes))
    print("Total size (MiB):", round(total_size / 1024**2, 2))
    print("Output:", output_dir)
    print("Metadata:", METADATA_PATH)


if __name__ == "__main__":
    extract_buildings()