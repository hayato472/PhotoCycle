"""Batch raycasting for sampled celestial disk visibility."""

import math

from typing import Protocol

import numpy as np
from numpy.typing import NDArray

from src.algorithm.visibility.celestial_disk import (
    CelestialDisk,
)

from src.algorithm.visibility.disk_sampling import (
    DEFAULT_QUALITY,
    DiskSamples,
    SamplingQuality,
    sample_disk,
)

from src.model.celestial_visibility import (
    CelestialVisibilityResult,
    DiskRayStatus,
)

from src.utils.numeric_validation import (
    validate_real_array,
)


class RaycastingBackend(Protocol):
    """Minimal interface required from a raycasting engine."""

    def intersects_any(
        self,
        origins,
        directions,
    ) -> NDArray[np.bool_]:
        ...


class CelestialVisibilityEngine:
    """Evaluate sampled disk visibility using an existing engine.

    The caller must provide origins and disk directions
    in the same local coordinate frame as the building mesh.

    Coverage information describes whether a ray can be
    classified as clear within the intended model domain.
    """

    def __init__(
        self,
        raycasting_engine: RaycastingBackend,
    ) -> None:

        if not callable(
            getattr(
                raycasting_engine,
                "intersects_any",
                None,
            )
        ):
            raise ValueError(
                "A valid raycasting engine is required."
            )

        self.engine = raycasting_engine

    @staticmethod
    def _validate_origin(origin):

        result = validate_real_array(
            origin,
            "origin",
        )

        if result.shape != (3,):
            raise ValueError(
                "Origin must have shape (3,)."
            )

        return result.copy()

    @staticmethod
    def _validate_coverage_mask(
        coverage_mask,
        count: int,
    ) -> NDArray[np.bool_]:

        # Without coverage evidence, a ray with no
        # building hit must remain UNKNOWN.
        if coverage_mask is None:
            return np.zeros(
                count,
                dtype=np.bool_,
            )

        if np.ma.isMaskedArray(coverage_mask):
            raise ValueError(
                "Coverage mask must not be masked."
            )

        mask = np.asarray(coverage_mask)

        if mask.dtype != np.bool_:
            raise ValueError(
                "Coverage mask must contain booleans."
            )

        if mask.shape != (count,):
            raise ValueError(
                "Coverage mask shape mismatch."
            )

        return mask.copy()
    def classify_directions(
        self,
        origin,
        directions,
        coverage_mask=None,
    ) -> NDArray[np.uint8]:
        """Classify rays independently of the sampling method.

        Directions must be unit vectors in the same
        local coordinate frame as the building mesh.

        Classification priority:
        1. Below geometric horizon.
        2. Known building intersection.
        3. Clear within confirmed model coverage.
        4. Unknown.
        """

        local_origin = self._validate_origin(origin)

        if np.ma.isMaskedArray(directions):
            raise ValueError(
                "Directions must not be masked."
            )

        if isinstance(directions, (list, tuple)):
            for row in directions:
                if np.ma.isMaskedArray(row):
                    raise ValueError(
                        "Direction rows must not be masked."
                    )

        try:
            if isinstance(directions, np.ndarray):
                array = np.asarray(directions)
            else:
                array = np.asarray(
                    directions,
                    dtype=object,
                )
        except (TypeError, ValueError, OverflowError) as exc:
            raise ValueError(
                "Invalid directions."
            ) from exc

        if (
            array.ndim != 2
            or array.shape[1] != 3
            or array.shape[0] == 0
        ):
            raise ValueError(
                "Directions must have shape (N, 3), "
                "with at least one ray."
            )

        validated = validate_real_array(
            array.reshape(-1),
            "directions",
        ).reshape(-1, 3)

        norms = np.linalg.norm(
            validated,
            axis=1,
        )

        if not np.allclose(
            norms,
            1.0,
            rtol=0.0,
            atol=1e-12,
        ):
            raise ValueError(
                "Directions must be unit vectors."
            )

        count = len(validated)

        coverage = self._validate_coverage_mask(
            coverage_mask,
            count,
        )

        statuses = np.full(
            count,
            DiskRayStatus.UNKNOWN,
            dtype=np.uint8,
        )

        below_horizon = validated[:, 2] < 0.0

        statuses[below_horizon] = (
            DiskRayStatus.BELOW_HORIZON
        )

        active_indices = np.flatnonzero(
            ~below_horizon
        )

        if active_indices.size > 0:

            active_directions = np.ascontiguousarray(
                validated[active_indices]
            )

            origins = np.repeat(
                local_origin[None, :],
                active_indices.size,
                axis=0,
            )

            raw_hits = self.engine.intersects_any(
                origins=origins,
                directions=active_directions,
            )

            if np.ma.isMaskedArray(raw_hits):
                raise RuntimeError(
                    "Invalid masked raycasting result."
                )

            hits = np.asarray(raw_hits)

            if (
                hits.dtype != np.bool_
                or hits.shape != (
                    active_indices.size,
                )
            ):
                raise RuntimeError(
                    "Invalid raycasting result."
                )

            blocked_indices = active_indices[hits]

            statuses[blocked_indices] = (
                DiskRayStatus.BLOCKED
            )

            clear_indices = active_indices[
                ~hits & coverage[active_indices]
            ]

            statuses[clear_indices] = (
                DiskRayStatus.CLEAR_IN_MODEL
            )

        statuses.setflags(write=False)

        return statuses

    def evaluate_samples(
        self,
        origin,
        samples: DiskSamples,
        coverage_mask=None,
    ) -> CelestialVisibilityResult:

        if not isinstance(samples, DiskSamples):
            raise ValueError(
                "samples must be a DiskSamples instance."
            )

        statuses = self.classify_directions(
            origin=origin,
            directions=samples.directions,
            coverage_mask=coverage_mask,
        )

        return self.aggregate_statuses(
            samples,
            statuses,
        )


    @staticmethod
    def aggregate_statuses(
        samples: DiskSamples,
        statuses: NDArray[np.uint8],
    ) -> CelestialVisibilityResult:

        count = samples.sample_count

        def count_status(status):

            return int(
                np.count_nonzero(
                    statuses == status
                )
            )

        clear_count = count_status(
            DiskRayStatus.CLEAR_IN_MODEL
        )

        blocked_count = count_status(
            DiskRayStatus.BLOCKED
        )

        below_count = count_status(
            DiskRayStatus.BELOW_HORIZON
        )

        unknown_count = count_status(
            DiskRayStatus.UNKNOWN
        )

        if (
            clear_count
            + blocked_count
            + below_count
            + unknown_count
            != count
        ):
            raise RuntimeError(
                "Invalid ray classification."
            )

        # Production sunflower samples have equal weights.
        # Integer counts avoid summation drift at 0 and 1.
        clear_fraction = clear_count / count

        blocked_fraction = blocked_count / count

        below_fraction = below_count / count

        unknown_fraction = unknown_count / count

        total = math.fsum(
            (
                clear_fraction,
                blocked_fraction,
                below_fraction,
                unknown_fraction,
            )
        )

        if not math.isclose(
            total,
            1.0,
            rel_tol=0.0,
            abs_tol=1e-12,
        ):
            raise RuntimeError(
                "Visibility fractions must sum to one."
            )

        statuses.setflags(write=False)

        return CelestialVisibilityResult(
            sample_count=count,

            clear_count=clear_count,
            blocked_count=blocked_count,
            below_horizon_count=below_count,
            unknown_count=unknown_count,

            clear_fraction=clear_fraction,
            blocked_fraction=blocked_fraction,
            below_horizon_fraction=below_fraction,
            unknown_fraction=unknown_fraction,

            solid_angle_sr=samples.solid_angle_sr,

            ray_statuses=statuses,
        )

    def evaluate(
        self,
        origin,
        disk: CelestialDisk,
        quality: SamplingQuality = DEFAULT_QUALITY,
        coverage_mask=None,
    ) -> CelestialVisibilityResult:

        samples = sample_disk(
            disk,
            quality,
        )

        return self.evaluate_samples(
            origin=origin,
            samples=samples,
            coverage_mask=coverage_mask,
        )
