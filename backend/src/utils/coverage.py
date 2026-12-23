import math

import jismesh.utils as ju


class MeshCoverage:

    def __init__(
        self,
        available_meshes: tuple[str, ...],
        missing_meshes: tuple[str, ...] = ()
    ):

        self.available_meshes = frozenset(
            available_meshes
        )

        self.missing_meshes = frozenset(
            missing_meshes
        )

        if (
            self.available_meshes
            & self.missing_meshes
        ):

            raise ValueError(
                "Available and missing meshes overlap"
            )

    @staticmethod
    def get_mesh_code(
        latitude: float,
        longitude: float
    ) -> str:

        if not all(
            math.isfinite(value)
            for value in (latitude, longitude)
        ):

            raise ValueError(
                "Coordinates must be finite"
            )

        if not 0 <= latitude < 66.6666666667:

            raise ValueError(
                "Latitude outside mesh system range"
            )

        if not 100 <= longitude < 180:

            raise ValueError(
                "Longitude outside mesh system range"
            )

        return str(
            ju.to_meshcode(
                latitude,
                longitude,
                3
            )
        )

    def contains(
        self,
        latitude: float,
        longitude: float
    ) -> bool:

        mesh_code = self.get_mesh_code(
            latitude,
            longitude
        )

        return mesh_code in self.available_meshes