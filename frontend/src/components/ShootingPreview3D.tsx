
import { useEffect, useRef, useState } from "react";

import * as Cesium from "cesium";

import "cesium/Build/Cesium/Widgets/widgets.css";
import "../styles/ShootingPreview3D.css";

import type { Stop } from "../mocks/mockPlans";

type Props = {
  stop: Stop;
};

type PlateauDataset = {
  city_code?: string;
  type_en?: string;
  format?: string;
  lod?: string | number;
  composite_url?: string | null;
  url?: string;
  year?: number | string;
};

type PlateauResponse = {
  datasets?: PlateauDataset[];
};

const DATA_CATALOG_URL =
  "https://api.plateauview.mlit.go.jp/datacatalog/plateau-datasets";

const CITY_CODE = "14100";

function getCameraHeading(composition: Stop["composition"]) {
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
  const containerRef = useRef<HTMLDivElement | null>(null);

  const viewerRef = useRef<Cesium.Viewer | null>(null);

  const tilesetRef =
    useRef<Cesium.Cesium3DTileset | null>(null);

  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");

  useEffect(() => {
    let cancelled = false;

    let viewer: Cesium.Viewer | null = null;
    let loadedTileset: Cesium.Cesium3DTileset | null = null;

    async function initialize() {
      if (!containerRef.current) return;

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
            requestRenderMode: true,
            maximumRenderTimeChange: Infinity,
          }
        );

        if (cancelled) {
          viewer.destroy();
          return;
        }

        viewerRef.current = viewer;

        viewer.scene.backgroundColor =
          Cesium.Color.fromCssColorString("#101820");

        viewer.scene.globe.show = false;

        viewer.scene.screenSpaceCameraController.enableCollisionDetection =
          true;

        const heading = Cesium.Math.toRadians(
          getCameraHeading(stop.composition)
        );

        // 撮影地点付近の地上視点

        viewer.camera.setView({
          destination: Cesium.Cartesian3.fromDegrees(
            stop.longitude,
            stop.latitude,
            35
          ),
          orientation: {
            heading,
            pitch: Cesium.Math.toRadians(-8),
            roll: 0,
          },
        });

        // PLATEAUデータカタログを取得

        const response = await fetch(DATA_CATALOG_URL);

        if (!response.ok) {
          throw new Error(
            `PLATEAU APIエラー: ${response.status}`
          );
        }

        const catalog =
          (await response.json()) as PlateauResponse;

        if (cancelled) return;

        const datasets = catalog.datasets ?? [];

        // 横浜市の建築物3D Tilesを検索

        const candidates = datasets
          .filter((item) =>
            item.city_code === CITY_CODE &&
            item.type_en === "bldg" &&
            item.format === "3D Tiles" &&
            item.composite_url
          )
          .sort((a, b) => {
            const lodA = Number(a.lod ?? 0);
            const lodB = Number(b.lod ?? 0);

            return lodB - lodA;
          });

        const selectedDataset = candidates.find(
          (item) => Number(item.lod) === 2
        ) ?? candidates[0];

        if (!selectedDataset?.composite_url) {
          throw new Error(
            "横浜市の建築物3D Tilesデータが見つかりません。"
          );
        }

        // 3D Tilesを読み込む

        loadedTileset =
          await Cesium.Cesium3DTileset.fromUrl(
            selectedDataset.composite_url
          );

        if (cancelled) {
          loadedTileset.destroy();
          return;
        }

        tilesetRef.current = loadedTileset;

        viewer.scene.primitives.add(loadedTileset);

        // 撮影地点を基準にカメラを再設定

        viewer.camera.setView({
          destination: Cesium.Cartesian3.fromDegrees(
            stop.longitude,
            stop.latitude,
            35
          ),
          orientation: {
            heading,
            pitch: Cesium.Math.toRadians(-8),
            roll: 0,
          },
        });

        viewer.scene.requestRender();

        setLoading(false);
      } catch (err) {
        console.error(
          "ShootingPreview3D error:",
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

    initialize();

    return () => {
      cancelled = true;

      if (viewer && !viewer.isDestroyed()) {
        viewer.destroy();
      }

      viewerRef.current = null;
      tilesetRef.current = null;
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
            PLATEAU建築物データを取得中...
          </span>
        </div>
      )}

      {error && (
        <div className="shooting-preview-error">
          <strong>
            3D予想図を表示できません
          </strong>

          <p>{error}</p>

          <small>
            データ配信状況またはネットワークを確認してください。
          </small>
        </div>
      )}

      <div className="shooting-preview-label">
        <span>3D CITY MODEL</span>
        <strong>{stop.name}</strong>
        <small>PLATEAU / YOKOHAMA</small>
      </div>

      <div className="shooting-preview-disclaimer">
        建築物モデルに基づく予想図
      </div>

    </section>
  );
}
