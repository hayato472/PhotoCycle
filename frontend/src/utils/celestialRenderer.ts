
import * as Cesium from "cesium";

import type {
  AstronomyPosition,
} from "../service/astronomyApi";

const DISPLAY_DISTANCE_METERS = 100_000;
const ENTITY_PREFIX = "photocycle-celestial-";
const TEXTURE_SIZE = 512;

// 方位角・高度角をENU方向ベクトルに変換
function getDirection(
  position: AstronomyPosition,
): Cesium.Cartesian3 {
  const az = Cesium.Math.toRadians(
    position.azimuth_deg,
  );

  const alt = Cesium.Math.toRadians(
    position.altitude_deg,
  );

  return new Cesium.Cartesian3(
    Math.cos(alt) * Math.sin(az),
    Math.cos(alt) * Math.cos(az),
    Math.sin(alt),
  );
}

function getCelestialCartesian(
  position: AstronomyPosition,
): Cesium.Cartesian3 {
  const observer = position.observer;

  const origin = Cesium.Cartesian3.fromDegrees(
    observer.longitude,
    observer.latitude,
    observer.ellipsoid_height_m,
  );

  const localPosition =
    Cesium.Cartesian3.multiplyByScalar(
      getDirection(position),
      DISPLAY_DISTANCE_METERS,
      new Cesium.Cartesian3(),
    );

  const transform =
    Cesium.Transforms.eastNorthUpToFixedFrame(origin);

  return Cesium.Matrix4.multiplyByPoint(
    transform,
    localPosition,
    new Cesium.Cartesian3(),
  );
}

// 実際の視直径を維持する
function getCelestialDiameter(
  position: AstronomyPosition,
): number {
  return (
    2 *
    DISPLAY_DISTANCE_METERS *
    Math.tan(
      Cesium.Math.toRadians(
        position.angular_diameter_deg / 2,
      ),
    )
  );
}

// 月から見た太陽の方向を画像座標へ変換
function getMoonLightDirection(
  moon: AstronomyPosition,
  sun?: AstronomyPosition,
): Cesium.Cartesian3 {
  const illumination = Cesium.Math.clamp(
    (moon.illumination_percent ?? 100) / 100,
    0,
    1,
  );

  const z = 2 * illumination - 1;

  const lateral = Math.sqrt(
    Math.max(0, 1 - z * z),
  );

  if (!sun) {
    const side =
      (moon.phase_angle_deg ?? 0) <= 180
        ? 1
        : -1;

    return new Cesium.Cartesian3(
      side * lateral,
      0,
      z,
    );
  }

  const moonDirection = getDirection(moon);
  const sunDirection = getDirection(sun);

  const az = Cesium.Math.toRadians(
    moon.azimuth_deg,
  );

  const right = new Cesium.Cartesian3(
    Math.cos(az),
    -Math.sin(az),
    0,
  );

  const up = Cesium.Cartesian3.cross(
    right,
    moonDirection,
    new Cesium.Cartesian3(),
  );

  Cesium.Cartesian3.normalize(up, up);

  const x = Cesium.Cartesian3.dot(
    sunDirection,
    right,
  );

  const y = Cesium.Cartesian3.dot(
    sunDirection,
    up,
  );

  const length = Math.hypot(x, y);

  if (length < 1e-8) {
    return new Cesium.Cartesian3(
      lateral,
      0,
      z,
    );
  }

  return new Cesium.Cartesian3(
    lateral * x / length,
    lateral * y / length,
    z,
  );
}

// 月の表面模様と満ち欠けを生成
function createMoonTexture(
  moon: AstronomyPosition,
  sun?: AstronomyPosition,
): HTMLCanvasElement {
  const canvas = document.createElement("canvas");

  canvas.width = TEXTURE_SIZE;
  canvas.height = TEXTURE_SIZE;

  const ctx = canvas.getContext("2d");

  if (!ctx) return canvas;

  const image = ctx.createImageData(
    TEXTURE_SIZE,
    TEXTURE_SIZE,
  );

  const light = getMoonLightDirection(
    moon,
    sun,
  );

  // 月の海を模した領域
  const maria = [
    [-0.32, 0.25, 0.26, 0.18],
    [0.20, 0.35, 0.21, 0.24],
    [-0.42, -0.12, 0.18, 0.30],
    [0.10, -0.15, 0.25, 0.17],
    [0.42, 0.05, 0.12, 0.19],
  ];

  for (let py = 0; py < TEXTURE_SIZE; py++) {
    for (let px = 0; px < TEXTURE_SIZE; px++) {
      const x =
        (px + 0.5 - TEXTURE_SIZE / 2) /
        (TEXTURE_SIZE / 2);

      const y =
        -(py + 0.5 - TEXTURE_SIZE / 2) /
        (TEXTURE_SIZE / 2);

      const r2 = x * x + y * y;

      if (r2 >= 1) continue;

      const z = Math.sqrt(1 - r2);

      const dot =
        x * light.x +
        y * light.y +
        z * light.z;

      // 太陽光が当たる側だけを照らす
      const direct = Math.max(0, dot);

      let surface = 225;

      for (const [mx, my, rx, ry] of maria) {
        const d =
          ((x - mx) / rx) ** 2 +
          ((y - my) / ry) ** 2;

        surface -= 55 * Math.exp(-2 * d);
      }

      // 再現性のある微細な表面模様
      const noise =
        Math.sin(px * 12.9898 + py * 78.233) *
        43758.5453;

      surface +=
        (noise - Math.floor(noise) - 0.5) * 16;

      const brightness =
        0.015 +
        0.985 * Math.pow(direct, 0.35);

      const value = Math.min(
        255,
        Math.max(0, surface * brightness),
      );

      const i =
        (py * TEXTURE_SIZE + px) * 4;

      image.data[i] = value;
      image.data[i + 1] = value;
      image.data[i + 2] = value * 0.97;

      // 輪郭のアンチエイリアス
      image.data[i + 3] =
        255 * Math.min(
          1,
          (1 - Math.sqrt(r2)) *
            TEXTURE_SIZE / 2,
        );
    }
  }

  ctx.putImageData(image, 0, 0);

  return canvas;
}

// 太陽の明るい円盤を生成
function createSunTexture(): HTMLCanvasElement {
  const canvas = document.createElement("canvas");

  canvas.width = TEXTURE_SIZE;
  canvas.height = TEXTURE_SIZE;

  const ctx = canvas.getContext("2d");

  if (!ctx) return canvas;

  const center = TEXTURE_SIZE / 2;

  const gradient = ctx.createRadialGradient(
    center,
    center,
    0,
    center,
    center,
    center,
  );

  gradient.addColorStop(0, "#FFFFFF");
  gradient.addColorStop(0.75, "#FFFDF0");
  gradient.addColorStop(0.97, "#FFF0B5");
  gradient.addColorStop(1, "#FFE6A0");

  ctx.fillStyle = gradient;

  ctx.beginPath();

  ctx.arc(
    center,
    center,
    center - 0.5,
    0,
    Math.PI * 2,
  );

  ctx.fill();

  return canvas;
}

export function removeCelestialBodies(
  viewer: Cesium.Viewer,
): void {
  if (viewer.isDestroyed()) return;

  viewer.entities.removeById(
    `${ENTITY_PREFIX}sun`,
  );

  viewer.entities.removeById(
    `${ENTITY_PREFIX}moon`,
  );

  viewer.scene.requestRender();
}

export function renderCelestialBody(
  viewer: Cesium.Viewer,
  position: AstronomyPosition,
  sun?: AstronomyPosition,
): void {
  if (viewer.isDestroyed()) return;

  const id =
    `${ENTITY_PREFIX}${position.body}`;

  viewer.entities.removeById(id);

  if (
    position.altitude_deg < 0 ||
    position.above_geometric_horizon === false
  ) {
    viewer.scene.requestRender();
    return;
  }

  const center =
    getCelestialCartesian(position);

  const diameter =
    getCelestialDiameter(position);

  const texture =
    position.body === "sun"
      ? createSunTexture()
      : createMoonTexture(position, sun);

  const localUp =
    Cesium.Cartesian3.fromDegrees(
      position.observer.longitude,
      position.observer.latitude,
    );

  Cesium.Cartesian3.normalize(
    localUp,
    localUp,
  );

  viewer.entities.add({
    id,

    position: center,

    billboard: {
      image: texture,

      width: diameter,
      height: diameter,

      sizeInMeters: true,

      horizontalOrigin:
        Cesium.HorizontalOrigin.CENTER,

      verticalOrigin:
        Cesium.VerticalOrigin.CENTER,

      alignedAxis: localUp,

      color: Cesium.Color.WHITE,

      // 建物による遮蔽を維持
      disableDepthTestDistance: 0,
    },
  });

  viewer.scene.requestRender();
}

export function renderCelestialBodies(
  viewer: Cesium.Viewer,
  positions: AstronomyPosition[],
): void {
  if (viewer.isDestroyed()) return;

  removeCelestialBodies(viewer);

  if (viewer.scene.sun) {
    viewer.scene.sun.show = false;
  }

  if (viewer.scene.moon) {
    viewer.scene.moon.show = false;
  }

  const sun = positions.find(
    (position) => position.body === "sun",
  );

  for (const position of positions) {
    renderCelestialBody(
      viewer,
      position,
      sun,
    );
  }

  viewer.scene.requestRender();
}
