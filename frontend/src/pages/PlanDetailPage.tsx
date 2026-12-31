import { Component, lazy, Suspense, useRef, useState, type ReactNode } from "react";
import { useNavigate, useParams, useLocation } from "react-router-dom";
import {
  ArrowLeft, Bike, Box, Camera, Check, ChevronRight, Clock, Footprints,
  Map as MapIcon, Moon, Navigation, Sun, Sunset, TrainFront,
} from "lucide-react";
import { mockPlans, type Plan, type Stop } from "../mocks/mockPlans";
import { getShootingDateTime, getStopShootingDateTime, formatStopTime } from "../utils/shootingDateTime";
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
  const plan: Plan | undefined = state?.activePlan?.id === planId ? state.activePlan
    : (state?.plans as Plan[] | undefined)?.find(item => item.id === planId)
    ?? (state?.resultSource === "scored" ? undefined : mockPlans.find(item => item.id === planId));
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

  const stop = plan.stops[Math.min(index, plan.stops.length - 1)];
  const datetime = getStopShootingDateTime(conditions, stop);
  const date = datetime ? new Date(Date.parse(datetime) + 9 * 3600_000).toISOString().slice(0, 10) : today;
  const showTime = (item: Stop) => {
    const iso = getStopShootingDateTime(conditions, item);
    return iso ? (item.shootingDateTimeUtc ? formatStopTime(iso) : clock.format(new Date(iso))) : `出発${item.arrivalOffset}分後`;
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
          onClick={() => navigate("/plans", { state: { searchConditions: conditions, plans: state?.plans ?? [plan], resultSource: plan.source ?? "sample", selectedPlanId: plan.id } })}>
          <ArrowLeft size={21} />
        </button>
        <h1>撮影プラン詳細</h1><span className="step-index">3 / 3</span>
      </header>
      <div className="trip-body">
        <section className="trip-summary">
          <h2>{plan.title}</h2>
          <span><Clock size={17}/>{state?.completedStopIds?.length ? "残り約" : ""}{plan.duration}分</span>
          <span><Camera size={17}/>{plan.stops.length}地点</span>
          <span>{plan.transport}</span>
          {plan.scoreAverage !== undefined && <span>平均 {plan.scoreAverage.toFixed(1)}点</span>}
        </section>
        <div className="trip-grid">
          <section className="trip-stage" ref={panel} tabIndex={-1} aria-label="撮影地点の地図">
            <div className="trip-switch" role="group" aria-label="地図の種類">
              <button aria-pressed={!route} onClick={() => setRoute(false)}><Box size={19}/>3Dで見る</button>
              <button aria-pressed={route} onClick={() => setRoute(true)}><MapIcon size={19}/>ルート地図</button>
            </div>
            <div className="trip-title" aria-live="polite">
              <h2>{route ? "撮影ルート" : stop.name}</h2>
              <span>{route ? plan.stops.length + "地点" : showTime(stop) + " 撮影"}</span>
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
                      targetBody={stop.shootingBody ?? conditions?.targetBody ?? "auto"} previewMode={mode} previewDate={date}/>}
              </Suspense>
            </MapBoundary>
            {!route && <>
              <p className="trip-hint">{datetime
                ? "時間帯を変えても撮影予定は変わりません。"
                : "撮影時刻を見るには、撮影条件で日時を指定してください。"}</p>
              <div className="trip-tip">
                <strong><Camera size={18}/>撮影のポイント</strong>
                <p>{stop.reason}。撮影時間は{stop.shootingMinutes}分です。</p>
                {stop.score !== undefined && <p>撮影スコア {stop.score.toFixed(1)} / 100 · {stop.weatherAvailable ? "気象評価あり" : "気象未取得（満点85点）"}。{stop.accessVerified !== true && "立入り可否未確認。"}</p>}
                {stop.arrivalDateTimeUtc && <p>到着 {formatStopTime(stop.arrivalDateTimeUtc)} · 準備{stop.prepMinutes}分 · 待ち{stop.waitMinutes}分</p>}
                <details><summary>撮影地点の座標</summary>
                  緯度 {stop.latitude.toFixed(5)}　経度 {stop.longitude.toFixed(5)}
                </details>
              </div>
            </>}
          </section>
          <section className="trip-itinerary">
            <h2>撮影スケジュール</h2>
            <p className="trip-hint">地点を選ぶと、その場所の景色が見られます。</p>
            {plan.origin && <p className="trip-hint">出発：{plan.origin.name} · {plan.planningStartUtc && formatStopTime(plan.planningStartUtc)}</p>}
            <ol>
              {plan.stops.map((item, i) => {
                const leg = plan.legs.find(l => l.fromStopId === item.id && l.toStopId === plan.stops[i + 1]?.id);
                const Icon = leg && transport[leg.mode];
                const selected = index === i && !route;
                return (
                  <li key={item.id}>
                    <button aria-pressed={selected} aria-label={item.name + "の3Dを見る " + showTime(item)}
                      onClick={() => selectSpot(i)}>
                      <span>{i + 1}</span>
                      <span><strong>{item.name}</strong>
                        <small>{showTime(item)} ・ 撮影{item.shootingMinutes}分 ・ {item.composition}{item.score !== undefined && " · " + item.score.toFixed(1) + "点"}</small>
                        {item.arrivalDateTimeUtc && <small>到着 {formatStopTime(item.arrivalDateTimeUtc)} · 準備{item.prepMinutes}分</small>}</span>
                      {selected ? <Check size={20}/> : <ChevronRight size={20}/>}
                    </button>
                    {leg && Icon && <div className="trip-leg"><Icon size={18}/>{leg.mode}で{leg.duration}分</div>}
                  </li>
                );
              })}
            </ol>
            <p className="trip-hint">{plan.source === "scored" ? "バックエンドの時刻別スコアによる候補。移動時間は概算・地形遮蔽は未評価です。撮影の成功を保証しません。" : "横浜のサンプルプランです。景色・雲・夜間の照明はシミュレーションです。"}</p>
          </section>
        </div>
      </div>
      <footer className="trip-footer">
        <button className="trip-start" onClick={() => navigate(`/movement/${plan.id}`, {
          state: {
            planId: plan.id, activePlan: plan, plans: state?.plans, searchConditions: conditions,
            completedStopIds: state?.completedStopIds ?? [], shootingRecords: state?.shootingRecords ?? [], currentIndex: state?.currentIndex ?? 0, phase: "moving",
            startedAt: state?.startedAt ?? new Date().toISOString(),
          },
        })}>
          <Navigation size={20}/>最初の地点へ向かう
        </button>
      </footer>
    </main>
  );
}
