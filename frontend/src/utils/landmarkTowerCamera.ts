import * as Cesium from "cesium";

import {
  applyShootingCamera,
  SHOOTING_CAMERA,
} from "./shootingCamera";

import type {
  ShootingCameraPose,
} from "./shootingCamera";

const LANDMARK_TOWER = {
  latitude: 35.4546,
  longitude: 139.63148,
  height: 296,
  groundElevation: 5,
};

export function lookAtLandmarkTower(
  viewer: Cesium.Viewer,
  pose: ShootingCameraPose,
): void {
  if (viewer.isDestroyed()) return;

  const origin =
    Cesium.Cartesian3.fromDegrees(
      pose.longitude,
      pose.latitude,
      pose.heightMeters
    );

  const groundHeight =
    SHOOTING_CAMERA.temporaryGroundHeightMeters
    + LANDMARK_TOWER.groundElevation;

  const ground =
    Cesium.Cartesian3.fromDegrees(
      LANDMARK_TOWER.longitude,
      LANDMARK_TOWER.latitude,
      groundHeight
    );

  const top =
    Cesium.Cartesian3.fromDegrees(
      LANDMARK_TOWER.longitude,
      LANDMARK_TOWER.latitude,
      groundHeight + LANDMARK_TOWER.height
    );

  const transform =
    Cesium.Transforms.eastNorthUpToFixedFrame(
      origin
    );

  const inverse =
    Cesium.Matrix4.inverseTransformation(
      transform,
      new Cesium.Matrix4()
    );

  const localGround =
    Cesium.Matrix4.multiplyByPoint(
      inverse,
      ground,
      new Cesium.Cartesian3()
    );

  const localTop =
    Cesium.Matrix4.multiplyByPoint(
      inverse,
      top,
      new Cesium.Cartesian3()
    );

  const distance = Math.hypot(
    localGround.x,
    localGround.y
  );

  // 方位角

  pose.headingDegrees =
    (
      Cesium.Math.toDegrees(
        Math.atan2(
          localGround.x,
          localGround.y
        )
      ) + 360
    ) % 360;

  // 建物の下端・上端の角度

  const bottomAngle = Math.atan2(
    localGround.z,
    distance
  );

  const topAngle = Math.atan2(
    localTop.z,
    Math.hypot(
      localTop.x,
      localTop.y
    )
  );

  // 建物全体の中央に向ける

  pose.pitchDegrees =
    Cesium.Math.clamp(
      Cesium.Math.toDegrees(
        (topAngle + bottomAngle) / 2
      ),
      SHOOTING_CAMERA.minPitchDegrees,
      SHOOTING_CAMERA.maxPitchDegrees
    );

  // 建物の上下に余白を追加

  const verticalFov =
    topAngle - bottomAngle
    + Cesium.Math.toRadians(8);

  const canvas = viewer.scene.canvas;

  const aspectRatio =
    canvas.clientHeight > 0
      ? canvas.clientWidth /
        canvas.clientHeight
      : 1.6;

  // 建物全体が入る焦点距離

  pose.focalLength = Cesium.Math.clamp(
    36 / (
      2 *
      aspectRatio *
      Math.tan(verticalFov / 2)
    ),
    SHOOTING_CAMERA.minFocalLength,
    120
  );

  applyShootingCamera(viewer, pose);

  console.info("[Landmark Tower Camera]", {
    distance,
    heading: pose.headingDegrees,
    pitch: pose.pitchDegrees,
    focalLength: pose.focalLength,
  });
}
