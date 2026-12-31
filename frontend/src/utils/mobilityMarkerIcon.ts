import type { MobilityMarker } from "./mobilityJourney";
import type { MarkerGroup } from "./mobilityMarkerGroups";

// Small inline vector icons, so no remote assets or map-style dependencies are needed.
const ns = "http://www.w3.org/2000/svg";
type Glyph = "bike" | "camera" | "navigation" | "rail" | "rent" | "return";
function icon(glyph: Glyph, size = 20): SVGSVGElement {
  const svg = document.createElementNS(ns, "svg");
  svg.setAttribute("viewBox", "0 0 24 24");
  svg.setAttribute("width", String(size));
  svg.setAttribute("height", String(size));
  svg.setAttribute("fill", "none");
  svg.setAttribute("stroke", "currentColor");
  svg.setAttribute("stroke-width", "1.9");
  svg.setAttribute("stroke-linecap", "round");
  svg.setAttribute("stroke-linejoin", "round");
  svg.setAttribute("aria-hidden", "true");
  svg.setAttribute("focusable", "false");
  const path = (d: string) => {
    const el = document.createElementNS(ns, "path");
    el.setAttribute("d", d); svg.append(el);
  };
  const circle = (cx: number, cy: number, r: number) => {
    const el = document.createElementNS(ns, "circle");
    el.setAttribute("cx", String(cx)); el.setAttribute("cy", String(cy)); el.setAttribute("r", String(r));
    svg.append(el);
  };
  switch(glyph) {
    case "bike":
      circle(5.5, 16.5, 4); circle(18.5, 16.5, 4);
      path("M5.5 16.5 10 8.5l4.2 8H5.5M10 8.5h6.3l2.2 8M14.5 5.5h2.4l1.4 3M8 8.5h4");
      break;
    case "camera":
      path("M3 7h4l2-3h6l2 3h4v13H3z"); circle(12, 13.5, 3.5); break;
    case "navigation":
      path("m12 3 8 17-8-4-8 4z"); break;
    case "rail":
      path("M7 3h10a3 3 0 0 1 3 3v11a2 2 0 0 1-2 2H6a2 2 0 0 1-2-2V6a3 3 0 0 1 3-3ZM4 11h16M12 3v8M7 19l-2 3m12-3 2 3");
      circle(8,15,0.7); circle(16,15,0.7); break;
    case "rent": path("M6 18 18 6M8 6h10v10"); break;
    case "return": path("M18 6 6 18M6 8v10h10"); break;
  }
  return svg;
}
const isPort = (m: MobilityMarker) => m.kind === "rent" || m.kind === "return";
export function markerRole(m: MobilityMarker): string {
  switch(m.kind) {
    case "origin": return "出発地点";
    case "destination": return "撮影地点";
    case "rent": return "貸出ポート";
    case "return": return "返却ポート";
    case "rail": return m.label === "降" ? "下車駅" : m.label === "乗" ? "乗車駅" : "駅";
  }
}
function glyphFor(m: MobilityMarker): Glyph {
  return m.kind === "origin" ? "navigation" : m.kind === "destination" ? "camera" : m.kind === "rail" ? "rail" : "bike";
}
export function markerButton(group: MarkerGroup): HTMLButtonElement {
  const m = group.primary;
  const element = document.createElement("button");
  element.type = "button";
  // Top-level MapLibre marker itself carries z-index; no transform/position override.
  element.className = group.isCluster ? "mob-map-pin mob-map-cluster" :
    "mob-map-pin " + m.kind + (m.provider ? " " + m.provider : "") + (m.selected ? " selected" : "");
  const n = group.nearby.length + (group.isCluster ? 1 : 0);
  element.dataset.markerId = m.id;
  element.dataset.markerGroupSize = String(group.nearby.length + 1);
  if (group.isCluster) {
    element.append(icon("bike", 16));
    const count = document.createElement("span");
    count.className = "mob-map-cluster-number"; count.textContent = String(n); element.append(count);
    const color = document.createElement("span");
    color.className = "mob-map-cluster-providers"; color.setAttribute("aria-hidden","true");
    for (const provider of new Set([m, ...group.nearby].map(p => p.provider))) {
      if (!provider) continue;
      const dot = document.createElement("i");
      dot.className = provider; color.append(dot);
    }
    element.append(color);
    element.setAttribute("aria-label", "周辺の貸出・返却候補 " + n + "件");
  } else {
    element.append(icon(glyphFor(m), isPort(m) ? m.selected ? 21 : 17 : 20));
    if (isPort(m) || m.kind === "rail") {
      const tag = document.createElement("span");
      tag.className = "mob-map-pin-role";
      tag.append(icon(m.kind === "return" || m.label === "降" ? "return" : "rent", 12));
      element.append(tag);
    }
    if (n > 0) {
      const count = document.createElement("span");
      count.className = "mob-map-nearby-count"; count.textContent = "+" + n;
      element.append(count);
    }
    element.setAttribute("aria-label", [m.selected && isPort(m) ? "選択中" : "", markerRole(m), m.place.name, m.detail ?? "",
      n ? "周辺候補 " + n + "件" : ""].filter(Boolean).join(" "));
  }
  return element;
}

function popupRow(m: MobilityMarker): HTMLElement {
  const row = document.createElement("div");
  row.className = "mob-map-popup-row";
  const role = document.createElement("span");
  role.className = "mob-map-popup-role " + (m.provider ?? "");
  role.append(icon(glyphFor(m), 15));
  const label = document.createElement("span");
  label.textContent = (m.selected && isPort(m) ? "選択中 · " : "") + markerRole(m);
  role.append(label);
  const name = document.createElement("strong"); name.textContent = m.place.name;
  row.append(role, name);
  if (m.detail) {
    const detail = document.createElement("p"); detail.textContent = m.detail; row.append(detail);
  }
  return row;
}

export function markerPopup(group: MarkerGroup): HTMLElement {
  const popup = document.createElement("div");
  popup.className = "mob-map-popup-list";
  if (!group.isCluster) popup.append(popupRow(group.primary));
  if (group.nearby.length || group.isCluster) {
    const items = group.isCluster ? [group.primary, ...group.nearby] : group.nearby;
    const heading = document.createElement("h3"); heading.textContent = "周辺の貸出・返却候補 " + items.length + "件";
    heading.className = "mob-map-popup-heading";
    popup.append(heading);
    items.forEach(item => popup.append(popupRow(item)));
  }
  return popup;
}
