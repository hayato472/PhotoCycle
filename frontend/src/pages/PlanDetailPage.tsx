import { Component, lazy, Suspense, useRef, useState, type ReactNode } from "react";
import { useNavigate, useParams, useLocation } from "react-router-dom";
import {
  ArrowLeft, Bike, Box, Camera, Check, ChevronRight, Clock, Footprints,
  Map as MapIcon, Moon, Navigation, Sun, Sunset, TrainFront,
} from "lucide-react";
import { mockPlans } from "../mocks/mockPlans";
import { getShootingDateTime } from "../utils/shootingDateTime";
import "../styles/PlanDetailPage.css";

const PlanMap = lazy(() => import("../components/PlanMap"));
const ShootingPreview3D = lazy(() => import("../components/ShootingPreview3D"));

const modes = [
  { id: "plan", label: "撮影時刻", Icon: Clock },
  { id: "day", label: "昼", Icon: Sun },
  { id: "dusk", label: "夕方", Icon: Sunset },
  { id: "night", label: "夜", Icon: Moon },
] as const;
const transport = { 徒歩: Footprints, シェアサイクル: Bike, 鉄道: TrainFront };
const clock = new Intl.DateTimeFormat("ja-JP", {
  timeZone: "Asia/Tokyo", hour: "2-digit", minute: "2-digit", hourCycle: "h23",
});

// 地図ライブラリの取得に失敗しても、時刻表やナビは操作できるようにする。
class MapBoundary extends Component<{ children: ReactNode }> {
  state = { failed: false };
  static getDerivedStateFromError() { return { failed: true }; }
  render() {
    return this.state.failed
      ? <p className="trip-loading" role="alert">地図を開けません。通信環境を確認して、ページを再読み込みしてください。</p>
      : this.props.children;
  }
}

export default function PlanDetailPage() {
  const { planId } = useParams();
  return <Trip key={planId} />;
}

function Trip() {
  const { planId } = useParams();
  const navigate = useNavigate();
  const { state } = useLocation();
  const conditions = state?.searchConditions ?? state;
  const plan = mockPlans.find(item => item.id === planId);
  const [index, setIndex] = useState(0);
  const [route, setRoute] = useState(false);
  const [mode, setMode] = useState<typeof modes[number]["id"]>(
    getShootingDateTime(conditions, 0) ? "plan" : "night",
  );
  const panel = useRef<HTMLElement>(null);
  const [today] = useState(() => new Date(Date.now() + 9 * 3600_000).toISOString().slice(0, 10));

  if (!plan?.stops.length) {
    return <main className="trip"><p>撮影プランが見つかりません。</p>
      <button onClick={() => navigate("/plans")}>プラン一覧に戻る</button></main>;
  }

  const stop = plan.stops[index];
  const datetime = getShootingDateTime(conditions, stop.arrivalOffset);
  const date = datetime ? new Date(Date.parse(datetime) + 9 * 3600_000).toISOString().slice(0, 10) : today;
  const showTime = (offset: number) => {
    const iso = getShootingDateTime(conditions, offset);
    return iso ? clock.format(new Date(iso)) : `出発${offset}分後`;
  };

  function selectSpot(i: number) {
    setIndex(i);
    setRoute(false);
    if (window.matchMedia("(max-width: 899px)").matches) {
      panel.current?.scrollIntoView({ block: "start" });
      panel.current?.focus({ preventScroll: true });
    }
  }

  return (
    <main className="trip">
      <header className="trip-header">
        <button aria-label="プラン一覧に戻る"
          onClick={() => navigate("/plans", { state: { ...conditions, selectedPlanId: plan.id } })}>
          <ArrowLeft size={21} />
        </button>
        <h1>撮影プラン詳細</h1><span className="step-index">3 / 3</span>
      </header>
      <div className="trip-body">
        <section className="trip-summary">
          <h2>{plan.title}</h2>
          <span><Clock size={17}/>{plan.duration}分</span>
          <span><Camera size={17}/>{plan.stops.length}地点</span>
          <span>{plan.transport}</span>
        </section>
        <div className="trip-grid">
          <section className="trip-stage" ref={panel} tabIndex={-1} aria-label="撮影地点の地図">
            <div className="trip-switch" role="group" aria-label="地図の種類">
              <button aria-pressed={!route} onClick={() => setRoute(false)}><Box size={19}/>3Dで見る</button>
              <button aria-pressed={route} onClick={() => setRoute(true)}><MapIcon size={19}/>ルート地図</button>
            </div>
            <div className="trip-title" aria-live="polite">
              <h2>{route ? "撮影ルート" : stop.name}</h2>
              <span>{route ? plan.stops.length + "地点" : showTime(stop.arrivalOffset) + " 撮影"}</span>
            </div>
            {!route && <div className="trip-times" role="group" aria-label="景色の時間帯">
              {modes.map(({ id, label, Icon }) =>
                <button key={id} disabled={id === "plan" && !datetime}
                  aria-pressed={mode === id} onClick={() => setMode(id)}>
                  <Icon size={18} />{label}
                </button>
              )}
            </div>}
            <MapBoundary key={String(route)}>
              <Suspense fallback={<div className="trip-loading" role="status">地図を準備しています…</div>}>
                {route
                  ? <PlanMap plan={plan} />
                  : <ShootingPreview3D stop={stop} shootingDateTime={datetime}
                      targetBody={conditions?.targetBody ?? "auto"} previewMode={mode} previewDate={date}/>}
              </Suspense>
            </MapBoundary>
            {!route && <>
              <p className="trip-hint">{datetime
                ? "時間帯を変えても撮影予定は変わりません。"
                : "撮影時刻を見るには、撮影条件で日時を指定してください。"}</p>
              <div className="trip-tip">
                <strong><Camera size={18}/>撮影のポイント</strong>
                <p>{stop.reason}。撮影時間は{stop.shootingMinutes}分です。</p>
                <details><summary>撮影地点の座標</summary>
                  緯度 {stop.latitude.toFixed(5)}　経度 {stop.longitude.toFixed(5)}
                </details>
              </div>
            </>}
          </section>
          <section className="trip-itinerary">
            <h2>撮影スケジュール</h2>
            <p className="trip-hint">地点を選ぶと、その場所の景色が見られます。</p>
            <ol>
              {plan.stops.map((item, i) => {
                const leg = plan.legs.find(l => l.fromStopId === item.id && l.toStopId === plan.stops[i + 1]?.id);
                const Icon = leg && transport[leg.mode];
                const selected = index === i && !route;
                return (
                  <li key={item.id}>
                    <button aria-pressed={selected} aria-label={item.name + "の3Dを見る " + showTime(item.arrivalOffset)}
                      onClick={() => selectSpot(i)}>
                      <span>{i + 1}</span>
                      <span><strong>{item.name}</strong>
                        <small>{showTime(item.arrivalOffset)} ・ 撮影{item.shootingMinutes}分 ・ {item.composition}</small></span>
                      {selected ? <Check size={20}/> : <ChevronRight size={20}/>}
                    </button>
                    {leg && Icon && <div className="trip-leg"><Icon size={18}/>{leg.mode}で{leg.duration}分</div>}
                  </li>
                );
              })}
            </ol>
            <p className="trip-hint">横浜のサンプルプランです。景色・雲・夜間の照明はシミュレーションです。</p>
          </section>
        </div>
      </div>
      <footer className="trip-footer">
        <button className="trip-start" onClick={() => navigate(`/movement/${plan.id}`, {
          state: {
            planId: plan.id, activePlan: plan, searchConditions: conditions,
            completedStopIds: [], shootingRecords: [], currentIndex: 0, phase: "moving",
            startedAt: new Date().toISOString(),
          },
        })}>
          <Navigation size={20}/>最初の地点へ向かう
        </button>
      </footer>
    </main>
  );
}
