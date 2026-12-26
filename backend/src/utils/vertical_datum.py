"""Convert heights between ellipsoidal and orthometric references."""

import math

import numpy as np

from src.model.vertical_datum import (
    GeoidInfo,
    HeightConversionResult,
    HeightReference,
)

from src.repository.geoid_repository import (
    GeoidRepository,
)

from src.utils.numeric_validation import (
    validate_real_scalar,
    validate_real_array,
)


class VerticalDatumConverter:
    """Convert observation heights using a verified geoid model."""

    def __init__(
        self,
        repository: GeoidRepository,
    ) -> None:

        if not repository.is_loaded:
            raise RuntimeError(
                "Geoid repository must be loaded."
            )

        self._repository = repository

    @property
    def geoid_info(self) -> GeoidInfo:

        return self._repository.info

    @staticmethod
    def _normalize_reference(
        reference: HeightReference | str,
    ) -> HeightReference:

        try:
            return HeightReference(reference)

        except (ValueError, TypeError) as exc:
            raise ValueError(
                "Height reference must be "
                "'ellipsoid' or 'orthometric'."
            ) from exc

    def _build_result(
        self,
        latitude: float,
        longitude: float,
        ellipsoid_height_m: float,
        orthometric_height_m: float,
        geoid_height_m: float,
        reference: HeightReference,
    ) -> HeightConversionResult:

        info = self.geoid_info

        return HeightConversionResult(
            latitude=float(latitude),
            longitude=float(longitude),
            ellipsoid_height_m=float(
                ellipsoid_height_m
            ),
            orthometric_height_m=float(
                orthometric_height_m
            ),
            geoid_height_m=float(
                geoid_height_m
            ),
            input_reference=reference,
            geoid_model=info.dataset,
            geoid_version=info.version,
            geographic_crs=info.geographic_crs,
            vertical_crs=info.vertical_crs,
        )

    def convert(
        self,
        latitude: float,
        longitude: float,
        height_m: float,
        reference: HeightReference | str,
    ) -> HeightConversionResult:
        """Convert a single observation height."""

        reference = self._normalize_reference(
            reference
        )

        latitude = validate_real_scalar(
            latitude,
            "latitude",
        )

        longitude = validate_real_scalar(
            longitude,
            "longitude",
        )

        height = validate_real_scalar(
            height_m,
            "height_m",
        )

        geoid_height = (
            self._repository.get_geoid_height(
                latitude=latitude,
                longitude=longitude,
            )
        )

        if reference == HeightReference.ELLIPSOID:

            ellipsoid_height = height

            orthometric_height = (
                height - geoid_height
            )

        else:

            orthometric_height = height

            ellipsoid_height = (
                height + geoid_height
            )

        if not (
            math.isfinite(ellipsoid_height)
            and math.isfinite(orthometric_height)
        ):
            raise ValueError(
                "Non-finite height conversion result."
            )

        return self._build_result(
            latitude=latitude,
            longitude=longitude,
            ellipsoid_height_m=ellipsoid_height,
            orthometric_height_m=orthometric_height,
            geoid_height_m=geoid_height,
            reference=reference,
        )

    def convert_many(
        self,
        latitudes,
        longitudes,
        heights_m,
        reference: HeightReference | str,
    ) -> list[HeightConversionResult]:
        """Convert multiple observation heights."""

        reference = self._normalize_reference(
            reference
        )

        latitudes = validate_real_array(
            latitudes,
            "latitudes",
        )

        longitudes = validate_real_array(
            longitudes,
            "longitudes",
        )

        heights = validate_real_array(
            heights_m,
            "heights_m",
        )

        if not (
            latitudes.shape
            == longitudes.shape
            == heights.shape
        ):
            raise ValueError(
                "Input array shapes must match."
            )

        geoid_heights = (
            self._repository.get_geoid_heights(
                latitudes=latitudes,
                longitudes=longitudes,
            )
        )

        with np.errstate(over="ignore"):

            if reference == HeightReference.ELLIPSOID:

                ellipsoid_heights = heights

                orthometric_heights = (
                    heights - geoid_heights
                )

            else:

                orthometric_heights = heights

                ellipsoid_heights = (
                    heights + geoid_heights
                )

        if not (
            np.isfinite(ellipsoid_heights).all()
            and np.isfinite(orthometric_heights).all()
        ):
            raise ValueError(
                "Non-finite height conversion result."
            )

        return [
            self._build_result(
                latitude=latitude,
                longitude=longitude,
                ellipsoid_height_m=ellipsoid_height,
                orthometric_height_m=orthometric_height,
                geoid_height_m=geoid_height,
                reference=reference,
            )
            for (
                latitude,
                longitude,
                ellipsoid_height,
                orthometric_height,
                geoid_height,
            ) in zip(
                latitudes,
                longitudes,
                ellipsoid_heights,
                orthometric_heights,
                geoid_heights,
                strict=True,
            )
        ]

    def ellipsoid_to_orthometric(
        self,
        latitude: float,
        longitude: float,
        ellipsoid_height_m: float,
    ) -> float:
        """Convert ellipsoidal height to orthometric height."""

        result = self.convert(
            latitude=latitude,
            longitude=longitude,
            height_m=ellipsoid_height_m,
            reference=HeightReference.ELLIPSOID,
        )

        return result.orthometric_height_m

    def orthometric_to_ellipsoid(
        self,
        latitude: float,
        longitude: float,
        orthometric_height_m: float,
    ) -> float:
        """Convert orthometric height to ellipsoidal height."""

        result = self.convert(
            latitude=latitude,
            longitude=longitude,
            height_m=orthometric_height_m,
            reference=HeightReference.ORTHOMETRIC,
        )

        return result.ellipsoid_height_m