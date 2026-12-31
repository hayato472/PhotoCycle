import { Component, lazy, Suspense, useEffect, useRef, useState, type ReactNode } from "react";
import { useNavigate, useLocation, useParams } from "react-router-dom";
import {
  ArrowLeft, ArrowRight, Bike, Camera, Check, ChevronDown, ChevronRight, CircleParking,
  ExternalLink, Footprints, MapPin, Navigation, RefreshCw, TrainFront, Volume2, VolumeX,
} from "lucide-react";
import { mockPlans, type Plan, type Stop } from "../mocks/mockPlans";
import BikePortPlanner, { PortSummary } from "../components/BikePortPlanner";
import { getProviderOptions, getStationDetail, providerNames,
  type Coordinates, type PortChoice, type ProviderOptions } from "../service/bikeshareApi";
import {
  availabilityText, bikeSteps, directionsUrl, distanceLabel, isRentalOpen, isUsable,
  portPlace, railSteps, straightDistance, validCoordinates, validPair, walkSteps,
  type BikeJourney, type MobilityMarker, type Place, type RailJourney, type TransportMode,
} from "../utils/mobilityJourney";
import { getStopShootingDateTime, formatStopTime } from "../utils/shootingDateTime";
import "../styles/MovementNavigationPage.css";

const MobilityMap = lazy(() => import("../components/MobilityMap"));
const icons = { walk: Footprints, rent: Bike, cycle: Bike, return: CircleParking, rail: TrainFront };
const transports = [
  { mode: "徒歩", Icon: Footprints },
  { mode: "シェアサイクル", Icon: Bike },
  { mode: "鉄道", Icon: TrainFront },
] as const;
const flowPreview: Record<TransportMode, string[]> = {
  徒歩: ["徒歩", "撮影"],
  シェアサイクル: ["徒歩", "貸出", "自転車", "返却", "徒歩", "撮影"],
  鉄道: ["徒歩", "鉄道", "徒歩", "撮影"],
};
const stepLabels = { walk: "徒歩", rent: "貸出", cycle: "自転車", return: "返却", rail: "鉄道" };
type Position = Coordinates & { accuracy: number; heading: number | null; speed: number | null };
type Conditions = {
  cycle?: boolean; train?: boolean; locationType?: string; locationName?: string;
  startLocation?: Coordinates | null; date?: string; time?: string; [key: string]: unknown;
};
type Session = {
  activePlan?: Plan; searchConditions?: Conditions; currentIndex?: number; completedStopIds?: string[];
  shootingRecords?: unknown[]; position?: Position | null; gpsEnabled?: boolean;
  selectedMode?: TransportMode; startedAt?: string; [key: string]: unknown;
};
type JourneyState = {
  mode: TransportMode; origin: Place; bike: BikeJourney | null; rail: RailJourney; step: number;
};
type Pick = "origin" | "railFrom" | "railTo";
const clock = new Intl.DateTimeFormat("ja-JP", { timeZone: "Asia/Tokyo", hour: "2-digit", minute: "2-digit", hourCycle: "h23" });
const emptyStation = (): Place => ({ name: "", coordinates: null });

class MapBoundary extends Component<{ children: ReactNode }> {
  state = { failed: false };
  static getDerivedStateFromError() { return { failed: true }; }
  render() {
    return this.state.failed ? <p className="mob-map-fallback">地図を開けません。移動案内は下のパネルから利用できます。</p> : this.props.children;
  }
}
function initialOrigin(plan: Plan, index: number, session: Session): Place {
  if (plan.origin && plan.routeStartStopId === plan.stops[index]?.id) return { name: plan.origin.name, coordinates: validCoordinates(plan.origin) };
  const previous = plan.stops[index - 1];
  if (previous && session.completedStopIds?.includes(previous.id)) return { name: previous.name, coordinates: validCoordinates(previous) };
  const conditions = session.searchConditions;
  const c = validCoordinates(conditions?.startLocation);
  return {
    name: conditions?.locationName?.trim() || (c ? "指定した出発地点" : "出発地点"),
    coordinates: c,
  };
}
function restoreJourney(key: string | null, fallback: JourneyState, modes: TransportMode[]): JourneyState {
  if (!key) return fallback;
  try {
    const value = JSON.parse(sessionStorage.getItem(key) ?? "null") as JourneyState | null;
    if (!value || !modes.includes(value.mode) || !value.origin || !value.rail?.from || !value.rail?.to ||
      !Number.isInteger(value.step) || value.step < 0) return fallback;
    if (value.mode === "シェアサイクル" && value.bike) {
      const { rent, drop, provider } = value.bike;
      if (!rent?.station?.information || !drop?.station?.information ||
          rent.station.information.provider !== provider || drop.station.information.provider !== provider ||
          !validCoordinates(rent.station.information) || !validCoordinates(drop.station.information)) return fallback;
    }
    const max = value.mode === "シェアサイクル" && value.bike ? 4 : value.mode === "鉄道" ? 2 : 0;
    return { ...value, step: Math.min(value.step, max) };
  } catch { return fallback; }
}
function stationName(place: Place, placeholder: string): Place {
  return { ...place, name: place.name.trim() || placeholder };
}
function pointLabel(place: Place) {
  return place.coordinates ? place.coordinates.latitude.toFixed(5) + ", " + place.coordinates.longitude.toFixed(5) : "座標未指定";
}
function StationInput({ label, station, disabled, onChange, onPick }: {
  label: string; station: Place; disabled: boolean; onChange: (name: string) => void; onPick: () => void;
}) {
  return <div className="mob-station-input">
    <label>{label}<input disabled={disabled} value={station.name} onChange={e => onChange(e.target.value)}
      placeholder={label === "乗車駅" ? "例：桜木町駅（横浜）" : "例：日本大通り駅（横浜）"}/></label>
    <button className="mob-secondary" type="button" disabled={disabled || !station.name.trim()} onClick={onPick}><MapPin size={16}/>地図で指定</button>
    {station.coordinates && <small>{pointLabel(station)}</small>}
  </div>;
}

export default function MovementNavigationPage() {
  const location = useLocation();
  const navigate = useNavigate();
  const { planId } = useParams();
  const session = (location.state ?? {}) as Session;
  const plan = session.activePlan?.id === planId ? session.activePlan : mockPlans.find(p => p.id === planId);
  const done = session.completedStopIds ?? [];
  const requested = session.currentIndex;
  const index = typeof requested === "number" && plan?.stops[requested] && !done.includes(plan.stops[requested].id)
    ? requested : plan?.stops.findIndex(s => !done.includes(s.id)) ?? -1;
  const stop = plan?.stops[index];
  if (!plan || !stop) return <main className="mobility-page mob-invalid">
    <h1>撮影プランが見つかりません</h1><button className="mob-primary" type="button" onClick={() => navigate("/plans")}>プラン一覧へ</button>
  </main>;
  return <JourneyNavigator key={location.key + ":" + stop.id} plan={plan} stop={stop} index={index} session={session}/>;
}

function JourneyNavigator({ plan, stop, index, session }: { plan: Plan; stop: Stop; index: number; session: Session }) {
  const navigate = useNavigate();
  const conditions = session.searchConditions ?? {};
  const completed = session.completedStopIds ?? [];
  const allowed: TransportMode[] = ["徒歩", ...(conditions.cycle !== false ? ["シェアサイクル" as const] : []),
    ...(conditions.train !== false ? ["鉄道" as const] : [])];
  const initialMode = session.selectedMode && allowed.includes(session.selectedMode) ? session.selectedMode : "徒歩";
  const storageKey = session.startedAt ? "photocycle:mobility:v1:" + plan.id + ":" + session.startedAt + ":" + (plan.revision ?? "initial") + ":" + stop.id : null;
  const [state, setState] = useState<JourneyState>(() => restoreJourney(storageKey, {
    mode: initialMode, origin: initialOrigin(plan, index, session), bike: null,
    rail: { from: emptyStation(), to: emptyStation() }, step: 0,
  }, allowed));
  const { mode, origin, bike, rail, step } = state;
  const destination: Place = { name: stop.name, coordinates: validCoordinates(stop) };
  const railReady = !!rail.from.name.trim() && !!rail.to.name.trim() && rail.from.name.trim() !== rail.to.name.trim();
  const railDisplay = { from: stationName(rail.from, "乗車駅（未設定）"), to: stationName(rail.to, "下車駅（未設定）") };
  const steps = mode === "徒歩" ? walkSteps(origin, destination) :
    mode === "シェアサイクル" ? bike ? bikeSteps(origin, destination, bike) : [] :
    railReady ? railSteps(origin, destination, railDisplay) : [];
  const active = steps[step];
  const rentalOpen = isRentalOpen(mode, bike, step);
  const bikeReturned = mode === "シェアサイクル" && !!bike && step === 4;
  const locked = rentalOpen || bikeReturned;
  const [now, setNow] = useState(Date.now());
  const [gps, setGps] = useState(session.gpsEnabled === true);
  const [position, setPosition] = useState<Position | null>(session.position ?? null);
  const [gpsAt, setGpsAt] = useState(0);
  const [gpsError, setGpsError] = useState("");
  const [voice, setVoice] = useState(false);
  const [pick, setPick] = useState<Pick | null>(null);
  const [radius, setRadius] = useState(800);
  const [revision, setRevision] = useState(0);
  const [options, setOptions] = useState<{ scope: string; data: ProviderOptions[] }>({ scope: "", data: [] });
  const [loading, setLoading] = useState(false);
  const [apiError, setApiError] = useState("");
  const [bikeExpanded, setBikeExpanded] = useState(true);
  const [checking, setChecking] = useState(false);
  const [checkError, setCheckError] = useState("");
  const checkController = useRef<AbortController | null>(null);
  const [storageError, setStorageError] = useState(false);
  const mapPanel = useRef<HTMLDivElement>(null);
  const flowPanel = useRef<HTMLElement>(null);
  const bikePanel = useRef<HTMLDivElement>(null);
  const railPanel = useRef<HTMLElement>(null);
  const freshGps = gps && !!position && gpsAt > 0 && now - gpsAt < 30_000;
  const originCoordinates = validCoordinates(origin.coordinates);
  const bikeReady = !!originCoordinates && !!destination.coordinates;
  const rentalProvider = rentalOpen && bike ? bike.provider : undefined;
  const scope = [mode, originCoordinates?.latitude, originCoordinates?.longitude, stop.latitude, stop.longitude,
    radius, revision, rentalProvider ?? "", bikeReturned].join(":");
  const visibleOptions = options.scope === scope ? options.data : [];
  const shootingTime = getStopShootingDateTime(conditions, stop);
  const delayed = !!stop.arrivalDateTimeUtc && now > Date.parse(stop.arrivalDateTimeUtc) + 5 * 60_000;

  useEffect(() => {
    const id = window.setInterval(() => setNow(Date.now()), 10_000);
    return () => window.clearInterval(id);
  }, []);
  useEffect(() => {
    if (!storageKey) return;
    try { sessionStorage.setItem(storageKey, JSON.stringify(state)); }
    catch { setStorageError(true); }
  }, [storageKey, state]);
  useEffect(() => () => { checkController.current?.abort(); if ("speechSynthesis" in window) window.speechSynthesis.cancel(); }, []);

  useEffect(() => {
    if (!gps) return;
    if (!navigator.geolocation) { setGpsError("この端末ではGPSを利用できません"); return; }
    const id = navigator.geolocation.watchPosition(result => {
      const c = validCoordinates(result.coords);
      if (!c) return;
      setPosition({ ...c, accuracy: result.coords.accuracy, heading: result.coords.heading, speed: result.coords.speed });
      setGpsAt(Date.now()); setNow(Date.now()); setGpsError("");
      // Freeze the search center at the first fix, never query on every GPS movement.
      if (result.coords.accuracy <= 100) setState(previous =>
        !previous.origin.coordinates && previous.step === 0 && !previous.bike
          ? { ...previous, origin: { name: "現在地（出発地点）", coordinates: c } } : previous);
    }, error => { setGpsAt(0); setGpsError(error.message || "現在地を取得できません"); },
    { enableHighAccuracy: true, timeout: 15000, maximumAge: 5000 });
    return () => navigator.geolocation.clearWatch(id);
  }, [gps]);

  useEffect(() => {
    if (mode !== "シェアサイクル" || !bikeReady || bikeReturned) return;
    const controller = new AbortController();
    let alive = true;
    setLoading(true); setApiError(""); setOptions({ scope, data: [] });
    const timeout = window.setTimeout(() => {
      controller.abort();
      if (alive) { setApiError("ポート情報の取得がタイムアウトしました。更新してください。"); setLoading(false); }
    }, 25_000);
    void getProviderOptions({ latitude: originCoordinates!.latitude, longitude: originCoordinates!.longitude },
      { latitude: stop.latitude, longitude: stop.longitude }, radius, controller.signal, rentalProvider)
      .then(data => { if (alive && !controller.signal.aborted) { setOptions({ scope, data }); setNow(Date.now()); } })
      .catch(() => { if (alive && !controller.signal.aborted) setApiError("ポート情報を取得できませんでした。"); })
      .finally(() => { window.clearTimeout(timeout); if (alive && !controller.signal.aborted) setLoading(false); });
    return () => { alive = false; controller.abort(); window.clearTimeout(timeout); };
  }, [scope, mode, bikeReady, bikeReturned, originCoordinates?.latitude, originCoordinates?.longitude,
    stop.latitude, stop.longitude, radius, rentalProvider]);

  function persist(next: JourneyState) {
    setState(next);
    if (storageKey) {
      try { sessionStorage.setItem(storageKey, JSON.stringify(next)); }
      catch { setStorageError(true); }
    }
  }
  function clearProgress() {
    if (storageKey) try { sessionStorage.removeItem(storageKey); } catch { /* storage disabled */ }
  }
  function getSession() {
    return { ...session, planId: plan.id, activePlan: plan, searchConditions: conditions, currentIndex: index,
      completedStopIds: completed, shootingRecords: session.shootingRecords ?? [],
      position: freshGps ? position : null, gpsEnabled: gps, selectedMode: mode,
      phase: "moving", startedAt: session.startedAt ?? new Date().toISOString(), resumeSession: true };
  }
  function speak(title: string) {
    if (!("speechSynthesis" in window)) return;
    window.speechSynthesis.cancel();
    const utterance = new SpeechSynthesisUtterance(title);
    utterance.lang = "ja-JP"; window.speechSynthesis.speak(utterance);
  }
  function changeMode(next: TransportMode) {
    if (locked || next === mode) return;
    checkController.current?.abort(); setChecking(false); setCheckError("");
    setPick(null); setBikeExpanded(true);
    persist({ ...state, mode: next, step: 0, bike: null });
  }
  function setOrigin(c: Coordinates, name: string) {
    if (locked) return;
    checkController.current?.abort(); setChecking(false); setCheckError("");
    persist({ ...state, origin: { name, coordinates: c }, bike: null, step: 0 });
    setBikeExpanded(true); setPick(null);
  }
  function beginPick(target: Pick) {
    setPick(target); mapPanel.current?.scrollIntoView({ behavior: "smooth", block: "start" });
  }
  function handlePick(c: Coordinates) {
    if (pick === "origin") setOrigin(c, "地図で指定した出発地点");
    else if (pick && mode === "鉄道" && step === 0) {
      const side = pick === "railFrom" ? "from" : "to";
      persist({ ...state, rail: { ...rail, [side]: { ...rail[side], coordinates: c } } });
      setPick(null);
    }
  }
  function changeStation(side: "from" | "to", name: string) {
    if (step !== 0) return;
    setPick(null);
    persist({ ...state, rail: { ...rail, [side]: { name, coordinates: null } } });
  }
  function showFlow() { window.requestAnimationFrame(() => flowPanel.current?.scrollIntoView({ block: "start", behavior: "smooth" })); }
  function chooseBike(journey: BikeJourney) {
    if (locked || loading || !validPair(journey.rent, journey.drop)) return;
    checkController.current?.abort(); setChecking(false); setCheckError("");
    persist({ ...state, bike: journey, step: 0 });
    setBikeExpanded(false); setPick(null); showFlow();
    if (voice) speak("貸出ポートへ歩いてください。" + journey.rent.station.information.name);
  }
  function replaceReturn(port: PortChoice) {
    if (!bike || !rentalOpen || port.station.information.provider !== bike.provider || !isUsable(port, "return")) return;
    checkController.current?.abort(); setChecking(false); setCheckError("");
    persist({ ...state, bike: { ...bike, drop: port }, step: 2 });
    setBikeExpanded(false); showFlow();
    if (voice) speak("返却ポートを変更しました。" + port.station.information.name);
  }
  async function refreshSelected() {
    if (!bike || checking) return;
    const original = bike;
    const ctl = new AbortController();
    checkController.current?.abort(); checkController.current = ctl;
    setChecking(true); setCheckError("");
    const timeout = window.setTimeout(() => {
      ctl.abort();
      if (checkController.current === ctl) { setChecking(false); setCheckError("ポート情報の更新がタイムアウトしました。"); }
    }, 20_000);
    try {
      const results = await Promise.allSettled([
        getStationDetail(original.rent, ctl.signal), getStationDetail(original.drop, ctl.signal),
      ]);
      if (ctl.signal.aborted) return;
      const updated = { ...original, rent: results[0].status === "fulfilled" ? results[0].value : original.rent,
        drop: results[1].status === "fulfilled" ? results[1].value : original.drop };
      setState(previous => {
        if (previous.bike?.rent.station.station_key !== original.rent.station.station_key ||
            previous.bike?.drop.station.station_key !== original.drop.station.station_key) return previous;
        return { ...previous, bike: updated };
      });
      setNow(Date.now());
      if (results.some(r => r.status === "rejected")) setCheckError("一部の情報を更新できません。表示中の取得値を利用確定とみなさないでください。");
    } finally {
      window.clearTimeout(timeout);
      if (checkController.current === ctl && !ctl.signal.aborted) setChecking(false);
    }
  }
  function advance() {
    if (!active || (mode === "鉄道" && !railReady)) return;
    if (step === steps.length - 1) {
      if (rentalOpen) return;
      clearProgress();
      navigate("/navigation/" + plan.id, { state: { ...getSession(), phase: "shooting" } });
      return;
    }
    const next = step + 1;
    persist({ ...state, step: next }); showFlow();
    if (voice) speak(steps[next].title + "。" + steps[next].to.name);
  }
  function footerAction() {
    if (stepCanAdvance) { advance(); return; }
    if (mode === "鉄道") railPanel.current?.scrollIntoView({ block: "start", behavior: "smooth" });
    else if (mode === "シェアサイクル") {
      if (!bikeReady) beginPick("origin");
      else bikePanel.current?.scrollIntoView({ block: "start", behavior: "smooth" });
    }
  }
  function end() {
    const message = rentalOpen ? "自転車は未返却です。ナビを終了しても貸出は終了しません。終了してよいですか？" :
      "撮影ナビゲーションを終了しますか？";
    if (!window.confirm(message)) return;
    // Keep open rental progress in this tab if the user intentionally ends the guide.
    if (!rentalOpen) clearProgress();
    navigate("/completion", { replace: true, state: { ...getSession(), finishedAt: new Date().toISOString() } });
  }

  const markers: MobilityMarker[] = [
    { id: "origin", place: origin, kind: "origin", selected: true },
    { id: "destination", place: destination, kind: "destination", selected: true, detail: "撮影地点 " + (index + 1) },
  ];
  if (mode === "鉄道") {
    markers.push({ id: "rail-from", place: rail.from, kind: "rail", label: "乗", selected: true },
      { id: "rail-to", place: rail.to, kind: "rail", label: "降", selected: true });
  }
  if (mode === "シェアサイクル") {
    function addPort(port: PortChoice, purpose: "rent" | "return", selected: boolean) {
      const provider = port.station.information.provider;
      const status = purpose === "rent" ? port.station.status?.num_bikes_available : port.station.status?.num_docks_available;
      const id = purpose + ":" + port.station.station_key;
      const existing = markers.findIndex(m => m.id === id);
      const value: MobilityMarker = { id, place: portPlace(port), kind: purpose, selected, provider,
        detail: providerNames[provider] + " · " + (purpose === "rent" ? "貸出 " : "返却 ") + (status ?? "不明") + (purpose === "rent" ? "台" : "枠") +
          " · " + availabilityText(port, purpose, now) };
      if (existing < 0) markers.push(value); else if (selected) markers[existing] = value;
    }
    if (bikeExpanded || !bike) for (const entry of visibleOptions) {
      if (!rentalOpen) entry.rent.slice(0, 4).forEach(p => addPort(p, "rent", false));
      entry.drop.slice(0, 4).forEach(p => addPort(p, "return", false));
    }
    if (bike) { addPort(bike.rent, "rent", true); addPort(bike.drop, "return", true); }
  }
  const toCoordinates = active?.to.coordinates;
  const nearDistance = freshGps && position && toCoordinates ? straightDistance(position, toCoordinates) : null;
  const stepCanAdvance = !!active && (mode !== "鉄道" || railReady);
  const ActiveIcon = active ? icons[active.kind] : Bike;
  const directionMode = active?.kind === "rail" ? "transit" : active?.kind === "cycle" ? "bicycling" : "walking";
  const directionLink = active && active.from && (mode !== "鉄道" || railReady)
    ? directionsUrl(freshGps && active.kind !== "rail" ? null : (active.from.coordinates || active.from.name !== "出発地点") ? active.from : null, active.to, directionMode) : null;
  return <main className="mobility-page">
    <header className="mob-header">
      <button type="button" className="mob-icon-button" aria-label="プラン詳細へ戻る" disabled={rentalOpen}
        onClick={() => navigate("/plans/" + plan.id, { state: { ...session, activePlan: plan, searchConditions: conditions, resultSource: plan.source ?? "sample" } })}><ArrowLeft size={22}/></button>
      <div><span>移動ナビ</span><h1>{stop.name}</h1></div>
      <button className="mob-end" type="button" onClick={end}>終了</button>
    </header>
    <div className="mob-layout">
      <div className="mob-map-panel" ref={mapPanel}>
        <MapBoundary><Suspense fallback={<div className="mob-map-fallback">地図を読み込み中…</div>}>
          <MobilityMap markers={markers} steps={steps} activeIndex={step}
            currentPosition={freshGps ? position : null} picking={!!pick} onPick={handlePick}/>
        </Suspense></MapBoundary>
        {pick && <div className="mob-pick-banner" role="status">
          地図をタップして{pick === "origin" ? "出発地点" : pick === "railFrom" ? "乗車駅" : "下車駅"}を指定
          <button type="button" onClick={() => setPick(null)}>取消</button>
        </div>}
        <div className="mob-map-top">
          <div className="mob-map-chip"><span className={"mob-gps-dot " + (freshGps ? "on" : "")}/>{freshGps ? "GPS取得済み" : gps ? "GPS待機中" : "GPS未取得"}</div>
          {mode === "シェアサイクル" && <div className="mob-map-chip mob-provider-key"><span><Bike size={13}/>HELLO</span><span><Bike size={13}/>ドコモ</span></div>
          }
          {mode === "シェアサイクル" && <div className="mob-map-chip mob-port-role-key"><span>↗ 貸出</span><span>↙ 返却</span></div>}
        </div>
      </div>
      <div className="mob-panel">
        <div className="mob-scroll">
          <div className="mob-section-head mob-destination">
            <div><p>次の撮影地点 · {index + 1}/{plan.stops.length}</p><h2>{stop.name}</h2></div>
            {shootingTime && <div className="mob-time"><span>撮影予定</span><strong>{stop.shootingDateTimeUtc ? formatStopTime(shootingTime) : clock.format(new Date(shootingTime))}</strong></div>}
          </div>
          <div className="mob-mode-tabs" role="group" aria-label="移動手段">
            {transports.filter(t => allowed.includes(t.mode)).map(({ mode: item, Icon }) =>
              <button type="button" key={item} aria-pressed={mode === item} disabled={locked && mode !== item} onClick={() => changeMode(item)}>
                <Icon size={23}/><span>{item === "シェアサイクル" ? "シェアサイクル" : item}</span></button>)}
          </div>
          {rentalOpen && <p className="mob-warning">貸出中 · 返却完了を確認するまで移動手段を切り替えられません。</p>}
          {storageError && <p className="mob-warning">進行状況を端末に保存できません。移動中はページを閉じないでください。</p>}
          <div className="mob-origin">
            <div><MapPin size={17}/><span>{origin.name}<small>{pointLabel(origin)}</small></span></div>
            <button className="mob-secondary" type="button" disabled={locked || step > 0} onClick={() => beginPick("origin")}>地図で変更</button>
          </div>
          <div className="mob-quick">
            <button type="button" className="mob-secondary" onClick={() => { setGps(!gps); if (gps) setGpsAt(0); }}>
              <Navigation size={17}/>{gps ? "GPS停止" : "現在地取得"}</button>
            {freshGps && !locked && step === 0 && position &&
              <button type="button" className="mob-secondary" onClick={() => setOrigin(position, "現在地（出発地点）")}>出発地点に設定</button>}
            <button type="button" className="mob-secondary" onClick={() => {
              if (voice) { if ("speechSynthesis" in window) window.speechSynthesis.cancel(); setVoice(false); }
              else { setVoice(true); if (active) speak(active.title + "。" + active.to.name); }
            }} disabled={!("speechSynthesis" in window)} aria-pressed={voice}>
              {voice ? <Volume2 size={17}/> : <VolumeX size={17}/>}音声 {voice ? "ON" : "OFF"}</button>
            <button type="button" className="mob-secondary" disabled={rentalOpen} onClick={() => navigate("/replan/" + plan.id, { state: getSession() })}>
              <RefreshCw size={16}/>再計算</button>
          </div>
          {delayed && <p role="status" className="mob-warning">撮影予定から遅れが生じる可能性があります。{rentalOpen ? "返却完了後に再計算してください。" : "再計算で現在時刻に合う撮影候補を探せます。"}</p>}
          {gpsError && <p role="status" className="mob-warning">{gpsError}</p>}

          <section className="mob-flow" ref={flowPanel}>
            <div className="mob-section-head"><h2>移動の流れ</h2>
              <span>{steps.length ? Math.min(step + 1, steps.length) + " / " + steps.length : mode === "鉄道" ? "駅未設定" : "ポート未選択"}</span></div>
            <div className="mob-flow-strip" aria-label="移動の全行程">
              {flowPreview[mode].map((label, i) => <div className="mob-flow-part" key={i}>
                {i > 0 && <ChevronRight size={13} className="mob-flow-arrow"/>}
                <span className={i === step && steps.length ? "active" : i < step ? "done" : ""}>{i < step ? <Check size={12}/> : null}{label}</span>
              </div>)}
            </div>
            {active && <div className="mob-current">
              <div className="mob-active-icon"><ActiveIcon size={27}/></div>
              <div className="mob-current-text"><small>次にすること · {stepLabels[active.kind]}</small>
                <h3>{active.title}</h3><strong>{active.to.name}</strong>
                {nearDistance !== null && <p>現在地から直線 {distanceLabel(nearDistance)}</p>}
                {(active.kind === "rent" || active.kind === "return") && <p>事業者アプリで{active.kind === "rent" ? "借りてから" : "返してから"}確認してください。</p>}
              </div>
            </div>}
            {directionLink && <a className="mob-external" href={directionLink} target="_blank" rel="noopener noreferrer">
              <Navigation size={17}/>この区間の経路を地図で開く<ExternalLink size={15}/></a>}
            {steps.length > 0 && <ol className="mob-timeline">
              {steps.map((item, i) => {
                const Icon = icons[item.kind];
                return <li key={i} className={i === step ? "active" : i < step ? "done" : ""} aria-current={i === step ? "step" : undefined}>
                  <div className="mob-step-icon">{i < step ? <Check size={17}/> : <Icon size={17}/>}</div>
                  <div><strong>{item.title}</strong>
                    <small>{item.kind === "rail" ? item.from?.name + " → " + item.to.name : item.to.name}</small></div>
                  <span>{i < step ? "完了" : i === step ? "現在" : ""}</span>
                </li>;
              })}
              <li className="mob-final-step"><div className="mob-step-icon"><Camera size={17}/></div><div><strong>撮影</strong><small>{stop.name}</small></div></li>
            </ol>}
          </section>

          {mode === "シェアサイクル" && bike && <section className="mob-selected">
            <div className="mob-section-head"><div><h2>{providerNames[bike.provider]}</h2><p>選択した貸出・返却ポート</p></div>
              <button type="button" className="mob-icon-button" disabled={checking} aria-label="選択したポートの状況を更新"
                onClick={() => void refreshSelected()}><RefreshCw size={18} className={checking ? "mob-spin" : ""}/></button></div>
            <PortSummary port={bike.rent} purpose="rent" now={now}/>
            <PortSummary port={bike.drop} purpose="return" now={now}/>
            {checkError && <p className="mob-warning" role="alert">{checkError}</p>}
            {step < 2 && (!isUsable(bike.rent, "rent", now) || !isUsable(bike.drop, "return", now)) &&
              <p className="mob-warning">選択ポートの空き状況を再確認してください。台数・返却枠は確保されていません。</p>}
            {rentalOpen && !isUsable(bike.drop, "return", now) && <p className="mob-warning">返却可否が確認できません。更新するか、同じ事業者の別ポートを選択してください。</p>}
            {!bikeReturned && <button type="button" className="mob-secondary mob-full" aria-expanded={bikeExpanded} onClick={() => setBikeExpanded(!bikeExpanded)}>
              {rentalOpen ? "別の返却ポートを見る" : "他の事業者・ポートを見る"}<ChevronDown size={17}/></button>}
          </section>}
          {mode === "シェアサイクル" && !bikeReturned && (!bike || bikeExpanded) &&
            <div ref={bikePanel}><BikePortPlanner options={visibleOptions} now={now} pending={bikeReady && (loading || options.scope !== scope && !apiError)}
              error={apiError} radius={radius} setRadius={setRadius} refresh={() => setRevision(r => r + 1)}
              selected={bike} rentedProvider={rentalProvider ?? null} onSelect={chooseBike} onChangeReturn={replaceReturn} ready={bikeReady}/></div>}

          {mode === "鉄道" && <section className="mob-rail" ref={railPanel}>
            <div className="mob-section-head"><div><h2>乗車・下車駅</h2><p>外部の乗換案内で確認し、駅を設定</p></div><TrainFront size={23}/></div>
            <a className="mob-external" href={directionsUrl(origin.coordinates || origin.name !== "出発地点" ? origin : null, destination, "transit")}
              target="_blank" rel="noopener noreferrer">鉄道を含む経路・乗換案内を開く<ExternalLink size={16}/></a>
            <StationInput label="乗車駅" station={rail.from} disabled={step > 0} onChange={name => changeStation("from", name)} onPick={() => beginPick("railFrom")}/>
            <StationInput label="下車駅" station={rail.to} disabled={step > 0} onChange={name => changeStation("to", name)} onPick={() => beginPick("railTo")}/>
            {!railReady && <p className="mob-warning">乗車駅と下車駅をそれぞれ入力してください。</p>}
            <p className="mob-note">鉄道の駅・運行時刻・運賃はバックエンド未提供です。駅名は手動設定で、時刻・乗換・実際の経路は外部地図の案内を確認してください。</p>
          </section>}
          <p className="mob-note">撮影予定時刻は選択中のプランです。移動手段を変更した場合は必要に応じて再計算してください。</p>
        </div>
        <footer className="mob-footer">
          <button className="mob-primary" type="button" onClick={footerAction}>
            {active && stepCanAdvance ? active.confirm : mode === "鉄道" ? "乗車・下車駅を設定" : bikeReady ? "シェアサイクル候補を見る" : "出発地点を地図で指定"}
            <ArrowRight size={20}/></button>
        </footer>
      </div>
    </div>
  </main>;
}
