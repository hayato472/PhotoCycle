"""Data models for framing-aware composition evaluation."""

from dataclasses import dataclass

from src.model.composition_evaluation import (
    CompositionEvaluation,
)

from src.algorithm.composition.landmark_silhouette import (
    LandmarkSilhouette,
)

from src.algorithm.optimization.framing_optimizer import (
    FramingOptimizationResult,
)


@dataclass(frozen=True, slots=True)
class ProjectionContainmentVerification:
    """Numerical containment diagnostics for one target."""

    analytical_bounds: tuple[
        float, float, float, float
    ]

    projected_bounds: tuple[
        float, float, float, float
    ]

    analytical_bounds_max_excess: float

    minimum_extent_max_excess: float
    recommended_extent_max_excess: float

    minimum_fov_roundtrip_max_excess: float
    recommended_fov_roundtrip_max_excess: float

    verified: bool


@dataclass(frozen=True, slots=True)
class FramedCompositionVerification:
    """Verification of the optimized projection."""

    observer_origin_matched: bool

    landmark_input_triangle_count: int
    landmark_clipped_triangle_count: int
    landmark_projected_triangle_count: int
    landmark_degenerate_triangle_count: int

    landmark_referenced_vertex_count: int

    landmark_component_count: int
    landmark_hole_count: int
    landmark_opening_count: int

    near_plane_clipped: bool

    celestial_boundary_count: int

    landmark_containment: (
        ProjectionContainmentVerification
    )

    celestial_containment: (
        ProjectionContainmentVerification
    )

    relative_tolerance: float
    absolute_tolerance: float

    framing_verified: bool

    visibility_verified: bool = False
    global_optimum_verified: bool = False


@dataclass(frozen=True, slots=True, eq=False)
class FramedCompositionResult:
    """Ranking and framing evaluations of the same scene."""

    landmark_id: str

    ranking_evaluation: CompositionEvaluation

    framing_optimization: FramingOptimizationResult

    framed_evaluation: CompositionEvaluation

    framed_silhouette: LandmarkSilhouette

    verification: FramedCompositionVerification

    elapsed_ms: float

    approximate: bool = True

    @property
    def ranking_score(self) -> float:

        return self.ranking_evaluation.score.score

    @property
    def framed_score(self) -> float:

        return self.framed_evaluation.score.score

    @property
    def score_difference(self) -> float:

        return self.framed_score - self.ranking_score

    @property
    def composition_type_changed(self) -> bool:

        return (
            self.ranking_evaluation.score.composition_type
            != self.framed_evaluation.score.composition_type
        )

    @property
    def framing_verified(self) -> bool:

        return (
            self.framing_optimization.framing_verified
            and self.verification.framing_verified
            and self.verification.landmark_containment.verified
            and self.verification.celestial_containment.verified
        )

    @property
    def visibility_verified(self) -> bool:

        return False

    @property
    def global_optimum_verified(self) -> bool:

        return False
