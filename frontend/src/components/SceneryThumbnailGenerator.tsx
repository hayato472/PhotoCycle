
import { useEffect, useRef } from "react";
import * as Cesium from "cesium";

import "cesium/Build/Cesium/Widgets/widgets.css";

import type { Stop } from "../mocks/mockPlans";

import {
  TILESET_CONFIGS,
  TILESET_OPTIONS,
  SCENE_OPTIONS,
  INITIAL_CAMERA,
  DEFAULT_LOD,
  SCENERY_QUALITY,
} from "../config/plateau";

import { captureScenery } from "../utils/sceneryCapture";

type Props = {
  stops: Stop[];
  onCapture: (stopId: string, imageUrl: string) => void;
  onError?: (stopId: string, message: string) => void;
};

type QualityMode = "fast" | "high";

type CachedImage = {
  imageUrl: string;
  quality: QualityMode;
};

const imageCache = new Map<string, CachedImage>();

function getCameraHeading(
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

function getCacheKey(stop: Stop): string {
  return [
    "scenery-v2",
    stop.id,
    stop.latitude,
    stop.longitude,
    stop.composition,
    DEFAULT_LOD,
    INITIAL_CAMERA.heightMeters,
    INITIAL_CAMERA.pitchDegrees,
    INITIAL_CAMERA.rollDegrees,
    JSON.stringify(SCENERY_QUALITY),
  ].join(":");
}

export default function SceneryThumbnailGenerator({
  stops,
  onCapture,
  onError,
}: Props) {
  const containerRef =
    useRef<HTMLDivElement | null>(null);

  const callbacksRef = useRef({
    onCapture,
    onError,
  });

  useEffect(() => {
    callbacksRef.current = {
      onCapture,
      onError,
    };
  }, [onCapture, onError]);

  useEffect(() => {
    const controller = new AbortController();

    let viewer: Cesium.Viewer | null = null;

    const tilesets: Cesium.Cesium3DTileset[] = [];

    function isCancelled(): boolean {
      return controller.signal.aborted;
    }

    function releaseViewer() {
      if (viewer && !viewer.isDestroyed()) {
        viewer.destroy();
      }

      viewer = null;
    }

    async function captureStop(
      stop: Stop,
      mode: QualityMode
    ) {
      if (
        isCancelled() ||
        !viewer ||
        viewer.isDestroyed() ||
        !containerRef.current
      ) {
        return;
      }

      const settings = SCENERY_QUALITY[mode];

      const cacheKey = getCacheKey(stop);

      const cached = imageCache.get(cacheKey);

      // 高画質画像が存在する場合は再生成しない

      if (cached?.quality === "high") {
        return;
      }

      if (mode === "fast" && cached) {
        return;
      }

      const startTime = performance.now();

      try {
        // 描画解像度を切り替える

        containerRef.current.style.width =
          `${settings.width}px`;

        containerRef.current.style.height =
          `${settings.height}px`;

        viewer.resolutionScale = 1;

        viewer.resize();

        // 3Dタイルの描画品質を変更

        for (const tileset of tilesets) {
          tileset.maximumScreenSpaceError =
            settings.maximumScreenSpaceError;
        }

        // カメラ位置を設定

        viewer.camera.setView({
          destination:
            Cesium.Cartesian3.fromDegrees(
              stop.longitude,
              stop.latitude,
              INITIAL_CAMERA.heightMeters
            ),

          orientation: {
            heading: Cesium.Math.toRadians(
              getCameraHeading(stop.composition)
            ),

            pitch: Cesium.Math.toRadians(
              INITIAL_CAMERA.pitchDegrees
            ),

            roll: Cesium.Math.toRadians(
              INITIAL_CAMERA.rollDegrees
            ),
          },
        });

        viewer.scene.requestRender();

        // 静止画を取得

        const imageUrl = await captureScenery(
          viewer,
          tilesets,
          {
            width: settings.width,
            quality: settings.quality,
            timeoutMs: settings.timeoutMs,
            signal: controller.signal,
          }
        );

        if (isCancelled()) {
          return;
        }

        // キャッシュを更新

        imageCache.set(cacheKey, {
          imageUrl,
          quality: mode,
        });

        // カード画像を更新

        callbacksRef.current.onCapture(
          stop.id,
          imageUrl
        );

        const elapsed =
          (performance.now() - startTime) / 1000;

        console.info(
          `[Scenery] ${stop.name} | ${mode} | ${elapsed.toFixed(2)}s`
        );

      } catch (error) {
        if (isCancelled()) {
          return;
        }

        const message =
          error instanceof Error
            ? error.message
            : "静止画の生成に失敗しました。";

        console.warn(
          `[Scenery] ${stop.name} | ${mode}`,
          message
        );

        // 高画質化に失敗しても暫定画像は残す

        if (!imageCache.has(cacheKey)) {
          callbacksRef.current.onError?.(
            stop.id,
            message
          );
        }
      }
    }

    async function generateThumbnails() {
      // 生成済み画像を即時表示

      for (const stop of stops) {
        const cached = imageCache.get(
          getCacheKey(stop)
        );

        if (cached) {
          callbacksRef.current.onCapture(
            stop.id,
            cached.imageUrl
          );
        }
      }

      const needsGeneration = stops.some(
        (stop) =>
          imageCache.get(getCacheKey(stop))
            ?.quality !== "high"
      );

      if (
        !needsGeneration ||
        !containerRef.current ||
        isCancelled()
      ) {
        return;
      }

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

        viewer.resolutionScale = 1;

        viewer.scene.globe.baseColor =
          Cesium.Color.fromCssColorString(
            SCENE_OPTIONS.globeBaseColor
          );

        viewer.scene.backgroundColor =
          Cesium.Color.fromCssColorString(
            SCENE_OPTIONS.backgroundColor
          );

        // アンチエイリアス

        viewer.scene.postProcessStages.fxaa.enabled =
          true;

        // バックグラウンドViewerの操作を無効化

        viewer.scene.screenSpaceCameraController
          .enableInputs = false;

        // 最初の撮影地点を初期位置にする

        const firstStop = stops[0];

        if (firstStop) {
          viewer.camera.setView({
            destination:
              Cesium.Cartesian3.fromDegrees(
                firstStop.longitude,
                firstStop.latitude,
                INITIAL_CAMERA.heightMeters
              ),

            orientation: {
              heading: Cesium.Math.toRadians(
                getCameraHeading(
                  firstStop.composition
                )
              ),

              pitch: Cesium.Math.toRadians(
                INITIAL_CAMERA.pitchDegrees
              ),

              roll: Cesium.Math.toRadians(
                INITIAL_CAMERA.rollDegrees
              ),
            },
          });
        }

        // PLATEAUデータを並列読み込み

        const results = await Promise.allSettled(
          TILESET_CONFIGS.map(async (config) => {
            const tileset =
              await Cesium.Cesium3DTileset.fromUrl(
                config.urls[DEFAULT_LOD],
                {
                  ...TILESET_OPTIONS,

                  maximumScreenSpaceError:
                    SCENERY_QUALITY.fast
                      .maximumScreenSpaceError,
                }
              );

            if (
              isCancelled() ||
              !viewer ||
              viewer.isDestroyed()
            ) {
              tileset.destroy();
              return;
            }

            viewer.scene.primitives.add(tileset);

            tilesets.push(tileset);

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

        if (isCancelled()) {
          return;
        }

        if (
          tilesets.length === 0 ||
          results.some(
            (result) =>
              result.status === "rejected"
          )
        ) {
          throw new Error(
            "PLATEAU都市モデルの読み込みに失敗しました。"
          );
        }

        // 第1段階：全地点の暫定画像を生成

        console.info(
          "[Scenery] Fast generation started"
        );

        for (const stop of stops) {
          if (isCancelled()) {
            return;
          }

          await captureStop(stop, "fast");
        }

        // 第2段階：高画質画像に更新

        console.info(
          "[Scenery] High quality generation started"
        );

        for (const stop of stops) {
          if (isCancelled()) {
            return;
          }

          await captureStop(stop, "high");
        }

        console.info(
          "[Scenery] Generation completed"
        );

      } catch (error) {
        if (isCancelled()) {
          return;
        }

        const message =
          error instanceof Error
            ? error.message
            : "3Dモデルの初期化に失敗しました。";

        for (const stop of stops) {
          if (!imageCache.has(getCacheKey(stop))) {
            callbacksRef.current.onError?.(
              stop.id,
              message
            );
          }
        }

        console.error("[Scenery]", error);

      } finally {
        releaseViewer();
      }
    }

    void generateThumbnails();

    return () => {
      controller.abort();
      releaseViewer();
    };
  }, [stops]);

  return (
    <div
      ref={containerRef}
      aria-hidden="true"
      style={{
        position: "fixed",
        left: "-10000px",
        top: 0,
        width: `${SCENERY_QUALITY.fast.width}px`,
        height: `${SCENERY_QUALITY.fast.height}px`,
        pointerEvents: "none",
        overflow: "hidden",
      }}
    />
  );
}
