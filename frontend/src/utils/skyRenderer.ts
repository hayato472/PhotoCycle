import * as Cesium from "cesium";

const SKY_STATES = [
  {
    altitude: -18,
    sky: "#050914",
    ground: "#111827",
    light: 0.18,
  },
  {
    altitude: -12,
    sky: "#101B35",
    ground: "#202938",
    light: 0.28,
  },
  {
    altitude: -6,
    sky: "#34466F",
    ground: "#384253",
    light: 0.45,
  },
  {
    altitude: 0,
    sky: "#D39479",
    ground: "#69616A",
    light: 0.75,
  },
  {
    altitude: 10,
    sky: "#80B6E3",
    ground: "#78838B",
    light: 1.5,
  },
  {
    altitude: 90,
    sky: "#69A9DF",
    ground: "#89939D",
    light: 2.0,
  },
];

export function applySkyAppearance(
  viewer: Cesium.Viewer,
  sunAltitude: number,
): void {
  if (viewer.isDestroyed()) return;

  if (!Number.isFinite(sunAltitude)) return;

  const altitude = Cesium.Math.clamp(
    sunAltitude,
    -18,
    90,
  );

  let lower = SKY_STATES[0];
  let upper = SKY_STATES[1];

  for (let i = 0; i < SKY_STATES.length - 1; i++) {
    if (altitude <= SKY_STATES[i + 1].altitude) {
      lower = SKY_STATES[i];
      upper = SKY_STATES[i + 1];
      break;
    }
  }

  const t =
    (altitude - lower.altitude) /
    (upper.altitude - lower.altitude);

  const skyColor = Cesium.Color.lerp(
    Cesium.Color.fromCssColorString(lower.sky),
    Cesium.Color.fromCssColorString(upper.sky),
    t,
    new Cesium.Color(),
  );

  const groundColor = Cesium.Color.lerp(
    Cesium.Color.fromCssColorString(lower.ground),
    Cesium.Color.fromCssColorString(upper.ground),
    t,
    new Cesium.Color(),
  );

  const lightIntensity = Cesium.Math.lerp(
    lower.light,
    upper.light,
    t,
  );

  const scene = viewer.scene;

  if (scene.skyBox) {
    scene.skyBox.show = false;
  }

  if (scene.skyAtmosphere) {
    scene.skyAtmosphere.show = false;
  }

  scene.backgroundColor = skyColor;

  scene.globe.showGroundAtmosphere = false;

  scene.globe.baseColor = groundColor;

  scene.light = new Cesium.SunLight({
    intensity: lightIntensity,
  });

  scene.requestRender();
}