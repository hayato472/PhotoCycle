
import { useEffect, useRef, useState } from "react";

import * as Cesium from "cesium";

import "cesium/Build/Cesium/Widgets/widgets.css";

import "../styles/ShootingPreview3D.css";

import type { Stop } from "../mocks/mockPlans";

import {
  TILESET_CONFIGS,
  TILESET_OPTIONS,
  SCENE_OPTIONS,
  DEFAULT_LOD,
  INTERACTIVE_QUALITY,
} from "../config/plateau";

import {
  createShootingCameraPose,
  applyShootingCamera,
  installShootingCameraControls,
} from "../utils/shootingCamera";

import { captureScenery } from "../utils/sceneryCapture";

type Props = {
  stop: Stop;
  onCapture?: (imageUrl: string) => void;
};

export default function ShootingPreview3D({
  stop,
  onCapture,
}: Props) {
  const containerRef =
    useRef<HTMLDivElement | null>(null);

  const onCaptureRef = useRef(onCapture);

  const [loading, setLoading] = useState(true);

  const [error, setError] = useState("");

  useEffect(() => {
    onCaptureRef.current = onCapture;
  }, [onCapture]);

  useEffect(() => {
    let cancelled = false;

    let viewer: Cesium.Viewer | null = null;

    let removeControls: (() => void) | undefined;

    let resizeObserver: ResizeObserver | undefined;

    let captureTimer:
      ReturnType<typeof setTimeout> | undefined;

    let captureController:
      AbortController | undefined;

    const loadedTilesets:
      Cesium.Cesium3DTileset[] = [];

    const pose = createShootingCameraPose(stop);

    // 操作後の構図を静止画として保存

    function scheduleCapture() {
      clearTimeout(captureTimer);

      captureController?.abort();

      if (!onCaptureRef.current) {
        return;
      }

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
          const imageUrl = await captureScenery(
            viewer,
            loadedTilesets,
            {
              width: 1920,
              quality: 0.98,
              timeoutMs: 30000,
              signal: controller.signal,
            }
          );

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
      if (!containerRef.current) {
        return;
      }

      setLoading(true);
      setError("");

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

        // 高画質描画

        viewer.resolutionScale =
          INTERACTIVE_QUALITY.resolutionScale;

        viewer.scene.msaaSamples =
          INTERACTIVE_QUALITY.msaaSamples;

        viewer.scene.postProcessStages.fxaa.enabled =
          true;

        viewer.scene.globe.baseColor =
          Cesium.Color.fromCssColorString(
            SCENE_OPTIONS.globeBaseColor
          );

        viewer.scene.backgroundColor =
          Cesium.Color.fromCssColorString(
            SCENE_OPTIONS.backgroundColor
          );

        // Cesium標準の移動操作を停止

        viewer.scene.screenSpaceCameraController
          .enableInputs = false;

        // 地上目線・初期画角を設定

        applyShootingCamera(viewer, pose);

        // PLATEAU LOD2の読み込み

        const results = await Promise.allSettled(
          TILESET_CONFIGS.map(async (config) => {
            const tileset =
              await Cesium.Cesium3DTileset.fromUrl(
                config.urls[DEFAULT_LOD],
                {
                  ...TILESET_OPTIONS,

                  maximumScreenSpaceError:
                    INTERACTIVE_QUALITY
                      .maximumScreenSpaceError,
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

        // 撮影位置を再設定

        applyShootingCamera(viewer, pose);

        // ピンチ・ドラッグ・ホイール操作

        removeControls =
          installShootingCameraControls(
            viewer,
            pose,
            () => {
              scheduleCapture();
            }
          );

        // 画面サイズ変更への対応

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

      clearTimeout(captureTimer);

      captureController?.abort();

      resizeObserver?.disconnect();

      removeControls?.();

      if (viewer && !viewer.isDestroyed()) {
        viewer.destroy();
      }

      viewer = null;
    };
  }, [
    stop.id,
    stop.latitude,
    stop.longitude,
    stop.composition,
  ]);

  return (
    <section className="shooting-preview-3d">

      <div
        className="shooting-preview-3d-canvas"
        ref={containerRef}
      />

      {/* 固定ファインダー・三分割線 */}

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
