from src.service.shooting_diversity import rerank
from dataclasses import asdict
from datetime import datetime
from hashlib import sha256
from time import perf_counter

import numpy as np

from src.model.astronomy import CelestialBody, Observer

from src.algorithm.composition.angular_geometry import (
    calculate_angular_bounds,
)

from src.algorithm.composition.celestial_composition import (
    evaluate_composition,
)

from src.algorithm.composition.conservative_filter import (
    conservative_composition_mask,
)

from src.algorithm.visibility.terrain_occlusion import apply_terrain
from src.algorithm.visibility.celestial_disk import (
    CelestialDisk,
)

from src.algorithm.visibility.disk_sampling import (
    SamplingQuality,
    sample_disk,
)

from src.algorithm.visibility.celestial_visibility import (
    CelestialVisibilityEngine,
)

from src.algorithm.visibility.composite_raycasting import (
    CompositeRaycastingEngine,
)

from src.algorithm.visibility.landmark_visibility import (
    LandmarkVisibilityEngine,
)

from src.algorithm.scoring.shooting_score import (
    calculate_shooting_score,
    calculate_location_score,
)

from src.algorithm.scoring.weather_score import (
    calculate_weather_score,
)

from src.client.open_meteo_client import (
    WeatherProviderError,
)

from src.service.weather_service import (
    WeatherForecastRangeError,
)
from src.service.shooting_framing_service import (
    build_shooting_framing,
)

from dataclasses import replace

from src.model.vertical_datum import HeightReference
from src.utils.bounded_cache import BoundedLRUCache


class ShootingSearchService:

    MAX_CANDIDATES = 10000
    MAX_RESULTS = 50
    CELESTIAL_VISIBILITY_CACHE_SIZE = 8192
    LANDMARK_VISIBILITY_CACHE_SIZE = 8192

    def __init__(
        self,
        candidate_service,
        landmark_repository,
        celestial_visibility_service,
        weather_service=None,
    ):

        self.candidates = candidate_service
        self.landmarks = landmark_repository
        self.celestial = celestial_visibility_service
        self.weather = weather_service

        self.astronomy = self.celestial.astronomy
        self.converter = self.celestial.converter

        city_engine = self.celestial.visibility.engine

        landmarks = self.landmarks.get_all()

        self.composite_engine = CompositeRaycastingEngine(
            city_engine=city_engine,
            landmarks=landmarks,
        )

        self.celestial_engine = CelestialVisibilityEngine(
            self.composite_engine
        )

        self.landmark_engine = LandmarkVisibilityEngine(
            city_engine=city_engine,
            landmarks=landmarks,
        )
        self._bounds_cache = BoundedLRUCache(8192)
        self._celestial_visibility_cache = BoundedLRUCache(
            self.CELESTIAL_VISIBILITY_CACHE_SIZE
        )

        self._landmark_visibility_cache = BoundedLRUCache(
            self.LANDMARK_VISIBILITY_CACHE_SIZE
        )

    @property
    def is_ready(self):

        return (
            self.candidates.is_ready
            and self.landmarks.is_loaded
            and self.celestial.is_ready
        )

    def check_occlusion_mask(
        self,
        latitude,
        longitude,
        height_m,
        height_reference: HeightReference | str,
        body,
        datetime_value,
        resolution=64,
        *,
        terrain_repository=None,
    ):
        """Evaluate occlusion using the shooting model."""

        if not self.is_ready:
            raise RuntimeError(
                "Shooting search service unavailable."
            )

        result = self.celestial.check_mask(
            latitude=latitude,
            longitude=longitude,
            height_m=height_m,
            height_reference=height_reference,
            body=body,
            datetime_value=datetime_value,
            resolution=resolution,
            occlusion_engine=self.celestial_engine,
            terrain_repository=terrain_repository,
        )

        return replace(
            result,
            building_model="plateau_with_synthetic_landmarks",
        )



    def get_landmarks(self):

        results = []

        for landmark in self.landmarks.get_all():

            latitude, longitude, elevation = (
                self.converter.local_to_geographic(
                    landmark.center
                )
            )

            results.append({
                "landmark_id": landmark.landmark_id,
                "name": landmark.name,
                "latitude": latitude,
                "longitude": longitude,
                "height_m": landmark.height_m,
                "center_elevation_m": elevation,
                "geometry_source": landmark.geometry_source,
                "geometry_verified": landmark.geometry_verified,
                "lod": landmark.lod,
            })

        return results

    def _get_origin(self, candidate):

        return self.converter.geographic_to_local(
            candidate.latitude,
            candidate.longitude,
            candidate.orthometric_height_m,
        )

    def _get_position(
        self,
        candidate,
        body,
        datetime_value,
    ):

        return self.astronomy.get_position(
            body=body,
            observer=Observer(
                latitude=candidate.latitude,
                longitude=candidate.longitude,
                ellipsoid_height_m=(
                    candidate.ellipsoid_height_m
                ),
            ),
            datetime_value=datetime_value,
        )

    def _get_positions_batch(
        self,
        candidates,
        body,
        datetime_value,
    ):
        """複数撮影候補地点の天体位置を一括取得する。"""

        candidates = tuple(candidates)

        if not candidates:
            return {}

        observers = [
            Observer(
                latitude=candidate.latitude,
                longitude=candidate.longitude,
                ellipsoid_height_m=(
                    candidate.ellipsoid_height_m
                ),
            )
            for candidate in candidates
        ]

        positions = self.astronomy.get_observer_positions(
            body=body,
            observers=observers,
            datetime_value=datetime_value,
        )

        if len(positions) != len(candidates):
            raise RuntimeError(
                "Observer batch result count mismatch."
            )

        return {
            candidate.candidate_id: position
            for candidate, position in zip(
                candidates,
                positions,
            )
        }

    def _get_grid_azimuth(
        self,
        candidate,
        position,
    ):

        return self.converter.true_to_grid_azimuth(
            candidate.latitude,
            candidate.longitude,
            position.azimuth_deg,
        )

    @staticmethod
    def _geometry_key(vertices):
        # Fingerprint once per landmark, including in-place mesh updates.
        array = np.ascontiguousarray(vertices)
        return array.shape, array.dtype.str, sha256(array).digest()

    def _angular_bounds(self, origin, vertices, geometry_key):
        if geometry_key is None:
            return calculate_angular_bounds(observer=origin, vertices=vertices)

        key = (geometry_key, origin.shape, origin.dtype.str, origin.tobytes())
        found, bounds, generation = self._bounds_cache.get_with_generation(key)
        if not found:
            bounds = calculate_angular_bounds(observer=origin, vertices=vertices)
            self._bounds_cache.put_if_generation(key, bounds, generation)
        return bounds

    def _get_composition(
        self,
        origin,
        landmark,
        position,
        grid_azimuth,
        geometry_key=None,
    ):
        bounds = self._angular_bounds(origin, landmark.vertices, geometry_key)

        return evaluate_composition(
            bounds=bounds,
            celestial_grid_azimuth_deg=grid_azimuth,
            celestial_altitude_deg=position.altitude_deg,
            angular_diameter_deg=(
                position.angular_diameter_deg
            ),
        )

    def _get_weather(self, datetime_value):

        if self.weather is None:
            return None

        try:

            return self.weather.get_weather(
                datetime_value
            )

        except (
            WeatherProviderError,
            WeatherForecastRangeError,
        ):

            return None

    def _get_celestial_visibility(
        self,
        candidate,
        origin,
        position,
        grid_azimuth,
        quality,
        terrain_repository=None,
        search_only=False,
    ):

        visibility = self._get_building_visibility(
            candidate=candidate,
            origin=origin,
            position=position,
            grid_azimuth=grid_azimuth,
            quality=quality,
        )

        if terrain_repository is None:
            return visibility

        # 地形判定によって不適格な地点が
        # 適格になることはない。
        if (
            search_only
            and visibility.clear_fraction < 0.50
        ):
            return visibility

        disk = CelestialDisk(
            azimuth_deg=grid_azimuth,
            altitude_deg=position.altitude_deg,
            angular_diameter_deg=(
                position.angular_diameter_deg
            ),
        )

        samples = sample_disk(
            disk,
            quality,
        )

        statuses = apply_terrain(
            visibility.ray_statuses,
            samples.directions,
            terrain_repository,
            candidate.latitude,
            candidate.longitude,
            candidate.orthometric_height_m,
        )

        return self.celestial_engine.aggregate_statuses(
            samples,
            statuses,
        )

    def _evaluate_pair(
        self,
        candidate,
        landmark,
        body,
        position,
        origin,
        grid_azimuth,
        celestial_visibility,
        weather_result,
        distance_m,
        quality=SamplingQuality.STANDARD,
        terrain_checked=False,
    ):

        composition = self._get_composition(
            origin,
            landmark,
            position,
            grid_azimuth,
        )

        landmark_visibility = None

        if (
            composition.score >= 0.10
            and celestial_visibility.clear_fraction >= 0.50
            and celestial_visibility.unknown_fraction == 0
        ):

                landmark_visibility = (
                self._get_landmark_visibility(
                    origin=origin,
                    landmark=landmark,
                    quality=quality,
                )
            )

        weather_score = calculate_weather_score(
            result=weather_result,
            body=body,
            altitude_deg=position.altitude_deg,
        )

        score = calculate_shooting_score(
            composition_score=composition.score,
            celestial_visibility=(
                celestial_visibility.clear_fraction
            ),
            landmark_visibility=(
                landmark_visibility.visible_fraction
                if landmark_visibility is not None
                else None
            ),
            weather_score=weather_score.score,
            location_score=calculate_location_score(
                candidate.category
            ),
            unknown_fraction=(
                celestial_visibility.unknown_fraction
            ),
        )

        convergence = self.converter.meridian_convergence(
            candidate.latitude,
            candidate.longitude,
        )

        camera_azimuth = (
            composition.camera_grid_azimuth_deg
            + convergence
        ) % 360.0

        return {
            "candidate": asdict(candidate),
            "landmark": {
                "landmark_id": landmark.landmark_id,
                "name": landmark.name,
                "geometry_source": landmark.geometry_source,
                "geometry_verified": landmark.geometry_verified,
                "height_m": landmark.height_m,
                "lod": landmark.lod,
            },
            "distance_m": float(distance_m),
            "body": body.value,
            "datetime_utc": position.datetime_utc,
            "position": {
                "azimuth_deg": position.azimuth_deg,
                "altitude_deg": position.altitude_deg,
                "angular_diameter_deg": (
                    position.angular_diameter_deg
                ),
            },
            "composition": asdict(composition),
            "camera": {
                "azimuth_deg": camera_azimuth,
                "altitude_deg": (
                    composition.camera_altitude_deg
                ),
                "azimuth_reference": "true_north",
                "ellipsoid_height_m": (
                    candidate.ellipsoid_height_m
                ),
            },
            "celestial_visibility": {
                "visible_fraction": (
                    celestial_visibility.clear_fraction
                ),
                "blocked_fraction": (
                    celestial_visibility.blocked_fraction
                ),
                "unknown_fraction": (
                    celestial_visibility.unknown_fraction
                ),
                "below_horizon_fraction": (
                    celestial_visibility.below_horizon_fraction
                ),
                "sample_count": (
                    celestial_visibility.sample_count
                ),
            },
            "landmark_visibility": (
                asdict(landmark_visibility)
                if landmark_visibility is not None
                else None
            ),
            "weather": asdict(weather_score),
            "score": asdict(score),
            "approximate": True,
            "terrain_checked": terrain_checked,
            "access_verified": candidate.access_verified,
            "full_visibility_confirmed": False,
        }
    def _build_framing(
        self,
        row,
        aspect_ratio,
        margin_ratio,
    ):

        candidate = self.candidates.get_candidate(
            row["candidate"]["candidate_id"]
        )

        landmark = self.landmarks.get_landmark(
            row["landmark"]["landmark_id"]
        )

        if candidate is None or landmark is None:
            return {
                "status": "unavailable",
                "reason": "geometry_unavailable",
                "framing_verified": False,
            }

        position = row["position"]

        origin = self._get_origin(candidate)

        grid_azimuth = (
            self.converter.true_to_grid_azimuth(
                candidate.latitude,
                candidate.longitude,
                position["azimuth_deg"],
            )
        )

        convergence = (
            self.converter.meridian_convergence(
                candidate.latitude,
                candidate.longitude,
            )
        )

        return build_shooting_framing(
            origin=origin,
            landmark=landmark,
            grid_azimuth_deg=grid_azimuth,
            altitude_deg=position["altitude_deg"],
            angular_diameter_deg=(
                position["angular_diameter_deg"]
            ),
            meridian_convergence_deg=convergence,
            aspect_ratio=aspect_ratio,
            margin_ratio=margin_ratio,
        )

    def _evaluate_at_position(
        self,
        *,
        candidate,
        landmark,
        body,
        position,
        origin,
        quality=SamplingQuality.STANDARD,
        include_weather=True,
        terrain_repository=None,
    ):
        """計算済みの天体位置を利用して撮影評価を行う。"""

        grid_azimuth = self._get_grid_azimuth(
            candidate,
            position,
        )

        visibility = self._get_celestial_visibility(
            candidate,
            origin,
            position,
            grid_azimuth,
            quality,
            terrain_repository=terrain_repository,
        )

        return self._evaluate_pair(
            terrain_checked=terrain_repository is not None,
            candidate=candidate,
            landmark=landmark,
            body=body,
            position=position,
            origin=origin,
            grid_azimuth=grid_azimuth,
            celestial_visibility=visibility,
            weather_result=(
                self._get_weather(position.datetime_utc)
                if include_weather
                else None
            ),
            distance_m=0.0,
            quality=quality,
        )

    def evaluate(
        self,
        candidate_id,
        landmark_id,
        body,
        datetime_value,
        quality=SamplingQuality.STANDARD,
        *,
        include_weather=True,
        include_framing=False,
        aspect_ratio=4.0 / 3.0,
        margin_ratio=0.10,
        terrain_repository=None,
    ):

        if not self.is_ready:
            raise RuntimeError("Shooting service unavailable")

        candidate = self.candidates.get_candidate(
            candidate_id
        )

        if candidate is None:
            raise ValueError("Unknown candidate ID")

        try:
            landmark = self.landmarks.get_landmark(
                landmark_id
            )
        except KeyError as exc:
            raise ValueError(
                "Unknown landmark ID"
            ) from exc

        if landmark is None:
            raise ValueError("Unknown landmark ID")

        origin = self._get_origin(candidate)

        position = self._get_position(
            candidate,
            body,
            datetime_value,
        )

        result = self._evaluate_at_position(
            candidate=candidate,
            landmark=landmark,
            body=body,
            position=position,
            origin=origin,
            quality=quality,
            include_weather=include_weather,
            terrain_repository=terrain_repository,
        )

        if include_framing:

            result["framing"] = self._build_framing(
                row=result,
                aspect_ratio=aspect_ratio,
                margin_ratio=margin_ratio,
            )

        return result

    def evaluate_times(
        self,
        candidate_id,
        landmark_id,
        body,
        datetimes,
        quality=SamplingQuality.STANDARD,
        *,
        include_weather=False,
        terrain_repository=None,
    ):
        """同一地点・施設に対する複数時刻の撮影評価。"""

        if not self.is_ready:
            raise RuntimeError(
                "Shooting service unavailable"
            )

        datetimes = tuple(datetimes)

        if not 1 <= len(datetimes) <= 300:
            raise ValueError(
                "Time evaluation count must be "
                "between 1 and 300."
            )

        body = CelestialBody(body)
        quality = SamplingQuality(quality)

        candidate = self.candidates.get_candidate(
            candidate_id
        )

        if candidate is None:
            raise ValueError("Unknown candidate ID")

        try:
            landmark = self.landmarks.get_landmark(
                landmark_id
            )
        except KeyError as exc:
            raise ValueError(
                "Unknown landmark ID"
            ) from exc

        if landmark is None:
            raise ValueError("Unknown landmark ID")

        origin = self._get_origin(candidate)

        observer = Observer(
            latitude=candidate.latitude,
            longitude=candidate.longitude,
            ellipsoid_height_m=(
                candidate.ellipsoid_height_m
            ),
        )

        positions = self.astronomy.get_positions(
            body=body,
            observer=observer,
            datetimes=datetimes,
        )

        if len(positions) != len(datetimes):
            raise RuntimeError(
                "Time evaluation position count mismatch."
            )

        return [
            self._evaluate_at_position(
                candidate=candidate,
                landmark=landmark,
                body=body,
                position=position,
                origin=origin,
                quality=quality,
                include_weather=include_weather,
                terrain_repository=terrain_repository,
            )
            for position in positions
        ]

    def search(
        self,
        latitude,
        longitude,
        datetime_value,
        body,
        radius_m=2000.0,
        landmark_ids=None,
        limit=20,
        quality=SamplingQuality.STANDARD,
        *,
        search_mode="optimized",
        include_framing=False,
        framing_limit=3,
        aspect_ratio=4.0 / 3.0,
        margin_ratio=0.10,
        terrain_repository=None,
    ):

        start = perf_counter()

        if search_mode not in (
            "optimized",
            "exhaustive",
        ):
            raise ValueError("Invalid search mode")

        if not self.is_ready:
            raise RuntimeError("Shooting service unavailable")

        if not 1 <= limit <= self.MAX_RESULTS:
            raise ValueError("Invalid result limit")

        if (
            type(framing_limit) is not int
            or not 1 <= framing_limit <= 5
        ):
            raise ValueError("Invalid framing limit")

        if not 0 < radius_m <= 10000:
            raise ValueError("Invalid search radius")

        if not isinstance(body, CelestialBody):
            raise ValueError("Invalid celestial body")

        if (
            not isinstance(datetime_value, datetime)
            or datetime_value.tzinfo is None
            or datetime_value.utcoffset() is None
        ):
            raise ValueError("Timezone required")

        if landmark_ids:

            landmarks = []

            for landmark_id in dict.fromkeys(landmark_ids):

                landmark = self.landmarks.get_landmark(
                    landmark_id
                )

                if landmark is None:
                    raise ValueError(
                        f"Unknown landmark: {landmark_id}"
                    )

                landmarks.append(landmark)

        else:

            landmarks = self.landmarks.get_all()

        nearby = self.candidates.search_nearby(
            latitude=latitude,
            longitude=longitude,
            radius_m=radius_m,
            limit=self.MAX_CANDIDATES,
        )

        shortlist = []
        evaluated_count = 0
        results = []

        composition_pair_count = 0
        prefilter_retained_count = 0
        prefilter_pruned_count = 0

        prefilter_seconds = 0.0
        composition_seconds = 0.0

        if nearby:

            representative = nearby[0].candidate

            reference_position = self._get_position(
                representative,
                body,
                datetime_value,
            )

            if reference_position.altitude_deg >= 0:

                origins = np.array([
                    self._get_origin(item.candidate)
                    for item in nearby
                ], dtype=np.float64)

                grid_azimuths = np.array([
                    self._get_grid_azimuth(
                        item.candidate,
                        reference_position,
                    )
                    for item in nearby
                ], dtype=np.float64)

                for landmark in landmarks:

                    filter_start = perf_counter()

                    valid = ~np.all(
                        (
                            origins[:, :2]
                            >= landmark.bounds_min[:2]
                        )
                        & (
                            origins[:, :2]
                            <= landmark.bounds_max[:2]
                        ),
                        axis=1,
                    )

                    composition_pair_count += int(
                        np.count_nonzero(valid)
                    )

                    if search_mode == "optimized":

                        mask = conservative_composition_mask(
                            origins=origins,
                            bounds_min=landmark.bounds_min,
                            bounds_max=landmark.bounds_max,
                            celestial_azimuths_deg=grid_azimuths,
                            celestial_altitudes_deg=(
                                reference_position.altitude_deg
                            ),
                            angular_diameter_deg=(
                                reference_position.angular_diameter_deg
                            ),
                            min_score=0.08,
                            sigma_deg=1.5,
                        )

                        mask &= valid

                    else:

                        mask = valid

                    prefilter_retained_count += int(
                        np.count_nonzero(mask)
                    )

                    prefilter_seconds += (
                        perf_counter() - filter_start
                    )

                    composition_start = perf_counter()

                    indices = np.flatnonzero(mask)
                    geometry_key = None
                    if indices.size and search_mode == "optimized":
                        geometry_key = self._geometry_key(landmark.vertices)
                    for index in indices:

                        item = nearby[index]
                        origin = origins[index]

                        composition = self._get_composition(
                            origin,
                            landmark,
                            reference_position,
                            grid_azimuths[index],
                            geometry_key=geometry_key,
                        )

                        if composition.score < 0.08:
                            continue

                        shortlist.append((
                            composition.score,
                            item,
                            landmark,
                            origin,
                        ))

                    composition_seconds += (
                        perf_counter() - composition_start
                    )

        prefilter_pruned_count = (
            composition_pair_count
            - prefilter_retained_count
        )

        qualified_count = len(shortlist)

        shortlist.sort(
            key=lambda item: (
                -item[0],
                item[1].distance_m,
                item[1].candidate.candidate_id,
                item[2].landmark_id,
            )
        )


        weather_result = (
            self._get_weather(datetime_value)
            if shortlist
            else None
        )


        # 構図評価を通過した撮影候補地点を一意化する。
        unique_candidates = {}

        for _, item, _, _ in shortlist:

            candidate = item.candidate

            unique_candidates.setdefault(
                candidate.candidate_id,
                candidate,
            )

        # 同一時刻の天体位置を一括計算する。
        batch_positions = self._get_positions_batch(
            candidates=unique_candidates.values(),
            body=body,
            datetime_value=datetime_value,
        )

        celestial_cache = {}

        for _, item, landmark, origin in shortlist:


            candidate = item.candidate

            key = candidate.candidate_id

            if key not in celestial_cache:

                position = batch_positions[key]

                grid_azimuth = self._get_grid_azimuth(
                    candidate,
                    position,
                )

                visibility = self._get_celestial_visibility(
                    candidate,
                    origin,
                    position,
                    grid_azimuth,
                    quality,
                terrain_repository=terrain_repository,
                search_only=True,
                )

                celestial_cache[key] = (
                    position,
                    grid_azimuth,
                    visibility,
                )

            position, grid_azimuth, visibility = (
                celestial_cache[key]
            )

            evaluated_count += 1

            if (
                visibility.clear_fraction < 0.50
                or visibility.unknown_fraction > 0
            ):
                continue

            result = self._evaluate_pair(
                terrain_checked=terrain_repository is not None,
                candidate=candidate,
                landmark=landmark,
                body=body,
                position=position,
                origin=origin,
                grid_azimuth=grid_azimuth,
                celestial_visibility=visibility,
                weather_result=weather_result,
                distance_m=item.distance_m,
                quality=quality,
            )

            if result["score"]["eligible"]:

                results.append(result)

        results.sort(
            key=lambda result: (
                -result["score"]["total_score"],
                result["distance_m"],
                result["candidate"]["candidate_id"],
                result["landmark"]["landmark_id"],
            )
        )
        selected_results = rerank(results, limit)
        # Keep the documented score-descending response order after diversity selection.
        selected_results.sort(key=lambda r: (-r["score"]["total_score"], r["distance_m"], r["candidate"]["candidate_id"], r["landmark"]["landmark_id"]))

        framing_elapsed_ms = 0.0
        framing_attempted_count = 0
        framing_available_count = 0

        if include_framing:

            framing_start = perf_counter()

            for row in selected_results[:framing_limit]:

                row["framing"] = self._build_framing(
                    row=row,
                    aspect_ratio=aspect_ratio,
                    margin_ratio=margin_ratio,
                )

                framing_attempted_count += 1

                if row["framing"]["status"] == "available":

                    framing_available_count += 1

            framing_elapsed_ms = round(
                (perf_counter() - framing_start) * 1000,
                3,
            )
        return {
            "body": body.value,
            "datetime": datetime_value,
            "radius_m": radius_m,
            "candidate_count": len(nearby),
            "landmark_count": len(landmarks),
            "search_mode": search_mode,
            "composition_pair_count": (
                composition_pair_count
            ),
            "prefilter_retained_count": (
                prefilter_retained_count
            ),
            "prefilter_pruned_count": (
                prefilter_pruned_count
            ),
            "prefilter_elapsed_ms": round(
                prefilter_seconds * 1000,
                3,
            ),
            "composition_elapsed_ms": round(
                composition_seconds * 1000,
                3,
            ),
            "qualified_pair_count": qualified_count,
            "shortlist_count": len(shortlist),
            "evaluated_count": evaluated_count,
            "eligible_count": len(results),
            "result_count": len(selected_results),
            "results": selected_results,
            **(
                {
                    "framing_summary": {
                        "requested": True,
                        "limit": framing_limit,
                        "attempted_count": (
                            framing_attempted_count
                        ),
                        "available_count": (
                            framing_available_count
                        ),
                        "unavailable_count": (
                            framing_attempted_count
                            - framing_available_count
                        ),
                        "elapsed_ms": framing_elapsed_ms,
                    },
                }
                if include_framing
                else {}
            ),
            "search_truncated": (
                len(nearby) >= self.MAX_CANDIDATES
            ),
            "weather_available": weather_result is not None,
            "synthetic_model_count": (
                self.composite_engine.synthetic_count
            ),
            "elapsed_ms": round(
                (perf_counter() - start) * 1000,
                3,
            ),
            "approximate": True,
        }
    def _get_building_visibility(
        self,
        candidate,
        origin,
        position,
        grid_azimuth,
        quality,
    ):
        """建物モデルによる天体可視性を取得する。"""

        quality = SamplingQuality(quality)

        key = (
            candidate.latitude,
            candidate.longitude,
            tuple(float(value) for value in origin),
            float(grid_azimuth),
            float(position.altitude_deg),
            float(position.angular_diameter_deg),
            quality,
        )

        found, cached, generation = (
            self._celestial_visibility_cache.get_with_generation(key)
        )

        if found:
            return cached

        disk = CelestialDisk(
            azimuth_deg=grid_azimuth,
            altitude_deg=position.altitude_deg,
            angular_diameter_deg=(
                position.angular_diameter_deg
            ),
        )

        samples = sample_disk(
            disk,
            quality,
        )

        mesh_code = self.celestial.coverage.get_mesh_code(
            candidate.latitude,
            candidate.longitude,
        )

        if (
            mesh_code
            in self.celestial.coverage.available_meshes
        ):

            coverage_mask = (
                self.celestial.ray_coverage.evaluate(
                    origin,
                    samples.directions,
                )
            )

        else:

            coverage_mask = np.zeros(
                samples.sample_count,
                dtype=bool,
            )

        visibility = self.celestial_engine.evaluate_samples(
            origin=origin,
            samples=samples,
            coverage_mask=coverage_mask,
        )

        # bytesを基底とする配列に変換し、
        # キャッシュ内の判定結果の書き換えを防止する。
        immutable_statuses = np.frombuffer(
            visibility.ray_statuses.tobytes(),
            dtype=np.uint8,
        )

        visibility = replace(
            visibility,
            ray_statuses=immutable_statuses,
        )

        self._celestial_visibility_cache.put_if_generation(
            key,
            visibility,
            generation,
        )

        return visibility
    def _get_landmark_visibility(
        self,
        origin,
        landmark,
        quality,
    ):
        """ランドマークの幾何学的可視性を取得する。"""

        quality = SamplingQuality(quality)

        key = (
            tuple(float(value) for value in origin),
            landmark.landmark_id,
            quality,
        )

        found, cached, generation = (
            self._landmark_visibility_cache.get_with_generation(key)
        )

        if found:
            return cached

        visibility = self.landmark_engine.evaluate(
            origin=origin,
            landmark=landmark,
            quality=quality,
        )

        self._landmark_visibility_cache.put_if_generation(
            key,
            visibility,
            generation,
        )

        return visibility
    def clear_visibility_caches(self):
        """可視性キャッシュと統計情報を初期化する。"""

        self._bounds_cache.clear(reset_statistics=True)
        self._celestial_visibility_cache.clear(
            reset_statistics=True
        )

        self._landmark_visibility_cache.clear(
            reset_statistics=True
        )

    def visibility_cache_info(self):
        """可視性キャッシュの利用状況を取得する。"""

        return {
            "celestial": (
                self._celestial_visibility_cache.info()
            ),
            "landmark": (
                self._landmark_visibility_cache.info()
            ),
        }
