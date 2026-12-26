"""Production sunflower sampling for celestial disks."""

import math

from dataclasses import dataclass
from enum import Enum
from numbers import Integral

import numpy as np
from numpy.typing import NDArray

from src.algorithm.visibility.celestial_disk import CelestialDisk


FloatArray = NDArray[np.float64]

GOLDEN_ANGLE_RAD = math.pi * (3.0 - math.sqrt(5.0))

MAX_SAMPLE_COUNT = 65536


class SamplingQuality(str, Enum):
    """Supported production sampling quality levels."""

    FAST = "fast"
    STANDARD = "standard"
    HIGH = "high"

    @property
    def sample_count(self) -> int:
        return {
            SamplingQuality.FAST: 64,
            SamplingQuality.STANDARD: 256,
            SamplingQuality.HIGH: 1024,
        }[self]


DEFAULT_QUALITY = SamplingQuality.STANDARD


def validate_sample_count(count: int) -> int:
    """Validate the number of requested samples."""

    if isinstance(count, (bool, np.bool_)):
        raise ValueError("Sample count must be an integer.")

    if not isinstance(count, Integral):
        raise ValueError("Sample count must be an integer.")

    count = int(count)

    if not 1 <= count <= MAX_SAMPLE_COUNT:
        raise ValueError(
            f"Sample count must be between 1 and "
            f"{MAX_SAMPLE_COUNT}."
        )

    return count


@dataclass(frozen=True, slots=True, eq=False, init=False)
class DiskSamples:
    """Equal-solid-angle sunflower samples of a celestial disk.

    coordinates:
        Original equal-area unit-disk coordinates.

    corrected_coordinates:
        Coordinates corrected for CelestialDisk's angular mapping.

    directions:
        Three-dimensional unit vectors in the disk's reference frame.

    weights:
        Normalized quadrature weights.

    solid_angle_sr:
        Total disk solid angle in steradians.
    """

    disk: CelestialDisk
    sample_count: int
    coordinates: FloatArray
    corrected_coordinates: FloatArray
    directions: FloatArray
    weights: FloatArray
    solid_angle_sr: float

    def __init__(
        self,
        disk: CelestialDisk,
        sample_count: int,
    ) -> None:

        if not isinstance(disk, CelestialDisk):
            raise ValueError("disk must be a CelestialDisk.")

        count = validate_sample_count(sample_count)

        # Deterministic equal-area sunflower placement.
        indices = np.arange(count, dtype=np.float64)

        radii = np.sqrt(
            (indices + 0.5) / count
        )

        angles = np.remainder(
            indices * GOLDEN_ANGLE_RAD,
            2.0 * np.pi,
        )

        coordinates = np.column_stack(
            (
                radii * np.cos(angles),
                radii * np.sin(angles),
            )
        )

        # Convert equal-area coordinates to equal-solid-angle
        # angular coordinates.
        rho = disk.angular_radius_rad

        half_sine = math.sin(rho * 0.5)

        if rho <= 1e-8:
            corrected = coordinates.copy()

        else:
            theta = 2.0 * np.arcsin(
                np.clip(
                    radii * half_sine,
                    0.0,
                    1.0,
                )
            )

            corrected_radii = theta / rho

            scales = corrected_radii / radii

            corrected = (
                coordinates * scales[:, None]
            )

        # Reuse the existing validated celestial disk model.
        directions = disk.directions_at(corrected)

        weights = np.full(
            count,
            1.0 / count,
            dtype=np.float64,
        )

        solid_angle = (
            4.0 * math.pi * half_sine**2
        )

        if (
            not math.isfinite(solid_angle)
            or solid_angle <= 0.0
        ):
            raise ValueError(
                "Disk solid angle cannot be represented."
            )

        if directions.shape != (count, 3):
            raise RuntimeError(
                "Unexpected direction array shape."
            )

        if not np.isfinite(directions).all():
            raise RuntimeError(
                "Generated directions must be finite."
            )

        if not np.allclose(
            np.linalg.norm(directions, axis=1),
            1.0,
            rtol=0.0,
            atol=1e-12,
        ):
            raise RuntimeError(
                "Generated directions must be unit vectors."
            )

        # Prevent accidental modification.
        for array in (
            coordinates,
            corrected,
            directions,
            weights,
        ):
            array.setflags(write=False)

        object.__setattr__(self, "disk", disk)

        object.__setattr__(
            self, "sample_count", count
        )

        object.__setattr__(
            self, "coordinates", coordinates
        )

        object.__setattr__(
            self, "corrected_coordinates", corrected
        )

        object.__setattr__(
            self, "directions", directions
        )

        object.__setattr__(
            self, "weights", weights
        )

        object.__setattr__(
            self, "solid_angle_sr", solid_angle
        )

    @property
    def actual_count(self) -> int:
        return self.sample_count


def sample_disk(
    disk: CelestialDisk,
    quality: SamplingQuality = DEFAULT_QUALITY,
) -> DiskSamples:
    """Generate disk samples using a production quality level."""

    if not isinstance(quality, SamplingQuality):
        raise ValueError(
            "quality must be a SamplingQuality."
        )

    return DiskSamples(
        disk=disk,
        sample_count=quality.sample_count,
    )


def sample_disk_with_count(
    disk: CelestialDisk,
    sample_count: int,
) -> DiskSamples:
    """Generate samples using an explicit count."""

    return DiskSamples(
        disk=disk,
        sample_count=sample_count,
    )
