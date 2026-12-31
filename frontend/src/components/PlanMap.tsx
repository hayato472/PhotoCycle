
import { useEffect, useRef } from "react";
import * as maplibregl from "maplibre-gl";
import workerUrl from "maplibre-gl/dist/maplibre-gl-worker.mjs?url";
import type { Plan } from "../mocks/mockPlans";
import "maplibre-gl/dist/maplibre-gl.css";
import "../styles/PlanMap.css";

maplibregl.setWorkerUrl(workerUrl);

type CurrentPosition = {
  latitude: number;
  longitude: number;
  accuracy: number;
  heading: number | null;
  speed: number | null;
};

type PlanMapProps = {
  plan: Plan;
  position?: CurrentPosition | null;
  followNavigation?: boolean;
};

const transportColors = {
  "徒歩": "#77B8C5",
  "シェアサイクル": "#ACA3C4",
  "鉄道": "#E8B66D",
};

export default function PlanMap({
  plan,
  position,
  followNavigation = false,
}: PlanMapProps) {
  const containerRef = useRef<HTMLDivElement | null>(null);

  const mapRef = useRef<maplibregl.Map | null>(null);

  const currentMarkerRef =
    useRef<maplibregl.Marker | null>(null);

  const accuracyElementRef =
    useRef<HTMLDivElement | null>(null);

  // 地図・撮影地点・ルートの初期化

  useEffect(() => {
    if (!containerRef.current) return;

    const map = new maplibregl.Map({
      container: containerRef.current,
      style: "https://basemaps.cartocdn.com/gl/dark-matter-gl-style/style.json",
      center: [139.641, 35.452],
      zoom: 13.5,
      pitch: 0,
      bearing: 0,
    });

    mapRef.current = map;

    map.addControl(
      new maplibregl.NavigationControl({
        showCompass: true,
        showZoom: true,
      }),
      "top-right"
    );

    const markers: maplibregl.Marker[] = [];

    map.on("error", (event) => {
      console.error("MapLibre error:", event.error);
    });

    map.on("load", () => {
      const bounds = new maplibregl.LngLatBounds();

      // 移動ルートの描画

      plan.legs.forEach((leg, index) => {
        const from = plan.stops.find(
          (stop) => stop.id === leg.fromStopId
        );

        const to = plan.stops.find(
          (stop) => stop.id === leg.toStopId
        );

        if (!from || !to) return;

        const sourceId = `route-source-${index}`;
        const layerId = `route-layer-${index}`;

        map.addSource(sourceId, {
          type: "geojson",
          data: {
            type: "Feature",
            properties: {
              mode: leg.mode,
            },
            geometry: {
              type: "LineString",
              coordinates: [
                [from.longitude, from.latitude],
                [to.longitude, to.latitude],
              ],
            },
          },
        });

        // ルートの外枠

        map.addLayer({
          id: `${layerId}-outline`,
          type: "line",
          source: sourceId,
          layout: {
            "line-join": "round",
            "line-cap": "round",
          },
          paint: {
            "line-color": "#10151D",
            "line-width": 8,
            "line-opacity": 0.8,
          },
        });

        // 移動手段別のルート

        map.addLayer({
          id: layerId,
          type: "line",
          source: sourceId,
          layout: {
            "line-join": "round",
            "line-cap": "round",
          },
          paint: {
            "line-color": transportColors[leg.mode],
            "line-width": 4,
            "line-opacity": 0.95,
            "line-dasharray": [2, 2],
          },
        });
      });

      const first = plan.stops.find(s => s.id === plan.routeStartStopId);
      if (plan.origin && first) {
        const origin: [number, number] = [plan.origin.longitude, plan.origin.latitude];
        bounds.extend(origin);
        map.addSource("scored-origin-leg", { type: "geojson", data: {
          type: "Feature", properties: {}, geometry: { type: "LineString", coordinates: [origin, [first.longitude, first.latitude]] },
        } });
        map.addLayer({ id: "scored-origin-leg", type: "line", source: "scored-origin-leg",
          paint: { "line-color": transportColors["徒歩"], "line-width": 4, "line-dasharray": [2, 2] } });
        const label = document.createElement("button");
        label.type = "button"; label.className = "plan-map-marker";
        label.textContent = "S"; label.setAttribute("aria-label", plan.origin.name);
        markers.push(new maplibregl.Marker({ element: label }).setLngLat(origin)
          .setPopup(new maplibregl.Popup({ offset: 20 }).setText(plan.origin.name)).addTo(map));
      }

      // 撮影地点の番号付きピン

      plan.stops.forEach((stop, index) => {
        const coordinates: [number, number] = [
          stop.longitude,
          stop.latitude,
        ];

        const markerElement =
          document.createElement("button");

        markerElement.type = "button";
        markerElement.className = "plan-map-marker";
        markerElement.textContent = String(index + 1);

        markerElement.setAttribute(
          "aria-label",
          `${index + 1}：${stop.name}`
        );

        const popupContent =
          document.createElement("div");

        popupContent.className = "plan-map-popup";

        const title = document.createElement("strong");
        title.textContent = stop.name;

        const composition =
          document.createElement("p");

        composition.textContent =
          `構図：${stop.composition}`;

        popupContent.append(title, composition);

        const popup = new maplibregl.Popup({
          offset: 20,
          closeButton: true,
        }).setDOMContent(popupContent);

        const marker = new maplibregl.Marker({
          element: markerElement,
          anchor: "center",
        })
          .setLngLat(coordinates)
          .setPopup(popup)
          .addTo(map);

        markers.push(marker);
        bounds.extend(coordinates);
      });

      // 地図の表示範囲を調整

      if (plan.stops.length > 1 || (plan.origin && first)) {
        map.fitBounds(bounds, {
          padding: 50,
          maxZoom: 16,
          duration: 800,
        });
      } else if (plan.stops.length === 1) {
        map.jumpTo({
          center: [
            plan.stops[0].longitude,
            plan.stops[0].latitude,
          ],
          zoom: 15,
        });
      }
    });

    // 地図のリソースを解放

    return () => {
      markers.forEach((marker) => marker.remove());

      currentMarkerRef.current?.remove();
      currentMarkerRef.current = null;
      accuracyElementRef.current = null;

      map.remove();
      mapRef.current = null;
    };
  }, [plan]);

  // GPS現在地マーカーの更新

  useEffect(() => {
    const map = mapRef.current;

    if (!map) return;

    if (!position) {
      currentMarkerRef.current?.remove();
      currentMarkerRef.current = null;
      accuracyElementRef.current = null;
      return;
    }

    const coordinates: [number, number] = [
      position.longitude,
      position.latitude,
    ];

    // 初回のみ現在地マーカーを生成

    if (!currentMarkerRef.current) {
      const markerElement =
        document.createElement("div");

      markerElement.className =
        "plan-map-current-position";

      markerElement.setAttribute(
        "aria-label",
        "現在地"
      );

      const accuracyElement =
        document.createElement("div");

      accuracyElement.className =
        "plan-map-position-accuracy";

      const dotElement =
        document.createElement("div");

      dotElement.className =
        "plan-map-position-dot";

      markerElement.append(
        accuracyElement,
        dotElement
      );

      accuracyElementRef.current = accuracyElement;

      currentMarkerRef.current =
        new maplibregl.Marker({
          element: markerElement,
          anchor: "center",
        })
          .setLngLat(coordinates)
          .addTo(map);
    } else {
      currentMarkerRef.current.setLngLat(
        coordinates
      );
    }

    // 現在地の位置精度を画面上の円に変換

    function updateAccuracyCircle() {
      const accuracyElement =
        accuracyElementRef.current;

      if (!accuracyElement || !position || !map) {
        return;
      }

      const metersPerPixel =
        (
          40075016.686 *
          Math.cos(
            position.latitude * Math.PI / 180
          )
        ) /
        (512 * Math.pow(2, map.getZoom()));

      const diameter =
        (position.accuracy * 2) / metersPerPixel;

      accuracyElement.style.width =
        `${diameter}px`;

      accuracyElement.style.height =
        `${diameter}px`;
    }

    updateAccuracyCircle();

    map.on("zoom", updateAccuracyCircle);

    return () => {
      map.off("zoom", updateAccuracyCircle);
    };
  }, [position, plan]);

  // ナビゲーション中の地図追従

  useEffect(() => {
    const map = mapRef.current;

    if (!map || !position || !followNavigation) {
      return;
    }

    // CameraOptionsではなく、
    // easeToの引数に直接オプションを渡す

    map.easeTo({
      center: [
        position.longitude,
        position.latitude,
      ],
      zoom: Math.max(map.getZoom(), 16),
      duration: 450,
      essential: true,

      ...(position.heading !== null
        ? {
            bearing: position.heading,
            pitch: 45,
          }
        : {}),
    });

  }, [
    position?.latitude,
    position?.longitude,
    position?.heading,
    followNavigation,
  ]);

  // 現在地へ地図を移動

  function moveToCurrentPosition() {
    if (!position || !mapRef.current) return;

    mapRef.current.flyTo({
      center: [
        position.longitude,
        position.latitude,
      ],
      zoom: 16,
      bearing:
        followNavigation && position.heading !== null
          ? position.heading
          : mapRef.current.getBearing(),
      pitch: followNavigation ? 45 : mapRef.current.getPitch(),
      duration: 800,
    });
  }

  const usedModes = [
    ...new Set([...plan.legs.map((leg) => leg.mode), ...(plan.origin ? ["徒歩" as const] : [])]),
  ];

  return (
    <div>
      <div className="plan-map-wrapper">
        <div
          ref={containerRef}
          className="plan-map-container"
          aria-label="撮影ルートの地図"
        />

        {position && (
          <button
            type="button"
            className="plan-map-location-button"
            aria-label="現在地へ移動"
            onClick={moveToCurrentPosition}
          >
            <svg
              width="22"
              height="22"
              viewBox="0 0 24 24"
              fill="none"
              stroke="currentColor"
              strokeWidth="1.8"
            >
              <circle cx="12" cy="12" r="7" />
              <circle
                cx="12"
                cy="12"
                r="2.5"
                fill="currentColor"
              />
              <path d="M12 1V5" />
              <path d="M12 19V23" />
              <path d="M1 12H5" />
              <path d="M19 12H23" />
            </svg>
          </button>
        )}
      </div>

      <div className="plan-map-legend">
        {usedModes.map((mode) => (
          <div
            className="plan-map-legend-item"
            key={mode}
          >
            <span
              className="plan-map-legend-line"
              style={{
                borderColor: transportColors[mode],
              }}
            />

            <span>{mode}</span>
          </div>
        ))}

        {position && (
          <div className="plan-map-legend-item">
            <span className="plan-map-current-legend" />
            <span>現在地</span>
          </div>
        )}
      </div>

      <p className="plan-map-route-note">
        {plan.source === "scored" ? "※ 地点間の概略ルートです。" : "※ 開発用の仮ルートです。"}
        実際の道路・鉄道路線とは異なります。
      </p>
    </div>
  );
}
