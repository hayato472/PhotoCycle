"""Generate license management information for Cloud Run."""

import copy
import hashlib
import json
from pathlib import Path


ROOT_DIR = Path(__file__).resolve().parents[2]

SOURCE_PATH = ROOT_DIR / "data/metadata/runtime_licenses.json"
OUTPUT_PATH = ROOT_DIR / "data/metadata/cloud_runtime_licenses.json"


def sha256(path):
    digest = hashlib.sha256()

    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b""):
            digest.update(chunk)

    return digest.hexdigest()


def record(path, sources, processing):
    return {
        "path": path,
        "source_ids": sources,
        "processing": processing,
        "team_distribution": "pending",
        "public_distribution": "pending",
    }


def main():
    original = json.loads(
        SOURCE_PATH.read_text(encoding="utf-8")
    )

    data = copy.deepcopy(original)

    data["package_name"] = "photocycle-cloud-runtime-v1"

    data["cloud_deployment_policy"] = {
        "private_cloud_use": "pending",
        "public_api_use": "pending",
        "public_data_distribution": "pending",
    }

    additional_files = []

    for mode in ("walk", "bike"):
        prefix = f"data/processed/routing/{mode}"

        additional_files.extend([
            record(
                f"{prefix}.graphml",
                ["osm", "photocycle"],
                "OSM道路ネットワークの抽出・加工",
            ),
            record(
                f"{prefix}.json",
                ["osm", "photocycle"],
                "道路ネットワークの取得・生成情報",
            ),
            record(
                f"{prefix}.routing-v1.bin",
                ["osm", "photocycle"],
                "CSR形式の高速経路探索データ生成",
            ),
        ])

    additional_files.extend([
        record(
            "data/processed/terrain/yokohama_relief_bounds.npz",
            ["gsi_dem", "photocycle"],
            "地形遮蔽判定用の補助標高データ生成",
        ),
        record(
            "data/metadata/plateau.json",
            ["plateau", "photocycle"],
            "PLATEAUの取得元および生成情報",
        ),
        record(
            "data/metadata/runtime_licenses.json",
            ["photocycle"],
            "既存の実行時データライセンス管理情報",
        ),
    ])

    data["files"].extend(additional_files)

    registered = set()
    total_size = 0

    for item in data["files"]:
        name = item["path"]
        path = ROOT_DIR / name

        if name in registered:
            raise ValueError(f"Duplicate file: {name}")

        if not path.is_file():
            raise FileNotFoundError(path)

        for source_id in item["source_ids"]:
            if source_id not in data["sources"]:
                raise ValueError(f"Unknown source: {source_id}")

        registered.add(name)

        item["private_cloud_use"] = "pending"
        item["public_api_use"] = "pending"
        item["size_bytes"] = path.stat().st_size
        item["sha256"] = sha256(path)

        total_size += item["size_bytes"]

    if len(registered) != 24:
        raise ValueError("Unexpected file count")

    with OUTPUT_PATH.open("x", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)
        f.write("\n")

    print("=== Cloud Runtime License Manifest ===")
    print("Package:", data["package_name"])
    print("Sources:", len(data["sources"]))
    print("Files:", len(registered))
    print(f"Total size: {total_size / 1024**2:.2f} MiB")
    print("Private cloud use: PENDING")
    print("Public API use: PENDING")
    print("Output:", OUTPUT_PATH)


if __name__ == "__main__":
    main()