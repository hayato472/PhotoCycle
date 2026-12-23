import argparse
import json
import subprocess
import sys
import time

from config import (
    ROOT_DIR,
    PROCESSED_DIR,
    TARGET_MESH_CODES,
    get_available_mesh_codes,
    get_missing_mesh_codes,
    get_output_path,
    create_output_directories
)


SCRIPT_DIR = ROOT_DIR / "preprocessing/plateau"

STEPS = (
    "parse_citygml.py",
    "parse_lod2.py",
    "validate_lod2_geometry.py",
    "validate_building_parts.py",
    "merge_lod.py"
)


def build_mesh(mesh_code):

    start = time.perf_counter()

    result = {
        "mesh_code": mesh_code,
        "status": "running",
        "steps": []
    }

    print("\n" + "=" * 60)
    print("Building mesh:", mesh_code)
    print("=" * 60)

    for script in STEPS:

        step_start = time.perf_counter()

        print(
            f"\n--- {script} ---",
            flush=True
        )

        command = [
            sys.executable,
            str(SCRIPT_DIR / script),
            "--mesh",
            mesh_code
        ]

        process = subprocess.run(
            command,
            cwd=ROOT_DIR
        )

        elapsed = time.perf_counter() - step_start

        result["steps"].append({
            "script": script,
            "return_code": process.returncode,
            "elapsed_seconds": round(elapsed, 3)
        })

        if process.returncode != 0:

            result["status"] = "failed"

            result["failed_step"] = script

            result["elapsed_seconds"] = round(
                time.perf_counter() - start,
                3
            )

            return result

    report_path = get_output_path(
        mesh_code,
        "hybrid_report.json"
    )

    with report_path.open(encoding="utf-8") as f:
        report = json.load(f)

    result["status"] = "success"

    result["statistics"] = report["statistics"]

    result["vertices"] = report["vertices"]

    result["triangles"] = report["triangles"]

    result["elapsed_seconds"] = round(
        time.perf_counter() - start,
        3
    )

    return result


def save_summary(summary):

    summary_path = (
        PROCESSED_DIR / "build_summary.json"
    )

    temporary_path = summary_path.with_suffix(
        ".json.tmp"
    )

    with temporary_path.open(
        "w", encoding="utf-8"
    ) as f:

        json.dump(
            summary,
            f,
            ensure_ascii=False,
            indent=2
        )

    temporary_path.replace(summary_path)

    return summary_path


def main():

    parser = argparse.ArgumentParser(
        description="Build PLATEAU hybrid meshes"
    )

    group = parser.add_mutually_exclusive_group(
        required=True
    )

    group.add_argument(
        "--mesh",
        help="Build a single mesh"
    )

    group.add_argument(
        "--all",
        action="store_true",
        help="Build all available target meshes"
    )

    args = parser.parse_args()

    create_output_directories()

    available = get_available_mesh_codes()
    missing = get_missing_mesh_codes()

    if args.all:

        mesh_codes = available

    else:

        if args.mesh not in available:

            parser.error(
                f"Mesh is not available: {args.mesh}"
            )

        mesh_codes = [args.mesh]

    if not mesh_codes:
        parser.error("No available meshes")

    start = time.perf_counter()

    summary = {
        "target_meshes": list(TARGET_MESH_CODES),
        "requested_meshes": mesh_codes,
        "missing_meshes": missing,
        "results": [],
        "status": "running"
    }

    print("=== PLATEAU batch processing ===")
    print("Requested meshes:", len(mesh_codes))
    print("Missing meshes:", missing)

    for index, mesh_code in enumerate(
        mesh_codes, start=1
    ):

        print(
            f"\nProgress: {index}/{len(mesh_codes)}",
            flush=True
        )

        try:

            result = build_mesh(mesh_code)

        except Exception as error:

            result = {
                "mesh_code": mesh_code,
                "status": "failed",
                "error": str(error)
            }

        summary["results"].append(result)

        save_summary(summary)

    successful = [
        result
        for result in summary["results"]
        if result["status"] == "success"
    ]

    failed = [
        result
        for result in summary["results"]
        if result["status"] == "failed"
    ]

    summary["successful_meshes"] = len(successful)
    summary["failed_meshes"] = len(failed)

    summary["total_buildings"] = sum(
        r["statistics"]["buildings_total"]
        for r in successful
    )

    summary["total_lod1_buildings"] = sum(
        r["statistics"]["lod1_buildings"]
        for r in successful
    )

    summary["total_lod2_buildings"] = sum(
        r["statistics"]["lod2_buildings"]
        for r in successful
    )

    summary["total_vertices"] = sum(
        r["vertices"]
        for r in successful
    )

    summary["total_triangles"] = sum(
        r["triangles"]
        for r in successful
    )

    summary["elapsed_seconds"] = round(
        time.perf_counter() - start,
        3
    )

    summary["status"] = (
        "failed" if failed else "success"
    )

    summary_path = save_summary(summary)

    print("\n=== Batch processing result ===")

    print("Successful meshes:", len(successful))
    print("Failed meshes:", len(failed))

    print("Buildings:", summary["total_buildings"])

    print("LOD1:", summary["total_lod1_buildings"])
    print("LOD2:", summary["total_lod2_buildings"])

    print("Vertices:", summary["total_vertices"])
    print("Triangles:", summary["total_triangles"])

    print(
        "Elapsed seconds:",
        summary["elapsed_seconds"]
    )

    print("\n=== Failed meshes ===")

    for result in failed:

        print(
            result["mesh_code"],
            result.get("failed_step"),
            result.get("error", "")
        )

    print("\nSummary:", summary_path)

    if failed:
        sys.exit(1)


if __name__ == "__main__":
    main()