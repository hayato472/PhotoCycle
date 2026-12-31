// Contract: backend/src/dto/bikeshare_dto.py and docs/frontend_bikeshare_guide.md.
export const providers = ["hellocycling", "docomo-cycle"] as const;
export type BikeProvider = typeof providers[number];
export const providerNames: Record<BikeProvider, string> = {
  hellocycling: "HELLO CYCLING",
  "docomo-cycle": "ドコモ・バイクシェア",
};
export type Coordinates = { latitude: number; longitude: number };
export type Purpose = "rent" | "return";
export type Freshness = "fresh" | "stale" | "expired" | "unknown";
type FeedState = "empty" | "ready" | "degraded" | "unavailable";

export interface StationInformation extends Coordinates {
  provider: BikeProvider;
  station_id: string;
  name: string;
  capacity: number | null;
}
export interface StationStatus {
  provider: BikeProvider;
  station_id: string;
  num_bikes_available: number | null;
  num_docks_available: number | null;
  is_installed: boolean | null;
  is_renting: boolean | null;
  is_returning: boolean | null;
  station_reported_at_utc: string | null;
}
export interface Availability {
  freshness: Freshness;
  data_age_seconds: number | null;
  rentable: boolean | null;
  returnable: boolean | null;
  availability_guaranteed: false;
}
export interface StationView {
  station_key: string;
  information: StationInformation;
  status: StationStatus | null;
}
export interface NearbyItem {
  station: StationView;
  distance_m: number;
  availability: Availability;
}
export interface ProviderDataState {
  provider: BikeProvider;
  information_state: FeedState;
  status_state: FeedState;
  has_information: boolean;
  has_status: boolean;
  station_count: number;
  matched_count: number;
  information_only_count: number;
  status_only_count: number;
  information_updated_at_utc: string | null;
  status_updated_at_utc: string | null;
  information_cache_age_seconds: number | null;
  status_cache_age_seconds: number | null;
  information_refresh_failed: boolean;
  status_refresh_failed: boolean;
}
export interface NearbyResponse {
  latitude: number;
  longitude: number;
  radius_m: number;
  purpose: Purpose | "all";
  limit: number;
  count: number;
  partial: boolean;
  availability_guaranteed: false;
  evaluated_at_utc: string;
  providers: ProviderDataState[];
  stations: NearbyItem[];
}
export interface StationResponse {
  station: StationView;
  availability: Availability;
  provider: ProviderDataState;
  evaluated_at_utc: string;
}
export interface PortChoice extends NearbyItem {
  evaluatedAt: string;
  receivedAtMs: number;
}
export interface ProviderOptions {
  provider: BikeProvider;
  rent: PortChoice[];
  drop: PortChoice[];
  partial: boolean;
  errors: string[];
}

export class BikeShareApiError extends Error {
  readonly status: number;
  constructor(status: number, detail: string) {
    super(detail);
    this.name = "BikeShareApiError";
    this.status = status;
  }
}
async function get<T>(path: string, signal: AbortSignal): Promise<T> {
  const response = await fetch("/api/bikeshare" + path, { signal, cache: "no-store" });
  if (!response.ok) {
    const detail = await response.json().catch(() => null);
    throw new BikeShareApiError(response.status,
      response.status === 503 ? "サービスを現在利用できません" :
      typeof detail?.detail === "string" ? detail.detail : "通信エラー (" + response.status + ")");
  }
  return await response.json() as T;
}

export function searchNearbyStations(center: Coordinates, purpose: Purpose, provider: BikeProvider,
  radius: number, signal: AbortSignal): Promise<NearbyResponse> {
  const query = new URLSearchParams({
    latitude: String(center.latitude), longitude: String(center.longitude),
    radius_m: String(radius), purpose, provider, limit: "20",
  });
  return get<NearbyResponse>("/stations/nearby?" + query, signal);
}
export async function getStationDetail(choice: PortChoice, signal: AbortSignal): Promise<PortChoice> {
  const info = choice.station.information;
  const data = await get<StationResponse>("/stations/" + info.provider + "/" +
    encodeURIComponent(info.station_id), signal);
  if (data.station.station_key !== choice.station.station_key) throw new Error("ポートIDが一致しません");
  return { ...choice, station: data.station, availability: data.availability,
    evaluatedAt: data.evaluated_at_utc, receivedAtMs: Date.now() };
}
function ports(data: NearbyResponse, provider: BikeProvider, receivedAtMs: number): PortChoice[] {
  return data.stations.filter(item => item.station.information.provider === provider).map(item => ({
    ...item, evaluatedAt: data.evaluated_at_utc, receivedAtMs,
  }));
}
function message(error: unknown): string {
  return error instanceof Error ? error.message : "ポートを取得できません";
}

// Per-provider searches avoid one operator dominating the result limit.
// During a rental only this provider's return stations are looked up.
export async function getProviderOptions(
  origin: Coordinates, destination: Coordinates, radius: number, signal: AbortSignal,
  rentedProvider?: BikeProvider,
): Promise<ProviderOptions[]> {
  const targets = rentedProvider ? [rentedProvider] : [...providers];
  return Promise.all(targets.map(async provider => {
    const [rent, drop] = await Promise.allSettled([
      rentedProvider ? Promise.resolve(null) : searchNearbyStations(origin, "rent", provider, radius, signal)
        .then(data => ({ data, receivedAtMs: Date.now() })),
      searchNearbyStations(destination, "return", provider, radius, signal)
        .then(data => ({ data, receivedAtMs: Date.now() })),
    ]);
    const rentData = rent.status === "fulfilled" ? rent.value : null;
    const dropData = drop.status === "fulfilled" ? drop.value : null;
    return {
      provider,
      rent: rentData ? ports(rentData.data, provider, rentData.receivedAtMs) : [],
      drop: dropData ? ports(dropData.data, provider, dropData.receivedAtMs) : [],
      partial: Boolean(rentData?.data.partial || dropData?.data.partial || rent.status === "rejected" || drop.status === "rejected"),
      errors: [
        ...(rent.status === "rejected" ? ["貸出: " + message(rent.reason)] : []),
        ...(drop.status === "rejected" ? ["返却: " + message(drop.reason)] : []),
      ],
    };
  }));
}
