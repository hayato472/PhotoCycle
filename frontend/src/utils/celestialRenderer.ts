import * as Cesium from "cesium";

import type {
  AstronomyPosition,
} from "../service/astronomyApi";

const DISPLAY_DISTANCE_METERS = 100_000;

const ENTITY_PREFIX = "photocycle-celestial-";

function getCelestialCartesian(
  position: AstronomyPosition,
): Cesium.Cartesian3 {

  const observer = position.observer;

  const origin = Cesium.Cartesian3.fromDegrees(
    observer.longitude,
    observer.latitude,
    observer.ellipsoid_height_m,
  );

  const azimuth = Cesium.Math.toRadians(
    position.azimuth_deg,
  );

  const altitude = Cesium.Math.toRadians(
    position.altitude_deg,
  );

  const distance = DISPLAY_DISTANCE_METERS;

  // ENU座標系：東・北・上
  const east =
    distance * Math.cos(altitude) * Math.sin(azimuth);

  const north =
    distance * Math.cos(altitude) * Math.cos(azimuth);

  const up =
    distance * Math.sin(altitude);

  const localPosition = new Cesium.Cartesian3(
    east,
    north,
    up,
  );

  const transform =
    Cesium.Transforms.eastNorthUpToFixedFrame(origin);

  return Cesium.Matrix4.multiplyByPoint(
    transform,
    localPosition,
    new Cesium.Cartesian3(),
  );
}

function getCelestialRadius(
  position: AstronomyPosition,
): number {

  const angularRadius = Cesium.Math.toRadians(
    position.angular_diameter_deg / 2,
  );

  return (
    DISPLAY_DISTANCE_METERS *
    Math.sin(angularRadius)
  );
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
): void {

  if (viewer.isDestroyed()) return;

  const id = `${ENTITY_PREFIX}${position.body}`;

  viewer.entities.removeById(id);

  // 地平線より下の天体は表示しない
  if (
    position.altitude_deg < 0 ||
    position.above_geometric_horizon === false
  ) {
    viewer.scene.requestRender();
    return;
  }

  const center = getCelestialCartesian(position);

  const radius = getCelestialRadius(position);

  const color =
    position.body === "sun"
      ? Cesium.Color.fromCssColorString("#FFF3C4")
      : Cesium.Color.fromCssColorString("#E5E7EB");

  viewer.entities.add({
    id,

    position: center,

    ellipsoid: {
      radii: new Cesium.Cartesian3(
        radius,
        radius,
        radius,
      ),

      material: color,

      outline: false,

      shadows: Cesium.ShadowMode.DISABLED,

      slicePartitions: 64,

      stackPartitions: 64,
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

  // Cesium標準の太陽・月との二重表示を防ぐ
  if (viewer.scene.sun) {
    viewer.scene.sun.show = false;
  }

  if (viewer.scene.moon) {
    viewer.scene.moon.show = false;
  }

  for (const position of positions) {
    renderCelestialBody(viewer, position);
  }

  viewer.scene.requestRender();
}