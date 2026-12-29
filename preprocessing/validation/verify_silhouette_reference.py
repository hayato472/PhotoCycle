import json

import numpy as np

from verify_silhouette_convergence import (
    ROOT_DIR,
    OUTPUT_DIR,
    TestClient,
    app,
    create_camera_frame,
    direction_to_angles,
    build_landmark_silhouette,
    create_disk,
    calculate_relationship,
    calculate_errors,
)


BOUNDARY_COUNTS = [
    512,
    1024,
    2048,
    4096,
    16384,
    32768,
    65536,
]

REFERENCE_COUNT = 65536

FRACTION_TOLERANCE = 1e-4
DISTANCE_TOLERANCE = 1e-4
CONSERVATION_TOLERANCE = 1e-9

REFERENCE_TOLERANCE = 1e-6

BOOLEAN_FIELDS = [
    "center_inside_landmark",
    "center_inside_opening",
    "intersects_landmark",
    "intersects_opening",
    "fully_inside_landmark",
    "fully_inside_opening",
]


def load_worst_cases():

    path = (
        OUTPUT_DIR
        / "silhouette_convergence.json"
    )

    report = json.loads(
        path.read_text(encoding="utf-8")
    )

    cases = {}

    for count in [
        "512",
        "1024",
        "2048",
        "4096",
    ]:

        for metric in [
            "overlap",
            "opening",
            "outside",
            "distance",
        ]:

            case = report["results"][count][
                "worst_cases"
            ][metric]

            key = (
                case["landmark"],
                case["distance_m"],
                case["observer_azimuth_deg"],
                case["diameter_deg"],
                case["image_x"],
                case["image_y"],
            )

            cases[key] = {
                name: value
                for name, value in case.items()
                if name != "error"
            }

    return list(cases.values())


def passes_accuracy(errors):

    return (
        errors["overlap"] <= FRACTION_TOLERANCE
        and errors["opening"] <= FRACTION_TOLERANCE
        and errors["outside"] <= FRACTION_TOLERANCE
        and errors["distance"] <= DISTANCE_TOLERANCE
        and errors["conservation"]
        <= CONSERVATION_TOLERANCE
    )


def main():

    cases = load_worst_cases()

    print("=== Reference verification ===")
    print("Unique cases:", len(cases))
    print("Reference count:", REFERENCE_COUNT)

    assert len(cases) > 0

    results = []

    standard_pass = True
    high_pass = True
    reference_pass = True
    boolean_pass = True

    with TestClient(app):

        service = app.state.shooting_service

        assert service is not None
        assert service.is_ready

        landmarks = {
            landmark.landmark_id: landmark
            for landmark in service.landmarks.get_all()
        }

        for index, case in enumerate(cases, 1):

            landmark = landmarks[
                case["landmark"]
            ]

            center = (
                landmark.bounds_min
                + landmark.bounds_max
            ) / 2

            distance = case["distance_m"]

            angle = np.radians(
                case["observer_azimuth_deg"]
            )

            origin = np.array([
                center[0]
                + distance * np.sin(angle),

                center[1]
                + distance * np.cos(angle),

                landmark.bounds_min[2] + 1.5,
            ])

            camera_azimuth, camera_altitude = (
                direction_to_angles(
                    center - origin
                )
            )

            frame = create_camera_frame(
                origin=origin,
                grid_azimuth_deg=camera_azimuth,
                altitude_deg=camera_altitude,
            )

            silhouette = build_landmark_silhouette(
                frame=frame,
                vertices=landmark.vertices,
                faces=landmark.faces,
            )

            disk = create_disk(
                frame=frame,
                x=case["image_x"],
                y=case["image_y"],
                diameter_deg=case["diameter_deg"],
            )

            print(f"\n=== Case {index} ===")
            print("Landmark:", landmark.landmark_id)
            print("Distance:", distance)
            print(
                "Observer azimuth:",
                case["observer_azimuth_deg"],
            )
            print("Position:", case["position"])

            measurements = {}

            for count in BOUNDARY_COUNTS:

                relationship, elapsed_ms = (
                    calculate_relationship(
                        frame,
                        silhouette,
                        disk,
                        count,
                    )
                )

                measurements[count] = (
                    relationship,
                    elapsed_ms,
                )

            reference = measurements[
                REFERENCE_COUNT
            ][0]

            case_results = {}

            for count in BOUNDARY_COUNTS:

                actual, elapsed_ms = (
                    measurements[count]
                )

                errors = calculate_errors(
                    actual,
                    reference,
                )

                raw_distance_error = abs(
                    actual.boundary_distance
                    - reference.boundary_distance
                )

                diameter_error = abs(
                    actual.equivalent_celestial_diameter
                    - reference.equivalent_celestial_diameter
                )

                area_relative_error = abs(
                    actual.celestial_area
                    - reference.celestial_area
                ) / reference.celestial_area

                boolean_mismatches = [
                    field
                    for field in BOOLEAN_FIELDS
                    if getattr(actual, field)
                    != getattr(reference, field)
                ]

                passed = passes_accuracy(errors)

                print(f"\nBoundary count: {count}")

                for name, value in errors.items():

                    print(
                        f"  {name}: {value:.12g}"
                    )

                print(
                    "  Raw distance error:",
                    f"{raw_distance_error:.12g}",
                )

                print(
                    "  Equivalent diameter error:",
                    f"{diameter_error:.12g}",
                )

                print(
                    "  Relative disk area error:",
                    f"{area_relative_error:.12g}",
                )

                print(
                    "  Boolean mismatches:",
                    boolean_mismatches,
                )

                print(
                    "  Elapsed ms:",
                    round(elapsed_ms, 4),
                )

                print(
                    "  Accuracy:",
                    "PASS" if passed else "FAIL",
                )

                case_results[str(count)] = {
                    "errors": errors,
                    "raw_distance_error": raw_distance_error,
                    "equivalent_diameter_error": diameter_error,
                    "relative_disk_area_error": area_relative_error,
                    "boolean_mismatches": boolean_mismatches,
                    "elapsed_ms": elapsed_ms,
                    "passed": passed,
                }

                if count == 2048:

                    standard_pass &= passed
                    boolean_pass &= not boolean_mismatches

                if count == 4096:

                    high_pass &= passed
                    boolean_pass &= not boolean_mismatches

                if count in [16384, 32768]:

                    reference_pass &= (
                        max(
                            errors["overlap"],
                            errors["opening"],
                            errors["outside"],
                            errors["distance"],
                        ) <= REFERENCE_TOLERANCE
                        and errors["conservation"]
                        <= CONSERVATION_TOLERANCE
                    )

            results.append({
                "case": case,
                "measurements": case_results,
            })

    print("\n=== Final verification ===")

    print(
        "Standard 2048:",
        "PASS" if standard_pass else "FAIL",
    )

    print(
        "High precision 4096:",
        "PASS" if high_pass else "FAIL",
    )

    print(
        "Reference convergence:",
        "PASS" if reference_pass else "FAIL",
    )

    print(
        "Boolean consistency:",
        "PASS" if boolean_pass else "FAIL",
    )

    output = (
        OUTPUT_DIR
        / "silhouette_reference_verification.json"
    )

    output.write_text(
        json.dumps(
            {
                "case_count": len(cases),
                "reference_count": REFERENCE_COUNT,
                "standard_pass": standard_pass,
                "high_pass": high_pass,
                "reference_pass": reference_pass,
                "boolean_pass": boolean_pass,
                "results": results,
            },
            ensure_ascii=False,
            indent=2,
            allow_nan=False,
        ),
        encoding="utf-8",
    )

    print("Saved:", output)

    if all([
        standard_pass,
        high_pass,
        reference_pass,
        boolean_pass,
    ]):

        print("\nPASS: Final reference verification")

    else:

        print("\nFAIL: Additional investigation required")

        raise SystemExit(1)


if __name__ == "__main__":
    main()