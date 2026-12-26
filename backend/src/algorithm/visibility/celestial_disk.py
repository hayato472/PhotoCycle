"""Mathematical representation of a celestial disk."""

import math

from dataclasses import dataclass

import numpy as np

from numpy.typing import NDArray
from src.utils.numeric_validation import (
    validate_real_scalar,
    validate_real_array,
)

@dataclass(frozen=True, slots=True)
class CelestialDisk:
    """A circular celestial disk in an ENU-oriented frame.

    Azimuth is measured clockwise from the north axis.
    Altitude is measured from the horizontal plane.

    All input angles are expressed in degrees.

    The caller is responsible for selecting the correct
    north reference, such as true north or grid north.
    """

    azimuth_deg: float
    altitude_deg: float
    angular_diameter_deg: float

    def __post_init__(self) -> None:
        """Validate and normalize the disk parameters."""

        azimuth = validate_real_scalar(
            self.azimuth_deg,
            "azimuth_deg",
        )

        altitude = validate_real_scalar(
            self.altitude_deg,
            "altitude_deg",
        )

        diameter = validate_real_scalar(
            self.angular_diameter_deg,
            "angular_diameter_deg",
        )

        if not -90.0 <= altitude <= 90.0:
            raise ValueError(
                "altitude_deg must be between "
                "-90 and 90."
            )

        if not 0.0 < diameter < 180.0:
            raise ValueError(
                "angular_diameter_deg must be "
                "greater than 0 and less than 180."
            )

        if math.radians(diameter / 2.0) == 0.0:
            raise ValueError(
                "Angular radius is too small "
                "to represent in radians."
            )

        azimuth %= 360.0

        # Floating-point modulo can round a tiny
        # negative angle to exactly 360 degrees.
        if azimuth >= 360.0:
            azimuth = 0.0

        object.__setattr__(
            self,
            "azimuth_deg",
            azimuth,
        )

        object.__setattr__(
            self,
            "altitude_deg",
            altitude,
        )

        object.__setattr__(
            self,
            "angular_diameter_deg",
            diameter,
        )

    @property
    def angular_radius_deg(self) -> float:
        """Return the angular radius in degrees."""

        return self.angular_diameter_deg / 2.0

    @property
    def angular_radius_rad(self) -> float:
        """Return the angular radius in radians."""

        return math.radians(
            self.angular_radius_deg
        )

    @property
    def center_direction(self) -> NDArray[np.float64]:
        """Return the center direction as a unit vector."""

        # Azimuth is geometrically irrelevant
        # at the zenith and nadir.
        if self.altitude_deg == 90.0:
            return np.array(
                [0.0, 0.0, 1.0],
                dtype=np.float64,
            )

        if self.altitude_deg == -90.0:
            return np.array(
                [0.0, 0.0, -1.0],
                dtype=np.float64,
            )

        azimuth_rad = math.radians(
            self.azimuth_deg
        )

        altitude_rad = math.radians(
            self.altitude_deg
        )

        cos_altitude = math.cos(
            altitude_rad
        )

        direction = np.array(
            [
                cos_altitude * math.sin(azimuth_rad),
                cos_altitude * math.cos(azimuth_rad),
                math.sin(altitude_rad),
            ],
            dtype=np.float64,
        )

        return direction / np.linalg.norm(
            direction
        )

    @property
    def horizontal_basis(self) -> NDArray[np.float64]:
        """Return the unit basis toward increasing azimuth."""

        azimuth_rad = math.radians(
            self.azimuth_deg
        )

        direction = np.array(
            [
                math.cos(azimuth_rad),
                -math.sin(azimuth_rad),
                0.0,
            ],
            dtype=np.float64,
        )

        return direction / np.linalg.norm(
            direction
        )

    @property
    def vertical_basis(self) -> NDArray[np.float64]:
        """Return the unit basis toward increasing altitude."""

        azimuth_rad = math.radians(
            self.azimuth_deg
        )

        # Preserve exact orthogonality at the
        # zenith and nadir.
        if self.altitude_deg == 90.0:
            sin_altitude = 1.0
            cos_altitude = 0.0

        elif self.altitude_deg == -90.0:
            sin_altitude = -1.0
            cos_altitude = 0.0

        else:
            altitude_rad = math.radians(
                self.altitude_deg
            )

            sin_altitude = math.sin(
                altitude_rad
            )

            cos_altitude = math.cos(
                altitude_rad
            )

        direction = np.array(
            [
                -sin_altitude * math.sin(azimuth_rad),
                -sin_altitude * math.cos(azimuth_rad),
                cos_altitude,
            ],
            dtype=np.float64,
        )

        return direction / np.linalg.norm(
            direction
        )

    @property
    def basis_matrix(self) -> NDArray[np.float64]:
        """Return a matrix with horizontal, vertical,
        and center directions as its columns.
        """

        return np.column_stack(
            (
                self.horizontal_basis,
                self.vertical_basis,
                self.center_direction,
            )
        )


    @staticmethod
    def _validate_disk_coordinates(
        coordinates,
    ) -> NDArray[np.float64]:
        """Validate a non-empty array of disk coordinates.

        Reject masked arrays before NumPy conversion,
        including masked rows inside lists or tuples.

        Preserve the fast path for ordinary ndarrays.
        """

        if np.ma.isMaskedArray(coordinates):
            raise ValueError(
                "Disk coordinates must not be "
                "a masked array."
            )

        # Inspect nested rows before np.asarray can
        # discard their mask information.
        if isinstance(coordinates, (list, tuple)):
            for index, row in enumerate(coordinates):
                if np.ma.isMaskedArray(row):
                    raise ValueError(
                        f"disk_coordinates[{index}] "
                        "must not be a masked array."
                    )

        try:
            if isinstance(coordinates, np.ndarray):
                array = np.asarray(coordinates)

            else:
                array = np.asarray(
                    coordinates,
                    dtype=object,
                )

        except (
            TypeError,
            ValueError,
            OverflowError,
        ) as exc:
            raise ValueError(
                "Invalid disk coordinates."
            ) from exc

        if (
            array.ndim != 2
            or array.shape[1] != 2
        ):
            raise ValueError(
                "Disk coordinates must have "
                "shape (N, 2)."
            )

        if array.shape[0] == 0:
            raise ValueError(
                "Disk coordinates must not be empty."
            )

        validated = validate_real_array(
            array.reshape(-1),
            "disk_coordinates",
        )

        return validated.reshape(-1, 2)

    def direction_at(
        self,
        x: float,
        y: float,
    ) -> NDArray[np.float64]:
        """Return the direction at one disk coordinate."""

        x = validate_real_scalar(
            x,
            "x",
        )

        y = validate_real_scalar(
            y,
            "y",
        )

        return self.directions_at(
            np.array(
                [[x, y]],
                dtype=np.float64,
            )
        )[0]

    def directions_at(
        self,
        coordinates,
    ) -> NDArray[np.float64]:
        """Return unit directions for disk coordinates.

        Input shape: (N, 2).
        Output shape: (N, 3).

        The normalized radial distance is mapped
        linearly to angular distance from the
        center of the celestial disk.
        """

        points = self._validate_disk_coordinates(
            coordinates
        )

        boundary_tolerance = 1e-12

        # Reject large coordinates before computing
        # radial distances.
        if np.any(
            np.abs(points)
            > 1.0 + boundary_tolerance
        ):
            raise ValueError(
                "Disk coordinates must be "
                "inside the unit disk."
            )

        radii = np.hypot(
            points[:, 0],
            points[:, 1],
        )

        outside = (
            radii > 1.0 + boundary_tolerance
        )

        if np.any(outside):
            index = int(
                np.flatnonzero(outside)[0]
            )

            raise ValueError(
                "Disk coordinate outside "
                f"the unit disk at index {index}."
            )

        # Correct only small floating-point
        # overshoots at the disk boundary.
        correction = np.maximum(
            radii,
            1.0,
        )

        points = (
            points / correction[:, None]
        )

        radii = np.minimum(
            radii,
            1.0,
        )

        rho = self.angular_radius_rad

        theta = radii * rho

        center = self.center_direction
        horizontal = self.horizontal_basis
        vertical = self.vertical_basis

        tangent = (
            points[:, 0, None] * horizontal
            + points[:, 1, None] * vertical
        )

        scale = (
            rho * np.sinc(theta / np.pi)
        )

        directions = (
            np.cos(theta)[:, None] * center
            + scale[:, None] * tangent
        )

        norms = np.linalg.norm(
            directions,
            axis=1,
        )

        if (
            not np.isfinite(directions).all()
            or not np.isfinite(norms).all()
            or np.any(norms <= 0.0)
        ):
            raise RuntimeError(
                "Invalid generated disk directions."
            )

        directions = (
            directions / norms[:, None]
        )

        return directions
