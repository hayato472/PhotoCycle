import { useEffect, useRef, useState } from "react";
import * as Cesium from "cesium";

import {
  lookAtLandmarkTower,
} from "../utils/landmarkTowerCamera";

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
  DEFAULT_LOD,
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

export default function ShootingPreview3D({
  stop,
  targetBody = "auto",
  shootingDateTime,
  onCapture,
}: Props) {
  const containerRef =
    useRef<HTMLDivElement | null>(null);

  const onCaptureRef = useRef(onCapture);

  const landmarkControlRef = useRef<
    ((target: "tower" | "original") => void) | null
  >(null);

  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [skyWarning, setSkyWarning] = useState("");

  useEffect(() => {
    onCaptureRef.current = onCapture;
  }, [onCapture]);

  useEffect(() => {
    let cancelled = false;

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
          nightBuildingShader =
            createNightBuildingShader(
              positions.sun.altitude_deg
            );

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
              width: 1920,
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

            contextOptions: {
              webgl: {
                preserveDrawingBuffer: true,
              },
            },
          }
        );

        // 描画エラーの監視

        removeRenderError =
          viewer.scene.renderError.addEventListener(
            (_scene, err) => {
              console.error(
                "[Cesium Render Error]",
                err
              );

              if (!cancelled) {
                setError("3D描画エラーが発生しました。");
                setLoading(false);
              }
            }
          );

        // GPU負荷を一時的に軽減

        viewer.resolutionScale = 1.0;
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

        const observerHeight =
          await getObserverHeight(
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

        await loadCelestialBodies();

        if (
          cancelled ||
          !viewer ||
          viewer.isDestroyed()
        ) {
          return;
        }

        // PLATEAU 標準LODを読み込む

        const results = await Promise.allSettled(
          TILESET_CONFIGS.map(async (config) => {
            const tileset =
              await Cesium.Cesium3DTileset.fromUrl(
                config.urls[DEFAULT_LOD],
                {
                  ...TILESET_OPTIONS,
                  maximumScreenSpaceError: 24,
                }
              );

            if (
              cancelled ||
              !viewer ||
              viewer.isDestroyed()
            ) {
              tileset.destroy();
              return;
            }

            loadedTilesets.push(tileset);

            // 建物のみに夜間補正を適用
            if (nightBuildingShader) {
              tileset.customShader =
                nightBuildingShader;
            }

            viewer.scene.primitives.add(tileset);

            tileset.tileFailed.addEventListener(
              (event) => {
                console.warn(
                  `[PLATEAU] ${config.name}`,
                  event
                );
              }
            );
          })
        );

        if (
          cancelled ||
          !viewer ||
          viewer.isDestroyed()
        ) {
          return;
        }

        if (loadedTilesets.length === 0) {
          throw new Error(
            "3D都市モデルを読み込めませんでした。"
          );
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

          if (target === "tower") {
            lookAtLandmarkTower(viewer, pose);
          } else {
            Object.assign(pose, originalPose);
            applyShootingCamera(viewer, pose);
          }

          viewer.scene.requestRender();
        };

        // ピンチ・ドラッグ・ホイール操作

        removeControls =
          installShootingCameraControls(
            viewer,
            pose,
            () => {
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
            applyShootingCamera(viewer, pose);
          }
        });

        resizeObserver.observe(
          containerRef.current
        );

        viewer.scene.requestRender();

        setLoading(false);

      } catch (err) {
        if (!cancelled) {
          setError(
            err instanceof Error
              ? err.message
              : "3D予想図の読み込みに失敗しました。"
          );

          setLoading(false);
        }

        console.error(
          "[ShootingPreview3D]",
          err
        );
      }
    }

    void initialize();

    return () => {
      cancelled = true;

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
        className="shooting-preview-3d-canvas"
        ref={containerRef}
      />

      {!loading && !error && (
        <div className="landmark-camera-controls">

          <button
            type="button"
            onClick={() =>
              landmarkControlRef.current?.("tower")
            }
          >
            ランドマーク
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

      {!loading && !error && skyWarning && (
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
          {skyWarning}
        </div>
      )}

      {loading && (
        <div className="shooting-preview-overlay">
          <div className="shooting-preview-spinner" />
          <strong>
            3D都市モデルを読み込んでいます
          </strong>
        </div>
      )}

      {error && (
        <div className="shooting-preview-error">
          <p>{error}</p>
        </div>
      )}

    </section>
  );
}
