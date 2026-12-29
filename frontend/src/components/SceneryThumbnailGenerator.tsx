import { useEffect, useRef } from "react";
import * as Cesium from "cesium";

import "cesium/Build/Cesium/Widgets/widgets.css";

import type { Stop } from "../mocks/mockPlans";

import {
  TILESET_CONFIGS,
  TILESET_OPTIONS,
  SCENE_OPTIONS,
  DEFAULT_LOD,
  SCENERY_QUALITY,
} from "../config/plateau";

import { getObserverHeight } from "../service/elevationApi";
import { captureScenery } from "../utils/sceneryCapture";

import {
  createShootingCameraPose,
  applyShootingCamera,
  SHOOTING_CAMERA,
} from "../utils/shootingCamera";

import {
  getCelestialPositions,
} from "../service/astronomyApi";

import type {
  AstronomyPosition,
} from "../service/astronomyApi";

import {
  renderCelestialBodies,
  removeCelestialBodies,
} from "../utils/celestialRenderer";

import {
  applySkyAppearance,
  resetSkyAppearance,
  loadSkyWeather,
  skyWeatherWarning,
  markSkyReference,
} from "../utils/skyRenderer";

import {
  selectTargetCelestialBody,
  applyCelestialCamera,
} from "../utils/celestialCamera";

import {
  getShootingDateTime,
} from "../utils/shootingDateTime";

type Props = {
  stops: Stop[];

  searchConditions?: {
    date?: string;
    time?: string;
  } | null;

  onCapture: (
    stopId: string,
    imageUrl: string
  ) => void;

  onError?: (
    stopId: string,
    message: string
  ) => void;
};

type QualityMode = "fast" | "high";

type CachedImage = {
  imageUrl: string;
  quality: QualityMode;
  expiresAt: number;
};

type CelestialPositions = {
  sun: AstronomyPosition;
  moon: AstronomyPosition;
};

const imageCache =
  new Map<string, CachedImage>();

const astronomyCache =
  new Map<string, CelestialPositions>();

const MAX_IMAGE_CACHE = 24;
const MAX_ASTRONOMY_CACHE = 100;

function getFreshImage(key: string): CachedImage | undefined {
  const cached = imageCache.get(key);
  if (cached && cached.expiresAt <= Date.now()) {
    imageCache.delete(key);
    return undefined;
  }
  return cached;
}

function setCache<K, V>(
  cache: Map<K, V>,
  key: K,
  value: V,
  limit: number,
) {
  cache.delete(key);
  cache.set(key, value);

  while (cache.size > limit) {
    const oldest = cache.keys().next();

    if (oldest.done) break;

    cache.delete(oldest.value);
  }
}

function getCacheKey(
  stop: Stop,
  shootingDateTime: string | null,
): string {
  return [
    "scenery-v6-night-lighting",
    stop.id,
    stop.latitude,
    stop.longitude,
    stop.composition,
    shootingDateTime ?? "no-date",
    DEFAULT_LOD,
    JSON.stringify(SHOOTING_CAMERA),
    JSON.stringify(SCENERY_QUALITY),
  ].join(":");
}

export default function SceneryThumbnailGenerator({
  stops,
  searchConditions,
  onCapture,
  onError,
}: Props) {
  const containerRef =
    useRef<HTMLDivElement | null>(null);

  const callbacksRef = useRef({
    onCapture,
    onError,
  });

  const date = searchConditions?.date;
  const time = searchConditions?.time;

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

    function getStopDateTime(
      stop: Stop,
    ): string | null {
      return getShootingDateTime(
        { date, time },
        stop.arrivalOffset,
      );
    }

    function getStopCacheKey(
      stop: Stop,
    ): string {
      return getCacheKey(
        stop,
        getStopDateTime(stop),
      );
    }

    async function prepareScene(
      activeViewer: Cesium.Viewer,
      stop: Stop,
    ) {
      const pose =
        createShootingCameraPose(stop);

      const observerHeight =
        await getObserverHeight(
          pose.latitude,
          pose.longitude,
          SHOOTING_CAMERA.eyeHeightMeters,
          controller.signal,
        );

      if (
        isCancelled() ||
        activeViewer.isDestroyed()
      ) {
        return;
      }

      const heightWarning =
        observerHeight === null
          ? "暫定カメラ高さ"
          : "";

      if (observerHeight !== null) {
        pose.heightMeters = observerHeight;
      }

      const shootingDateTime =
        getStopDateTime(stop);

      // 前の地点の天体を削除
      removeCelestialBodies(activeViewer);

      // 前の地点の空・照明をリセット
      resetSkyAppearance(activeViewer);
      activeViewer.scene.backgroundColor =
        Cesium.Color.fromCssColorString(
          SCENE_OPTIONS.backgroundColor,
        );

      activeViewer.scene.globe.baseColor =
        Cesium.Color.fromCssColorString(
          SCENE_OPTIONS.globeBaseColor,
        );

      activeViewer.scene.light =
        new Cesium.SunLight({
          intensity: 2,
        });

      // 撮影者視点にカメラを配置
      applyShootingCamera(
        activeViewer,
        pose,
      );

      if (!shootingDateTime) {
        activeViewer.scene.requestRender();
        return [
          heightWarning,
          "撮影日時未指定・参考景観",
        ].filter(Boolean).join(" / ");
      }

      const weatherPromise = loadSkyWeather(
        shootingDateTime,
        controller.signal,
      );

      const julianDate =
        Cesium.JulianDate.fromIso8601(
          shootingDateTime,
        );

      activeViewer.clock.currentTime =
        julianDate;

      activeViewer.clock.shouldAnimate =
        false;

      const astronomyKey = [
        pose.latitude,
        pose.longitude,
        pose.heightMeters,
        shootingDateTime,
      ].join(":");

      let positions =
        astronomyCache.get(astronomyKey);

      // fast / high で天体計算結果を共有
      if (!positions) {
        positions =
          await getCelestialPositions(
            {
              latitude: pose.latitude,
              longitude: pose.longitude,
              ellipsoid_height_m:
                pose.heightMeters,
            },
            shootingDateTime,
            controller.signal,
          );

        if (
          isCancelled() ||
          activeViewer.isDestroyed()
        ) {
          return;
        }

        setCache(
          astronomyCache,
          astronomyKey,
          positions,
          MAX_ASTRONOMY_CACHE,
        );
      }

      if (
        isCancelled() ||
        activeViewer.isDestroyed()
      ) {
        return;
      }

      const weather = await weatherPromise;
      if (isCancelled() || activeViewer.isDestroyed()) return;

      // 撮影日時と気象予報を反映した空
      applySkyAppearance(activeViewer, positions.sun, weather);

      // 太陽・月・満ち欠け
      renderCelestialBodies(
        activeViewer,
        [
          positions.sun,
          positions.moon,
        ],
      );

      // 3Dプレビューと共通のカメラ制御
      const target =
        selectTargetCelestialBody(
          positions,
          "auto",
        );

      if (target) {
        applyCelestialCamera(
          activeViewer,
          pose,
          target,
        );
      }

      activeViewer.scene.requestRender();
      return [
        heightWarning,
        skyWeatherWarning(weather, positions.sun.altitude_deg),
      ].filter(Boolean).join(" / ");
    }

    async function captureStop(
      stop: Stop,
      mode: QualityMode,
    ) {
      if (
        isCancelled() ||
        !viewer ||
        viewer.isDestroyed() ||
        !containerRef.current
      ) {
        return;
      }

      const activeViewer = viewer;

      const settings =
        SCENERY_QUALITY[mode];

      const cacheKey =
        getStopCacheKey(stop);

      const cached = getFreshImage(cacheKey);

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

        activeViewer.resolutionScale = 1;

        activeViewer.resize();

        // 3Dタイルの品質を切り替える
        for (const tileset of tilesets) {
          tileset.maximumScreenSpaceError =
            settings.maximumScreenSpaceError;
        }

        // 天体・空・撮影者視点を反映
        const warning = await prepareScene(activeViewer, stop);

        if (
          isCancelled() ||
          activeViewer.isDestroyed()
        ) {
          return;
        }

        activeViewer.scene.requestRender();

        // 静止画を取得
        const rawImage =
          await captureScenery(
            activeViewer,
            tilesets,
            {
              width: settings.width,
              quality: settings.quality,
              timeoutMs: settings.timeoutMs,
              signal: controller.signal,
            },
          );

        if (isCancelled()) return;
        const imageUrl = await markSkyReference(rawImage, warning ?? "");
        if (isCancelled()) return;

        setCache(
          imageCache,
          cacheKey,
          {
            imageUrl,
            quality: mode,
            expiresAt: Date.now() + (warning ? 120000 : 300000),
          },
          MAX_IMAGE_CACHE,
        );

        callbacksRef.current.onCapture(
          stop.id,
          imageUrl,
        );

        const elapsed =
          (performance.now() - startTime) /
          1000;

        console.info(
          `[Scenery] ${stop.name} | ${mode} | ${elapsed.toFixed(2)}s`,
        );

      } catch (error) {
        if (isCancelled()) return;

        const message =
          error instanceof Error
            ? error.message
            : "静止画の生成に失敗しました。";

        console.warn(
          `[Scenery] ${stop.name} | ${mode}`,
          message,
        );

        // 高画質化に失敗しても暫定画像を残す
        if (!getFreshImage(cacheKey)) {
          callbacksRef.current.onError?.(
            stop.id,
            message,
          );
        }
      }
    }

    async function generateThumbnails() {
      // キャッシュ済み画像を即時表示
      for (const stop of stops) {
        const cached = getFreshImage(getStopCacheKey(stop));

        if (cached) {
          callbacksRef.current.onCapture(
            stop.id,
            cached.imageUrl,
          );
        }
      }

      const needsGeneration = stops.some(
        (stop) =>
          getFreshImage(getStopCacheKey(stop))?.quality !== "high",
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
          },
        );

        viewer.resolutionScale = 1;

        // WebGLの負荷を抑える
        viewer.scene.msaaSamples = 1;

        viewer.scene.highDynamicRange = false;

        viewer.scene.postProcessStages
          .fxaa.enabled = false;

        viewer.scene.globe
          .showGroundAtmosphere = false;

        viewer.scene.globe
          .enableLighting = false;

        viewer.scene.globe
          .depthTestAgainstTerrain = true;

        viewer.scene.globe.baseColor =
          Cesium.Color.fromCssColorString(
            SCENE_OPTIONS.globeBaseColor,
          );

        viewer.scene.backgroundColor =
          Cesium.Color.fromCssColorString(
            SCENE_OPTIONS.backgroundColor,
          );

        if (viewer.scene.sun) {
          viewer.scene.sun.show = false;
        }

        if (viewer.scene.moon) {
          viewer.scene.moon.show = false;
        }

        viewer.scene.screenSpaceCameraController
          .enableInputs = false;

        // 最初の撮影地点を初期位置に設定
        const firstStop = stops[0];

        if (firstStop) {
          applyShootingCamera(
            viewer,
            createShootingCameraPose(
              firstStop,
            ),
          );
        }

        // PLATEAUデータを並列読み込み
        const results =
          await Promise.allSettled(
            TILESET_CONFIGS.map(
              async (config) => {
                const tileset =
                  await Cesium.Cesium3DTileset
                    .fromUrl(
                      config.urls[DEFAULT_LOD],
                      {
                        ...TILESET_OPTIONS,

                        maximumScreenSpaceError:
                          SCENERY_QUALITY.fast
                            .maximumScreenSpaceError,
                      },
                    );

                if (
                  isCancelled() ||
                  !viewer ||
                  viewer.isDestroyed()
                ) {
                  tileset.destroy();
                  return;
                }

                viewer.scene.primitives.add(
                  tileset,
                );

                tilesets.push(tileset);

                tileset.tileFailed
                  .addEventListener(
                    (event) => {
                      console.warn(
                        `[PLATEAU] ${config.name}`,
                        event,
                      );
                    },
                  );
              },
            ),
          );

        if (isCancelled()) return;

        if (
          tilesets.length === 0 ||
          results.some(
            (result) =>
              result.status === "rejected",
          )
        ) {
          throw new Error(
            "PLATEAU都市モデルの読み込みに失敗しました。",
          );
        }

        // 第1段階：全地点の暫定画像
        console.info(
          "[Scenery] Fast generation started",
        );

        for (const stop of stops) {
          if (isCancelled()) return;

          await captureStop(
            stop,
            "fast",
          );
        }

        // 第2段階：全地点の高画質画像
        console.info(
          "[Scenery] High quality generation started",
        );

        for (const stop of stops) {
          if (isCancelled()) return;

          await captureStop(
            stop,
            "high",
          );
        }

        console.info(
          "[Scenery] Generation completed",
        );

      } catch (error) {
        if (isCancelled()) return;

        const message =
          error instanceof Error
            ? error.message
            : "3Dモデルの初期化に失敗しました。";

        for (const stop of stops) {
          if (
            !getFreshImage(getStopCacheKey(stop))
          ) {
            callbacksRef.current.onError?.(
              stop.id,
              message,
            );
          }
        }

        console.error(
          "[Scenery]",
          error,
        );

      } finally {
        releaseViewer();
      }
    }

    void generateThumbnails();

    return () => {
      controller.abort();
      releaseViewer();
    };
  }, [stops, date, time]);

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
