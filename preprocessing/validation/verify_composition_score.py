import json
import math
import sys

from collections import Counter
from pathlib import Path
from time import perf_counter
from types import SimpleNamespace

import numpy as np

from shapely.geometry import box, Point


ROOT_DIR = Path(__file__).resolve().parents[2]

BACKEND_DIR = ROOT_DIR / "backend"

sys.path.insert(0, str(BACKEND_DIR))


from src.algorithm.scoring.composition_score import (
    calculate_composition_score,
)


OUTPUT_DIR = ROOT_DIR / "data" / "visualization"

BOUNDARY_COUNT = 2048

SAMPLE_COUNT = 4001

JUMP_THRESHOLD = 0.02


def evaluate(geometry, x, y, radius):

    landmark = SimpleNamespace(
        geometry=geometry,
    )

    celestial = SimpleNamespace(
        geometry=Point(x, y).buffer(
            radius,
            quad_segs=BOUNDARY_COUNT // 4,
        ),
        center=np.array(
            [x, y],
            dtype=np.float64,
        ),
    )

    result = calculate_composition_score(
        landmark,
        celestial,
    )

    assert math.isfinite(result.score)

    assert 0.0 <= result.score <= 1.0

    return result


def evaluate_sweep(
    name,
    geometry,
    parameters,
    position_function,
):

    start = perf_counter()

    records = []

    for parameter in parameters:

        parameter = float(parameter)

        x, y, radius = position_function(
            parameter
        )

        result = evaluate(
            geometry,
            x,
            y,
            radius,
        )

        records.append({
            "parameter": parameter,

            "x": float(x),
            "y": float(y),
            "radius": float(radius),

            "score": result.score,

            "composition_type": (
                result.composition_type.value
            ),

            "dominant_score_type": (
                result.dominant_score_type
            ),

            "proximity_score": (
                result.proximity_score
            ),

            "size_score": result.size_score,

            "overlap_score": (
                result.overlap_score
            ),

            "direction_score": (
                result.direction_score
            ),

            "opening_fill_score": (
                result.opening_fill_score
            ),

            "opening_clearance_score": (
                result.opening_clearance_score
            ),

            "near_score": result.near_score,

            "partial_overlap_score": (
                result.partial_overlap_score
            ),

            "opening_score": (
                result.opening_score
            ),

            "partial_opening_score": (
                result.partial_opening_score
            ),

            "scenic_score": result.scenic_score,

            "warnings": list(result.warnings),
        })

    scores = np.asarray([
        record["score"]
        for record in records
    ])

    differences = np.abs(
        np.diff(scores)
    )

    max_index = int(
        np.argmax(differences)
    )

    peak_index = int(
        np.argmax(scores)
    )

    jump_indices = np.flatnonzero(
        differences > JUMP_THRESHOLD
    )

    transitions = []

    for i in range(len(records) - 1):

        first = records[i]
        second = records[i + 1]

        if (
            first["composition_type"]
            != second["composition_type"]
        ):

            transitions.append({
                "before": first,
                "after": second,
                "score_difference": float(
                    differences[i]
                ),
            })

    elapsed = perf_counter() - start

    summary = {
        "name": name,

        "sample_count": len(records),

        "minimum_score": float(
            scores.min()
        ),

        "maximum_score": float(
            scores.max()
        ),

        "mean_score": float(
            scores.mean()
        ),

        "maximum_adjacent_difference": float(
            differences.max()
        ),

        "p95_adjacent_difference": float(
            np.percentile(differences, 95)
        ),

        "p99_adjacent_difference": float(
            np.percentile(differences, 99)
        ),

        "large_jump_count": len(jump_indices),

        "peak": records[peak_index],

        "worst_transition": {
            "before": records[max_index],

            "after": records[max_index + 1],

            "difference": float(
                differences[max_index]
            ),
        },

        "classification_counts": dict(
            Counter(
                record["composition_type"]
                for record in records
            )
        ),

        "dominant_score_counts": dict(
            Counter(
                record["dominant_score_type"]
                for record in records
            )
        ),

        "classification_transitions": (
            transitions
        ),

        "elapsed_seconds": elapsed,

        "mean_ms": (
            elapsed * 1000 / len(records)
        ),
    }

    print(f"\n=== {name} ===")

    print("Samples:", len(records))

    print(
        "Score range:",
        f"{scores.min():.9f}",
        "to",
        f"{scores.max():.9f}",
    )

    print(
        "Maximum adjacent difference:",
        f"{differences.max():.9f}",
    )

    print(
        "P99 adjacent difference:",
        f"{summary['p99_adjacent_difference']:.9f}",
    )

    print(
        "Large jumps:",
        len(jump_indices),
    )

    print(
        "Peak parameter:",
        records[peak_index]["parameter"],
    )

    print(
        "Peak classification:",
        records[peak_index]["composition_type"],
    )

    print(
        "Worst transition:",
        records[max_index]["parameter"],
        "->",
        records[max_index + 1]["parameter"],
    )

    print(
        "Classification:",
        records[max_index]["composition_type"],
        "->",
        records[max_index + 1]["composition_type"],
    )

    print(
        "Score:",
        records[max_index]["score"],
        "->",
        records[max_index + 1]["score"],
    )

    print(
        "Classification counts:",
        summary["classification_counts"],
    )

    print(
        "Dominant score counts:",
        summary["dominant_score_counts"],
    )

    print(
        "Elapsed seconds:",
        round(elapsed, 4),
    )

    return {
        "summary": summary,
        "records": records,
    }


def main():

    OUTPUT_DIR.mkdir(
        parents=True,
        exist_ok=True,
    )

    solid = box(
        -1, -1, 1, 1
    )

    ring = box(
        -2, -2, 2, 2
    ).difference(
        box(
            -0.5, -0.5, 0.5, 0.5
        )
    )

    start = perf_counter()

    results = {}

    # A. Cross a solid landmark.

    results["solid_crossing"] = evaluate_sweep(
        "A. Solid crossing",
        solid,
        np.linspace(
            -3.0, 3.0, SAMPLE_COUNT
        ),
        lambda x: (x, 0.0, 0.2),
    )

    # B. Cross an opening.

    results["opening_crossing"] = evaluate_sweep(
        "B. Opening crossing",
        ring,
        np.linspace(
            -1.0, 1.0, SAMPLE_COUNT
        ),
        lambda x: (x, 0.0, 0.2),
    )

    # C. Move around the landmark.

    results["direction_rotation"] = evaluate_sweep(
        "C. Direction rotation",
        solid,
        np.linspace(
            0.0, 360.0, SAMPLE_COUNT
        ),
        lambda angle: (
            1.6 * math.cos(
                math.radians(angle)
            ),
            1.6 * math.sin(
                math.radians(angle)
            ),
            0.2,
        ),
    )

    # D. Move away from the landmark.

    results["distance_decay"] = evaluate_sweep(
        "D. Distance decay",
        solid,
        np.linspace(
            1.2, 50.0, SAMPLE_COUNT
        ),
        lambda x: (x, 0.0, 0.2),
    )

    # E. Change celestial size while
    # keeping a normalized gap of 0.25.

    results["size_variation"] = evaluate_sweep(
        "E. Size variation",
        solid,
        np.geomspace(
            0.001, 2.0, SAMPLE_COUNT
        ),
        lambda radius: (
            0.0,
            1.0 + 1.5 * radius,
            radius,
        ),
    )

    total_samples = sum(
        result["summary"]["sample_count"]
        for result in results.values()
    )

    total_jumps = sum(
        result["summary"]["large_jump_count"]
        for result in results.values()
    )

    maximum_jump = max(
        result["summary"][
            "maximum_adjacent_difference"
        ]
        for result in results.values()
    )

    elapsed = perf_counter() - start

    report = {
        "boundary_count": BOUNDARY_COUNT,

        "jump_threshold": JUMP_THRESHOLD,

        "total_samples": total_samples,

        "total_large_jumps": total_jumps,

        "maximum_adjacent_difference": (
            maximum_jump
        ),

        "elapsed_seconds": elapsed,

        "results": results,
    }

    output_path = (
        OUTPUT_DIR
        / "composition_score_baseline.json"
    )

    with output_path.open(
        "w",
        encoding="utf-8",
    ) as file:

        json.dump(
            report,
            file,
            ensure_ascii=False,
            indent=2,
            allow_nan=False,
        )

    print("\n=== Overall summary ===")

    print(
        "Total samples:",
        total_samples,
    )

    print(
        "Total large jumps:",
        total_jumps,
    )

    print(
        "Maximum adjacent difference:",
        maximum_jump,
    )

    print(
        "Far-distance final score:",
        results["distance_decay"][
            "records"
        ][-1]["score"],
    )

    print(
        "Elapsed seconds:",
        round(elapsed, 4),
    )

    print(
        "Output:",
        output_path,
    )

    print(
        "\nPASS: All scores are finite "
        "and within [0, 1]"
    )

    if total_jumps > 0:

        print(
            "NOTICE: Large score changes "
            "require investigation"
        )

    else:

        print(
            "NOTICE: No large adjacent "
            "score changes detected"
        )


if __name__ == "__main__":

    main()