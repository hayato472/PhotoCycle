
import { useEffect, useRef, useState } from "react";

import * as Cesium from "cesium";

import "cesium/Build/Cesium/Widgets/widgets.css";
import "../styles/ShootingPreview3D.css";

import type { Stop } from "../mocks/mockPlans";

import {
  TILESET_CONFIGS,
  TILESET_OPTIONS,
  SCENE_OPTIONS,
  INITIAL_CAMERA,
  DEFAULT_LOD,
} from "../config/plateau";

type Props = {
  stop: Stop;
};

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

export default function ShootingPreview3D({
  stop,
}: Props) {
  const containerRef =
    useRef<HTMLDivElement | null>(null);

  const viewerRef =
    useRef<Cesium.Viewer | null>(null);

  const tilesetsRef =
    useRef<Cesium.Cesium3DTileset[]>([]);

  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");

  useEffect(() => {
    let cancelled = false;

    let viewer: Cesium.Viewer | null = null;

    const loadedTilesets:
      Cesium.Cesium3DTileset[] = [];

    async function initialize() {
      if (!containerRef.current) return;

      setLoading(true);
      setError("");

      try {
        // Cesium Viewer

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

            requestRenderMode:
              SCENE_OPTIONS.requestRenderMode,
          }
        );

        if (cancelled) {
          viewer.destroy();
          return;
        }

        viewerRef.current = viewer;

        // 背景・地表設定

        viewer.scene.globe.baseColor =
          Cesium.Color.fromCssColorString(
            SCENE_OPTIONS.globeBaseColor
          );

        viewer.scene.backgroundColor =
          Cesium.Color.fromCssColorString(
            SCENE_OPTIONS.backgroundColor
          );

        // 撮影地点にカメラを設定

        const heading = Cesium.Math.toRadians(
          getCameraHeading(stop.composition)
        );

        viewer.camera.setView({
          destination:
            Cesium.Cartesian3.fromDegrees(
              stop.longitude,
              stop.latitude,
              INITIAL_CAMERA.heightMeters
            ),

          orientation: {
            heading,
            pitch: Cesium.Math.toRadians(
              INITIAL_CAMERA.pitchDegrees
            ),
            roll: Cesium.Math.toRadians(
              INITIAL_CAMERA.rollDegrees
            ),
          },
        });

        // 西区・中区のLOD1を読み込む

        const results = await Promise.allSettled(
          TILESET_CONFIGS.map(async (config) => {
            const tileset =
              await Cesium.Cesium3DTileset.fromUrl(
                config.urls[DEFAULT_LOD],
                { ...TILESET_OPTIONS }
              );

            if (cancelled) {
              tileset.destroy();
              return;
            }

            loadedTilesets.push(tileset);

            viewer!.scene.primitives.add(
              tileset
            );

            // 個別タイルの読み込みエラー

            tileset.tileFailed.addEventListener(
              (event) => {
                console.error(
                  `[PLATEAU] ${config.name} tile failed`,
                  event
                );
              }
            );

            tileset.initialTilesLoaded.addEventListener(
              () => {
                console.info(
                  `[PLATEAU] ${config.name} LOD${DEFAULT_LOD}: Ready`
                );

                viewer?.scene.requestRender();
              }
            );

            console.info(
              `[PLATEAU] ${config.name} LOD${DEFAULT_LOD}: Added`
            );
          })
        );

        if (cancelled) return;

        // 読み込み結果を確認

        const failures = results
          .map((result, index) => ({
            result,
            config: TILESET_CONFIGS[index],
          }))
          .filter(
            (item) => item.result.status === "rejected"
          );

        if (failures.length > 0) {
          failures.forEach(({ result, config }) => {
            if (result.status === "rejected") {
              console.error(
                `[PLATEAU] ${config.name} initialization failed`,
                result.reason
              );
            }
          });

          if (loadedTilesets.length === 0) {
            throw new Error(
              "西区・中区のPLATEAUデータを読み込めませんでした。"
            );
          }

          setError(
            `一部の区域のみ表示されています。読み込み失敗: ${failures.map((item) => item.config.name).join("、")}`
          );
        }

        tilesetsRef.current = loadedTilesets;

        // 撮影地点のカメラを再設定

        viewer.camera.setView({
          destination:
            Cesium.Cartesian3.fromDegrees(
              stop.longitude,
              stop.latitude,
              INITIAL_CAMERA.heightMeters
            ),

          orientation: {
            heading,
            pitch: Cesium.Math.toRadians(
              INITIAL_CAMERA.pitchDegrees
            ),
            roll: Cesium.Math.toRadians(
              INITIAL_CAMERA.rollDegrees
            ),
          },
        });

        viewer.scene.requestRender();

        setLoading(false);

      } catch (err) {
        console.error(
          "[ShootingPreview3D] Initialization error",
          err
        );

        if (!cancelled) {
          setError(
            err instanceof Error
              ? err.message
              : "3D予想図を読み込めませんでした。"
          );

          setLoading(false);
        }
      }
    }

    void initialize();

    return () => {
      cancelled = true;

      // Tilesetを破棄

      for (const tileset of loadedTilesets) {
        if (
          !tileset.isDestroyed()
        ) {
          viewer?.scene.primitives.remove(
            tileset
          );

          if (!tileset.isDestroyed()) {
            tileset.destroy();
          }
        }
      }

      tilesetsRef.current = [];

      // Viewerを破棄

      if (
        viewer &&
        !viewer.isDestroyed()
      ) {
        viewer.destroy();
      }

      viewerRef.current = null;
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

      {loading && (
        <div className="shooting-preview-overlay">

          <div className="shooting-preview-spinner" />

          <strong>
            3D都市モデルを読み込んでいます
          </strong>

          <span>
            横浜市西区・中区 / PLATEAU LOD1
          </span>

        </div>
      )}

      {error && (
        <div className="shooting-preview-error">

          <strong>
            3D予想図の読み込み状況
          </strong>

          <p>{error}</p>

          <small>
            Consoleで区域ごとの読み込み結果を確認してください。
          </small>

        </div>
      )}

      <div className="shooting-preview-label">

        <span>3D CITY MODEL</span>

        <strong>{stop.name}</strong>

        <small>
          PLATEAU 2024 / YOKOHAMA
        </small>

      </div>

      <div className="shooting-preview-disclaimer">
        建築物モデルに基づく予想図
      </div>

    </section>
  );
}
