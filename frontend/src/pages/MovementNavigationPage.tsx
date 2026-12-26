
import {
  useState,
  useEffect,
  lazy,
  Suspense,
} from "react";

import {
  useNavigate,
  useLocation,
  useParams,
} from "react-router-dom";

import { mockPlans } from "../mocks/mockPlans";
import type { Plan } from "../mocks/mockPlans";

import "../styles/MovementNavigationPage.css";

const PlanMap = lazy(
  () => import("../components/PlanMap")
);

type CurrentPosition = {
  latitude: number;
  longitude: number;
  accuracy: number;
  heading: number | null;
  speed: number | null;
};

type TransportMode =
  | "徒歩"
  | "シェアサイクル"
  | "鉄道";

export default function MovementNavigationPage() {
  const navigate = useNavigate();
  const location = useLocation();
  const { planId } = useParams();

  const session = location.state ?? {};

  const plan: Plan | undefined =
    session.activePlan?.id === planId
      ? session.activePlan
      : mockPlans.find(
          (item) => item.id === planId
        );

  const searchConditions =
    session.searchConditions ?? {};

  const completedStopIds: string[] =
    session.completedStopIds ?? [];

  const shootingRecords =
    session.shootingRecords ?? [];

  const currentIndex =
    typeof session.currentIndex === "number"
      ? session.currentIndex
      : Math.max(
          0,
          plan?.stops.findIndex(
            (stop) =>
              !completedStopIds.includes(stop.id)
          ) ?? 0
        );

  const currentStop =
    plan?.stops[currentIndex];

  // 詳細パネルの開閉

  const [detailsOpen, setDetailsOpen] =
    useState(false);

  // GPS

  const [position, setPosition] =
    useState<CurrentPosition | null>(
      session.position ?? null
    );

  const [gpsEnabled, setGpsEnabled] =
    useState(
      session.gpsEnabled === true
    );

  const [positionIsFresh, setPositionIsFresh] =
    useState(false);

  const [gpsError, setGpsError] =
    useState("");

  // 音声案内

  const [voiceEnabled, setVoiceEnabled] =
    useState(false);

  // 移動手段

  const availableModes: TransportMode[] = [
    "徒歩",
    ...(searchConditions.cycle !== false
      ? ["シェアサイクル" as const]
      : []),
    ...(searchConditions.train !== false
      ? ["鉄道" as const]
      : []),
  ];

  const [selectedMode, setSelectedMode] =
    useState<TransportMode>(
      availableModes.includes(session.selectedMode)
        ? session.selectedMode
        : "徒歩"
    );

  // GPSの継続取得

  useEffect(() => {
    if (!gpsEnabled) return;

    if (!navigator.geolocation) {
      setGpsError(
        "この端末では現在地を取得できません。"
      );
      return;
    }

    const watchId =
      navigator.geolocation.watchPosition(
        (result) => {
          const coords = result.coords;

          setPosition({
            latitude: coords.latitude,
            longitude: coords.longitude,
            accuracy: coords.accuracy,
            heading:
              coords.heading !== null &&
              Number.isFinite(coords.heading) &&
              coords.speed !== null &&
              coords.speed >= 0.8 &&
              coords.accuracy <= 35
                ? coords.heading
                : null,
            speed: coords.speed,
          });

          setPositionIsFresh(true);
          setGpsError("");
        },
        (error) => {
          setPositionIsFresh(false);

          setGpsError(
            `現在地を取得できませんでした：${error.message}`
          );
        },
        {
          enableHighAccuracy: true,
          timeout: 15000,
          maximumAge: 5000,
        }
      );

    return () => {
      navigator.geolocation.clearWatch(watchId);
    };
  }, [gpsEnabled]);

  // プランが存在しない場合

  if (!plan || !currentStop) {
    return (
      <main className="movement-page">
        <div className="movement-error">
          <h1>撮影プランが見つかりません</h1>

          <p>
            プラン詳細画面から
            移動ナビゲーションを開始してください。
          </p>

          <button
            type="button"
            onClick={() => navigate("/plans")}
          >
            プラン一覧に戻る
          </button>
        </div>
      </main>
    );
  }

  // セッション情報

  function getSession() {
    return {
      ...session,
      planId: plan!.id,
      activePlan: plan,
      currentIndex,
      completedStopIds,
      shootingRecords,
      position,
      gpsEnabled,
      selectedMode,
      phase: "moving",
      searchConditions,
      startedAt:
        session.startedAt ??
        new Date().toISOString(),
      resumeSession: true,
    };
  }

  // GPSの開始・停止

  function handleGpsToggle() {
    if (gpsEnabled) {
      setGpsEnabled(false);
      setPosition(null);
      setPositionIsFresh(false);
      setGpsError("");
    } else {
      setGpsEnabled(true);
    }
  }

  // 撮影地点に到着

  function handleArrival() {
    navigate(`/navigation/${plan!.id}`, {
      state: {
        ...getSession(),
        phase: "shooting",
      },
    });
  }

  // 再計算

  function handleReplan() {
    navigate(`/replan/${plan!.id}`, {
      state: getSession(),
    });
  }

  // ナビゲーション終了

  function handleEnd() {
    const confirmed = window.confirm(
      "撮影ナビゲーションを終了しますか？"
    );

    if (!confirmed) return;

    navigate("/completion", {
      state: {
        planId: plan!.id,
        activePlan: plan,
        completedStopIds,
        shootingRecords,
        startedAt:
          session.startedAt ??
          new Date().toISOString(),
        finishedAt: new Date().toISOString(),
        searchConditions,
      },
      replace: true,
    });
  }

  return (
    <main className="movement-page">

      {/* 全画面地図 */}

      <div className="movement-map-layer">
        <Suspense
          fallback={
            <div className="movement-map-loading">
              地図を読み込んでいます...
            </div>
          }
        >
          <PlanMap
            plan={plan}
            position={position}
            followNavigation={gpsEnabled}
          />
        </Suspense>
      </div>

      {/* ヘッダー */}

      <header className="movement-topbar">
        <button
          type="button"
          className="movement-back-button"
          aria-label="プラン詳細に戻る"
          onClick={() =>
            navigate(`/plans/${plan!.id}`, {
              state: searchConditions,
            })
          }
        >
          ←
        </button>

        <div className="movement-header-title">
          <span>PHOTOCYCLE</span>
          <strong>移動ナビゲーション</strong>
        </div>

        <button
          type="button"
          className="movement-end-button"
          onClick={handleEnd}
        >
          終了
        </button>
      </header>

      {/* 右左折案内 */}

      <section className="movement-instruction">
        <div className="movement-direction-icon">
          <svg
            viewBox="0 0 48 48"
            width="48"
            height="48"
            fill="none"
            stroke="currentColor"
            strokeWidth="3.5"
            strokeLinecap="round"
            strokeLinejoin="round"
          >
            <path d="M12 40V22a10 10 0 0 1 10-10h13" />
            <path d="M27 5l9 7-9 7" />
          </svg>
        </div>

        <div className="movement-instruction-text">
          <span>次の案内・経路API接続待ち</span>

          <h1>経路案内データ待機中</h1>

          <p>
            右左折・移動距離は経路API接続後に表示されます。
          </p>
        </div>
      </section>

      {/* GPS状態 */}

      <div className="movement-gps-status">
        <span
          className={`movement-gps-indicator ${
            positionIsFresh ? "active" : ""
          }`}
        />

        <span>
          {gpsError
            ? "GPSエラー"
            : positionIsFresh
            ? "現在地取得済み"
            : gpsEnabled
            ? "現在地を取得しています..."
            : "GPS未取得"}
        </span>
      </div>

      {gpsError && (
        <div className="movement-gps-error">
          {gpsError}
        </div>
      )}

      {/* 下部パネル */}

      <section
        className={`movement-bottom-panel ${
          detailsOpen ? "expanded" : "collapsed"
        }`}
      >

        {/* 常時表示する目的地ヘッダー */}

        <button
          type="button"
          className="movement-panel-toggle"
          aria-expanded={detailsOpen}
          onClick={() =>
            setDetailsOpen((value) => !value)
          }
        >
          <div className="movement-destination-heading">
            <div>
              <span className="movement-panel-label">
                NEXT DESTINATION
              </span>

              <h2>{currentStop.name}</h2>
            </div>

            <strong className="movement-destination-number">
              {String(currentIndex + 1).padStart(2, "0")}
            </strong>
          </div>

          <div className="movement-toggle-hint">
            <span>
              {detailsOpen
                ? "詳細を閉じる"
                : "タップして詳細を表示"}
            </span>

            <span
              className={`movement-chevron ${
                detailsOpen ? "open" : ""
              }`}
            >
              ⌃
            </span>
          </div>
        </button>

        {/* 展開時だけ表示 */}

        {detailsOpen && (
          <div className="movement-panel-details">

            <div className="movement-destination-composition">
              <span>撮影予定の構図</span>
              <strong>{currentStop.composition}</strong>
            </div>

            {/* 到着予測・残り距離 */}

            <div className="movement-statistics">
              <div className="movement-stat-card">
                <span>到着予測</span>
                <strong>--</strong>
                <small>経路API接続後に表示</small>
              </div>

              <div className="movement-stat-card">
                <span>残り距離</span>
                <strong>--</strong>
                <small>経路API接続後に表示</small>
              </div>
            </div>

            {/* 操作 */}

            <div className="movement-quick-controls">
              <button
                type="button"
                className={`movement-control-button ${
                  gpsEnabled ? "active" : ""
                }`}
                onClick={handleGpsToggle}
              >
                <span>◎</span>
                {gpsEnabled ? "GPS停止" : "現在地取得"}
              </button>

              <button
                type="button"
                className={`movement-control-button ${
                  voiceEnabled ? "active" : ""
                }`}
                onClick={() =>
                  setVoiceEnabled((value) => !value)
                }
              >
                <span>◖))</span>
                音声案内 {voiceEnabled ? "ON" : "OFF"}
              </button>

              <button
                type="button"
                className="movement-control-button"
                onClick={handleReplan}
              >
                <span>↻</span>
                再計算
              </button>
            </div>

            {/* 移動手段 */}

            <div className="movement-transport-row">
              <span>移動手段</span>

              <select
                value={selectedMode}
                onChange={(event) =>
                  setSelectedMode(
                    event.target.value as TransportMode
                  )
                }
                aria-label="移動手段"
              >
                {availableModes.map((mode) => (
                  <option key={mode} value={mode}>
                    {mode}
                  </option>
                ))}
              </select>
            </div>

            {/* 到着ボタン */}

            <button
              type="button"
              className="movement-arrival-button"
              onClick={handleArrival}
            >
              撮影地点に到着 →
            </button>

          </div>
        )}
      </section>
    </main>
  );
}
