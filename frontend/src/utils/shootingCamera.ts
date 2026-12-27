
import * as Cesium from "cesium";

import type { Stop } from "../mocks/mockPlans";

// カメラ設定

export const SHOOTING_CAMERA = {
  eyeHeightMeters: 1.6,

  // 横浜沿岸部の暫定的な楕円体地表高
  temporaryGroundHeightMeters: 40,

  minFocalLength: 24,
  maxFocalLength: 120,
  defaultFocalLength: 35,

  defaultPitchDegrees: 0,

  minPitchDegrees: -60,
  maxPitchDegrees: 85,

  dragSensitivity: 0.15,
  wheelSensitivity: 0.0015,
} as const;

// カメラの状態

export type ShootingCameraPose = {
  longitude: number;
  latitude: number;
  heightMeters: number;
  headingDegrees: number;
  pitchDegrees: number;
  focalLength: number;
};

// 数値の範囲を制限

function clamp(
  value: number,
  min: number,
  max: number
): number {
  return Math.min(max, Math.max(min, value));
}

// 構図に応じた暫定的な撮影方向

export function getCameraHeading(
  composition: Stop["composition"]
): number {
  switch (composition) {
    case "真上":
      return 0;

    case "間":
      return 45;

    case "背後":
      return 180;

    case "横":
      return 90;

    default:
      return 0;
  }
}

// 撮影地点の初期カメラ状態

export function createShootingCameraPose(
  stop: Stop
): ShootingCameraPose {
  return {
    longitude: stop.longitude,

    latitude: stop.latitude,

    heightMeters:
      SHOOTING_CAMERA.temporaryGroundHeightMeters +
      SHOOTING_CAMERA.eyeHeightMeters,

    headingDegrees:
      getCameraHeading(stop.composition),

    pitchDegrees:
      SHOOTING_CAMERA.defaultPitchDegrees,

    focalLength:
      SHOOTING_CAMERA.defaultFocalLength,
  };
}

// 焦点距離から水平画角を計算

export function getHorizontalFov(
  focalLength: number
): number {
  const focal = clamp(
    focalLength,
    SHOOTING_CAMERA.minFocalLength,
    SHOOTING_CAMERA.maxFocalLength
  );

  return 2 * Math.atan(36 / (2 * focal));
}

// Cesiumの画角を設定

export function applyCameraFov(
  viewer: Cesium.Viewer,
  focalLength: number
) {
  const frustum = viewer.camera.frustum;

  if (
    !(frustum instanceof Cesium.PerspectiveFrustum)
  ) {
    return;
  }

  const horizontalFov =
    getHorizontalFov(focalLength);

  const aspectRatio = frustum.aspectRatio;

  if (
    aspectRatio &&
    aspectRatio < 1
  ) {
    frustum.fov =
      2 *
      Math.atan(
        Math.tan(horizontalFov / 2) /
          aspectRatio
      );
  } else {
    frustum.fov = horizontalFov;
  }

  viewer.scene.requestRender();
}

// 撮影位置・方向・画角を反映

export function applyShootingCamera(
  viewer: Cesium.Viewer,
  pose: ShootingCameraPose
) {
  if (viewer.isDestroyed()) {
    return;
  }

  viewer.camera.setView({
    destination:
      Cesium.Cartesian3.fromDegrees(
        pose.longitude,
        pose.latitude,
        pose.heightMeters
      ),

    orientation: {
      heading: Cesium.Math.toRadians(
        pose.headingDegrees
      ),

      pitch: Cesium.Math.toRadians(
        pose.pitchDegrees
      ),

      roll: 0,
    },
  });

  applyCameraFov(
    viewer,
    pose.focalLength
  );

  viewer.scene.requestRender();
}

// ピンチ・ドラッグ・ホイール操作

export function installShootingCameraControls(
  viewer: Cesium.Viewer,
  pose: ShootingCameraPose,
  onChange?: (pose: ShootingCameraPose) => void
): () => void {
  const canvas = viewer.scene.canvas;

  const cameraController =
    viewer.scene.screenSpaceCameraController;

  const previousEnableInputs =
    cameraController.enableInputs;

  // Cesium標準のカメラ移動を無効化

  cameraController.enableInputs = false;

  const previousTouchAction =
    canvas.style.touchAction;

  canvas.style.touchAction = "none";

  const pointers = new Map<
    number,
    { x: number; y: number }
  >();

  let previousPinchDistance = 0;

  function getPinchDistance(): number {
    const points = Array.from(
      pointers.values()
    );

    if (points.length !== 2) {
      return 0;
    }

    return Math.hypot(
      points[0].x - points[1].x,
      points[0].y - points[1].y
    );
  }

  function updateCamera() {
    if (viewer.isDestroyed()) {
      return;
    }

    applyShootingCamera(
      viewer,
      pose
    );

    onChange?.({ ...pose });
  }

  function updateZoom(scale: number) {
    if (
      !Number.isFinite(scale) ||
      scale <= 0
    ) {
      return;
    }

    pose.focalLength = clamp(
      pose.focalLength * scale,
      SHOOTING_CAMERA.minFocalLength,
      SHOOTING_CAMERA.maxFocalLength
    );

    updateCamera();
  }

  function handlePointerDown(
    event: PointerEvent
  ) {
    if (
      event.pointerType === "mouse" &&
      event.button !== 0
    ) {
      return;
    }

    event.preventDefault();

    pointers.set(event.pointerId, {
      x: event.clientX,
      y: event.clientY,
    });

    canvas.setPointerCapture(
      event.pointerId
    );

    previousPinchDistance =
      getPinchDistance();
  }

  function handlePointerMove(
    event: PointerEvent
  ) {
    const previous = pointers.get(
      event.pointerId
    );

    if (!previous) {
      return;
    }

    event.preventDefault();

    const deltaX =
      event.clientX - previous.x;

    const deltaY =
      event.clientY - previous.y;

    pointers.set(event.pointerId, {
      x: event.clientX,
      y: event.clientY,
    });

    // 2本指：ピンチズーム

    if (pointers.size === 2) {
      const distance =
        getPinchDistance();

      if (
        previousPinchDistance > 0 &&
        distance > 0
      ) {
        updateZoom(
          distance /
            previousPinchDistance
        );
      }

      previousPinchDistance =
        distance;

      return;
    }

    // 1本指：撮影方向の調整

    if (pointers.size === 1) {
      const sensitivity =
        SHOOTING_CAMERA.dragSensitivity *
        (
          SHOOTING_CAMERA.defaultFocalLength /
          pose.focalLength
        );

      pose.headingDegrees =
        (
          (
            pose.headingDegrees -
            deltaX * sensitivity
          ) % 360 + 360
        ) % 360;

      pose.pitchDegrees = clamp(
        pose.pitchDegrees +
          deltaY * sensitivity,

        SHOOTING_CAMERA.minPitchDegrees,

        SHOOTING_CAMERA.maxPitchDegrees
      );

      updateCamera();
    }
  }

  function handlePointerUp(
    event: PointerEvent
  ) {
    pointers.delete(event.pointerId);

    previousPinchDistance =
      getPinchDistance();

    if (
      canvas.hasPointerCapture(
        event.pointerId
      )
    ) {
      canvas.releasePointerCapture(
        event.pointerId
      );
    }
  }

  function handleWheel(
    event: WheelEvent
  ) {
    event.preventDefault();

    const unit =
      event.deltaMode === 1
        ? 16
        : event.deltaMode === 2
          ? canvas.clientHeight
          : 1;

    const delta = clamp(
      event.deltaY * unit,
      -500,
      500
    );

    const scale = Math.exp(
      -delta *
        SHOOTING_CAMERA.wheelSensitivity
    );

    updateZoom(scale);
  }

  canvas.addEventListener(
    "pointerdown",
    handlePointerDown
  );

  canvas.addEventListener(
    "pointermove",
    handlePointerMove
  );

  canvas.addEventListener(
    "pointerup",
    handlePointerUp
  );

  canvas.addEventListener(
    "pointercancel",
    handlePointerUp
  );

  canvas.addEventListener(
    "lostpointercapture",
    handlePointerUp
  );

  canvas.addEventListener(
    "wheel",
    handleWheel,
    { passive: false }
  );

  // コンポーネント破棄時の後処理

  return () => {
    canvas.removeEventListener(
      "pointerdown",
      handlePointerDown
    );

    canvas.removeEventListener(
      "pointermove",
      handlePointerMove
    );

    canvas.removeEventListener(
      "pointerup",
      handlePointerUp
    );

    canvas.removeEventListener(
      "pointercancel",
      handlePointerUp
    );

    canvas.removeEventListener(
      "lostpointercapture",
      handlePointerUp
    );

    canvas.removeEventListener(
      "wheel",
      handleWheel
    );

    pointers.clear();

    canvas.style.touchAction =
      previousTouchAction;

    if (!viewer.isDestroyed()) {
      cameraController.enableInputs =
        previousEnableInputs;
    }
  };
}
