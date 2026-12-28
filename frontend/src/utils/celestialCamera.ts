
import * as Cesium from "cesium";

import type {
  AstronomyPosition,
  CelestialBody,
} from "../service/astronomyApi";

import {
  applyShootingCamera,
  SHOOTING_CAMERA,
} from "./shootingCamera";

import type {
  ShootingCameraPose,
} from "./shootingCamera";

export type CelestialPreference =
  | CelestialBody
  | "auto";

type CelestialPositions = {
  sun: AstronomyPosition;
  moon: AstronomyPosition;
};

function isAboveHorizon(
  position: AstronomyPosition,
): boolean {
  return (
    position.altitude_deg >= 0 &&
    position.above_geometric_horizon !== false
  );
}

export function selectTargetCelestialBody(
  positions: CelestialPositions,
  preference: CelestialPreference = "auto",
): AstronomyPosition | null {
  const { sun, moon } = positions;

  if (preference === "sun") {
    return isAboveHorizon(sun) ? sun : null;
  }

  if (preference === "moon") {
    return isAboveHorizon(moon) ? moon : null;
  }

  if (isAboveHorizon(sun)) return sun;
  if (isAboveHorizon(moon)) return moon;

  return null;
}

export function applyCelestialCamera(
  viewer: Cesium.Viewer,
  pose: ShootingCameraPose,
  target: AstronomyPosition,
): void {
  if (viewer.isDestroyed()) return;

  const altitude = target.altitude_deg;

  // 天体の方向
  pose.headingDegrees = target.azimuth_deg;

  // 地平線より下にも余裕を持たせる
  const bottomAngle = -5;

  // 天体の上にも余白を確保
  const topAngle = altitude + 5;

  const verticalFov = topAngle - bottomAngle;

  // 実際のプレビューの縦横比
  const canvas = viewer.scene.canvas;

  const aspectRatio =
    canvas.clientWidth > 0 &&
    canvas.clientHeight > 0
      ? canvas.clientWidth / canvas.clientHeight
      : 1.6;

  // 必要な垂直画角から焦点距離を逆算
  const focalLength =
    36 /
    (
      2 *
      aspectRatio *
      Math.tan(
        Cesium.Math.toRadians(verticalFov / 2)
      )
    );

  // 天体と地平線の中間にカメラを向ける
  pose.pitchDegrees = Cesium.Math.clamp(
    (topAngle + bottomAngle) / 2,
    SHOOTING_CAMERA.minPitchDegrees,
    SHOOTING_CAMERA.maxPitchDegrees,
  );

  // 月だけでなく街並みも収まる画角
  pose.focalLength = Cesium.Math.clamp(
    focalLength,
    SHOOTING_CAMERA.minFocalLength,
    target.body === "moon" ? 85 : 50,
  );

  applyShootingCamera(viewer, pose);

  viewer.scene.requestRender();

  console.info("[CelestialCamera]", {
    body: target.body,
    heading: pose.headingDegrees,
    pitch: pose.pitchDegrees,
    focalLength: pose.focalLength,
  });
}
