from dataclasses import dataclass
import math

from verify_silhouette_convergence import (
    create_disk,
)

from src.algorithm.composition.celestial_projection import (
    project_celestial_disk,
)

from src.algorithm.scoring.composition_score import (
    calculate_composition_score,
)


EPSILON_VALUES = (
    1e-2,
    1e-3,
    1e-4,
    1e-5,
    1e-6,
    1e-7,
    1e-8,
)

DEFAULT_BOUNDARY_COUNT = 2048

CONTINUITY_TOLERANCE = 1e-6


@dataclass(frozen=True, slots=True)
class ContinuityMeasurement:

    epsilon: float
    displacement: float

    left_score: float
    center_score: float
    right_score: float

    left_error: float
    right_error: float
    pair_error: float
    maximum_error: float

    left_type: str
    center_type: str
    right_type: str

    classification_changed: bool


@dataclass(frozen=True, slots=True)
class ContinuityResult:

    position_name: str
    source: str

    equivalent_diameter: float

    measurements: tuple[
        ContinuityMeasurement, ...
    ]

    initial_error: float
    final_error: float

    maximum_error: float
    classification_change_count: int

    passed: bool


def _evaluate_position(
    silhouette,
    frame,
    x,
    y,
    diameter_deg,
    boundary_count,
):

    disk = create_disk(
        frame,
        x,
        y,
        diameter_deg,
    )

    projection = project_celestial_disk(
        frame,
        disk,
        boundary_count=boundary_count,
    )

    result = calculate_composition_score(
        silhouette,
        projection,
    )

    score = float(result.score)

    if (
        not math.isfinite(score)
        or not 0.0 <= score <= 1.0
    ):
        raise ValueError(
            "Invalid composition score"
        )

    return result, projection


def evaluate_continuity(
    silhouette,
    frame,
    position,
    diameter_deg,
    boundary_count=DEFAULT_BOUNDARY_COUNT,
    epsilon_values=EPSILON_VALUES,
    tolerance=CONTINUITY_TOLERANCE,
):

    epsilon_values = tuple(epsilon_values)

    if not epsilon_values:
        raise ValueError("Empty epsilon values")

    if not all(
        math.isfinite(value)
        and value > 0.0
        for value in epsilon_values
    ):
        raise ValueError("Invalid epsilon")

    if any(
        first <= second
        for first, second in zip(
            epsilon_values,
            epsilon_values[1:],
        )
    ):
        raise ValueError(
            "Epsilon values must decrease"
        )

    if (
        not math.isfinite(tolerance)
        or tolerance <= 0.0
    ):
        raise ValueError("Invalid tolerance")

    normal_length = math.hypot(
        position.normal_x,
        position.normal_y,
    )

    if not math.isclose(
        normal_length,
        1.0,
        rel_tol=0.0,
        abs_tol=1e-12,
    ):
        raise ValueError("Invalid unit normal")

    center, center_projection = (
        _evaluate_position(
            silhouette,
            frame,
            position.x,
            position.y,
            diameter_deg,
            boundary_count,
        )
    )

    equivalent_diameter = (
        2.0 * math.sqrt(
            center_projection.area / math.pi
        )
    )

    center_score = float(center.score)

    center_type = center.composition_type.value

    measurements = []

    for epsilon in epsilon_values:

        displacement = (
            epsilon * equivalent_diameter
        )

        dx = (
            displacement
            * position.normal_x
        )

        dy = (
            displacement
            * position.normal_y
        )

        left_x = position.x - dx
        left_y = position.y - dy

        right_x = position.x + dx
        right_y = position.y + dy

        if (
            (left_x, left_y)
            == (position.x, position.y)
            or (right_x, right_y)
            == (position.x, position.y)
        ):
            raise ValueError(
                "Displacement lost to rounding"
            )

        left, _ = _evaluate_position(
            silhouette,
            frame,
            left_x,
            left_y,
            diameter_deg,
            boundary_count,
        )

        right, _ = _evaluate_position(
            silhouette,
            frame,
            right_x,
            right_y,
            diameter_deg,
            boundary_count,
        )

        left_score = float(left.score)
        right_score = float(right.score)

        left_error = abs(
            left_score - center_score
        )

        right_error = abs(
            right_score - center_score
        )

        pair_error = abs(
            right_score - left_score
        )

        maximum_error = max(
            left_error,
            right_error,
            pair_error,
        )

        left_type = left.composition_type.value
        right_type = right.composition_type.value

        measurements.append(
            ContinuityMeasurement(
                epsilon=epsilon,
                displacement=displacement,

                left_score=left_score,
                center_score=center_score,
                right_score=right_score,

                left_error=left_error,
                right_error=right_error,
                pair_error=pair_error,

                maximum_error=maximum_error,

                left_type=left_type,
                center_type=center_type,
                right_type=right_type,

                classification_changed=(
                    len({
                        left_type,
                        center_type,
                        right_type,
                    }) > 1
                ),
            )
        )

    initial_error = (
        measurements[0].maximum_error
    )

    final_error = (
        measurements[-1].maximum_error
    )

    return ContinuityResult(
        position_name=position.name,
        source=position.source,

        equivalent_diameter=equivalent_diameter,

        measurements=tuple(measurements),

        initial_error=initial_error,
        final_error=final_error,

        maximum_error=max(
            item.maximum_error
            for item in measurements
        ),

        classification_change_count=sum(
            item.classification_changed
            for item in measurements
        ),

        passed=(
            final_error <= tolerance
        ),
    )