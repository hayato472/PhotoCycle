from dataclasses import dataclass

import math

from src.algorithm.composition.prepared_landmark_geometry import (
    PreparedLandmarkGeometry,
    prepare_landmark_geometry,
)

from src.model.composition import (
    CompositionType,
    CompositionClassification,
)

from src.algorithm.composition.silhouette_relationship import (
    calculate_silhouette_relationship,
)

from src.algorithm.composition.contour_direction import (
    calculate_contour_direction,
)

from src.algorithm.composition.apparent_geometry import (
    calculate_apparent_geometry,
)


@dataclass(frozen=True, slots=True)
class ClassificationThresholds:

    area_tolerance: float = 1e-4

    minimum_overlap_fraction: float = 0.01

    minimum_opening_fraction: float = 0.01

    maximum_near_distance: float = 2.0

    direction_boundary_margin_deg: float = 2.0

    minimum_opening_clearance: float = 0.05

    def __post_init__(self):

        values = (
            self.area_tolerance,
            self.minimum_overlap_fraction,
            self.minimum_opening_fraction,
            self.maximum_near_distance,
            self.direction_boundary_margin_deg,
            self.minimum_opening_clearance,
        )

        if not all(
            isinstance(value, (int, float))
            and not isinstance(value, bool)
            and math.isfinite(value)
            for value in values
        ):
            raise ValueError(
                "Invalid classification thresholds"
            )

        if not (
            0 < self.area_tolerance
            < self.minimum_overlap_fraction <= 1
        ):
            raise ValueError(
                "Invalid overlap threshold"
            )

        if not (
            self.area_tolerance
            < self.minimum_opening_fraction <= 1
        ):
            raise ValueError(
                "Invalid opening threshold"
            )

        if self.maximum_near_distance <= 0:
            raise ValueError(
                "Invalid near distance"
            )

        if not (
            0 <= self.direction_boundary_margin_deg < 45
        ):
            raise ValueError(
                "Invalid direction boundary margin"
            )

        if self.minimum_opening_clearance < 0:
            raise ValueError(
                "Invalid opening clearance"
            )


DEFAULT_THRESHOLDS = ClassificationThresholds()


def _angular_distance(first, second):

    return abs(
        (first - second + 180.0)
        % 360.0 - 180.0
    )


def _classify_direction(
    direction,
    thresholds,
):

    if (
        direction.ambiguous
        or direction.direction_deg is None
        or direction.direction_spread_deg is None
    ):

        return (
            CompositionType.UNCLASSIFIED,
            "ambiguous_contour_direction",
            False,
        )

    angle = direction.direction_deg % 360.0

    boundaries = (
        45.0,
        135.0,
        225.0,
        315.0,
    )

    boundary_distance = min(
        _angular_distance(angle, boundary)
        for boundary in boundaries
    )

    uncertainty = (
        thresholds.direction_boundary_margin_deg
        + direction.direction_spread_deg / 2.0
    )

    if boundary_distance <= uncertainty:

        return (
            CompositionType.UNCLASSIFIED,
            "near_direction_boundary",
            True,
        )

    if 45.0 < angle < 135.0:

        return (
            CompositionType.TOP,
            "near_upper_contour",
            False,
        )

    if 135.0 < angle < 225.0:

        return (
            CompositionType.LEFT,
            "near_left_contour",
            False,
        )

    if angle > 315.0 or angle < 45.0:

        return (
            CompositionType.RIGHT,
            "near_right_contour",
            False,
        )

    return (
        CompositionType.UNCLASSIFIED,
        "lower_contour",
        False,
    )


def _classify_composition_with_apparent(
    landmark,
    celestial,
    thresholds=DEFAULT_THRESHOLDS,
    *,
    prepared: PreparedLandmarkGeometry | None = None,
):

    if prepared is None:

        prepared = prepare_landmark_geometry(
            landmark
        )

    elif prepared.geometry is not landmark.geometry:

        raise ValueError(
            "Prepared geometry does not match landmark"
        )

    relationship = (
        calculate_silhouette_relationship(
            landmark,
            celestial,
            prepared=prepared,
        )
    )

    direction = (
        calculate_contour_direction(
            landmark,
            celestial,
            prepared=prepared,
        )
    )

    apparent = (
        calculate_apparent_geometry(
            landmark,
            celestial,
            prepared=prepared,
        )
    )

    overlap = relationship.overlap_fraction
    opening = relationship.opening_fraction
    outside = relationship.outside_fraction

    distance = (
        relationship.normalized_boundary_distance
    )

    clearance = (
        apparent.normalized_opening_clearance
    )

    warnings = []

    near_boundary = False

    # 1. Full occultation by the target.

    if relationship.fully_inside_landmark:

        composition_type = (
            CompositionType.OCCULTED
        )

        reason = "disk_inside_landmark"

    # 2. Full containment in one opening.

    elif (
        relationship.fully_inside_opening
        and apparent.fully_inside_opening
    ):

        composition_type = (
            CompositionType.OPENING
        )

        reason = "disk_inside_opening"

        if (
            clearance is not None
            and clearance
            <= thresholds.minimum_opening_clearance
        ):

            warnings.append(
                "small_opening_clearance"
            )

    # 3. Significant opening overlap.

    elif (
        opening
        >= thresholds.minimum_opening_fraction
    ):

        composition_type = (
            CompositionType.PARTIAL_OPENING
        )

        reason = "significant_opening_overlap"

    # 4. Significant landmark overlap.

    elif (
        overlap
        >= thresholds.minimum_overlap_fraction
    ):

        composition_type = (
            CompositionType.PARTIAL_OVERLAP
        )

        reason = "significant_landmark_overlap"

    # 5. Small but non-negligible overlap.

    elif (
        overlap > thresholds.area_tolerance
        or opening > thresholds.area_tolerance
    ):

        composition_type = (
            CompositionType.UNCLASSIFIED
        )

        reason = "minor_overlap_or_opening"

        near_boundary = True

    # 6. Separated scenic composition.

    elif (
        distance
        > thresholds.maximum_near_distance
    ):

        composition_type = (
            CompositionType.SCENIC
        )

        reason = "separated_from_landmark"

    # 7. Near-contour composition.

    else:

        (
            composition_type,
            reason,
            near_boundary,
        ) = _classify_direction(
            direction,
            thresholds,
        )

    # Diagnostic warnings.

    if (
        0 < overlap <= thresholds.area_tolerance
        or 0 < opening <= thresholds.area_tolerance
    ):

        warnings.append(
            "small_area_intersection"
        )

    if (
        relationship.intersects_landmark
        and overlap <= thresholds.area_tolerance
    ):

        warnings.append(
            "landmark_contact_or_near_contact"
        )

    if (
        not relationship.fully_inside_landmark
        and overlap >= 1 - thresholds.area_tolerance
    ):

        warnings.append(
            "almost_fully_occulted"
        )

    if (
        not apparent.fully_inside_opening
        and opening >= 1 - thresholds.area_tolerance
    ):

        warnings.append(
            "almost_fully_inside_opening"
        )

    if direction.ambiguous:

        warnings.append(
            "ambiguous_contour_direction"
        )

    if near_boundary:

        warnings.append(
            "near_classification_boundary"
        )

    classification = CompositionClassification(
        composition_type=composition_type,

        classification_reason=reason,

        overlap_fraction=overlap,
        opening_fraction=opening,
        outside_fraction=outside,

        normalized_boundary_distance=distance,

        direction_deg=direction.direction_deg,

        direction_spread_deg=(
            direction.direction_spread_deg
        ),

        direction_ambiguous=direction.ambiguous,

        normalized_opening_clearance=clearance,

        near_classification_boundary=near_boundary,

        warnings=tuple(warnings),
    )


    return classification, apparent


def classify_composition(
    landmark,
    celestial,
    thresholds=DEFAULT_THRESHOLDS,
    *,
    prepared: PreparedLandmarkGeometry | None = None,
) -> CompositionClassification:

    classification, _ = (
        _classify_composition_with_apparent(
            landmark,
            celestial,
            thresholds,
            prepared=prepared,
        )
    )

    return classification
