import { useEffect, useRef } from "react";

import * as maplibregl from "maplibre-gl";

import workerUrl from
  "maplibre-gl/dist/maplibre-gl-worker.mjs?url";

import "maplibre-gl/dist/maplibre-gl.css";

maplibregl.setWorkerUrl(workerUrl);

export type StartCoordinates = {
  latitude: number;
  longitude: number;
  accuracy: number | null;
};

type Props = {
  selected: StartCoordinates | null;
  onSelect: (position: StartCoordinates) => void;
};

export default function StartLocationMap({
  selected,
  onSelect,
}: Props) {
  const containerRef =
    useRef<HTMLDivElement | null>(null);

  const mapRef =
    useRef<maplibregl.Map | null>(null);

  const markerRef =
    useRef<maplibregl.Marker | null>(null);

  const initialSelection = useRef(selected);

  useEffect(() => {
    if (!containerRef.current) return;

    const initial = initialSelection.current;

    const map = new maplibregl.Map({
      container: containerRef.current,

      style:
        "https://basemaps.cartocdn.com/gl/dark-matter-gl-style/style.json",

      center: initial
        ? [initial.longitude, initial.latitude]
        : [139.641, 35.452],

      zoom: 14,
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

    map.getCanvas().style.cursor = "crosshair";

    map.on("click", (event) => {
      const point = event.lngLat.wrap();

      onSelect({
        latitude: point.lat,
        longitude: point.lng,
        accuracy: null,
      });
    });

    map.on("error", (event) => {
      console.warn(
        "[StartLocationMap]",
        event.error
      );
    });

    return () => {
      markerRef.current?.remove();
      markerRef.current = null;

      map.remove();
      mapRef.current = null;
    };
  }, [onSelect]);

  useEffect(() => {
    const map = mapRef.current;

    if (!map) return;

    if (!selected) {
      markerRef.current?.remove();
      markerRef.current = null;
      return;
    }

    const coordinates: [number, number] = [
      selected.longitude,
      selected.latitude,
    ];

    if (!markerRef.current) {
      markerRef.current = new maplibregl.Marker({
        color: "#ACA3C4",
      })
        .setLngLat(coordinates)
        .addTo(map);
    } else {
      markerRef.current.setLngLat(coordinates);
    }
  }, [selected]);

  return (
    <div
      className="start-location-map"
      ref={containerRef}
      aria-label="出発地点を選択する地図"
    />
  );
}
