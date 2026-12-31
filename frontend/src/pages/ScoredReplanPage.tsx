import { lazy, Suspense, useEffect, useRef, useState } from "react";
import { useNavigate, useLocation } from "react-router-dom";
import { ArrowLeft, Navigation, RefreshCw, MapPin } from "lucide-react";
import type { Plan } from "../mocks/mockPlans";
import type { SearchConditions } from "../service/shootingApi";
import type { StartCoordinates } from "../components/StartLocationMap";
import { generateScoredPlans, validOrigin, walkMinutes } from "../utils/scoredItinerary";
import { formatStopTime } from "../utils/shootingDateTime";
import "../styles/ScoredReplanPage.css";

const MapPicker = lazy(() => import("../components/StartLocationMap"));
type Session = {
  activePlan: Plan; searchConditions: SearchConditions; completedStopIds?: string[];
  phase?: string; position?: StartCoordinates | null; [key: string]: unknown;
};

export default function ScoredReplanPage() {
  const navigate = useNavigate();
  const session = useLocation().state as Session;
  const plan = session.activePlan;
  const completed = plan.stops.filter(s => session.completedStopIds?.includes(s.id));
  const remaining = plan.stops.filter(s => !session.completedStopIds?.includes(s.id));
  const [origin, setOrigin] = useState<StartCoordinates | null>(null);
  const [originName, setOriginName] = useState("");
  const [map, setMap] = useState(false);
  const [gpsBusy, setGpsBusy] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [progress, setProgress] = useState("");
  const [results, setResults] = useState<Plan[] | null>(null);
  const [selected, setSelected] = useState("");
  const controller = useRef<AbortController | null>(null);
  const mounted = useRef(true);
  useEffect(() => { mounted.current = true; return () => { mounted.current = false; controller.current?.abort(); }; }, []);
  const choice = results?.find(p => p.id === selected);

  function back() {
    controller.current?.abort();
    navigate((session.phase === "shooting" ? "/navigation/" : "/movement/") + plan.id,
      { state: session, replace: true });
  }

  function selectOrigin(value: StartCoordinates, name: string) {
    setOrigin(value); setOriginName(name); setResults(null); setError("");
  }
  function gps() {
    if (!navigator.geolocation) { setError("現在地取得に対応していません。地図から指定してください。"); return; }
    setGpsBusy(true); setError("");
    navigator.geolocation.getCurrentPosition(p => {
      if (!mounted.current) return;
      setGpsBusy(false);
      selectOrigin({ latitude: p.coords.latitude, longitude: p.coords.longitude, accuracy: p.coords.accuracy }, "現在地");
    }, () => {
      if (!mounted.current) return;
      setGpsBusy(false); setError("現在地を取得できません。地図で指定してください。");
    }, { enableHighAccuracy: true, timeout: 15000, maximumAge: 0 });
  }
  async function recalculate() {
    if (!validOrigin(origin) || busy) return;
    controller.current?.abort();
    const next = new AbortController(); controller.current = next;
    setBusy(true); setError(""); setResults(null);
    // Actual user-device current time, rounded up to the next whole minute.
    const start = Math.ceil(Date.now() / 60_000) * 60_000;
    try {
      const plans = await generateScoredPlans(session.searchConditions ?? {}, next.signal, setProgress, {
        origin: { latitude: origin.latitude, longitude: origin.longitude, name: originName },
        start,
        omit: { candidateIds: completed.flatMap(s => s.candidateId ? [s.candidateId] : []),
          landmarkIds: completed.flatMap(s => s.landmarkId ? [s.landmarkId] : []) },
      });
      if (next.signal.aborted) return;
      setResults(plans); setSelected(plans[0]?.id ?? "");
    } catch (err) {
      if (!next.signal.aborted) setError(err instanceof Error ? err.message : "再計算に失敗しました。");
    } finally { if (!next.signal.aborted) setBusy(false); }
  }
  function adopt() {
    if (!choice) return;
    const first = choice.stops[0];
    const now = Date.now();
    const arrival = Math.max(Date.parse(first.arrivalDateTimeUtc!), now + walkMinutes(choice.origin!, first) * 60_000);
    const prep = (first.prepMinutes ?? 0) * 60_000;
    if (arrival + prep > Date.parse(first.shootingDateTimeUtc!)) {
      setError("最初の撮影予定に間に合わない可能性があります。現在時刻でもう一度再計算してください。"); return;
    }
    const revisedFirst = { ...first, arrivalDateTimeUtc: new Date(arrival).toISOString(),
      waitMinutes: Math.max(0, Math.floor((Date.parse(first.shootingDateTimeUtc!) - arrival - prep)/60_000)) };
    const doneIds = new Set(completed.map(s => s.id));
    const next: Plan = { ...choice, id: plan.id, title: choice.title + "（再計算）",
      stops: [...completed, revisedFirst, ...choice.stops.slice(1)],
      legs: [...plan.legs.filter(l => doneIds.has(l.fromStopId) && doneIds.has(l.toStopId)), ...choice.legs] };
    navigate("/movement/" + plan.id, { replace: true, state: {
      ...session, activePlan: next, plans: [next], currentIndex: completed.length,
      completedStopIds: [...doneIds], selectedMode: "徒歩", phase: "moving", position: null,
      resumeSession: true,
    } });
  }

  return <main className="sr-page">
    <header className="sr-header"><button onClick={back} aria-label="ナビに戻る"><ArrowLeft size={22}/></button><h1>撮影ルートを再計算</h1></header>
    <div className="sr-content">
      <section className="sr-card"><h2>現在の撮影予定</h2>
        <p className="sr-muted">{completed.length}地点 撮影済み · {remaining.length}地点 残り</p>
        {remaining.map(s => <div className="sr-row" key={s.id}><span>{s.name}</span><strong>{s.shootingDateTimeUtc ? formatStopTime(s.shootingDateTimeUtc) : ""}</strong></div>)}
      </section>
      <section className="sr-card"><h2>現在地</h2><p className="sr-muted">今から到達できる撮影候補を探します。</p>
        <div className="sr-actions"><button disabled={busy || gpsBusy} onClick={gps}><Navigation size={18}/>{gpsBusy ? "取得中…" : "GPSで取得"}</button>
          <button disabled={busy || gpsBusy} onClick={() => setMap(v => !v)}><MapPin size={18}/>地図で指定</button></div>
        {map && <Suspense fallback={<p>地図を準備中…</p>}><MapPicker selected={origin} onSelect={p => { if (!busy) selectOrigin(p, "地図で指定した現在地"); }}/></Suspense>}
        {origin && <p className="sr-muted">{originName} {origin.latitude.toFixed(5)}, {origin.longitude.toFixed(5)}</p>}
        <button className="sr-primary" disabled={busy || gpsBusy || !origin} onClick={() => void recalculate()}><RefreshCw size={18}/>{busy ? "再計算中…" : "現在時刻で検索"}</button>
        {busy && <p role="status">{progress}</p>}
        {error && <p className="sr-warning" role="alert">{error}</p>}
      </section>
      {results && <section className="sr-card"><h2>新しい撮影候補</h2>
        {!results.length && <p>到達可能な候補が見つかりませんでした。元の予定に戻るか、現在地を変更して再検索してください。</p>}
        {results.map(p => <button type="button" className="sr-option" key={p.id} aria-pressed={p.id === selected} onClick={() => setSelected(p.id)}>
          <span className="sr-option-title"><strong>{p.title}</strong><b>{p.scoreAverage?.toFixed(1)}点</b></span>
          <span className="sr-muted">残り約{p.duration}分 · 徒歩約{p.totalWalkMinutes}分 · {p.stops.length}地点</span>
          {p.stops.map(s => <span key={s.id} className="sr-row"><span>{s.name}</span><strong>{formatStopTime(s.shootingDateTimeUtc!)} · {s.score?.toFixed(1)}点</strong></span>)}
          {p.stops.some(s => !s.weatherAvailable) && <small>一部気象情報なし（満点85点）</small>}
        </button>)}
        <p className="sr-muted">移動時間は概算。撮影済みの地点・記録は保持されます。撮影可能性は5分間隔の評価です。</p>
      </section>}
    </div>
    <footer className="sr-footer"><button onClick={back}>元の予定に戻る</button><button className="sr-primary" disabled={!choice || busy} onClick={adopt}>新しいルートで進む</button></footer>
  </main>;
}
