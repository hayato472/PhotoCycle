import { useEffect, useRef, useState } from "react";
import * as maplibregl from "maplibre-gl";
import workerUrl from "maplibre-gl/dist/maplibre-gl-worker.mjs?url";
import type { Coordinates } from "../service/bikeshareApi";
import type { JourneyStep, MobilityMarker } from "../utils/mobilityJourney";
import "maplibre-gl/dist/maplibre-gl.css";

maplibregl.setWorkerUrl(workerUrl);
type Props = {
  markers: MobilityMarker[];
  steps: JourneyStep[];
  activeIndex: number;
  currentPosition: Coordinates | null;
  picking: boolean;
  onPick: (point: Coordinates) => void;
};
const colors = { walk: "#83d3d3", cycle: "#c5a9f5", rail: "#edbd75", rent: "#c5a9f5", return: "#c5a9f5" };
export default function MobilityMap({ markers, steps, activeIndex, currentPosition, picking, onPick }: Props) {
  const container = useRef<HTMLDivElement>(null);
  const map = useRef<maplibregl.Map | null>(null);
  const onPickRef = useRef(onPick);
  const pickingRef = useRef(picking);
  const gpsMarker = useRef<maplibregl.Marker | null>(null);
  const [loaded, setLoaded] = useState(false);
  const [error, setError] = useState(false);
  useEffect(() => { onPickRef.current = onPick; pickingRef.current = picking; }, [onPick, picking]);

  useEffect(() => {
    if (!container.current) return;
    let instance: maplibregl.Map;
    try {
      instance = new maplibregl.Map({
        container: container.current, style: "https://basemaps.cartocdn.com/gl/dark-matter-gl-style/style.json",
        center: [139.641, 35.452], zoom: 13.5, attributionControl: { compact: true },
      });
    } catch {
      setError(true); return;
    }
    map.current = instance;
    instance.addControl(new maplibregl.NavigationControl({ showCompass: true }), "top-right");
    instance.on("load", () => {
      instance.addSource("mobility-links", { type: "geojson", data: { type: "FeatureCollection", features: [] } });
      instance.addLayer({
        id: "mobility-links", type: "line", source: "mobility-links",
        paint: { "line-color": ["get", "color"], "line-width": ["get", "width"], "line-opacity": ["get", "opacity"], "line-dasharray": [2, 2] },
      });
      setLoaded(true); setError(false);
    });
    instance.on("error", () => { if (!instance.isStyleLoaded()) setError(true); });
    instance.on("click", event => {
      if (pickingRef.current) onPickRef.current({ latitude: event.lngLat.lat, longitude: event.lngLat.lng });
    });
    const ro = new ResizeObserver(() => instance.resize());
    ro.observe(container.current);
    return () => {
      ro.disconnect();
      gpsMarker.current?.remove(); gpsMarker.current = null;
      instance.remove(); map.current = null;
      setLoaded(false);
    };
  }, []);
  useEffect(() => {
    if (map.current) map.current.getCanvas().style.cursor = picking ? "crosshair" : "";
  }, [picking, loaded]);

  // Stabilize fit by marker geometry; freshness/status and GPS ticks must not recenter.
  const fitKey = JSON.stringify(markers.filter(m => m.place.coordinates)
    .map(m => [m.id, m.place.coordinates?.longitude, m.place.coordinates?.latitude]));
  const markerKey = JSON.stringify(markers);
  useEffect(() => {
    const instance = map.current;
    if (!instance || !loaded) return;
    const items = JSON.parse(markerKey) as MobilityMarker[];
    const nodes: maplibregl.Marker[] = [];
    for (const item of items) {
      const coord = item.place.coordinates;
      if (!coord) continue;
      const element = document.createElement("button");
      element.type = "button";
      element.className = "mob-map-pin " + item.kind + (item.provider ? " " + item.provider : "") + (item.selected ? " selected" : "");
      element.textContent = item.label ?? (item.kind === "origin" ? "出" : item.kind === "destination" ? "撮" : item.kind === "rail" ? "駅" : item.kind === "rent" ? "借" : "返");
      element.setAttribute("aria-label", item.place.name + " " + (item.detail ?? ""));
      const popup = document.createElement("div");
      const name = document.createElement("strong"); name.textContent = item.place.name;
      const detail = document.createElement("p"); detail.textContent = item.detail ?? "";
      popup.append(name, detail);
      nodes.push(new maplibregl.Marker({ element, anchor: "center", offset: item.provider ? [item.provider === "hellocycling" ? -15 : 15, item.kind === "rent" ? -8 : 8] : [0, 0] })
        .setLngLat([coord.longitude, coord.latitude])
        .setPopup(new maplibregl.Popup({ offset: 18 }).setDOMContent(popup)).addTo(instance));
    }
    return () => nodes.forEach(marker => marker.remove());
  }, [loaded, markerKey]);

  useEffect(() => {
    const instance = map.current;
    if (!instance || !loaded) return;
    const entries = JSON.parse(fitKey) as [string, number, number][];
    if (!entries.length) return;
    const bounds = new maplibregl.LngLatBounds();
    entries.forEach(([, lng, lat]) => bounds.extend([lng, lat]));
    if (entries.length === 1) instance.easeTo({ center: [entries[0][1], entries[0][2]], zoom: 15, duration: 400 });
    else instance.fitBounds(bounds, { padding: 56, maxZoom: 16, duration: 350 });
  }, [loaded, fitKey]);

  const linesKey = JSON.stringify(steps.flatMap((step, i) => {
    const a = step.from?.coordinates, b = step.to.coordinates;
    if (!a || !b) return [];
    return [{
      type: "Feature" as const, properties: { color: colors[step.kind], width: i === activeIndex ? 4 : 2.5,
        opacity: i < activeIndex ? .35 : i === activeIndex ? 1 : .65 },
      geometry: { type: "LineString" as const, coordinates: [[a.longitude, a.latitude], [b.longitude, b.latitude]] },
    }];
  }));
  useEffect(() => {
    if (!loaded) return;
    const source = map.current?.getSource("mobility-links") as maplibregl.GeoJSONSource | undefined;
    source?.setData({ type: "FeatureCollection", features: JSON.parse(linesKey) });
  }, [loaded, linesKey]);

  useEffect(() => {
    const instance = map.current;
    if (!instance || !loaded) return;
    if (!currentPosition) { gpsMarker.current?.remove(); gpsMarker.current = null; return; }
    if (!gpsMarker.current) {
      const node = document.createElement("div");
      node.className = "mob-map-gps"; node.setAttribute("aria-label", "現在地");
      gpsMarker.current = new maplibregl.Marker({ element: node }).setLngLat([currentPosition.longitude, currentPosition.latitude]).addTo(instance);
    } else gpsMarker.current.setLngLat([currentPosition.longitude, currentPosition.latitude]);
  }, [loaded, currentPosition]);

  return <div className="mob-map">
    <div className="mob-map-canvas" ref={container} aria-label="移動地点の地図"/>
    {error && <p className="mob-map-message" role="status">地図の取得に失敗しました。下の移動案内は引き続き利用できます。</p>}
    {!loaded && !error && <p className="mob-map-message">地図を読み込み中…</p>}
    {currentPosition && loaded && <button className="mob-map-location" type="button" onClick={() => map.current?.easeTo({
      center: [currentPosition.longitude, currentPosition.latitude], zoom: 16, duration: 400,
    })}>◎ 現在地</button>}
    <div className="mob-map-legend">点線：地点間の目安（道路・線路ではありません）</div>
  </div>;
}
