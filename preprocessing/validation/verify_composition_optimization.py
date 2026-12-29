import gc
import hashlib
import importlib.util
import math
import statistics
import sys

from collections import Counter
from dataclasses import fields
from pathlib import Path
from time import perf_counter
from types import SimpleNamespace

from shapely.geometry import (
    Point,
    Polygon,
    MultiPolygon,
    box,
)


ROOT = Path(__file__).resolve().parents[2]

sys.path.insert(0, str(ROOT / "backend"))


from src.algorithm.composition import (
    silhouette_relationship as relationship,
    contour_direction as contour,
    apparent_geometry as apparent,
    composition_classifier as classifier,
)

from src.algorithm.scoring import (
    opening_score as opening,
    composition_score as scoring,
)

from src.algorithm.composition.prepared_landmark_geometry import (
    prepare_landmark_geometry,
)


BACKUP = (
    Path.home()
    / "photocycle_backups"
    / "photocycle_composition_before_optimization"
)


EXPECTED_HASHES = {
    "composition_score.py":
        "c2428a080b6b0158ecf4787044c43ea711047fd489b7fbad601a5160056862c4",

    "composition_classifier.py":
        "b9dc42b06a3029ff913ff7729fa98ae1a6e13db81384ca8446fde5f57db40575",

    "apparent_geometry.py":
        "7b90ff8e76146705af077a6ea688796922723c3e322d930969b9ae4efb8d592c",

    "contour_direction.py":
        "f866a432b3e4b9f7b655839dac60de7c4a187a380e3e4171a9378766bf9010e7",

    "opening_score.py":
        "ef97a110de4fcfeba02e8e60235f7241ff3a81d240f6fb2832e637ebbaabad1e",
}


def require(condition, message):

    if not condition:
        raise AssertionError(message)


def load_reference(filename):

    path = BACKUP / filename

    require(
        path.is_file(),
        f"Missing reference: {path}",
    )

    digest = hashlib.sha256(
        path.read_bytes()
    ).hexdigest()

    require(
        digest == EXPECTED_HASHES[filename],
        f"Reference SHA256 mismatch: {filename}",
    )

    name = (
        "_photocycle_reference_"
        + path.stem
    )

    spec = importlib.util.spec_from_file_location(
        name,
        path,
    )

    require(
        spec is not None
        and spec.loader is not None,
        f"Unable to load: {path}",
    )

    module = importlib.util.module_from_spec(
        spec
    )

    sys.modules[name] = module

    spec.loader.exec_module(module)

    print("PASS: Reference SHA256:", filename)

    return module


def build_reference():

    ref_contour = load_reference(
        "contour_direction.py"
    )

    ref_apparent = load_reference(
        "apparent_geometry.py"
    )

    ref_opening = load_reference(
        "opening_score.py"
    )

    ref_classifier = load_reference(
        "composition_classifier.py"
    )

    ref_score = load_reference(
        "composition_score.py"
    )

    # Connect the original backup functions.
    # Do not use the optimized dependencies.

    ref_classifier.calculate_contour_direction = (
        ref_contour.calculate_contour_direction
    )

    ref_classifier.calculate_apparent_geometry = (
        ref_apparent.calculate_apparent_geometry
    )

    def unprepared_relationship(
        landmark,
        celestial,
    ):

        return (
            relationship.calculate_silhouette_relationship(
                landmark,
                celestial,
                prepared=None,
            )
        )

    ref_classifier.calculate_silhouette_relationship = (
        unprepared_relationship
    )

    ref_score.classify_composition = (
        ref_classifier.classify_composition
    )

    ref_score.calculate_apparent_geometry = (
        ref_apparent.calculate_apparent_geometry
    )

    ref_score.calculate_opening_score = (
        ref_opening.calculate_opening_score
    )

    require(
        ref_score.classify_composition
        is ref_classifier.classify_composition,
        "Reference classifier connection failed",
    )

    require(
        ref_score.calculate_apparent_geometry
        is ref_apparent.calculate_apparent_geometry,
        "Reference apparent connection failed",
    )

    require(
        ref_score.calculate_opening_score
        is ref_opening.calculate_opening_score,
        "Reference opening connection failed",
    )

    require(
        ref_classifier.calculate_contour_direction
        is ref_contour.calculate_contour_direction,
        "Reference contour connection failed",
    )

    require(
        ref_classifier.calculate_apparent_geometry
        is ref_apparent.calculate_apparent_geometry,
        "Reference classifier apparent connection failed",
    )

    print("PASS: Reference dependency connections")

    return SimpleNamespace(
        score=ref_score.calculate_composition_score,
        classification=ref_classifier.classify_composition,
        relationship=unprepared_relationship,
        contour=ref_contour.calculate_contour_direction,
        apparent=ref_apparent.calculate_apparent_geometry,
        opening=ref_opening.calculate_opening_score,
    )


def create_landmarks():

    ring = box(
        0, 0, 10, 10
    ).difference(
        box(2, 2, 8, 8)
    )

    grid = Polygon(
        box(0, 0, 19, 19).exterior,
        [
            box(
                x, y, x + 1, y + 1
            ).exterior
            for x in range(1, 18, 2)
            for y in range(1, 18, 2)
        ],
    )

    geometries = {
        "solid": box(0, 0, 10, 10),

        "ring": ring,

        "grid81": grid,

        "asymmetric": Polygon([
            (0, 0),
            (10, 0),
            (10, 3),
            (4, 3),
            (4, 10),
            (0, 10),
        ]),

        "disconnected": MultiPolygon([
            box(0, 0, 3, 10),
            box(7, 0, 10, 10),
        ]),

        "nested_island": MultiPolygon([
            ring,
            box(4, 4, 6, 6),
        ]),

        "tiny_opening": box(
            0, 0, 10, 10
        ).difference(
            box(4.9, 4.9, 5.1, 5.1)
        ),
    }

    return {
        name: SimpleNamespace(
            geometry=geometry,
            bounds=geometry.bounds,
        )
        for name, geometry in geometries.items()
    }


def create_celestial(x, y, radius):

    geometry = Point(
        x, y
    ).buffer(radius)

    return SimpleNamespace(
        geometry=geometry,
        center=(float(x), float(y)),
        area=float(geometry.area),
        bounds=geometry.bounds,
    )


def create_targets():

    targets = [
        create_celestial(x, y, radius)

        for x in range(-4, 24, 2)

        for y in range(-4, 24, 2)

        for radius in (0.2, 0.7, 1.5)
    ]

    targets.extend([
        create_celestial(5, 5, 0.05),
        create_celestial(5, 5, 0.1),
        create_celestial(5, 5, 3.0),
        create_celestial(5, 5, 20.0),
        create_celestial(5, 11, 1.0),
        create_celestial(-1, 5, 1.0),
        create_celestial(11, 5, 1.0),
        create_celestial(5, -1, 1.0),
        create_celestial(11, 11, 1.0),
    ])

    require(
        len(targets) == 597,
        "Unexpected target count",
    )

    return targets


def compare(expected, actual, context):

    expected_fields = tuple(
        field.name
        for field in fields(expected)
    )

    actual_fields = tuple(
        field.name
        for field in fields(actual)
    )

    require(
        expected_fields == actual_fields,
        f"Field definitions differ: {context}",
    )

    for name in expected_fields:

        first = getattr(expected, name)
        second = getattr(actual, name)

        require(
            type(first) is type(second),
            (
                f"Type mismatch: {context}, "
                f"field={name}, "
                f"reference={type(first)}, "
                f"actual={type(second)}"
            ),
        )

        if isinstance(first, float):

            require(
                math.isfinite(first)
                and math.isfinite(second),
                f"Non-finite result: {context}, {name}",
            )

        require(
            first == second,
            (
                f"Mismatch: {context}, "
                f"field={name}, "
                f"reference={first!r}, "
                f"actual={second!r}"
            ),
        )

    return len(expected_fields)


def validate(reference, landmarks, targets):

    counts = Counter()
    distribution = Counter()

    for name, landmark in landmarks.items():

        prepared = prepare_landmark_geometry(
            landmark
        )

        for index, celestial in enumerate(targets):

            context = f"{name}, target={index}"

            expected = reference.score(
                landmark,
                celestial,
            )

            automatic = (
                scoring.calculate_composition_score(
                    landmark,
                    celestial,
                )
            )

            shared = (
                scoring.calculate_composition_score(
                    landmark,
                    celestial,
                    prepared=prepared,
                )
            )

            require(
                len(fields(expected)) == 20,
                "Unexpected score field count",
            )

            counts["score_fields"] += compare(
                expected,
                automatic,
                context + ", automatic",
            )

            counts["score_fields"] += compare(
                expected,
                shared,
                context + ", shared",
            )

            counts["score_comparisons"] += 2

            pairs = (
                (
                    "classification",
                    reference.classification,
                    classifier.classify_composition,
                ),
                (
                    "relationship",
                    reference.relationship,
                    relationship.calculate_silhouette_relationship,
                ),
                (
                    "contour",
                    reference.contour,
                    contour.calculate_contour_direction,
                ),
                (
                    "apparent",
                    reference.apparent,
                    apparent.calculate_apparent_geometry,
                ),
                (
                    "opening",
                    reference.opening,
                    opening.calculate_opening_score,
                ),
            )

            for label, old_function, new_function in pairs:

                old_result = old_function(
                    landmark,
                    celestial,
                )

                new_result = new_function(
                    landmark,
                    celestial,
                    prepared=prepared,
                )

                counts[label + "_fields"] += compare(
                    old_result,
                    new_result,
                    context + ", " + label,
                )

                counts[label + "_comparisons"] += 1

            require(
                0.0 <= shared.score <= 1.0,
                f"Invalid score: {context}",
            )

            distribution[
                shared.composition_type.name
            ] += 1

            counts["cases"] += 1

        print(
            f"PASS: {name}, "
            f"cases={len(targets)}, "
            f"openings={prepared.opening_count}, "
            f"segments={prepared.segment_count}",
            flush=True,
        )

    require(
        counts["cases"] == 4179,
        "Unexpected case count",
    )

    require(
        counts["score_comparisons"] == 8358,
        "Unexpected score comparison count",
    )

    require(
        counts["score_fields"] == 167160,
        "Unexpected score field comparison count",
    )

    print("\n=== Regression summary ===")

    for name, count in counts.items():
        print(f"{name}: {count}")

    print(
        "Total field comparisons:",
        sum(
            value
            for key, value in counts.items()
            if key.endswith("_fields")
        ),
    )

    print("Mismatches: 0")

    print("\n=== Classification distribution ===")

    for name, count in sorted(
        distribution.items()
    ):
        print(f"{name}: {count}")


def benchmark(
    reference,
    landmarks,
    targets,
    mode,
):

    gc.collect()

    start = perf_counter()

    checksum = 0.0

    for landmark in landmarks.values():

        if mode == "shared":

            prepared = prepare_landmark_geometry(
                landmark
            )

        for celestial in targets:

            if mode == "reference":

                result = reference.score(
                    landmark,
                    celestial,
                )

            elif mode == "automatic":

                result = (
                    scoring.calculate_composition_score(
                        landmark,
                        celestial,
                    )
                )

            elif mode == "shared":

                result = (
                    scoring.calculate_composition_score(
                        landmark,
                        celestial,
                        prepared=prepared,
                    )
                )

            else:

                raise ValueError(mode)

            checksum += result.score

    elapsed = (
        perf_counter() - start
    ) * 1000.0

    return elapsed, checksum


def run_benchmark(
    reference,
    landmarks,
    targets,
):

    modes = (
        "reference",
        "automatic",
        "shared",
    )

    samples = {
        mode: []
        for mode in modes
    }

    expected_checksum = None

    print("\n=== Benchmark warm-up ===")

    for mode in modes:

        elapsed, checksum = benchmark(
            reference,
            landmarks,
            targets,
            mode,
        )

        if expected_checksum is None:
            expected_checksum = checksum

        require(
            checksum == expected_checksum,
            f"Checksum mismatch: {mode}",
        )

        print(
            f"{mode}: {elapsed:.3f} ms",
            flush=True,
        )

    print("\n=== Benchmark measurements ===")

    for round_index in range(3):

        order = (
            modes[round_index:]
            + modes[:round_index]
        )

        for mode in order:

            elapsed, checksum = benchmark(
                reference,
                landmarks,
                targets,
                mode,
            )

            require(
                checksum == expected_checksum,
                f"Checksum mismatch: {mode}",
            )

            samples[mode].append(elapsed)

            print(
                f"round={round_index + 1}, "
                f"{mode}={elapsed:.3f} ms",
                flush=True,
            )

    medians = {
        mode: statistics.median(values)
        for mode, values in samples.items()
    }

    print("\n=== Median benchmark ===")

    for mode, elapsed in medians.items():

        print(
            f"{mode}: {elapsed:.3f} ms"
        )

        print(
            f"{mode} per evaluation: "
            f"{elapsed / 4179:.6f} ms"
        )

    baseline = medians["reference"]

    for mode in ("automatic", "shared"):

        elapsed = medians[mode]

        print(
            f"{mode} speedup: "
            f"{baseline / elapsed:.3f}x"
        )

        print(
            f"{mode} reduction: "
            f"{(1 - elapsed / baseline) * 100:.3f}%"
        )

    print(
        "Shared benchmark includes "
        "one preparation per silhouette"
    )


def main():

    print("=== Reference initialization ===")

    print(
        "Reference mode: five original backups "
        "+ current unprepared relationship"
    )

    reference = build_reference()

    landmarks = create_landmarks()

    targets = create_targets()

    print("\n=== Test configuration ===")

    print("Landmarks:", len(landmarks))

    print("Targets per landmark:", len(targets))

    print(
        "Total cases:",
        len(landmarks) * len(targets),
    )

    print("\n=== Full regression ===")

    validate(
        reference,
        landmarks,
        targets,
    )

    run_benchmark(
        reference,
        landmarks,
        targets,
    )

    print(
        "\nPASS: Composition optimization verification"
    )


if __name__ == "__main__":
    main()
