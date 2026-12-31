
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

import {
  getStopShootingDateTime,
} from "../utils/shootingDateTime";

import "../styles/NavigationPage.css";

const ShootingPreview3D = lazy(
  () => import("../components/ShootingPreview3D")
);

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

type GuideTab = "composition" | "tips" | "map";

export type ShootingRecord = {
  stopId: string;
  completedAt: string;
  latitude: number;
  longitude: number;
};

export default function NavigationPage() {
  const navigate = useNavigate();
  const location = useLocation();
  const { planId } = useParams();

  const session = location.state ?? {};

  const resumedSession =
    session.resumeSession === true &&
    session.planId === planId
      ? session
      : null;

  const plan: Plan | undefined =
    resumedSession?.activePlan?.id === planId
      ? resumedSession.activePlan
      : session.activePlan?.id === planId
        ? session.activePlan
        : mockPlans.find(
            (item) => item.id === planId
          );

  const searchConditions =
    session.searchConditions ?? {};

  const [completedStopIds, setCompletedStopIds] =
    useState<string[]>(() => {
      const saved: string[] =
        session.completedStopIds ?? [];

      return [
        ...new Set(
          saved.filter((id) =>
            plan?.stops.some(
              (stop) => stop.id === id
            )
          )
        ),
      ];
    });

  const [shootingRecords, setShootingRecords] =
    useState<ShootingRecord[]>(() => {
      const saved: ShootingRecord[] =
        session.shootingRecords ?? [];

      return saved.filter((record) =>
        (session.completedStopIds ?? []).includes(
          record.stopId
        )
      );
    });

  const [currentIndex] = useState(() => {
    if (!plan || plan.stops.length === 0) {
      return 0;
    }

    const nextIndex = plan.stops.findIndex(
      (stop) =>
        !(session.completedStopIds ?? []).includes(
          stop.id
        )
    );

    return nextIndex >= 0
      ? nextIndex
      : plan.stops.length - 1;
  });

  const currentStop = plan?.stops[currentIndex];

  const [position, setPosition] =
    useState<CurrentPosition | null>(
      session.position ?? null
    );

  const [gpsEnabled, setGpsEnabled] =
    useState<boolean>(
      session.gpsEnabled === true
    );

  const [positionIsFresh, setPositionIsFresh] =
    useState(false);

  const [gpsError, setGpsError] =
    useState("");

  const [activeTab, setActiveTab] =
    useState<GuideTab>("composition");

  const [startedAt] = useState(
    () =>
      session.startedAt ??
      new Date().toISOString()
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
          setPosition({
            latitude: result.coords.latitude,
            longitude: result.coords.longitude,
            accuracy: result.coords.accuracy,
            heading: result.coords.heading,
            speed: result.coords.speed,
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

  if (!plan || !currentStop) {
    return (
      <main className="navigation-page">
        <div className="navigation-error-page">
          <h1>撮影プランが見つかりません</h1>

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

  const isLastStop =
    plan.stops.every(
      (stop) =>
        stop.id === currentStop.id ||
        completedStopIds.includes(stop.id)
    );

  const availableModes = [
    "徒歩",
    ...(searchConditions.cycle !== false
      ? ["シェアサイクル"]
      : []),
    ...(searchConditions.train !== false
      ? ["鉄道"]
      : []),
  ];

  // セッション情報の引き継ぎ

  function getSessionState() {
    return {
      planId: plan!.id,
      activePlan: plan,
      plans: session.plans,
      currentIndex,
      completedStopIds,
      shootingRecords,
      position: positionIsFresh ? position : null,
      gpsEnabled,
      phase: "shooting",
      startedAt,
      searchConditions,
      resumeSession: true,
    };
  }

  // 完了画面へ

  function finishNavigation(
    ids: string[],
    records: ShootingRecord[]
  ) {
    navigate("/completion", {
      state: {
        planId: plan!.id,
        activePlan: plan,
        completedStopIds: ids,
        shootingRecords: records,
        startedAt,
        finishedAt: new Date().toISOString(),
        searchConditions,
      },
      replace: true,
    });
  }

  // 撮影完了

  function handleShootingComplete() {
    if (
      completedStopIds.includes(currentStop!.id)
    ) {
      return;
    }

    const newRecord: ShootingRecord = {
      stopId: currentStop!.id,
      completedAt: new Date().toISOString(),
      latitude: currentStop!.latitude,
      longitude: currentStop!.longitude,
    };

    const nextRecords = [
      ...shootingRecords.filter(
        (record) =>
          record.stopId !== currentStop!.id
      ),
      newRecord,
    ];

    const nextCompletedIds = [
      ...new Set([
        ...completedStopIds,
        currentStop!.id,
      ]),
    ];

    setShootingRecords(nextRecords);
    setCompletedStopIds(nextCompletedIds);

    const nextIndex = plan!.stops.findIndex(
      (stop) =>
        !nextCompletedIds.includes(stop.id)
    );

    if (nextIndex === -1) {
      finishNavigation(
        nextCompletedIds,
        nextRecords
      );
      return;
    }

    const nextStop = plan!.stops[nextIndex];

    const nextLeg = plan!.legs.find(
      (leg) =>
        leg.fromStopId === currentStop!.id &&
        leg.toStopId === nextStop.id
    );

    const nextMode = nextLeg?.mode ?? "徒歩";

    navigate(`/movement/${plan!.id}`, {
      state: {
        ...getSessionState(),
        currentIndex: nextIndex,
        completedStopIds: nextCompletedIds,
        shootingRecords: nextRecords,
        selectedMode: availableModes.includes(nextMode)
          ? nextMode
          : "徒歩",
        phase: "moving",
      },
    });
  }

  // 再計算画面へ

  function handleReplan() {
    navigate(`/replan/${plan!.id}`, {
      state: {
        ...getSessionState(),
        phase: "shooting",
      },
    });
  }

  // ナビゲーション終了

  function handleEndNavigation() {
    const confirmed = window.confirm(
      "撮影ナビゲーションを終了しますか？"
    );

    if (!confirmed) return;

    finishNavigation(
      completedStopIds,
      shootingRecords
    );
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

  return (
    <main className="navigation-page">

      {/* ヘッダー */}

      <header className="navigation-header">
        <button
          type="button"
          className="navigation-back-button"
          onClick={handleEndNavigation}
          aria-label="終了"
        >
          ←
        </button>

        <div className="navigation-header-title">
          <span>PHOTOCYCLE</span>
          <h1>撮影ガイド</h1>
        </div>

        <button
          type="button"
          className="navigation-end-button"
          onClick={handleEndNavigation}
        >
          終了
        </button>
      </header>

      <div className="navigation-content">

        {/* 撮影地点 */}

        <section className="navigation-target-card">
          <div className="navigation-target-heading">
            <div>
              <span>NEXT SHOOTING SPOT</span>
              <h2>{currentStop.name}</h2>
            </div>

            <strong>
              {String(currentIndex + 1).padStart(2, "0")}
            </strong>
          </div>

          <div className="navigation-target-meta">
            <span>
              構図：{currentStop.composition}
            </span>

            <span>
              撮影予定：約{currentStop.shootingMinutes}分
            </span>
          </div>
        </section>

        {/* GPS状態 */}

        <section className="navigation-location-bar">
          <div className="navigation-location-status">
            <span
              className={`navigation-gps-dot ${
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

          <button
            type="button"
            onClick={handleGpsToggle}
          >
            {gpsEnabled ? "GPS停止" : "現在地取得"}
          </button>
        </section>

        {gpsError && (
          <p className="navigation-gps-error">
            {gpsError}
          </p>
        )}

        {/* 3つのタブ */}

        <nav className="navigation-guide-tabs">
          <button
            type="button"
            className={
              activeTab === "composition"
                ? "active"
                : ""
            }
            onClick={() => setActiveTab("composition")}
          >
            構図ガイド
          </button>

          <button
            type="button"
            className={
              activeTab === "tips"
                ? "active"
                : ""
            }
            onClick={() => setActiveTab("tips")}
          >
            撮影のポイント
          </button>

          <button
            type="button"
            className={
              activeTab === "map"
                ? "active"
                : ""
            }
            onClick={() => setActiveTab("map")}
          >
            地図
          </button>
        </nav>

        {/* 構図ガイド */}

        {activeTab === "composition" && (
          <section className="navigation-guide-panel">
            <div className="navigation-panel-heading">
              <div>
                <span>COMPOSITION PREVIEW</span>
                <h2>3D景色予想図</h2>
              </div>

              <span className="navigation-model-badge">
                PLATEAU
              </span>
            </div>

            <p className="navigation-panel-description">
              撮影地点から見える建築物の景色を
              3D都市モデルで確認します。
            </p>

            <Suspense
              fallback={
                <div className="navigation-map-placeholder">
                  3D予想図を準備しています...
                </div>
              }
            >
              <ShootingPreview3D
                stop={currentStop}
                targetBody={
                  currentStop.shootingBody ?? searchConditions?.targetBody ?? "auto"
                }
                shootingDateTime={
                  getStopShootingDateTime(
                    searchConditions,
                    currentStop
                  )
                }
              />
            </Suspense>

            <div className="navigation-composition-info">
              <div>
                <span>撮影地点</span>
                <strong>{currentStop.name}</strong>
              </div>

              <div>
                <span>推奨構図</span>
                <strong>{currentStop.composition}</strong>
              </div>

              <div>
                <span>緯度</span>
                <strong>
                  {currentStop.latitude.toFixed(5)}
                </strong>
              </div>

              <div>
                <span>経度</span>
                <strong>
                  {currentStop.longitude.toFixed(5)}
                </strong>
              </div>
            </div>
          </section>
        )}

        {/* 撮影のポイント */}

        {activeTab === "tips" && (
          <section className="navigation-guide-panel">
            <div className="navigation-panel-heading">
              <div>
                <span>SHOOTING TIPS</span>
                <h2>撮影のポイント</h2>
              </div>
            </div>

            <div className="navigation-tip-card">
              <span>01 / 構図</span>
              <h3>{currentStop.composition}</h3>
              <p>{currentStop.reason}</p>
            </div>

            <div className="navigation-tip-card">
              <span>02 / 撮影時間</span>
              <h3>約{currentStop.shootingMinutes}分</h3>
              <p>
                撮影位置とカメラの向きを調整し、
                3D予想図と実際の景色を確認してください。
              </p>
            </div>

            <div className="navigation-tip-card">
              <span>03 / 撮影地点</span>
              <h3>{currentStop.name}</h3>
              <p>
                安全に立ち止まれる場所を選び、
                周囲の歩行者や交通の妨げにならないよう
                撮影してください。
              </p>
            </div>

            <div className="navigation-tip-note">
              ※ 天候・天体位置・最適撮影時刻は
              気象・天体データとの接続後に表示します。
            </div>
          </section>
        )}

        {/* 地図 */}

        {activeTab === "map" && (
          <section className="navigation-guide-panel">
            <div className="navigation-panel-heading">
              <div>
                <span>LOCATION MAP</span>
                <h2>撮影地点周辺</h2>
              </div>
            </div>

            <Suspense
              fallback={
                <div className="navigation-map-placeholder">
                  地図を読み込んでいます...
                </div>
              }
            >
              <PlanMap
                plan={plan}
                position={position}
              />
            </Suspense>

            <div className="navigation-map-coordinates">
              <span>{currentStop.name}</span>

              <span>
                {currentStop.latitude.toFixed(5)},
                {" "}
                {currentStop.longitude.toFixed(5)}
              </span>
            </div>
          </section>
        )}

        {/* 撮影記録 */}

        <section className="navigation-record-info">
          <span>SHOOTING RECORD</span>

          <p>
            撮影完了を押すと、撮影地点・座標・
            完了時刻が記録されます。
          </p>
        </section>

      </div>

      {/* 固定フッター */}

      <footer className="navigation-footer">
        <button
          type="button"
          className="navigation-replan-button"
          onClick={handleReplan}
        >
          撮影プランを再計算
        </button>

        <button
          type="button"
          className="navigation-primary-button"
          onClick={handleShootingComplete}
        >
          {isLastStop
            ? "撮影完了・結果を見る →"
            : "撮影完了・次の地点へ →"}
        </button>
      </footer>

    </main>
  );
}
