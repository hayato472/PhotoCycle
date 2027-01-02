import { useEffect, useRef, useState } from "react";
import { messages, nextMode, oncePerViewer, profiles } from "../utils/previewRecovery";
import type { Mode } from "../utils/previewRecovery";
import * as Cesium from "cesium";

import { fitFrame, loadDistrict } from "../utils/previewFrame";
import type { Frame } from "../utils/previewFrame";

import {
  createNightBuildingShader,
} from "../utils/nightBuildingRenderer";

import "cesium/Build/Cesium/Widgets/widgets.css";
import "../styles/ShootingPreview3D.css";

import type { Stop } from "../mocks/mockPlans";

import {
  TILESET_CONFIGS,
  TILESET_OPTIONS,
  SCENE_OPTIONS,
  MIB,
} from "../config/plateau";

import {
  createShootingCameraPose,
  applyShootingCamera,
  installShootingCameraControls,
  SHOOTING_CAMERA,
} from "../utils/shootingCamera";

import { getObserverHeight } from "../service/elevationApi";
import { captureScenery } from "../utils/sceneryCapture";
import { getCelestialPositions } from "../service/astronomyApi";
import { renderCelestialBodies } from "../utils/celestialRenderer";
import {
  applySkyAppearance,
  loadSkyWeather,
  skyWeatherWarning,
  markSkyReference,
} from "../utils/skyRenderer";

import {
  selectTargetCelestialBody,
  applyCelestialCamera,
} from "../utils/celestialCamera";

import type {
  CelestialPreference,
} from "../utils/celestialCamera";

type Props = {
  targetBody?: CelestialPreference;
  stop: Stop;
  shootingDateTime?: string | null;
  onCapture?: (imageUrl: string) => void;
};

export default function ShootingPreview3D(props: Props) {
  const { stop, shootingDateTime, targetBody } = props;
  return <PreviewSession key={JSON.stringify([stop.id, stop.latitude, stop.longitude,
    shootingDateTime, targetBody])} {...props} />;
}

function PreviewSession({
  stop,
  targetBody = "auto",
  shootingDateTime,
  onCapture,
}: Props) {
  const containerRef =
    useRef<HTMLDivElement | null>(null);

  const onCaptureRef = useRef(onCapture);

  const landmarkControlRef = useRef<
    ((target: "target" | "original") => void) | null
  >(null);

  const [mode, setMode] = useState<Mode>("detail");
  const [notice, setNotice] = useState("");
  const detail = mode !== "light";
  const profile = profiles[mode];
  const [districts, setDistricts] = useState("");
  const [tileWarning, setTileWarning] = useState(false);
  const [cropped, setCropped] = useState(false);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [skyWarning, setSkyWarning] = useState("");

  useEffect(() => {
    onCaptureRef.current = onCapture;
  }, [onCapture]);

  useEffect(() => {
    if (error) return;
    let cancelled = false;
    let removeContextListener: (() => void) | undefined;
    const fail = oncePerViewer((fault) => {
      if (cancelled) return;
      cancelled = true;
      const next = nextMode(mode, fault);
      if (next) {
        setLoading(true);
        setNotice(messages[fault] + (next === "balanced" ? "。描画負荷を下げて再試行" : "。軽量表示に切替"));
        setMode(next);
      } else {
        setLoading(false);
        setError(messages[fault] + "。");
      }
    });

    let viewer: Cesium.Viewer | null = null;

    let removeControls: (() => void) | undefined;
    let removeRenderError: (() => void) | undefined;
    let resizeObserver: ResizeObserver | undefined;

    let captureTimer:
      ReturnType<typeof setTimeout> | undefined;

    let captureController:
      AbortController | undefined;

    const astronomyController =
      new AbortController();

    const loadedTilesets:
      Cesium.Cesium3DTileset[] = [];

    const pose = createShootingCameraPose(stop);
    let observedDisk: Parameters<typeof fitFrame>[2];
    let automaticFrame: Frame | undefined;

    let nightBuildingShader:
      Cesium.CustomShader | undefined;
    let captureWarning = "";
    let heightWarning = "";

    function setWarning(message: string) {
      captureWarning = [
        heightWarning,
        message,
      ].filter(Boolean).join(" / ");

      if (!cancelled) {
        setSkyWarning(captureWarning);
      }
    }

    async function loadCelestialBodies() {
      if (
        !shootingDateTime ||
        cancelled ||
        !viewer ||
        viewer.isDestroyed()
      ) {
        if (!shootingDateTime) setWarning("撮影日時未指定・参考景観");
        return;
      }

      try {
        const [positions, weather] = await Promise.all([
          getCelestialPositions(
            {
              latitude: pose.latitude,
              longitude: pose.longitude,
              ellipsoid_height_m: pose.heightMeters,
            },
            shootingDateTime,
            astronomyController.signal,
          ),
          loadSkyWeather(shootingDateTime, astronomyController.signal),
        ]);

        if (
          cancelled ||
          !viewer ||
          viewer.isDestroyed()
        ) {
          return;
        }

        console.info(
          "[Astronomy] Shooting time:",
          shootingDateTime
        );

        console.info(
          "[Astronomy] Sun:",
          positions.sun
        );

        console.info(
          "[Astronomy] Moon:",
          positions.moon
        );

        // 太陽の位置と気象予報から空のグラデーションを生成。
        applySkyAppearance(viewer, positions.sun, weather);

        // 太陽高度に応じて建物の材質補正を準備
        try {
          if (mode === "detail") {
            nightBuildingShader = createNightBuildingShader(positions.sun.altitude_deg);
          }

          console.info("[Night Building]", {
            enabled: nightBuildingShader !== undefined,
            solarAltitude: positions.sun.altitude_deg,
          });
        } catch (error) {
          console.warn(
            "[Night Building] 初期化失敗",
            error
          );
        }
        setWarning(skyWeatherWarning(weather, positions.sun.altitude_deg));

        console.info(
          "[Sky] Sun altitude:",
          positions.sun.altitude_deg
        );

        // 太陽と月を描画

        renderCelestialBodies(viewer, [
          positions.sun,
          positions.moon,
        ]);

        // 撮影対象の天体を選択

        const target =
          selectTargetCelestialBody(
            positions,
            targetBody
          );

        if (target) {
          observedDisk = target;
          applyCelestialCamera(
            viewer,
            pose,
            target
          );

          console.info(
            "[CelestialCamera] Target:",
            target.body,
            "Azimuth:",
            target.azimuth_deg,
            "Altitude:",
            target.altitude_deg
          );
        } else {
          const targetLabel =
            targetBody === "sun"
              ? "太陽"
              : targetBody === "moon"
                ? "月"
                : "撮影対象の天体";

          setWarning([
            skyWeatherWarning(weather, positions.sun.altitude_deg),
            `${targetLabel}は地平線より下にあります`,
          ].filter(Boolean).join(" / "));

          console.warn(
            "[CelestialCamera] 地平線上に対象天体がありません。"
          );
        }

        viewer.scene.requestRender();

      } catch (err) {
        if (
          !cancelled &&
          !astronomyController.signal.aborted
        ) {
          setWarning("天体データ未取得・参考景観");
          console.error(
            "[Astronomy] 天体描画処理に失敗しました。",
            err
          );
        }
      }
    }

    function scheduleCapture() {
      clearTimeout(captureTimer);
      captureController?.abort();

      if (!onCaptureRef.current) return;

      captureTimer = setTimeout(async () => {
        if (
          cancelled ||
          !viewer ||
          viewer.isDestroyed() ||
          loadedTilesets.length !== TILESET_CONFIGS.length
        ) {
          return;
        }

        const controller = new AbortController();
        captureController = controller;

        try {
          const rawImage = await captureScenery(
            viewer,
            loadedTilesets,
            {
              width: mode === "detail" ? 1440 : 960,
              quality: 0.98,
              timeoutMs: 30000,
              signal: controller.signal,
            }
          );

          if (cancelled || controller.signal.aborted) return;
          const imageUrl = await markSkyReference(rawImage, captureWarning);
          if (
            !cancelled &&
            !controller.signal.aborted
          ) {
            onCaptureRef.current?.(imageUrl);
          }

        } catch (err) {
          if (
            !cancelled &&
            !controller.signal.aborted
          ) {
            console.warn(
              "[ShootingPreview3D] Capture failed",
              err
            );
          }
        }
      }, 800);
    }

    async function initialize() {
      if (!containerRef.current) return;

      setLoading(true);
      setTileWarning(false);
      setCropped(false);
      setDistricts("");
      setError("");
      setWarning("");

      try {
        viewer = new Cesium.Viewer(
          containerRef.current,
          {
            animation: false,
            timeline: false,
            baseLayerPicker: false,
            geocoder: false,
            homeButton: false,
            sceneModePicker: false,
            navigationHelpButton: false,
            fullscreenButton: false,
            infoBox: false,
            selectionIndicator: false,

            baseLayer: false,

            skyBox: false,
            skyAtmosphere: false,

            terrainProvider:
              new Cesium.EllipsoidTerrainProvider(),

            requestRenderMode: true,
            showRenderLoopErrors: false,
            useBrowserRecommendedResolution: true,
            msaaSamples: 1,

            contextOptions: {
              webgl: {
                preserveDrawingBuffer: Boolean(onCaptureRef.current),
              },
            },
          }
        );

        const canvas = viewer.scene.canvas;
        const lost = () => fail("context");
        canvas.addEventListener("webglcontextlost", lost);
        removeContextListener = () => canvas.removeEventListener("webglcontextlost", lost);

        removeRenderError =
          viewer.scene.renderError.addEventListener(
            (_scene, err) => {
              console.error(
                "[Cesium Render Error]",
                err
              );

              fail("render");
            }
          );

        // GPU負荷を一時的に軽減

        viewer.resolutionScale = profile.scale;
        viewer.scene.msaaSamples = 1;

        viewer.scene.postProcessStages.fxaa.enabled =
          false;

        viewer.scene.highDynamicRange = false;

        // 大気描画を無効化

        viewer.scene.globe.showGroundAtmosphere =
          false;

        viewer.scene.globe.enableLighting = false;

        viewer.scene.globe.baseColor =
          Cesium.Color.fromCssColorString(
            SCENE_OPTIONS.globeBaseColor
          );

        viewer.scene.backgroundColor =
          Cesium.Color.fromCssColorString(
            SCENE_OPTIONS.backgroundColor
          );

        if (viewer.scene.sun) {
          viewer.scene.sun.show = false;
        }

        if (viewer.scene.moon) {
          viewer.scene.moon.show = false;
        }

        if (shootingDateTime) {
          viewer.clock.currentTime =
            Cesium.JulianDate.fromIso8601(
              shootingDateTime
            );

          viewer.clock.shouldAnimate = false;
        }

        viewer.scene.globe.depthTestAgainstTerrain =
          true;

        viewer.scene.screenSpaceCameraController
          .enableInputs = false;

        // 撮影者の楕円体高を取得

        const observerHeight = stop.preview && Number.isFinite(stop.preview.eye)
          ? stop.preview.eye : await getObserverHeight(
            pose.latitude,
            pose.longitude,
            SHOOTING_CAMERA.eyeHeightMeters,
            astronomyController.signal,
          );

        if (
          cancelled ||
          !viewer ||
          viewer.isDestroyed()
        ) {
          return;
        }

        if (observerHeight !== null) {
          pose.heightMeters = observerHeight;
        } else {
          heightWarning = "暫定カメラ高さ";
          setWarning("");
        }

        applyShootingCamera(viewer, pose);

        // 天体の取得・描画・カメラ設定

        const skyTimeout = setTimeout(() => astronomyController.abort(), 12000);
        try {
          await loadCelestialBodies();
          if (!cancelled && astronomyController.signal.aborted) {
            setWarning("天体データ取得時間超過・参考景観");
          }
        } finally {
          clearTimeout(skyTimeout);
        }

        if (
          cancelled ||
          !viewer ||
          viewer.isDestroyed()
        ) {
          return;
        }

        const framePose = (frame: Frame) => {
          const canvas = viewer!.scene.canvas;
          const aspect = canvas.clientWidth / canvas.clientHeight;
          automaticFrame = frame;
          const {clipped, ...camera} = fitFrame(frame, aspect,
            frame === stop.preview?.full ? observedDisk : undefined);
          Object.assign(pose, camera);
          setCropped(clipped);
        };
        if (stop.preview) framePose(stop.preview.full);
        applyShootingCamera(viewer, pose);

        const results = await Promise.allSettled(
          TILESET_CONFIGS.map(async (config) => {
            const {tiles: tileset, lod} = await loadDistrict(detail, async level => {
              if (cancelled) throw new DOMException("Cancelled", "AbortError");
              let expired = false;
              let timer: ReturnType<typeof setTimeout> | undefined;
              const request = Cesium.Cesium3DTileset.fromUrl(config.urls[level], {
                ...TILESET_OPTIONS,
                maximumScreenSpaceError: level === 2 ? profile.error : 28,
                cacheBytes: (level === 2 ? profile.cache : 32) * MIB,
                maximumCacheOverflowBytes: profile.overflow * MIB,
              }).then(value => {
                if (expired || cancelled) {
                  value.destroy();
                  throw new DOMException("Cancelled", "AbortError");
                }
                return value;
              });
              try {
                return await Promise.race([request, new Promise<never>((_, reject) => {
                  timer = setTimeout(() => {
                    expired = true;
                    reject(new Error("Tileset timeout"));
                  }, 12000);
                })]);
              } finally { clearTimeout(timer); }
            });

            if (
              cancelled ||
              !viewer ||
              viewer.isDestroyed()
            ) {
              tileset.destroy();
              return;
            }



            // 建物のみに夜間補正を適用
            if (nightBuildingShader) {
              tileset.customShader =
                nightBuildingShader;
            }

            viewer.scene.primitives.add(tileset);
            loadedTilesets.push(tileset);

            tileset.tileFailed.addEventListener(
              (event) => {
                if (!cancelled) setTileWarning(true);
                console.warn(
                  `[PLATEAU] ${config.name}`,
                  event
                );
              }
            );
            return lod;
          })
        );

        if (cancelled || !viewer || viewer.isDestroyed()) return;
        setDistricts(results.map((r,i) => TILESET_CONFIGS[i].name.slice(3) +
          (r.status === "fulfilled" && r.value ? " LOD" + r.value : " 欠落")).join(" / "));

        if (loadedTilesets.length === 0) {
          console.warn("[PLATEAU] No districts loaded", results);
          fail("data");
          return;
        }

        if (
          results.some(
            (result) =>
              result.status === "rejected"
          )
        ) {
          console.warn(
            "[PLATEAU] 一部区域の読み込みに失敗しました。"
          );
        }

        // 天体を基準としたカメラ位置を維持

        applyShootingCamera(viewer, pose);

        const originalPose = { ...pose };

        landmarkControlRef.current = (target) => {
          if (
            cancelled ||
            !viewer ||
            viewer.isDestroyed()
          ) {
            return;
          }

          if (target === "target") {
            if (!stop.preview) return;
            framePose(stop.preview.target);
            applyShootingCamera(viewer, pose);
          } else {
            Object.assign(pose, originalPose);
            if (stop.preview) framePose(stop.preview.full);
            applyShootingCamera(viewer, pose);
          }

          viewer.scene.requestRender();
          scheduleCapture();
        };

        // ピンチ・ドラッグ・ホイール操作

        removeControls =
          installShootingCameraControls(
            viewer,
            pose,
            () => {
              automaticFrame = undefined;
              setCropped(false);
              scheduleCapture();
            }
          );

        resizeObserver = new ResizeObserver(() => {
          if (
            !cancelled &&
            viewer &&
            !viewer.isDestroyed()
          ) {
            viewer.resize();
            if (automaticFrame) framePose(automaticFrame);
            applyShootingCamera(viewer, pose);
          }
        });

        resizeObserver.observe(
          containerRef.current
        );

        viewer.scene.requestRender();

        setLoading(false);

      } catch (err) {
        fail("setup");
        console.error(
          "[ShootingPreview3D]",
          err
        );
      }
    }

    // Let the previous WebGL canvas retire before creating the replacement.
    const start = setTimeout(() => void initialize(), mode === "detail" ? 0 : 650);

    return () => {
      cancelled = true;

      clearTimeout(start);
      removeContextListener?.();
      astronomyController.abort();

      clearTimeout(captureTimer);

      captureController?.abort();

      resizeObserver?.disconnect();

      removeControls?.();
      landmarkControlRef.current = null;
      removeRenderError?.();

      if (viewer && !viewer.isDestroyed()) {
        viewer.destroy();
      }

      if (
        nightBuildingShader &&
        !nightBuildingShader.isDestroyed()
      ) {
        nightBuildingShader.destroy();
      }

      nightBuildingShader = undefined;

      viewer = null;
    };
  }, [
    mode, profile, error, detail,
    stop.preview,
    stop.id,
    stop.latitude,
    stop.longitude,
    stop.composition,
    shootingDateTime,
    targetBody,
  ]);

  return (
    <section className="shooting-preview-3d">

      <div
        key={mode + error}
        className="shooting-preview-3d-canvas"
        ref={containerRef}
      />

      {!loading && !error && (
        <div className="landmark-camera-controls">
          <button type="button" onClick={() => {
            setLoading(true);
            setNotice("");
            setMode(detail ? "light" : "detail");
          }}>
            {detail ? "軽量に切替" : "詳細に切替"}
          </button>
          {!error && stop.preview && <>

          <button
            type="button"
            onClick={() =>
              landmarkControlRef.current?.("target")
            }
          >
            対象を拡大
          </button>

          <button
            type="button"
            aria-label="元の構図に戻す"
            onClick={() =>
              landmarkControlRef.current?.("original")
            }
          >
            ↺
          </button>
          </>}

        </div>
      )}

      {!loading && !error && (
        <div
          className="shooting-viewfinder"
          aria-hidden="true"
        >
          <div className="shooting-grid-v first" />
          <div className="shooting-grid-v second" />
          <div className="shooting-grid-h first" />
          <div className="shooting-grid-h second" />
        </div>
      )}

      {!loading && !error && (
        <div
          role="status"
          style={{
            position: "absolute",
            bottom: 14,
            left: 10,
            padding: "4px 8px",
            color: "#fff",
            background: "rgba(0,0,0,0.65)",
            borderRadius: 4,
            fontSize: 11,
            pointerEvents: "none",
            zIndex: 2,
          }}
        >
          {districts}（配信レイヤー）<br/>
          {notice && <>{notice}<br/></>}
          {[!stop.preview && "構図情報なし", cropped && "24mmでも構図の一部が画角外になる可能性があります",
            tileWarning && "一部欠落・画質を切り替えてください", skyWarning].filter(Boolean).join(" / ")}
        </div>
      )}

      {loading && (
        <div className="shooting-preview-overlay">
          <div className="shooting-preview-spinner" />
          <strong>
            {notice || "3D都市モデルを読み込んでいます"}
          </strong>
        </div>
      )}

      {error && (
        <div className="shooting-preview-error">
          <p role="alert">{error}</p>
          <div style={{display:"flex",gap:12}}>
            {(["light", "detail"] as const).map(choice =>
              <button key={choice} type="button" style={{padding:10, border:"1px solid", borderRadius:8}}
                onClick={() => {
                  setLoading(true);
                  setError("");
                  setNotice("");
                  setMode(choice);
                }}>{choice === "light" ? "軽量で再試行" : "詳細で再試行"}</button>)}
          </div>
        </div>
      )}

    </section>
  );
}
