import type { BikeProvider, Coordinates, PortChoice, ProviderOptions, Purpose } from "../service/bikeshareApi";

export type TransportMode = "徒歩" | "シェアサイクル" | "鉄道";
export type Place = { name: string; coordinates: Coordinates | null };
export type BikeJourney = { provider: BikeProvider; rent: PortChoice; drop: PortChoice };
export type RailJourney = { from: Place; to: Place };
export type StepKind = "walk" | "rent" | "cycle" | "return" | "rail";
export type JourneyStep = {
  kind: StepKind; title: string; from: Place | null; to: Place; confirm: string;
};
export type MobilityMarker = {
  id: string; place: Place; kind: "origin" | "destination" | "rent" | "return" | "rail";
  label?: string; detail?: string; selected?: boolean; provider?: BikeProvider;
};

export function validCoordinates(value: unknown): Coordinates | null {
  if (!value || typeof value !== "object") return null;
  const { latitude, longitude } = value as Partial<Coordinates>;
  return typeof latitude === "number" && typeof longitude === "number" &&
    Number.isFinite(latitude) && Number.isFinite(longitude) &&
    Math.abs(latitude) <= 90 && Math.abs(longitude) <= 180 ? { latitude, longitude } : null;
}
export function portPlace(port: PortChoice): Place {
  const { name, latitude, longitude } = port.station.information;
  return { name, coordinates: { latitude, longitude } };
}
export function knownAgeSeconds(port: PortChoice, now: number): number | null {
  const age = port.availability.data_age_seconds;
  if (age == null || !Number.isFinite(age) || age < 0 || !Number.isFinite(port.receivedAtMs)) return null;
  const elapsed = (now - port.receivedAtMs) / 1000;
  if (elapsed < 0) return null;
  return age + elapsed;
}
export function isUsable(port: PortChoice, purpose: Purpose, now = Date.now()): boolean {
  const age = knownAgeSeconds(port, now);
  return port.availability.freshness === "fresh" && age !== null && age <= 180 &&
    (purpose === "rent" ? port.availability.rentable === true : port.availability.returnable === true);
}
export function availabilityText(port: PortChoice, purpose: Purpose, now: number): string {
  if (isUsable(port, purpose, now)) return "利用可能（取得値）";
  const age = knownAgeSeconds(port, now);
  if (port.availability.freshness === "fresh" && (age === null || age > 180)) return "更新が必要";
  if (port.availability.freshness === "stale" || port.availability.freshness === "expired") return "古い情報";
  const value = purpose === "rent" ? port.availability.rentable : port.availability.returnable;
  return value === false ? "利用不可" : "利用可否不明";
}
export function validPair(rent: PortChoice, drop: PortChoice, now = Date.now()): boolean {
  return rent.station.information.provider === drop.station.information.provider &&
    rent.station.station_key !== drop.station.station_key &&
    !!validCoordinates(rent.station.information) && !!validCoordinates(drop.station.information) &&
    isUsable(rent, "rent", now) && isUsable(drop, "return", now);
}

// Ranking is ONLY combined geodesic approach/exit distance from backend,
// not route length, fare, travel time or availability at arrival.
export function recommendPair(options: ProviderOptions, now = Date.now()): BikeJourney | null {
  let best: BikeJourney | null = null;
  let shortest = Infinity;
  for (const rent of options.rent) for (const drop of options.drop) {
    if (rent.station.information.provider !== options.provider || !validPair(rent, drop, now)) continue;
    const distance = rent.distance_m + drop.distance_m;
    if (Number.isFinite(distance) && distance < shortest) {
      shortest = distance;
      best = { provider: options.provider, rent, drop };
    }
  }
  return best;
}
export function straightDistance(a: Coordinates, b: Coordinates): number {
  const rad = Math.PI / 180;
  const x = Math.sin((b.latitude - a.latitude) * rad / 2) ** 2 +
    Math.cos(a.latitude * rad) * Math.cos(b.latitude * rad) *
    Math.sin((b.longitude - a.longitude) * rad / 2) ** 2;
  return 6371008.8 * 2 * Math.asin(Math.sqrt(Math.min(1, Math.max(0, x))));
}
export function distanceLabel(m: number): string {
  return m < 1000 ? Math.round(m) + " m" : (m / 1000).toFixed(1) + " km";
}
export function walkSteps(origin: Place, destination: Place): JourneyStep[] {
  return [{ kind: "walk", title: "撮影地点へ歩く", from: origin, to: destination, confirm: "撮影地点に到着" }];
}
export function bikeSteps(origin: Place, destination: Place, bike: BikeJourney): JourneyStep[] {
  const rent = portPlace(bike.rent), drop = portPlace(bike.drop);
  return [
    { kind: "walk", title: "貸出ポートへ歩く", from: origin, to: rent, confirm: "貸出ポートに到着" },
    { kind: "rent", title: "自転車を借りる", from: null, to: rent, confirm: "借りたことを確認" },
    { kind: "cycle", title: "返却ポートへ移動", from: rent, to: drop, confirm: "返却ポートに到着" },
    { kind: "return", title: "自転車を返却する", from: null, to: drop, confirm: "返却完了を確認" },
    { kind: "walk", title: "撮影地点へ歩く", from: drop, to: destination, confirm: "撮影地点に到着" },
  ];
}
export function railSteps(origin: Place, destination: Place, rail: RailJourney): JourneyStep[] {
  return [
    { kind: "walk", title: "乗車駅へ歩く", from: origin, to: rail.from, confirm: "乗車駅に到着" },
    { kind: "rail", title: "鉄道で移動", from: rail.from, to: rail.to, confirm: "下車駅に到着" },
    { kind: "walk", title: "撮影地点へ歩く", from: rail.to, to: destination, confirm: "撮影地点に到着" },
  ];
}
function mapsPlace(place: Place): string {
  return place.coordinates ? place.coordinates.latitude + "," + place.coordinates.longitude : place.name.trim();
}
export function directionsUrl(from: Place | null, to: Place, mode: "walking" | "bicycling" | "transit"): string {
  const query = new URLSearchParams({ api: "1", destination: mapsPlace(to), travelmode: mode });
  if (from && mapsPlace(from)) query.set("origin", mapsPlace(from));
  return "https://www.google.com/maps/dir/?" + query;
}

// 2 (cycling) and 3 (return confirmation) mean a bike may be in the user's possession.
export function isRentalOpen(mode: TransportMode, bike: BikeJourney | null, step: number): boolean {
  return mode === "シェアサイクル" && bike !== null && (step === 2 || step === 3);
}
