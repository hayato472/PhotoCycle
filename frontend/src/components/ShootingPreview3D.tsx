import { useEffect, useRef, useState } from "react";
import { Crosshair, Grid3x3, Minus, Plus, RotateCcw } from "lucide-react";
import * as C from "cesium";
import "cesium/Build/Cesium/Widgets/widgets.css";
import "../styles/ShootingPreview3D.css";
import type { Stop } from "../mocks/mockPlans";
import { DETAIL_LOD, DEFAULT_LOD, TILESET_CONFIGS, TILESET_OPTIONS, PLATEAU_DATASET } from "../config/plateau";
import type { TilesetConfig } from "../config/plateau";
import { createShootingCameraPose, applyShootingCamera, installShootingCameraControls, SHOOTING_CAMERA } from "../utils/shootingCamera";
import { lookAtLandmarkTower } from "../utils/landmarkTowerCamera";
import { applyCelestialCamera, selectTargetCelestialBody, type CelestialPreference } from "../utils/celestialCamera";
import { renderCelestialBodies } from "../utils/celestialRenderer";
import { applySkyAppearance, loadSkyWeather, localSun, markSkyReference, sampleTime, skyWeatherWarning } from "../utils/skyRenderer";
import { createNightBuildingShader } from "../utils/nightBuildingRenderer";
import { captureScenery } from "../utils/sceneryCapture";
import { getObserverHeight } from "../service/elevationApi";
import { getCelestialPositions, type AstronomyPosition } from "../service/astronomyApi";

type Props = {
  stop: Stop;
  targetBody?: CelestialPreference;
  shootingDateTime?: string | null;
  previewMode?: "plan" | "day" | "dusk" | "night";
  previewDate?: string;
  onCapture?: (imageUrl: string) => void;
};

type City = {
  viewer: C.Viewer;
  tiles: Map<string, C.Cesium3DTileset>;
  shader?: C.CustomShader;
};

type Action = "in" | "out" | "reset" | "tower" | "celestial";
const label = new Intl.DateTimeFormat("ja-JP", {
  timeZone: "Asia/Tokyo", month: "numeric", day: "numeric", hour: "2-digit", minute: "2-digit",
});

// 区ごとに独立して読み込む。片方の障害で両区の表示を止めない。
function streamCity(city: City, status: (message: string) => void, fail: (message: string) => void) {
  const { viewer, tiles } = city;
  const quality = new Map<string, string>();
  const failed = new Set<string>();
  function report() {
    if (viewer.isDestroyed()) return;
    if (failed.size === TILESET_CONFIGS.length) {
      fail("建物データを取得できませんでした。通信環境をご確認ください。");
      return;
    }
    const parts = TILESET_CONFIGS.map(({ name, id }) =>
      name.replace("横浜市", "") + " " + (quality.get(id) ?? "読込中"));
    status(parts.join(" ・ "));
  }

  async function load(config: TilesetConfig, detail: boolean) {
    const { id } = config;
    const lod = detail ? DETAIL_LOD : DEFAULT_LOD;
    let replaced = false;
    function fallback() {
      if (replaced || viewer.isDestroyed()) return;
      replaced = true;
      const old = tiles.get(id);
      if (old) viewer.scene.primitives.remove(old);
      tiles.delete(id);
      if (detail) {
        quality.set(id, "軽量版を読込中");
        void load(config, false);
      } else {
        failed.add(id);
        quality.set(id, "取得不可");
      }
      report();
    }
    try {
      const tile = await C.Cesium3DTileset.fromUrl(config.urls[lod], {
        ...TILESET_OPTIONS,
        maximumScreenSpaceError: 24,
        skipLevelOfDetail: true,
        immediatelyLoadDesiredLevelOfDetail: true,
        shadows: C.ShadowMode.DISABLED,
        dynamicScreenSpaceError: true,
        dynamicScreenSpaceErrorDensity: 0.00065,
        dynamicScreenSpaceErrorFactor: 42,
        foveatedScreenSpaceError: true,
        progressiveResolutionHeightFraction: 0.25,
        preloadFlightDestinations: false,
      });
      if (viewer.isDestroyed()) { tile.destroy(); return; }
      tiles.set(id, tile);
      tile.customShader = city.shader;
      let errors = 0;
      let loaded = false;
      tile.tileLoad.addEventListener(() => {
        if (loaded || replaced || viewer.isDestroyed()) return;
        loaded = true;
        if (!errors) quality.set(id, detail ? "LOD2" : "LOD1（軽量）");
        report();
      });
      tile.tileFailed.addEventListener(() => {
        if (replaced || viewer.isDestroyed()) return;
        quality.set(id, `LOD${lod} 一部欠損`);
        report();
        if (++errors >= 2 && !loaded) queueMicrotask(fallback);
      });
      viewer.scene.primitives.add(tile);
      quality.set(id, detail ? "LOD2 読込中" : "LOD1 読込中");
      report();
      viewer.scene.requestRender();
    } catch {
      fallback();
    }
  }
  report();
  for (const config of TILESET_CONFIGS) void load(config, true);
}

export default function ShootingPreview3D({
  stop, targetBody = "auto", shootingDateTime, previewMode = "plan", previewDate, onCapture,
}: Props) {
  const container = useRef<HTMLDivElement>(null);
  const action = useRef<((name: Action) => void) | null>(null);
  const capture = useRef(onCapture);
  const runtime = useRef<City | null>(null);
  const [ready, setReady] = useState(false);
  const [error, setError] = useState("");
  const [attempt, setAttempt] = useState(0);
  const recovered = useRef(false);
  const [status, setStatus] = useState("");
  const [warning, setWarning] = useState("");
  const [celestialMessage, setCelestialMessage] = useState("");
  const [grid, setGrid] = useState(false);
  const [overhead, setOverhead] = useState<boolean | null>(null);
  const [defaultDate] = useState(() => new Date(Date.now() + 9 * 3600_000).toISOString().slice(0, 10));
  const date = previewDate ?? defaultDate;
  const planned = previewMode === "plan" && !!shootingDateTime;
  const aerial = overhead ?? (!planned && !!previewDate);
  const lift = aerial ? 35 : 0;
  const iso = planned ? shootingDateTime : sampleTime(
    date, previewMode === "plan" ? "day" : previewMode, stop.latitude, stop.longitude,
  );

  useEffect(() => { capture.current = onCapture; }, [onCapture]);

  // WebGL コンテキストとタイルキャッシュは地点・時刻を切り替えても共有。
  useEffect(() => {
    let current: City | undefined;
    let disposed = false;
    let recovery: ReturnType<typeof setTimeout> | undefined;
    function recover() {
      if (disposed || recovery !== undefined) return;
      if (recovered.current) {
        setError("3Dを描画できません。ルート地図と予定表もご利用いただけます。");
        return;
      }
      recovered.current = true;
      setReady(false);
      // 描画イベント中の破棄を避け、GPUの復旧を待って一度だけ作り直す。
      recovery = setTimeout(() => setAttempt(n => n + 1), 900);
    }
    const frame = requestAnimationFrame(() => {
      if (!container.current) return;
      try {
        const viewer = new C.Viewer(container.current, {
          animation: false, timeline: false, baseLayerPicker: false, geocoder: false,
          homeButton: false, sceneModePicker: false, navigationHelpButton: false,
          fullscreenButton: false, infoBox: false, selectionIndicator: false,
          baseLayer: false, skyBox: false, skyAtmosphere: false,
          terrainProvider: new C.EllipsoidTerrainProvider(),
          requestRenderMode: true, maximumRenderTimeChange: Infinity,
          contextOptions: { webgl: { preserveDrawingBuffer: !!capture.current } },
          showRenderLoopErrors: false,
        });
        current = { viewer, tiles: new Map(), shader: createNightBuildingShader() };
        const scene = viewer.scene;
        if (attempt > 0) viewer.resolutionScale = 0.75;
        scene.canvas.addEventListener("webglcontextlost", recover);
        scene.msaaSamples = 1;
        scene.highDynamicRange = false;
        scene.globe.showGroundAtmosphere = false;
        scene.globe.depthTestAgainstTerrain = true;
        scene.screenSpaceCameraController.enableInputs = false;
        if (scene.sun) scene.sun.show = false;
        if (scene.moon) scene.moon.show = false;
        viewer.clock.shouldAnimate = false;
        scene.renderError.addEventListener((_scene, reason) => {
          console.warn("[3D]", reason);
          recover();
        });
        runtime.current = current;
        setReady(true);
        streamCity(current, setStatus, setError);
      } catch (reason) {
        console.warn("[3D]", reason);
        setError("3Dを起動できません。WebGLに対応したブラウザーでお試しください。");
      }
    });
    return () => {
      disposed = true;
      clearTimeout(recovery);
      cancelAnimationFrame(frame);
      runtime.current = null;
      if (current && !current.viewer.isDestroyed()) {
        current.viewer.scene.canvas.removeEventListener("webglcontextlost", recover);
        current.viewer.destroy();
      }
      if (current?.shader && !current.shader.isDestroyed()) current.shader.destroy();
    };
  }, [attempt]);

  useEffect(() => {
    const city = runtime.current;
    if (!ready || !city || city.viewer.isDestroyed() || !container.current) return;
    const { viewer, tiles, shader } = city;
    const controller = new AbortController();
    const { signal } = controller;
    const pose = createShootingCameraPose(stop);
    const scoredPose = planned && !aerial && lift === 0
      && Number.isFinite(stop.cameraAzimuthDeg) && Number.isFinite(stop.cameraAltitudeDeg) && Number.isFinite(stop.cameraHeightM);
    pose.heightMeters += lift;
    let original = { ...pose };
    let touched = false;

    let celestialTarget: AstronomyPosition | null = null;
    let astronomyReady = false;

    setCelestialMessage("");
    let heightNote = "";
    let skyNote = planned ? "天体を計算中" : "参考時刻";
    let weather: Awaited<ReturnType<typeof loadSkyWeather>> = null;
    let sun = localSun(pose.latitude, pose.longitude, pose.heightMeters, iso);
    let timer: ReturnType<typeof setTimeout> | undefined;
    let captureController: AbortController | undefined;
    function notes() {
      return [heightNote, skyNote, skyWeatherWarning(weather, sun.altitude_deg)].filter(Boolean).join(" / ");
    }
    function takePhoto() {
      clearTimeout(timer);
      captureController?.abort();
      if (!capture.current) return;
      timer = setTimeout(async () => {
        if (signal.aborted || !tiles.size) return;
        const job = new AbortController();
        captureController = job;
        try {
          const image = await captureScenery(viewer, [...tiles.values()], {
            width: 1920, quality: 0.98, timeoutMs: 30000, signal: job.signal,
          });
          const marked = await markSkyReference(image, notes());
          if (!job.signal.aborted) capture.current?.(marked);
        } catch (err) {
          if (!job.signal.aborted) console.warn("[Capture]", err);
        }
      }, 800);
    }
    function illuminate(position: AstronomyPosition) {
      sun = position;
      applySkyAppearance(viewer, sun, weather);
      shader?.setUniform("u_nightStrength", C.Math.clamp((1 - sun.altitude_deg) / 9, 0, 1));
      setWarning(notes());
      viewer.scene.requestRender();
      takePhoto();
    }

    viewer.clock.currentTime = C.JulianDate.fromIso8601(iso);
    // サンプルは街並みを中心に。撮影予定には取得した天体の方向を使う。
    if (scoredPose) {
      pose.headingDegrees = stop.cameraAzimuthDeg!;
      pose.pitchDegrees = stop.cameraAltitudeDeg!;
      pose.heightMeters = stop.cameraHeightM!;
    } else lookAtLandmarkTower(viewer, pose);
    pose.focalLength = Math.min(pose.focalLength, 46);
    if (aerial) pose.pitchDegrees = Math.min(6, pose.pitchDegrees);
    applyShootingCamera(viewer, pose);
    original = { ...pose };
    illuminate(sun);
    renderCelestialBodies(viewer, [sun]);

    const resize = new ResizeObserver(() => {
      if (signal.aborted || viewer.isDestroyed()) return;
      viewer.resize();
      applyShootingCamera(viewer, pose);
    });
    resize.observe(container.current);
    const removeControls = installShootingCameraControls(viewer, pose, () => {
      touched = true;
      takePhoto();
    });
    action.current = (name) => {
      touched = true;
      if (name === "tower") lookAtLandmarkTower(viewer, pose);
      else if (name === "celestial") {
        if (!astronomyReady) {
          setCelestialMessage("天体情報が未取得です");
          return;
        }

        if (!celestialTarget) {
          setCelestialMessage("対象の天体は地平線の下です");
          return;
        }

        applyCelestialCamera(
          viewer,
          pose,
          celestialTarget
        );

        setCelestialMessage(
          (celestialTarget.body === "moon" ? "月" : "太陽")
          + " 方位 "
          + celestialTarget.azimuth_deg.toFixed(1)
          + "° / 高度 "
          + celestialTarget.altitude_deg.toFixed(1)
          + "°"
        );

        takePhoto();
        return;
      }
      else if (name === "reset") Object.assign(pose, original);
      else pose.focalLength = C.Math.clamp(
        pose.focalLength * (name === "in" ? 1.35 : 1 / 1.35),
        SHOOTING_CAMERA.minFocalLength, SHOOTING_CAMERA.maxFocalLength,
      );
      applyShootingCamera(viewer, pose);
      takePhoto();
    };

    // 標高に依存しない予報とタイル取得は並行。操作後に遅れてカメラを動かさない。
    {
      void loadSkyWeather(iso, signal).then(result => {
        if (signal.aborted || !result) return;
        weather = result;
        applySkyAppearance(viewer, sun, weather);
        setWarning(notes());
        takePhoto();
      });
    }
    async function updateObserver() {
      const height = scoredPose ? stop.cameraHeightM! : await getObserverHeight(
        pose.latitude, pose.longitude, SHOOTING_CAMERA.eyeHeightMeters, signal,
      );
      if (signal.aborted) return;
      if (height !== null) {
        pose.heightMeters = original.heightMeters = height + lift;
        applyShootingCamera(viewer, pose);
      } else heightNote = "高さは概算";
      setWarning(notes());

      try {
        const positions = await getCelestialPositions({
          latitude: pose.latitude, longitude: pose.longitude, ellipsoid_height_m: pose.heightMeters,
        }, iso, signal);
        if (signal.aborted) return;
        const target = selectTargetCelestialBody(positions, targetBody);

        celestialTarget = target;
        astronomyReady = true;

        console.info("[Celestial positions]", {
          datetime: iso,
          sun: positions.sun,
          moon: positions.moon,
          target,
        });
        skyNote = target ? "" : "対象は地平線の下です";
        illuminate(positions.sun);
        renderCelestialBodies(viewer, [positions.sun, positions.moon]);
        if (planned && target && !touched && !scoredPose) {
          applyCelestialCamera(viewer, pose, target);
          original = { ...pose };
        }
      } catch {
        if (signal.aborted) return;
        skyNote = "太陽は概算・月の情報なし";
        setWarning(notes());
      }
    }
    void updateObserver();
    return () => {
      controller.abort();
      clearTimeout(timer);
      captureController?.abort();
      resize.disconnect();
      removeControls();
      action.current = null;
    };
  }, [ready, stop, targetBody, iso, planned, lift, aerial]);

  return (
    <>
      <section className="shooting-preview-3d" aria-label={stop.name + "からの3D予想図"}>
        <div className="shooting-preview-3d-canvas" ref={container} />
        {grid && <div className="shooting-viewfinder" aria-hidden="true">
          <div className="shooting-grid-v first"/><div className="shooting-grid-v second"/>
          <div className="shooting-grid-h first"/><div className="shooting-grid-h second"/>
        </div>}
        {!ready && !error && <div className="shooting-preview-overlay" role="status">
          <div className="shooting-preview-spinner"/><strong>{attempt ? "描画負荷を下げて再試行しています…" : "3Dの街並みを準備しています…"}</strong>
        </div>}
        {error && <div className="shooting-preview-error" role="alert">
          <p>{error}</p>
          <button onClick={() => { setReady(false); setError(""); setAttempt(n => n + 1); }}>もう一度試す</button>
        </div>}
      </section>
      {ready && !error && <>
        <div className="scene-caption" role="status">
          <strong>{aerial ? "上空からの参考図" : planned ? "撮影予定" : "地上からの参考図"}　{label.format(new Date(iso))}</strong>
          <span>{status}</span>
        </div>
        <div className="scene-tools" role="group" aria-label="3Dの視点">
          <button onClick={() => setOverhead(!aerial)}>{aerial ? "地上へ" : "上空へ"}</button>
          <button aria-label="拡大" onClick={() => action.current?.("in")}><Plus size={19}/></button>
          <button aria-label="縮小" onClick={() => action.current?.("out")}><Minus size={19}/></button>
          <button onClick={() => action.current?.("tower")}><Crosshair size={17}/>タワー</button>
          <button onClick={() => action.current?.("celestial")}>天体</button>
          <button onClick={() => action.current?.("reset")}><RotateCcw size={17}/>元に戻す</button>
          <button aria-label="構図の補助線" aria-pressed={grid} onClick={() => setGrid(v => !v)}><Grid3x3 size={18}/></button>
        </div>
        {celestialMessage && (
          <p className="scene-caption" role="status">
            {celestialMessage}
          </p>
        )}
        <details className="scene-note">
          <summary>ドラッグで見回せます　操作方法と出典</summary>
          <p>2本指または＋と−で拡大・縮小できます。タワーを押すと横浜ランドマークタワーに向きます。上空は撮影位置から35m高い参考視点です。</p>
          <p>{warning}</p>
          <a href={PLATEAU_DATASET.website} target="_blank" rel="noreferrer">{PLATEAU_DATASET.attribution}（横浜市 2024年）</a>
        </details>
      </>}
    </>
  );
}
