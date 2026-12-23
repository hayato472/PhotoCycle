
import { useEffect, useRef, useState } from "react";
import mapboxgl from "mapbox-gl";
import "mapbox-gl/dist/mapbox-gl.css";
import "../styles/PlanMap.css";

export default function PlanMap() {
  const containerRef = useRef<HTMLDivElement | null>(null);
  const mapRef = useRef<mapboxgl.Map | null>(null);

  const [error, setError] = useState("");

  useEffect(() => {
    const token = import.meta.env.VITE_MAPBOX_ACCESS_TOKEN;

    if (!token) {
      setError("Mapboxのアクセストークンが設定されていません。");
      return;
    }

    if (!containerRef.current) return;

    mapboxgl.accessToken = token;

    const map = new mapboxgl.Map({
      container: containerRef.current,
      style: "mapbox://styles/mapbox/dark-v11",
      center: [139.641, 35.452],
      zoom: 13.5,
      pitch: 0,
      bearing: 0,
    });

    mapRef.current = map;

    map.addControl(
      new mapboxgl.NavigationControl({
        showCompass: true,
        showZoom: true,
      }),
      "top-right"
    );

    map.on("error", (event) => {
      console.error("Mapbox error:", event.error);
    });

    return () => {
      map.remove();
      mapRef.current = null;
    };
  }, []);

  return (
    <div className="plan-map-wrapper">
      <div
        ref={containerRef}
        className="plan-map-container"
        aria-label="撮影ルートの地図"
      />

      {error && (
        <div className="plan-map-error">
          <p>{error}</p>
        </div>
      )}
    </div>
  );
}
