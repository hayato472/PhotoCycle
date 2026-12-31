import * as Cesium from "cesium";
import type { AstronomyPosition } from "../service/astronomyApi";
import { getWeatherAt } from "../service/weatherApi";
import type { WeatherResponse } from "../service/weatherApi";

type RGB = readonly [number, number, number];

// 方向ごとの色を低解像度で作り、同じ空は地点切り替え時も再利用する。
const SIZE = 96;
type Cube = Record<"positiveX" | "negativeX" | "positiveY" | "negativeY" | "positiveZ" | "negativeZ", HTMLCanvasElement>;
// WebGL 再初期化後に以前の描画面（黒い画像）を再利用しない。
const skyCaches = new WeakMap<Cesium.Viewer, Map<string, Cube>>();
const CACHE_TTL_MS = 5 * 60 * 1000;
const weatherCache = new Map<
  string,
  { value: WeatherResponse; expiresAt: number }
>();

const clamp01 = (v: number) => Math.max(0, Math.min(1, v));
const mix = (a: number, b: number, t: number) => a + (b - a) * t;
const mixRGB = (a: RGB, b: RGB, t: number): RGB => [
  mix(a[0], b[0], t),
  mix(a[1], b[1], t),
  mix(a[2], b[2], t),
];

function smooth(a: number, b: number, x: number): number {
  const t = clamp01((x - a) / (b - a));
  return t * t * (3 - 2 * t);
}

export async function loadSkyWeather(
  datetime: string,
  signal?: AbortSignal,
): Promise<WeatherResponse | null> {
  if (signal?.aborted) return null;

  const cached = weatherCache.get(datetime);
  if (cached && cached.expiresAt > Date.now()) return cached.value;

  const controller = new AbortController();
  const abort = () => controller.abort();
  signal?.addEventListener("abort", abort, { once: true });
  const timer = setTimeout(abort, 8000);

  try {
    const value = await getWeatherAt(datetime, controller.signal);
    if (controller.signal.aborted) return null;
    weatherCache.delete(datetime);
    weatherCache.set(datetime, {
      value,
      expiresAt: Date.now() + (value.stale ? 60000 : CACHE_TTL_MS),
    });
    while (weatherCache.size > 100) {
      const key = weatherCache.keys().next();
      if (key.done) break;
      weatherCache.delete(key.value);
    }
    return value;
  } catch (error) {
    if (!signal?.aborted) console.warn("[Weather]", error);
    return null;
  } finally {
    clearTimeout(timer);
    signal?.removeEventListener("abort", abort);
  }
}

function finite(value: number | null | undefined): value is number {
  return typeof value === "number" && Number.isFinite(value);
}

export function skyWeatherWarning(
  weather: WeatherResponse | null,
  solarAltitude?: number,
): string {
  const warnings: string[] = ["雲の形は参考表示"];

  if (!weather || !finite(weather.weather?.cloud_cover)) {
    warnings.push("雲量予報なし");
  } else if (weather.stale) {
    warnings.push("気象予報の更新遅れ");
  }

  if (
    solarAltitude !== undefined &&
    solarAltitude < -6
  ) {
    warnings.push("夜景照明は参考表示");
  }

  return warnings.join(" / ");
}

// 太陽高度に応じた控えめな天空色。地平線と天頂を別々に設定。
const PALETTE: { altitude: number; zenith: RGB; horizon: RGB }[] = [
  { altitude: -18, zenith: [4, 9, 32], horizon: [55, 61, 102] },
  { altitude: -12, zenith: [9, 19, 58], horizon: [73, 87, 138] },
  { altitude: -6, zenith: [22, 43, 103], horizon: [208, 128, 131] },
  { altitude: 0, zenith: [43, 83, 149], horizon: [255, 183, 121] },
  { altitude: 10, zenith: [77, 137, 191], horizon: [198, 216, 230] },
  { altitude: 40, zenith: [56, 117, 181], horizon: [193, 214, 231] },
  { altitude: 90, zenith: [52, 112, 179], horizon: [190, 212, 231] },
];

function getPalette(altitude: number): { zenith: RGB; horizon: RGB } {
  const a = Math.max(-18, Math.min(90, altitude));
  for (let i = 1; i < PALETTE.length; i++) {
    const lo = PALETTE[i - 1];
    const hi = PALETTE[i];
    if (a <= hi.altitude) {
      const t = smooth(lo.altitude, hi.altitude, a);
      return {
        zenith: mixRGB(lo.zenith, hi.zenith, t),
        horizon: mixRGB(lo.horizon, hi.horizon, t),
      };
    }
  }
  return PALETTE[PALETTE.length - 1];
}

type SkyModel = {
  zenith: RGB;
  horizon: RGB;
  warm: number;
  cloud: number;
  layers: [number, number, number];
  haze: number;
  daylight: number;
  rain: number;
};

function createSkyModel(
  altitude: number,
  forecast: WeatherResponse | null,
): SkyModel {
  const { cloud_cover, visibility, precipitation } = forecast?.weather ?? {};
  const palette = getPalette(altitude);
  const cloud = finite(cloud_cover)
    ? clamp01(cloud_cover / 100)
    : 0.28; // 予報なしの中立的な参考表示（実際の雲量ではない）
  const haze = finite(visibility)
    ? 1 - clamp01(visibility / 15000)
    : 0;
  const rain = finite(precipitation)
    ? clamp01(precipitation / 3)
    : 0;
  const daylight = smooth(-15, 8, altitude);
  const twilight = Math.exp(-Math.pow((altitude + 1) / 7, 2));

  // 曇天になるほど夕焼けの彩度を落とす。
  const warm = 0.90 * twilight * Math.pow(1 - cloud, 1.3)
    * (1 - 0.65 * rain);

  const overcast = clamp01(0.92 * Math.pow(cloud, 1.2) + 0.16 * rain);
  const cloudZenith = mixRGB([16, 20, 30], [151, 159, 172], daylight);
  const cloudHorizon = mixRGB([35, 36, 48], [185, 190, 198], daylight);

  return {
    zenith: mixRGB(palette.zenith, cloudZenith, overcast),
    horizon: mixRGB(palette.horizon, cloudHorizon, overcast),
    warm,
    cloud,
    layers: [finite(forecast?.weather?.cloud_cover_low) ? clamp01(forecast.weather.cloud_cover_low / 100) : cloud, finite(forecast?.weather?.cloud_cover_mid) ? clamp01(forecast.weather.cloud_cover_mid / 100) : 0, finite(forecast?.weather?.cloud_cover_high) ? clamp01(forecast.weather.cloud_cover_high / 100) : 0],
    haze,
    daylight,
    rain,
  };
}

function sampleSky(
  model: SkyModel,
  elevationDot: number,
  sunDot: number,
): RGB {
  // 各ピクセルの世界方向から、地平線〜天頂のグラデーションを求める。
  const height = clamp01(elevationDot);
  const verticalMix = Math.pow(clamp01(height * 1.45), 0.54);
  let color = mixRGB(model.horizon, model.zenith, verticalMix);

  // 暖色は太陽側かつ地平線付近に限定する。
  const facingSun = Math.pow(Math.max(0, sunDot), 4);
  const horizonWeight = Math.exp(-height * 5.5);
  color = mixRGB(
    color,
    [255, 152, 73],
    model.warm * facingSun * horizonWeight,
  );

  const aureole = Math.pow(Math.max(0, sunDot), 80) * (1 - model.cloud);
  color = mixRGB(color, [255, 238, 192], aureole * (0.3 * model.daylight + model.warm));

  // 視程が低い時は地平線付近を淡い灰色にする。
  const hazeColor = mixRGB([28, 31, 42], [190, 194, 200], model.daylight);
  return mixRGB(color, hazeColor, model.haze * horizonWeight * 0.60);
}

// 雲の形は雲量から作る参考表現で、実際の雲の位置ではない。
const cloudTexture = (x: number, y: number, z: number, scale: number, phase: number): number => { const warp = 0.8 * Math.sin(scale * (0.35 * x - 0.55 * y + 0.4 * z) + phase); return 0.5 + 0.24 * Math.sin(scale * (x + 0.3 * y + 0.2 * z) + phase + warp) + 0.16 * Math.sin(scale * (0.4 * x - y + 0.7 * z) * 1.7 + phase * 2 - warp * 0.6) + 0.1 * Math.sin(scale * (-0.6 * x + 0.2 * y + z) * 2.5 - phase); };
const cloudMask = (coverage: number, texture: number): number => coverage <= 0 ? 0 : coverage >= 1 ? 1 : smooth(1 - coverage - 0.12, 1 - coverage + 0.12, texture);
type FaceMapper = (s: number, t: number) => RGB;

function makeFace(
  mapper: FaceMapper,
  up: Cesium.Cartesian3,
  sun: Cesium.Cartesian3,
  model: SkyModel,
): HTMLCanvasElement {
  const canvas = document.createElement("canvas");
  canvas.width = SIZE;
  canvas.height = SIZE;
  const ctx = canvas.getContext("2d", { willReadFrequently: true });
  if (!ctx) throw new Error("Sky canvas unavailable");

  const image = ctx.createImageData(SIZE, SIZE);
  for (let y = 0; y < SIZE; y++) {
    // Cesium の CubeMap は Canvas の Y 方向を反転してアップロードする。
    const t = 1 - 2 * (y + 0.5) / SIZE;
    for (let x = 0; x < SIZE; x++) {
      const s = 2 * (x + 0.5) / SIZE - 1;
      const [dx, dy, dz] = mapper(s, t);
      const inv = 1 / Math.hypot(dx, dy, dz);
      const height = (dx * up.x + dy * up.y + dz * up.z) * inv;
      const sunDot = (dx * sun.x + dy * sun.y + dz * sun.z) * inv;
      const sky = sampleSky(model, height, sunDot);
      const nx = dx * inv, ny = dy * inv, nz = dz * inv;
      const low = cloudMask(model.layers[0], cloudTexture(nx, ny, nz, 9, 0));
      const mid = cloudMask(model.layers[1], cloudTexture(nx, ny, nz, 15, 1.7));
      const high = cloudMask(model.layers[2], cloudTexture(nx, ny, nz, 23, 3.1));
      const opacity = smooth(-0.02, 0.15, height) * (1 - (1 - 0.65 * low) * (1 - 0.45 * mid) * (1 - 0.26 * high));
      const cloudColor = mixRGB([27, 33, 64], [235, 240, 247], model.daylight);
      const color = mixRGB(sky, cloudColor, opacity);
      const i = (y * SIZE + x) * 4;
      image.data[i] = Math.round(color[0]);
      image.data[i + 1] = Math.round(color[1]);
      image.data[i + 2] = Math.round(color[2]);
      image.data[i + 3] = 255;
    }
  }
  ctx.putImageData(image, 0, 0);
  return canvas;
}

export function resetSkyAppearance(viewer: Cesium.Viewer): void {
  if (viewer.isDestroyed()) return;
  if (viewer.scene.skyBox) viewer.scene.skyBox.show = false;
  if (viewer.scene.skyAtmosphere) viewer.scene.skyAtmosphere.show = false;
  viewer.scene.requestRender();
}

export function applySkyAppearance(
  viewer: Cesium.Viewer,
  sun: AstronomyPosition,
  forecast: WeatherResponse | null = null,
): void {
  if (viewer.isDestroyed()) return;
  if (!finite(sun.altitude_deg) || !finite(sun.azimuth_deg)) return;

  const scene = viewer.scene;
  const model = createSkyModel(sun.altitude_deg, forecast);
  const altitude = Cesium.Math.toRadians(sun.altitude_deg);
  const azimuth = Cesium.Math.toRadians(sun.azimuth_deg);
  const observer = sun.observer;

  // バックエンドの方位角・高度（ENU）を地球固定座標へ変換。
  const origin = Cesium.Cartesian3.fromDegrees(
    observer.longitude, observer.latitude, observer.ellipsoid_height_m,
  );
  const enu = Cesium.Transforms.eastNorthUpToFixedFrame(origin);
  const sunFixed = Cesium.Matrix4.multiplyByPointAsVector(
    enu,
    new Cesium.Cartesian3(
      Math.cos(altitude) * Math.sin(azimuth),
      Math.cos(altitude) * Math.cos(azimuth),
      Math.sin(altitude),
    ),
    new Cesium.Cartesian3(),
  );
  const upFixed = Cesium.Matrix4.multiplyByPointAsVector(
    enu, Cesium.Cartesian3.UNIT_Z, new Cesium.Cartesian3(),
  );

  // Cesium の SkyBox は TEME 座標系なので撮影時刻で逆変換する。
  const temeToFixed = Cesium.Transforms.computeTemeToPseudoFixedMatrix(
    viewer.clock.currentTime,
  );
  const fixedToTeme = Cesium.Matrix3.transpose(temeToFixed, new Cesium.Matrix3());
  const up = Cesium.Matrix3.multiplyByVector(fixedToTeme, upFixed, new Cesium.Cartesian3());
  const sunDir = Cesium.Matrix3.multiplyByVector(fixedToTeme, sunFixed, new Cesium.Cartesian3());

  if (scene.skyAtmosphere) scene.skyAtmosphere.show = false;
  scene.globe.showGroundAtmosphere = false;

  const [r, g, b] = model.horizon;
  scene.backgroundColor = Cesium.Color.fromBytes(
    Math.round(r), Math.round(g), Math.round(b), 255,
  );

  const ground = mixRGB([13, 23, 48], [93, 145, 176], model.daylight);
  scene.globe.baseColor = Cesium.Color.fromBytes(
    Math.round(ground[0]), Math.round(ground[1]), Math.round(ground[2]), 255,
  );

  // 夜景用の近似照明

  const nightWeight =
    1 - smooth(-12, 0, sun.altitude_deg);

  const naturalLightIntensity =
    mix(0.18, 2.0, model.daylight)
      * (1 - 0.45 * model.cloud * model.daylight)
      * (1 - 0.15 * model.rain);

  // 都市の街明かりを想定した補助照明。
  // 実際の窓や街灯の位置を再現するものではない。

  const nightLightIntensity =
    0.85 + model.cloud * 0.12;

  if (nightWeight <= 0.001) {

    // 昼間は既存の太陽光を使用

    scene.light = new Cesium.SunLight({
      intensity: naturalLightIntensity,
    });

  } else {

    // 夜間の補助光が建物を照らす方向
    // ENU座標系：東・北・上

    const nightDirectionLocal =
      new Cesium.Cartesian3(
        -0.45,
        0.35,
        -0.85
      );

    Cesium.Cartesian3.normalize(
      nightDirectionLocal,
      nightDirectionLocal
    );

    const nightDirection =
      Cesium.Matrix4.multiplyByPointAsVector(
        enu,
        nightDirectionLocal,
        new Cesium.Cartesian3()
      );

    Cesium.Cartesian3.normalize(
      nightDirection,
      nightDirection
    );

    // 太陽から地表に向かう光の方向

    const naturalDirection =
      Cesium.Cartesian3.negate(
        sunFixed,
        new Cesium.Cartesian3()
      );

    const lightDirection =
      Cesium.Cartesian3.lerp(
        naturalDirection,
        nightDirection,
        nightWeight,
        new Cesium.Cartesian3()
      );

    Cesium.Cartesian3.normalize(
      lightDirection,
      lightDirection
    );

    // 青みを抑えた夜間の照明色

    const lightColor = Cesium.Color.lerp(
      Cesium.Color.WHITE,
      Cesium.Color.fromBytes(
        218,
        226,
        245,
        255
      ),
      nightWeight,
      new Cesium.Color()
    );

    scene.light = new Cesium.DirectionalLight({
      direction: lightDirection,

      color: lightColor,

      intensity: mix(
        naturalLightIntensity,
        nightLightIntensity,
        nightWeight
      ),
    });
  }

  console.info("[Night Lighting]", {
    solarAltitude: sun.altitude_deg,
    nightWeight,
    intensity: scene.light.intensity,
  });

  // CPUで6面の画像を作る。独自のWebGLシェーダーは使用しない。
  const face = (mapper: FaceMapper) => makeFace(mapper, up, sunDir, model);
  try {
    const skies = skyCaches.get(viewer) ?? new Map<string, Cube>();
    skyCaches.set(viewer, skies);
    const key = [sun.datetime_utc, observer.latitude.toFixed(2), observer.longitude.toFixed(2),
      sun.altitude_deg.toFixed(1), sun.azimuth_deg.toFixed(1), model.cloud, ...model.layers, model.haze, model.rain].join("/");
    const sources = skies.get(key) ?? {
      positiveX: face((s, t) => [1, -t, -s]),
      negativeX: face((s, t) => [-1, -t, s]),
      positiveY: face((s, t) => [s, 1, t]),
      negativeY: face((s, t) => [s, -1, -t]),
      positiveZ: face((s, t) => [s, -t, 1]),
      negativeZ: face((s, t) => [-s, -t, -1]),
    };
    skies.set(key, sources);
    if (skies.size > 6) skies.delete(skies.keys().next().value!);
    if (scene.skyBox) {
      scene.skyBox.sources = sources;
      scene.skyBox.show = true;
    } else {
      scene.skyBox = new Cesium.SkyBox({ sources });
    }
  } catch (error) {
    // Canvas生成に失敗しても都市モデルは表示する。
    console.warn("[Sky] グラデーション生成失敗", error);
    resetSkyAppearance(viewer);
  }

  scene.requestRender();
}

// 気象予報が取得できない／古い場合だけ静止画に小さな注意を残す。
export async function markSkyReference(
  imageUrl: string,
  warning: string,
): Promise<string> {
  if (!warning) return imageUrl;

  const image = new Image();
  image.src = imageUrl;
  await image.decode();
  const canvas = document.createElement("canvas");
  canvas.width = image.naturalWidth;
  canvas.height = image.naturalHeight;
  const ctx = canvas.getContext("2d");
  if (!ctx) throw new Error("Reference image canvas unavailable");

  ctx.drawImage(image, 0, 0);
  const size = Math.max(15, Math.round(canvas.width * 0.022));
  ctx.font = `${size}px sans-serif`;
  const pad = size * 0.6;
  const height = size + pad * 2;
  const width = ctx.measureText(warning).width + pad * 2;
  ctx.fillStyle = "rgba(0,0,0,0.65)";
  ctx.fillRect(pad, canvas.height - height - pad, width, height);
  ctx.fillStyle = "#ffffff";
  ctx.textBaseline = "middle";
  ctx.fillText(warning, pad * 2, canvas.height - pad - height / 2);
  return canvas.toDataURL("image/webp", 0.98);
}

// 通信を待たずに使える概算値。撮影時刻の精密な天体データを取得できたら差し替える。
export function localSun(lat: number, lon: number, height: number, iso: string): AstronomyPosition {
  const time = Cesium.JulianDate.fromIso8601(iso);
  const position = Cesium.Simon1994PlanetaryPositions.computeSunPositionInEarthInertialFrame(time);
  const fixed = Cesium.Matrix3.multiplyByVector(
    Cesium.Transforms.computeTemeToPseudoFixedMatrix(time), position, new Cesium.Cartesian3(),
  );
  const origin = Cesium.Cartesian3.fromDegrees(lon, lat, height);
  const transform = Cesium.Matrix4.inverseTransformation(
    Cesium.Transforms.eastNorthUpToFixedFrame(origin), new Cesium.Matrix4(),
  );
  const dir = Cesium.Matrix4.multiplyByPoint(transform, fixed, new Cesium.Cartesian3());
  const altitude = Cesium.Math.toDegrees(Math.atan2(dir.z, Math.hypot(dir.x, dir.y)));
  const distance = Cesium.Cartesian3.magnitude(dir) / 1000;
  return {
    body: "sun", observer: { latitude: lat, longitude: lon, ellipsoid_height_m: height },
    datetime_utc: iso, distance_km: distance, altitude_deg: altitude,
    azimuth_deg: (360 + Cesium.Math.toDegrees(Math.atan2(dir.x, dir.y))) % 360,
    angular_diameter_deg: 2 * Cesium.Math.toDegrees(Math.asin(695700 / distance)),
    illumination_percent: null, phase_angle_deg: null,
    refraction_applied: false, above_geometric_horizon: altitude >= 0,
  };
}

// 横浜の夕景は季節で時刻が変わる。太陽が地平線の約3度下になる時刻を探す。
export function sampleTime(date: string, mode: "day" | "dusk" | "night", lat: number, lon: number) {
  const noon = Date.parse(date + "T12:00:00+09:00");
  if (mode !== "dusk") return new Date(noon + (mode === "night" ? 9 : 0) * 3600000).toISOString();
  let start = 0, end = 540;
  while (end - start > 1) {
    const minutes = Math.floor((start + end) / 2);
    const iso = new Date(noon + minutes * 60000).toISOString();
    if (localSun(lat, lon, 40, iso).altitude_deg > -3) start = minutes;
    else end = minutes;
  }
  return new Date(noon + end * 60000).toISOString();
}
