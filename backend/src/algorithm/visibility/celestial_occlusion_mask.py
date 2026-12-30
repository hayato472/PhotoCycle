"""Detailed celestial disk occlusion masks."""

from dataclasses import dataclass
from enum import IntEnum

import numpy as np
from numpy.typing import NDArray

from src.algorithm.visibility.celestial_visibility import (
    CelestialVisibilityEngine,
)

from src.algorithm.visibility.disk_grid_sampling import (
    DiskGridSamples,
)

from src.model.celestial_visibility import (
    DiskRayStatus,
)


class OcclusionMaskStatus(IntEnum):
    """Stable status codes for celestial occlusion masks."""

    OUTSIDE_DISK = 0
    VISIBLE = 1
    BLOCKED = 2
    BELOW_HORIZON = 3
    UNKNOWN = 4


RAY_STATUS_MAPPING = (
    (
        DiskRayStatus.CLEAR_IN_MODEL,
        OcclusionMaskStatus.VISIBLE,
    ),
    (
        DiskRayStatus.BLOCKED,
        OcclusionMaskStatus.BLOCKED,
    ),
    (
        DiskRayStatus.BELOW_HORIZON,
        OcclusionMaskStatus.BELOW_HORIZON,
    ),
    (
        DiskRayStatus.UNKNOWN,
        OcclusionMaskStatus.UNKNOWN,
    ),
)


@dataclass(frozen=True, slots=True, eq=False, init=False)
class CelestialOcclusionMask:
    """Two-dimensional classification of a celestial disk.

    Coordinates use an equal-solid-angle disk projection.

    Rows increase downward.
    Columns increase toward the disk's horizontal basis.

    Fractions are approximate cell-center estimates.
    """

    samples: DiskGridSamples
    mask: NDArray[np.uint8]

    visible_count: int
    blocked_count: int
    below_horizon_count: int
    unknown_count: int

    def __init__(
        self,
        samples: DiskGridSamples,
        ray_statuses,
    ) -> None:

        if not isinstance(samples, DiskGridSamples):
            raise ValueError(
                "samples must be DiskGridSamples."
            )

        if np.ma.isMaskedArray(ray_statuses):
            raise ValueError(
                "Ray statuses must not be masked."
            )

        try:
            statuses = np.asarray(ray_statuses)
        except (TypeError, ValueError, OverflowError) as exc:
            raise ValueError(
                "Invalid ray statuses."
            ) from exc

        if statuses.shape != (samples.sample_count,):
            raise ValueError(
                "Unexpected ray status array shape."
            )

        if statuses.dtype != np.uint8:
            raise ValueError(
                "Ray statuses must have uint8 dtype."
            )

        # Initialize all cells as outside the disk.
        mask = np.full(
            samples.grid_shape,
            OcclusionMaskStatus.OUTSIDE_DISK,
            dtype=np.uint8,
        )

        mapped = np.full(
            samples.sample_count,
            255,
            dtype=np.uint8,
        )

        counts = {}

        # Explicitly translate internal ray statuses.
        for ray_status, mask_status in RAY_STATUS_MAPPING:

            selected = statuses == ray_status

            mapped[selected] = mask_status

            counts[mask_status] = int(
                np.count_nonzero(selected)
            )

        if np.any(mapped == 255):
            raise ValueError(
                "Unrecognized ray status."
            )

        # Restore the original two-dimensional grid.
        mask[
            samples.row_indices,
            samples.column_indices,
        ] = mapped

        inside_count = sum(counts.values())

        if inside_count != samples.sample_count:
            raise RuntimeError(
                "Inconsistent mask sample count."
            )

        if not np.array_equal(
            mask != OcclusionMaskStatus.OUTSIDE_DISK,
            samples.inside_mask,
        ):
            raise RuntimeError(
                "Mask does not match the disk grid."
            )

        mask.setflags(write=False)

        object.__setattr__(self, "samples", samples)
        object.__setattr__(self, "mask", mask)

        object.__setattr__(
            self,
            "visible_count",
            counts[OcclusionMaskStatus.VISIBLE],
        )

        object.__setattr__(
            self,
            "blocked_count",
            counts[OcclusionMaskStatus.BLOCKED],
        )

        object.__setattr__(
            self,
            "below_horizon_count",
            counts[OcclusionMaskStatus.BELOW_HORIZON],
        )

        object.__setattr__(
            self,
            "unknown_count",
            counts[OcclusionMaskStatus.UNKNOWN],
        )

    @property
    def resolution(self) -> int:
        return self.samples.resolution

    @property
    def sample_count(self) -> int:
        return self.samples.sample_count

    @property
    def outside_count(self) -> int:
        return (
            self.resolution**2 - self.sample_count
        )

    @property
    def visible_fraction(self) -> float:
        return self.visible_count / self.sample_count

    @property
    def blocked_fraction(self) -> float:
        return self.blocked_count / self.sample_count

    @property
    def below_horizon_fraction(self) -> float:
        return (
            self.below_horizon_count
            / self.sample_count
        )

    @property
    def unknown_fraction(self) -> float:
        return self.unknown_count / self.sample_count

    @property
    def sampled_fully_clear(self) -> bool:
        return self.visible_count == self.sample_count

    @property
    def approximate(self) -> bool:
        return True

    @property
    def full_visibility_confirmed(self) -> bool:
        # A sampled building model cannot guarantee
        # continuous real-world visibility.
        return False


def evaluate_occlusion_mask(
    engine: CelestialVisibilityEngine,
    origin,
    samples: DiskGridSamples,
    coverage_mask=None,
    *,
    terrain_repository=None,
    observer=None,
) -> CelestialOcclusionMask:
    """Classify grid rays and reconstruct a disk mask."""

    if not isinstance(
        engine,
        CelestialVisibilityEngine,
    ):
        raise ValueError(
            "engine must be CelestialVisibilityEngine."
        )

    if not isinstance(samples, DiskGridSamples):
        raise ValueError(
            "samples must be DiskGridSamples."
        )

    statuses = engine.classify_directions(
        origin=origin,
        directions=samples.directions,
        coverage_mask=coverage_mask,
    )

    if terrain_repository is not None:
        from src.algorithm.visibility.terrain_occlusion import apply_terrain

        if observer is None:
            raise ValueError("Terrain requires a geographic observer.")
        statuses = apply_terrain(
            statuses, samples.directions, terrain_repository, *observer
        )

    return CelestialOcclusionMask(
        samples=samples,
        ray_statuses=statuses,
    )
