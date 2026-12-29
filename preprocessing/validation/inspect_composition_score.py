import json
import math

from pathlib import Path

import numpy as np

from shapely.geometry import box

from verify_composition_score import (
    evaluate,
    OUTPUT_DIR,
)


SOLID = box(-1, -1, 1, 1)

RING = box(
    -2, -2, 2, 2
).difference(
    box(-0.5, -0.5, 0.5, 0.5)
)

U_SHAPE = box(
    -2, -2, 2, 2
).difference(
    box(-1, -1, 1, 3)
)


def summarize(result):

    return {
        "score": result.score,
        "type": result.composition_type.value,
        "dominant": result.dominant_score_type,
        "near": result.near_score,
        "partial_overlap": (
            result.partial_overlap_score
        ),
        "opening": result.opening_score,
        "partial_opening": (
            result.partial_opening_score
        ),
        "scenic": result.scenic_score,
        "direction": result.direction_score,
        "fill": result.opening_fill_score,
        "clearance": (
            result.opening_clearance_score
        ),
        "warnings": list(result.warnings),
    }


def inspect_continuity(
    name,
    geometry,
    center,
    position_function,
):

    print(f"\n=== {name} ===")

    records = []

    for epsilon in (
        1e-2,
        1e-3,
        1e-4,
        1e-5,
        1e-6,
        1e-7,
        1e-8,
    ):

        left = evaluate(
            geometry,
            *position_function(center - epsilon),
        )

        middle = evaluate(
            geometry,
            *position_function(center),
        )

        right = evaluate(
            geometry,
            *position_function(center + epsilon),
        )

        difference = abs(
            left.score - right.score
        )

        center_difference = max(
            abs(left.score - middle.score),
            abs(right.score - middle.score),
        )

        record = {
            "epsilon": epsilon,
            "difference": difference,
            "center_difference": (
                center_difference
            ),
            "left": summarize(left),
            "center": summarize(middle),
            "right": summarize(right),
        }

        records.append(record)

        print(
            f"eps={epsilon:.0e}",
            f"left={left.score:.9f}",
            f"center={middle.score:.9f}",
            f"right={right.score:.9f}",
            f"diff={difference:.9f}",
            f"center_diff={center_difference:.9f}",
        )

        print(
            "  dominant:",
            left.dominant_score_type,
            middle.dominant_score_type,
            right.dominant_score_type,
        )

    return records


def inspect_distance_transition():

    print("\n=== Distance transition ===")

    records = []

    for distance in np.linspace(
        0.0, 5.0, 501
    ):

        distance = float(distance)

        x = 1.2 + 0.4 * distance

        result = evaluate(
            SOLID,
            x,
            0.0,
            0.2,
        )

        records.append({
            "distance": distance,
            **summarize(result),
        })

    transition = [
        record
        for record in records
        if 1.5 <= record["distance"] <= 2.5
    ]

    minimum = min(
        transition,
        key=lambda record: record["score"],
    )

    print("Transition minimum:", minimum)

    print("\nDistance    Near      Scenic    Final")

    for record in records[::25]:

        print(
            f"{record['distance']:8.2f}",
            f"{record['near']:9.6f}",
            f"{record['scenic']:9.6f}",
            f"{record['score']:9.6f}",
        )

    return {
        "minimum": minimum,
        "records": records,
    }


def inspect_overlap():

    print("\n=== Partial overlap details ===")

    records = []

    for x in np.linspace(
        0.8, 1.2, 41
    ):

        result = evaluate(
            SOLID,
            float(x),
            0.0,
            0.2,
        )

        record = {
            "x": float(x),
            **summarize(result),
        }

        records.append(record)

        print(
            f"x={x:.3f}",
            f"near={result.near_score:.6f}",
            f"overlap={result.partial_overlap_score:.6f}",
            f"final={result.score:.6f}",
            result.dominant_score_type,
        )

    return records


def inspect_opening():

    print("\n=== Opening details ===")

    records = []

    for x in np.linspace(
        0.0, 0.6, 61
    ):

        result = evaluate(
            RING,
            float(x),
            0.0,
            0.2,
        )

        record = {
            "x": float(x),
            **summarize(result),
        }

        records.append(record)

        print(
            f"x={x:.3f}",
            f"opening={result.opening_score:.6f}",
            f"partial={result.partial_opening_score:.6f}",
            f"final={result.score:.6f}",
            result.dominant_score_type,
        )

    return records


def main():

    results = {}

    # Refine the worst transition from
    # the original distance sweep.

    results["distance_continuity"] = (
        inspect_continuity(
            "Distance continuity",
            SOLID,
            2.0113,
            lambda x: (x, 0.0, 0.2),
        )
    )

    # Complete opening containment boundary.

    results["opening_continuity"] = (
        inspect_continuity(
            "Opening containment boundary",
            RING,
            0.3,
            lambda x: (x, 0.0, 0.2),
        )
    )

    # Symmetric nearest-contour directions.

    results["direction_continuity"] = (
        inspect_continuity(
            "Ambiguous contour direction",
            U_SHAPE,
            0.0,
            lambda x: (x, 1.0, 0.2),
        )
    )

    results["distance_transition"] = (
        inspect_distance_transition()
    )

    results["partial_overlap"] = (
        inspect_overlap()
    )

    results["opening_details"] = (
        inspect_opening()
    )

    OUTPUT_DIR.mkdir(
        parents=True,
        exist_ok=True,
    )

    output_path = (
        OUTPUT_DIR
        / "composition_score_diagnostics.json"
    )

    with output_path.open(
        "w",
        encoding="utf-8",
    ) as file:

        json.dump(
            results,
            file,
            ensure_ascii=False,
            indent=2,
            allow_nan=False,
        )

    print("\n=== Diagnostics completed ===")

    print("Output:", output_path)


if __name__ == "__main__":

    main()