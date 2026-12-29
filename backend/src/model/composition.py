from dataclasses import dataclass
from enum import Enum


class CompositionType(str, Enum):

    TOP = "top"
    LEFT = "left"
    RIGHT = "right"

    PARTIAL_OVERLAP = "partial_overlap"

    OPENING = "opening"
    PARTIAL_OPENING = "partial_opening"

    SCENIC = "scenic"

    OCCULTED = "occulted"

    UNCLASSIFIED = "unclassified"


@dataclass(frozen=True, slots=True)
class CompositionClassification:

    composition_type: CompositionType

    classification_reason: str

    overlap_fraction: float
    opening_fraction: float
    outside_fraction: float

    normalized_boundary_distance: float

    direction_deg: float | None
    direction_spread_deg: float | None

    direction_ambiguous: bool

    normalized_opening_clearance: float | None

    near_classification_boundary: bool

    warnings: tuple[str, ...]

    approximate: bool = True

    visibility_verified: bool = False

    framing_verified: bool = False