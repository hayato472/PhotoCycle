import type { MobilityMarker } from "./mobilityJourney";
import type { Coordinates } from "../service/bikeshareApi";

type Pixel = { x: number; y: number };
export type MarkerGroup = {
  primary: MobilityMarker;
  nearby: MobilityMarker[];
  isCluster: boolean;
};

const isPort = (m: MobilityMarker) => m.kind === "rent" || m.kind === "return";
const distance = (a: Pixel, b: Pixel) => Math.hypot(a.x - b.x, a.y - b.y);

/** Keep route endpoints and selected ports individually visible.
 * Group only nearby *unselected* port candidates. The count is the number
 * of candidate entries (rent/return), not a count of available bicycles.
 * Each group is anchored to an actual marker coordinate, never an invented port.
 */
export function groupMobilityMarkers(
  markers: MobilityMarker[],
  project: (coordinates: Coordinates) => Pixel,
  radius = 34,
): MarkerGroup[] {
  const items = markers.flatMap(marker => {
    if (!marker.place.coordinates) return [];
    const point = project(marker.place.coordinates);
    return Number.isFinite(point.x) && Number.isFinite(point.y) ? [{ marker, point }] : [];
  });
  const fixed = items.filter(({ marker }) => !isPort(marker) || marker.selected);
  const candidates = items.filter(({ marker }) => isPort(marker) && !marker.selected)
    .sort((a, b) => a.marker.id.localeCompare(b.marker.id));
  const groups: { group: MarkerGroup; point: Pixel }[] = fixed.map(({ marker, point }) => ({
    group: { primary: marker, nearby: [], isCluster: false }, point,
  }));
  const fixedCount = groups.length;

  for (const item of candidates) {
    // If a route pin is already here, its popup also includes the candidates.
    // Otherwise merge with the nearest existing candidate cluster.
    let nearest = -1;
    let best = Infinity;
    for (let i=0; i<groups.length; i++) {
      const d = distance(item.point, groups[i].point);
      const cutoff = i < fixedCount ? radius + 6 : radius;
      if (d < cutoff && d < best) { best = d; nearest = i; }
    }
    if (nearest !== -1) {
      const g = groups[nearest].group;
      g.nearby.push(item.marker);
      if (nearest >= fixedCount) g.isCluster = true;
    } else {
      groups.push({ group: { primary: item.marker, nearby: [], isCluster: false }, point: item.point });
    }
  }
  return groups.map(x => x.group);
}
