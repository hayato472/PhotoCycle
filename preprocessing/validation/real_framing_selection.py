"""Deterministic selection of real framing validation cases."""

from dataclasses import dataclass

from real_framing_cases import (
    RealFramingCase,
    generate_landmark_cases,
)


REFERENCE_CONDITIONS = (
    (100.0,   0.0, "center",      0.50),
    (100.0,  90.0, "top",         0.55),
    (100.0, 180.0, "left",        0.57),
    (300.0,  45.0, "right",       0.50),
    (300.0, 135.0, "bottom",      0.55),
    (300.0, 180.0, "upper_right", 0.55),
    (300.0, 225.0, "center",      0.57),
    (500.0, 270.0, "top",         0.50),
    (500.0, 315.0, "left",        0.55),
    (1000.0,  0.0, "bottom",      0.57),
    (1000.0, 90.0, "right",       0.55),
    (1000.0,270.0, "upper_right", 0.50),
)


@dataclass(frozen=True, slots=True)
class SelectedFramingCase:

    condition_index: int
    requested_distance_m: float
    case: RealFramingCase
    distance_substituted: bool


def select_reference_cases(landmark):

    available = [
        item
        for item in generate_landmark_cases(landmark)
        if isinstance(item, RealFramingCase)
    ]

    selected = []
    used_ids = set()

    for index, condition in enumerate(
        REFERENCE_CONDITIONS,
        start=1,
    ):

        distance, azimuth, placement, diameter = condition

        matches = [
            case
            for case in available
            if (
                case.observer_azimuth_deg == azimuth
                and case.placement == placement
                and case.angular_diameter_deg == diameter
                and case.distance_m >= distance
            )
        ]

        if not matches:

            raise RuntimeError(
                f"No valid reference condition: "
                f"{landmark.landmark_id}, "
                f"{condition}"
            )

        case = min(
            matches,
            key=lambda item: item.distance_m,
        )

        if case.case_id in used_ids:

            raise RuntimeError(
                f"Duplicate selected case: "
                f"{case.case_id}"
            )

        used_ids.add(case.case_id)

        selected.append(
            SelectedFramingCase(
                condition_index=index,
                requested_distance_m=distance,
                case=case,
                distance_substituted=(
                    case.distance_m != distance
                ),
            )
        )

    assert len(selected) == len(
        REFERENCE_CONDITIONS
    )

    return tuple(selected)
