import argparse
import gc
import hashlib
import json
import math
import platform
import resource
import statistics
import sys

from collections import Counter, defaultdict
from dataclasses import asdict
from pathlib import Path
from time import perf_counter

import numpy as np
import shapely

import verify_real_composition_optimization as replay
import verify_composition_optimization as reference_module


MODES = (
    "reference",
    "automatic",
    "shared",
)

SAMPLES_PER_CLASS = 3

EXPECTED_SCORE_HASH = (
    "1fb14173c3e67730204776f200950a627"
    "067e44bc527fbac0e68d34bb254c210"
)

OUTPUT_DIR = (
    replay.OUTPUT_DIR / "benchmark"
)


def select_records(records):

    groups = defaultdict(list)

    for index, record in enumerate(records):

        category = record["v2"]["composition_type"]

        groups[category].append((index, record))

    selected = []

    for category in sorted(groups):

        items = groups[category]

        count = min(
            SAMPLES_PER_CLASS,
            len(items),
        )

        if count == 1:

            indices = [0]

        else:

            indices = [
                i * (len(items) - 1) // (count - 1)
                for i in range(count)
            ]

        for index in indices:

            selected.append(items[index])

    selected.sort(key=lambda item: item[0])

    replay.require(
        len({index for index, _ in selected})
        == len(selected),
        "Duplicate sampled record",
    )

    return selected


def current_source_hash():

    path = (
        replay.BACKEND_DIR
        / "src/algorithm/scoring/composition_score.py"
    )

    return hashlib.sha256(
        path.read_bytes()
    ).hexdigest()


def build_inputs(landmark, report, smoke):

    groups = defaultdict(list)

    for record in report["records"]:

        replay.require(
            record["landmark_id"]
            == landmark.landmark_id,
            "Landmark mismatch",
        )

        key = (
            record["distance_m"],
            record["observer_azimuth_deg"],
        )

        groups[key].append(record)

    replay.require(
        len(groups) == report["silhouette_count"],
        "Unexpected silhouette count",
    )

    scenes = []

    for scene_index, (key, records) in enumerate(
        groups.items()
    ):

        if smoke and scene_index >= 1:
            break

        distance, azimuth = key

        frame, silhouette = replay.build_scene(
            landmark,
            distance,
            azimuth,
        )

        cases = []

        for index, record in select_records(records):

            disk = replay.create_disk(
                frame,
                record["image_x"],
                record["image_y"],
                record["diameter_deg"],
            )

            replay.compare(
                record["celestial_azimuth_deg"],
                replay.normalize(disk.azimuth_deg),
                "Sample celestial azimuth",
            )

            replay.compare(
                record["celestial_altitude_deg"],
                replay.normalize(disk.altitude_deg),
                "Sample celestial altitude",
            )

            projection = replay.project_celestial_disk(
                frame=frame,
                disk=disk,
                boundary_count=replay.BOUNDARY_COUNT,
            )

            case_id = (
                f"{landmark.landmark_id}/"
                f"{distance}/{azimuth}/{index}"
            )

            cases.append(
                (case_id, projection, record)
            )

        scenes.append(
            (silhouette, cases)
        )

    return scenes


def update_digest(digest, case_id, result):

    payload = json.dumps(
        {
            "case_id": case_id,
            "score": replay.normalize(asdict(result)),
        },
        sort_keys=True,
        allow_nan=False,
        separators=(",", ":"),
    )

    digest.update(
        payload.encode("utf-8") + b"\n"
    )


def run_mode(mode, scenes, reference):

    gc.collect()

    digest = hashlib.sha256()

    latencies = []

    preparation_ms = 0.0

    classifications = Counter()

    by_classification = defaultdict(list)

    for silhouette, cases in scenes:

        prepared = None

        if mode == "shared":

            start = perf_counter()

            prepared = replay.prepare_landmark_geometry(
                silhouette
            )

            preparation_ms += (
                perf_counter() - start
            ) * 1000

        for case_id, projection, record in cases:

            start = perf_counter()

            if mode == "reference":

                result = reference.score(
                    silhouette,
                    projection,
                )

            elif mode == "automatic":

                result = replay.calculate_composition_score(
                    silhouette,
                    projection,
                )

            elif mode == "shared":

                result = replay.calculate_composition_score(
                    silhouette,
                    projection,
                    prepared=prepared,
                )

            else:

                raise ValueError(mode)

            elapsed_ms = (
                perf_counter() - start
            ) * 1000

            latencies.append(elapsed_ms)

            # Validation and serialization are outside
            # the measured scoring interval.

            replay.compare_historical_score(
                record["v2"],
                result,
                case_id,
            )

            update_digest(
                digest,
                case_id,
                result,
            )

            category = replay.normalize(
                result.composition_type
            )

            classifications[category] += 1

            by_classification[category].append(
                elapsed_ms
            )

        del prepared

    return {
        "cases": len(latencies),
        "silhouettes": len(scenes),
        "latencies_ms": latencies,
        "preparation_ms": preparation_ms,
        "classifications": dict(classifications),
        "by_classification_ms": dict(by_classification),
        "result_sha256": digest.hexdigest(),
    }


def latency_summary(values):

    replay.require(
        len(values) > 0,
        "No benchmark samples",
    )

    return {
        "count": len(values),
        "total_ms": math.fsum(values),
        "mean_ms": statistics.mean(values),
        "p50_ms": statistics.median(values),
        "p95_ms": float(np.percentile(values, 95)),
        "p99_ms": float(np.percentile(values, 99)),
        "max_ms": max(values),
    }


def main():

    parser = argparse.ArgumentParser()

    parser.add_argument(
        "--mode",
        choices=MODES,
        required=True,
    )

    parser.add_argument(
        "--round",
        type=int,
        default=1,
    )

    parser.add_argument(
        "--landmark",
        choices=replay.EXPECTED_COUNTS,
    )

    parser.add_argument(
        "--smoke",
        action="store_true",
    )

    args = parser.parse_args()

    replay.require(
        args.round >= 1,
        "Invalid round",
    )

    replay.require(
        current_source_hash() == EXPECTED_SCORE_HASH,
        "Production score source changed",
    )

    reference = (
        reference_module.build_reference()
        if args.mode == "reference"
        else None
    )

    landmark_ids = (
        [args.landmark]
        if args.landmark
        else list(replay.EXPECTED_COUNTS)
    )

    all_latencies = []

    all_classifications = Counter()

    all_class_latencies = defaultdict(list)

    total_preparation_ms = 0.0

    total_silhouettes = 0

    results = {}

    started = perf_counter()

    with replay.TestClient(replay.app):

        service = replay.app.state.shooting_service

        replay.require(
            service is not None and service.is_ready,
            "Shooting service unavailable",
        )

        landmarks = {
            landmark.landmark_id: landmark
            for landmark in service.landmarks.get_all()
        }

        for landmark_id in landmark_ids:

            report = replay.load_historical(
                landmark_id
            )

            scenes = build_inputs(
                landmarks[landmark_id],
                report,
                args.smoke,
            )

            del report

            # Warm up the selected implementation.
            # Warm-up time is not included in measurements.

            warmup_scene = [
                (
                    scenes[0][0],
                    scenes[0][1][:3],
                )
            ]

            run_mode(
                args.mode,
                warmup_scene,
                reference,
            )

            del warmup_scene

            result = run_mode(
                args.mode,
                scenes,
                reference,
            )

            values = result.pop("latencies_ms")

            class_values = result.pop(
                "by_classification_ms"
            )

            result["latency"] = latency_summary(
                values
            )

            result["total_ms"] = (
                result["latency"]["total_ms"]
                + result["preparation_ms"]
            )

            result["by_classification"] = {
                category: latency_summary(items)
                for category, items in class_values.items()
            }

            results[landmark_id] = result

            all_latencies.extend(values)

            all_classifications.update(
                result["classifications"]
            )

            for category, items in class_values.items():

                all_class_latencies[category].extend(
                    items
                )

            total_preparation_ms += (
                result["preparation_ms"]
            )

            total_silhouettes += (
                result["silhouettes"]
            )

            print(
                f"PASS: {landmark_id} "
                f"mode={args.mode} "
                f"cases={result['cases']} "
                f"scoring_ms="
                f"{result['latency']['total_ms']:.3f} "
                f"preparation_ms="
                f"{result['preparation_ms']:.3f}",
                flush=True,
            )

            del scenes
            gc.collect()

    if not args.smoke and not args.landmark:

        replay.require(
            total_silhouettes == 342,
            "Incomplete benchmark silhouettes",
        )

        replay.require(
            len(all_classifications) == 9,
            "Missing composition classifications",
        )

        replay.require(
            0 < len(all_latencies) <= 9234,
            "Unexpected sample count",
        )

    replay.require(
        current_source_hash() == EXPECTED_SCORE_HASH,
        "Source changed during benchmark",
    )

    latency = latency_summary(all_latencies)

    total_ms = (
        latency["total_ms"]
        + total_preparation_ms
    )

    summary = {
        "mode": args.mode,
        "round": args.round,
        "smoke": args.smoke,
        "landmark_filter": args.landmark,
        "landmark_count": len(results),
        "silhouettes": total_silhouettes,
        "cases": len(all_latencies),
        "boundary_count": replay.BOUNDARY_COUNT,
        "samples_per_class": SAMPLES_PER_CLASS,
        "classifications": dict(all_classifications),
        "latency": latency,
        "preparation_ms": total_preparation_ms,
        "total_ms": total_ms,
        "effective_mean_ms": (
            total_ms / len(all_latencies)
        ),
        "evaluations_per_second": (
            len(all_latencies) * 1000 / total_ms
        ),
        "peak_rss_kib": resource.getrusage(
            resource.RUSAGE_SELF
        ).ru_maxrss,
        "elapsed_seconds": perf_counter() - started,
        "current_score_sha256": current_source_hash(),
        "environment": {
            "python": sys.version,
            "platform": platform.platform(),
            "numpy": np.__version__,
            "shapely": shapely.__version__,
            "geos": shapely.geos_version_string,
        },
        "by_classification": {
            category: latency_summary(values)
            for category, values
            in all_class_latencies.items()
        },
        "by_landmark": results,
    }

    OUTPUT_DIR.mkdir(
        parents=True,
        exist_ok=True,
    )

    scope = args.landmark or "all"

    suffix = "_smoke" if args.smoke else ""

    output = OUTPUT_DIR / (
        f"{scope}_{args.mode}_"
        f"round{args.round}{suffix}.json"
    )

    temporary = output.with_suffix(".json.part")

    temporary.write_text(
        json.dumps(
            summary,
            ensure_ascii=False,
            allow_nan=False,
            indent=2,
        ),
        encoding="utf-8",
    )

    temporary.replace(output)

    print("\n=== Benchmark summary ===")

    print(
        json.dumps(
            {
                key: value
                for key, value in summary.items()
                if key not in (
                    "by_landmark",
                    "by_classification",
                )
            },
            ensure_ascii=False,
            indent=2,
        )
    )

    print("Saved:", output)
    print("PASS: Benchmark completed")


if __name__ == "__main__":
    main()
