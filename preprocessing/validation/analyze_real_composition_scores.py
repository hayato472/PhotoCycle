
from __future__ import annotations

import hashlib
import json
from collections import Counter, defaultdict
from pathlib import Path
from time import perf_counter

import numpy as np
from scipy.stats import spearmanr


ROOT_DIR = Path(__file__).resolve().parents[2]
OUTPUT_DIR = ROOT_DIR / "data/visualization"

EXPECTED_COUNTS = {
    "landmark_tower": 7626,
    "intercontinental_hotel": 6636,
    "cosmo_clock_21": 9216,
    "red_brick_warehouse_1": 7584,
    "red_brick_warehouse_2": 7584,
    "marine_tower": 7584,
    "yokohama_customs": 7584,
    "kanagawa_prefectural_office": 7584,
    "port_opening_memorial": 7584,
    "world_porters": 6162,
    "yokohama_museum_of_art": 7584,
}

TOLERANCE = 1e-9


def require(condition, message):
    if not condition:
        raise RuntimeError(message)


def sha256_file(path):
    digest = hashlib.sha256()

    with path.open("rb") as file:
        for chunk in iter(lambda: file.read(1024 * 1024), b""):
            digest.update(chunk)

    return digest.hexdigest()


def summarize(values):
    values = np.asarray(values, dtype=np.float64)

    if values.size == 0:
        return None

    require(
        np.all(np.isfinite(values)),
        "Non-finite statistical value",
    )

    return {
        "count": int(values.size),
        "min": float(np.min(values)),
        "mean": float(np.mean(values)),
        "median": float(np.median(values)),
        "std": float(np.std(values)),
        "p05": float(np.percentile(values, 5)),
        "p25": float(np.percentile(values, 25)),
        "p75": float(np.percentile(values, 75)),
        "p95": float(np.percentile(values, 95)),
        "p99": float(np.percentile(values, 99)),
        "max": float(np.max(values)),
    }


def summarize_records(records):
    if not records:
        return {"count": 0}

    v1 = np.asarray([r["v1_score"] for r in records])
    v2 = np.asarray([r["v2_score"] for r in records])
    difference = v2 - v1

    return {
        "count": len(records),
        "v1_score": summarize(v1),
        "v2_score": summarize(v2),
        "score_difference": summarize(difference),
        "v2_higher": int(np.sum(difference > TOLERANCE)),
        "v2_lower": int(np.sum(difference < -TOLERANCE)),
        "unchanged": int(
            np.sum(np.abs(difference) <= TOLERANCE)
        ),
        "v1_ms": summarize([r["v1_ms"] for r in records]),
        "v2_ms": summarize([r["v2_ms"] for r in records]),
        "projection_ms": summarize(
            [r["projection_ms"] for r in records]
        ),
        "classification_counts": dict(
            Counter(r["classification"] for r in records)
        ),
        "max_decomposition_error": max(
            r["decomposition_error"] for r in records
        ),
        "max_upper_bound_excess": max(
            r["upper_bound_excess"] for r in records
        ),
    }


def grouped_statistics(records, key_function):
    groups = defaultdict(list)

    for record in records:
        groups[str(key_function(record))].append(record)

    return {
        key: summarize_records(group)
        for key, group in sorted(groups.items())
    }


def distance_group(record):
    distance = record["normalized_boundary_distance"]

    for upper in (0.5, 1, 2, 4, 8, 16):
        if distance < upper:
            lower = {
                0.5: 0,
                1: 0.5,
                2: 1,
                4: 2,
                8: 4,
                16: 8,
            }[upper]

            return f"{lower}-{upper}"

    return "16-inf"


def altitude_group(record):
    altitude = record["celestial_altitude_deg"]
    radius = record["diameter_deg"] / 2

    if altitude + radius < 0:
        return "fully_below_horizon"

    if altitude - radius < 0:
        return "intersects_horizon"

    if altitude < 5:
        return "0-5_deg"

    if altitude < 15:
        return "5-15_deg"

    if altitude < 30:
        return "15-30_deg"

    if altitude < 60:
        return "30-60_deg"

    return "60-90_deg"


def ranking_statistics(records):
    if len(records) < 2:
        return None

    v1 = np.asarray([r["v1_score"] for r in records])
    v2 = np.asarray([r["v2_score"] for r in records])

    correlation = None

    if np.ptp(v1) > 0 and np.ptp(v2) > 0:
        value = float(spearmanr(v1, v2).statistic)

        if np.isfinite(value):
            correlation = value

    comparisons = {}

    for requested_k in (10, 50, 100, 500, 1000):
        k = min(requested_k, len(records))

        # Include all cases tied at the cutoff.
        threshold_v1 = np.sort(v1)[-k]
        threshold_v2 = np.sort(v2)[-k]

        top_v1 = set(
            np.flatnonzero(v1 >= threshold_v1).tolist()
        )

        top_v2 = set(
            np.flatnonzero(v2 >= threshold_v2).tolist()
        )

        intersection = len(top_v1 & top_v2)
        union = len(top_v1 | top_v2)

        comparisons[str(requested_k)] = {
            "requested_k": requested_k,
            "effective_k": k,
            "v1_count": len(top_v1),
            "v2_count": len(top_v2),
            "intersection": intersection,
            "jaccard": intersection / union,
            "v1_retention": intersection / len(top_v1),
            "v2_retention": intersection / len(top_v2),
        }

    return {
        "spearman_correlation": correlation,
        "top_k": comparisons,
    }


def compact_record(item):
    v1 = item["v1"]
    v2 = item["v2"]

    return {
        "landmark_id": item["landmark_id"],
        "synthetic": item["synthetic"],
        "distance_m": item["distance_m"],
        "observer_azimuth_deg": item["observer_azimuth_deg"],
        "diameter_deg": item["diameter_deg"],
        "position_name": item["position_name"],
        "baseline_case": item["baseline_case"],
        "image_x": item["image_x"],
        "image_y": item["image_y"],
        "celestial_azimuth_deg": item["celestial_azimuth_deg"],
        "celestial_altitude_deg": item["celestial_altitude_deg"],
        "overlap_fraction": item["overlap_fraction"],
        "opening_fraction": item["opening_fraction"],
        "outside_fraction": item["outside_fraction"],
        "normalized_boundary_distance":
            item["normalized_boundary_distance"],
        "target_visible_fraction":
            item["target_visible_fraction"],
        "fully_inside_landmark":
            item["fully_inside_landmark"],
        "fully_inside_opening":
            item["fully_inside_opening"],
        "v1_score": v1["score"],
        "v2_score": v2["score"],
        "classification_v1": v1["composition_type"],
        "classification": v2["composition_type"],
        "classification_reason": v2["classification_reason"],
        "dominant_score_type": v2["dominant_score_type"],
        "size_score": v2["size_score"],
        "proximity_score": v2["proximity_score"],
        "direction_score": v2["direction_score"],
        "decomposition_error": item["decomposition_error"],
        "upper_bound_excess": item["upper_bound_excess"],
        "projection_ms": item["projection_ms"],
        "v1_ms": item["v1_ms"],
        "v2_ms": item["v2_ms"],
    }


def validate_record(item, landmark_id):
    require(
        item["landmark_id"] == landmark_id,
        "Landmark ID mismatch",
    )

    for version in ("v1", "v2"):
        score = item[version]["score"]

        require(
            np.isfinite(score) and 0 <= score <= 1,
            f"Invalid {version} score",
        )

    fractions = np.asarray([
        item["overlap_fraction"],
        item["opening_fraction"],
        item["outside_fraction"],
    ])

    require(
        np.all(np.isfinite(fractions)),
        "Non-finite area fraction",
    )

    require(
        np.all(fractions >= -TOLERANCE)
        and np.all(fractions <= 1 + TOLERANCE),
        "Invalid area fraction",
    )

    require(
        abs(float(fractions.sum()) - 1) <= TOLERANCE,
        "Area conservation violation",
    )

    require(
        abs(
            item["score_difference"]
            - (item["v2"]["score"] - item["v1"]["score"])
        ) <= TOLERANCE,
        "Score difference mismatch",
    )

    require(
        abs(
            sum(item["v2"]["components"].values())
            - item["v2"]["score"]
        ) <= TOLERANCE,
        "V2 decomposition mismatch",
    )

    require(
        abs(item["decomposition_error"]) <= TOLERANCE,
        "Decomposition error",
    )

    require(
        item["upper_bound_excess"] <= TOLERANCE,
        "Upper bound violation",
    )

    require(
        item["distance_m"] in (100, 300, 500, 1000),
        "Unexpected observation distance",
    )

    require(
        item["diameter_deg"] in (0.50, 0.55, 0.57),
        "Unexpected celestial diameter",
    )

    require(
        item["observer_azimuth_deg"] in range(0, 360, 45),
        "Unexpected observer azimuth",
    )

    require(
        -90 <= item["celestial_altitude_deg"] <= 90,
        "Invalid celestial altitude",
    )

    for key in (
        "normalized_boundary_distance",
        "projection_ms",
        "v1_ms",
        "v2_ms",
    ):
        require(
            np.isfinite(item[key]) and item[key] >= 0,
            f"Invalid {key}",
        )

    if item["v2"]["composition_type"] == "occulted":
        require(
            item["v2"]["score"] <= TOLERANCE,
            "Occulted case has positive score",
        )


def load_records():
    records = []
    sources = []

    v1_hashes = set()
    v2_hashes = set()

    silhouette_count = 0
    skipped_count = 0
    baseline_count = 0

    for landmark_id, expected_count in EXPECTED_COUNTS.items():
        path = OUTPUT_DIR / (
            f"real_composition_scores_{landmark_id}.json"
        )

        require(path.is_file(), f"Missing file: {path}")

        print("Loading:", landmark_id, flush=True)

        with path.open(encoding="utf-8") as file:
            data = json.load(file)

        require(not data["quick"], "Quick-run file detected")

        require(
            data["landmark_filter"] == landmark_id,
            "Landmark filter mismatch",
        )

        require(
            data["boundary_count"] == 2048,
            "Boundary count mismatch",
        )

        require(
            data["test_count"]
            == len(data["records"])
            == expected_count,
            "Test count mismatch",
        )

        require(
            data["overall"]["count"] == expected_count,
            "Summary count mismatch",
        )

        v1_hashes.add(data["score_v1_sha256"])
        v2_hashes.add(data["score_v2_sha256"])

        silhouette_count += data["silhouette_count"]
        skipped_count += data["skipped_count"]
        baseline_count += data["baseline_count"]

        identities = set()
        local_baseline_count = 0
        local_silhouettes = set()

        for item in data["records"]:
            validate_record(item, landmark_id)

            identity = (
                item["distance_m"],
                item["observer_azimuth_deg"],
                item["diameter_deg"],
                item["position_name"],
                item["image_x"],
                item["image_y"],
            )

            require(
                identity not in identities,
                f"Duplicate case: {landmark_id}, {identity}",
            )

            identities.add(identity)

            local_silhouettes.add((
                item["distance_m"],
                item["observer_azimuth_deg"],
            ))

            local_baseline_count += int(
                item["baseline_case"]
            )

            records.append(compact_record(item))

        require(
            local_baseline_count == data["baseline_count"],
            "Baseline count mismatch",
        )

        require(
            len(local_silhouettes) == data["silhouette_count"],
            "Silhouette count mismatch",
        )

        sources.append({
            "landmark_id": landmark_id,
            "filename": path.name,
            "sha256": sha256_file(path),
            "size_bytes": path.stat().st_size,
            "test_count": expected_count,
            "silhouette_count": data["silhouette_count"],
            "skipped_count": data["skipped_count"],
            "baseline_count": data["baseline_count"],
            "elapsed_seconds": data["elapsed_seconds"],
        })

        del data

    require(len(v1_hashes) == 1, "Mixed V1 versions")
    require(len(v2_hashes) == 1, "Mixed V2 versions")

    require(
        len(records) == sum(EXPECTED_COUNTS.values()),
        "Unexpected total test count",
    )

    require(silhouette_count == 342, "Silhouette total mismatch")
    require(skipped_count == 10, "Skipped total mismatch")
    require(baseline_count == 5334, "Baseline total mismatch")

    v1_hash = next(iter(v1_hashes))
    v2_hash = next(iter(v2_hashes))

    current_v1_hash = sha256_file(
        ROOT_DIR
        / "preprocessing/validation/reference"
        / "composition_score_v1.py"
    )

    current_v2_hash = sha256_file(
        ROOT_DIR
        / "backend/src/algorithm/scoring"
        / "composition_score.py"
    )

    require(
        v1_hash == current_v1_hash,
        "Current V1 source differs from validation source",
    )

    require(
        v2_hash == current_v2_hash,
        "Current V2 source differs from validation source",
    )

    metadata = {
        "landmark_count": len(sources),
        "test_count": len(records),
        "silhouette_count": silhouette_count,
        "skipped_count": skipped_count,
        "baseline_count": baseline_count,
        "boundary_count": 2048,
        "score_v1_sha256": v1_hash,
        "score_v2_sha256": v2_hash,
        "sources": sources,
    }

    return records, metadata


def main():
    start = perf_counter()

    records, metadata = load_records()

    print("\nPASS: Input integrity checks")

    baseline = [
        r for r in records if r["baseline_case"]
    ]

    extended = [
        r for r in records if not r["baseline_case"]
    ]

    fully_above_horizon = [
        r for r in records
        if r["celestial_altitude_deg"] - r["diameter_deg"] / 2 >= 0
    ]

    below_horizon = [
        r for r in records
        if altitude_group(r) == "fully_below_horizon"
    ]

    lower_contour = [
        r for r in records
        if r["classification_reason"] == "lower_contour"
    ]

    print("Calculating statistics...", flush=True)

    report = {
        "metadata": metadata,
        "overall": summarize_records(records),
        "baseline": summarize_records(baseline),
        "extended_only": summarize_records(extended),
        "by_landmark": grouped_statistics(
            records, lambda r: r["landmark_id"]
        ),
        "by_classification": grouped_statistics(
            records, lambda r: r["classification"]
        ),
        "by_dominant_score_type": grouped_statistics(
            records, lambda r: r["dominant_score_type"]
        ),
        "by_observation_distance": grouped_statistics(
            records, lambda r: r["distance_m"]
        ),
        "by_celestial_diameter": grouped_statistics(
            records, lambda r: r["diameter_deg"]
        ),
        "by_boundary_distance": grouped_statistics(
            records, distance_group
        ),
        "by_altitude": grouped_statistics(
            records, altitude_group
        ),
        "by_geometry_source": grouped_statistics(
            records,
            lambda r: "synthetic" if r["synthetic"] else "plateau",
        ),
        "baseline_by_landmark": grouped_statistics(
            baseline, lambda r: r["landmark_id"]
        ),
        "ranking": ranking_statistics(records),
        "baseline_ranking": ranking_statistics(baseline),
        "above_horizon_ranking": ranking_statistics(
            fully_above_horizon
        ),
        "classification_transitions": dict(Counter(
            f'{r["classification_v1"]} -> {r["classification"]}'
            for r in records
        )),
        "diagnostics": {
            "fully_below_horizon": summarize_records(
                below_horizon
            ),
            "lower_contour": summarize_records(lower_contour),
            "below_horizon_score_ge_0_8": sum(
                r["v2_score"] >= 0.8 for r in below_horizon
            ),
            "lower_contour_score_ge_0_8": sum(
                r["v2_score"] >= 0.8 for r in lower_contour
            ),
        },
        "examples": {
            "top_v1": sorted(
                records,
                key=lambda r: r["v1_score"],
                reverse=True,
            )[:50],
            "top_v2": sorted(
                records,
                key=lambda r: r["v2_score"],
                reverse=True,
            )[:50],
            "top_v2_above_horizon": sorted(
                fully_above_horizon,
                key=lambda r: r["v2_score"],
                reverse=True,
            )[:50],
            "largest_increases": sorted(
                records,
                key=lambda r: r["v2_score"] - r["v1_score"],
                reverse=True,
            )[:50],
            "largest_decreases": sorted(
                records,
                key=lambda r: r["v2_score"] - r["v1_score"],
            )[:50],
            "top_below_horizon": sorted(
                below_horizon,
                key=lambda r: r["v2_score"],
                reverse=True,
            )[:20],
        },
    }

    report["elapsed_seconds"] = perf_counter() - start

    output = OUTPUT_DIR / "real_composition_analysis.json"
    temporary = output.with_suffix(".json.part")

    with temporary.open("w", encoding="utf-8") as file:
        json.dump(
            report,
            file,
            ensure_ascii=False,
            indent=2,
            allow_nan=False,
        )

    temporary.replace(output)

    print("\n=== Overall summary ===")

    print(json.dumps(
        report["overall"],
        ensure_ascii=False,
        indent=2,
    ))

    for section in (
        "by_landmark",
        "by_classification",
        "by_observation_distance",
        "by_celestial_diameter",
        "by_boundary_distance",
        "by_altitude",
    ):
        print(f"\n=== {section} ===")

        for key, stats in report[section].items():
            print(
                key,
                "count:", stats["count"],
                "V1 mean:", round(stats["v1_score"]["mean"], 6),
                "V2 mean:", round(stats["v2_score"]["mean"], 6),
                "V2 P95:", round(stats["v2_score"]["p95"], 6),
                "V2 max:", round(stats["v2_score"]["max"], 6),
            )

    print("\n=== Baseline summary ===")
    print(json.dumps(report["baseline"], indent=2))

    print("\n=== Ranking comparison ===")
    print(json.dumps(report["ranking"], indent=2))

    print("\n=== Diagnostics ===")
    print(json.dumps(report["diagnostics"], indent=2))

    print("\nTotal cases:", len(records))
    print("Baseline cases:", len(baseline))
    print("Extended-only cases:", len(extended))
    print("Elapsed seconds:", report["elapsed_seconds"])
    print("Saved:", output)

    print("\nPASS: Integrated composition analysis completed")


if __name__ == "__main__":
    main()
