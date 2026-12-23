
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

import RadioIndicator from "../components/RadioIndicator";

import "../styles/NavigationPage.css";

const PlanMap = lazy(
  () => import("../components/PlanMap")
);

type NavigationPhase = "moving" | "shooting";

type TransportMode =
  | "徒歩"
  | "シェアサイクル"
  | "鉄道";

type CurrentPosition = {
  latitude: number;
  longitude: number;
  accuracy: number;
};

// 撮影記録の型定義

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

  // 再計算画面から戻った場合の情報

  const resumedSession =
    location.state?.resumeSession === true &&
    location.state?.planId === planId
      ? location.state
      : null;

  // 再計算後のプランを優先する

  const plan: Plan | undefined =
    resumedSession?.activePlan &&
    resumedSession.activePlan.id === planId
      ? resumedSession.activePlan
      : mockPlans.find(
          (item) => item.id === planId
        );

  const searchConditions = resumedSession
    ? resumedSession.searchConditions
    : location.state?.searchConditions ??
      location.state;

  // 撮影進捗の復元

  const [completedStopIds, setCompletedStopIds] =
    useState<string[]>(() => {
      const savedIds: string[] =
        resumedSession?.completedStopIds ?? [];

      return [
        ...new Set(
          savedIds.filter((id) =>
            plan?.stops.some(
              (stop) => stop.id === id
            )
          )
        ),
      ];
    });

  // 撮影記録の復元

  const [shootingRecords, setShootingRecords] =
    useState<ShootingRecord[]>(() => {
      const savedRecords: ShootingRecord[] =
        resumedSession?.shootingRecords ?? [];

      return savedRecords.filter(
        (record) =>
          completedStopIds.includes(record.stopId)
      );
    });

  const [currentIndex, setCurrentIndex] =
    useState(() => {
      if (!plan || plan.stops.length === 0) {
        return 0;
      }

      const nextIndex = plan.stops.findIndex(
        (stop) =>
          !completedStopIds.includes(stop.id)
      );

      return nextIndex >= 0
        ? nextIndex
        : plan.stops.length - 1;
    });

  const [phase, setPhase] =
    useState<NavigationPhase>(
      resumedSession?.phase === "shooting"
        ? "shooting"
        : "moving"
    );

  // 現在地の復元

  const [position, setPosition] =
    useState<CurrentPosition | null>(
      resumedSession?.position ?? null
    );

  const [gpsError, setGpsError] =
    useState("");

  const [gpsEnabled, setGpsEnabled] =
    useState<boolean>(
      resumedSession?.gpsEnabled === true
    );

  const [positionIsFresh, setPositionIsFresh] =
    useState(false);

  // 利用可能な移動手段

  const transportModes = [
    "徒歩",
    "シェアサイクル",
    "鉄道",
  ] as const;

  const availableModes =
    transportModes.filter((mode) => {
      if (mode === "徒歩") return true;

      if (mode === "シェアサイクル") {
        return searchConditions?.cycle !== false;
      }

      return searchConditions?.train !== false;
    });

  // 選択していた移動手段の復元

  const [selectedMode, setSelectedMode] =
    useState<TransportMode>(() => {
      const savedMode =
        resumedSession?.selectedMode;

      return availableModes.includes(savedMode)
        ? savedMode
        : "徒歩";
    });

  // 撮影開始時刻の復元

  const [startedAt] = useState(
    () =>
      resumedSession?.startedAt ??
      new Date().toISOString()
  );

  // GPSによる現在地の継続取得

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

  if (!plan || plan.stops.length === 0) {
    return (
      <main className="navigation-page">
        <p>撮影プランが見つかりません。</p>

        <button
          type="button"
          onClick={() => navigate("/plans")}
        >
          プラン一覧に戻る
        </button>
      </main>
    );
  }

  const currentStop = plan.stops[currentIndex];

  const completedCount =
    completedStopIds.length;

  const progress =
    (completedCount / plan.stops.length) * 100;

  const isLastStop =
    currentIndex === plan.stops.length - 1;

  const previousStop =
    currentIndex > 0
      ? plan.stops[currentIndex - 1]
      : null;

  const currentLeg = previousStop
    ? plan.legs.find(
        (leg) =>
          leg.fromStopId === previousStop.id &&
          leg.toStopId === currentStop.id
      )
    : null;

  // ナビゲーション終了
  // 撮影記録も完了画面に引き継ぐ

  function finishNavigation(
    ids: string[],
    records: ShootingRecord[] = shootingRecords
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

  function handleEndNavigation() {
    const confirmed = window.confirm(
      "撮影ナビゲーションを終了しますか？"
    );

    if (confirmed) {
      finishNavigation(
        completedStopIds,
        shootingRecords
      );
    }
  }

  // 撮影地点への到着

  function handleArrival() {
    setPhase("shooting");
  }

  // 撮影完了

  function handleShootingComplete() {
    if (
      completedStopIds.includes(currentStop.id)
    ) {
      return;
    }

    // 撮影完了時刻と地点座標を記録

    const newRecord: ShootingRecord = {
      stopId: currentStop.id,
      completedAt: new Date().toISOString(),
      latitude: currentStop.latitude,
      longitude: currentStop.longitude,
    };

    const nextShootingRecords = [
      ...shootingRecords.filter(
        (record) =>
          record.stopId !== currentStop.id
      ),
      newRecord,
    ];

    const nextCompletedIds = [
      ...new Set([
        ...completedStopIds,
        currentStop.id,
      ]),
    ];

    setShootingRecords(nextShootingRecords);
    setCompletedStopIds(nextCompletedIds);

    const nextIndex = plan!.stops.findIndex(
      (stop) =>
        !nextCompletedIds.includes(stop.id)
    );

    // 最後の地点では最新の記録を直接渡す

    if (nextIndex === -1) {
      finishNavigation(
        nextCompletedIds,
        nextShootingRecords
      );
      return;
    }

    const nextStop = plan!.stops[nextIndex];

    const nextLeg = plan!.legs.find(
      (leg) =>
        leg.fromStopId === currentStop.id &&
        leg.toStopId === nextStop.id
    );

    const nextMode = nextLeg?.mode ?? "徒歩";

    setSelectedMode(
      availableModes.includes(nextMode)
        ? nextMode
        : "徒歩"
    );

    setCurrentIndex(nextIndex);
    setPhase("moving");
  }

  // 再計算画面への情報引き継ぎ

  function handleReplan() {
    navigate(`/replan/${plan!.id}`, {
      state: {
        planId: plan!.id,
        activePlan: plan,
        currentIndex,
        completedStopIds,
        shootingRecords,
        phase,
        position,
        gpsEnabled,
        selectedMode,
        startedAt,
        searchConditions,
      },
    });
  }

  return (
    <main className="navigation-page">

      {/* ヘッダー */}

      <header className="navigation-header">
        <button
          type="button"
          className="navigation-back-button"
          aria-label="撮影ナビゲーションを終了"
          onClick={handleEndNavigation}
        >
          ←
        </button>

        <h1>撮影ナビゲーション</h1>

        <button
          type="button"
          className="navigation-end-button"
          onClick={handleEndNavigation}
        >
          終了
        </button>
      </header>

      <div className="navigation-content">

        {/* 撮影進捗 */}

        <section className="navigation-progress-section">
          <div className="navigation-progress-header">
            <span>撮影進捗</span>

            <strong>
              {completedCount} / {plan.stops.length} 地点
            </strong>
          </div>

          <div
            className="navigation-progress-track"
            role="progressbar"
            aria-valuemin={0}
            aria-valuemax={plan.stops.length}
            aria-valuenow={completedCount}
            aria-label="撮影進捗"
          >
            <div
              className="navigation-progress-fill"
              style={{
                width: `${progress}%`,
              }}
            />
          </div>
        </section>

        {/* 現在の撮影地点 */}

        <section className="navigation-target-card">
          <div className="navigation-target-header">
            <span>
              {phase === "moving"
                ? "次の撮影地点"
                : "撮影中"}
            </span>

            <strong>
              {String(currentIndex + 1).padStart(
                2,
                "0"
              )}
            </strong>
          </div>

          <h2>{currentStop.name}</h2>

          <div className="navigation-target-details">
            <span>
              構図：{currentStop.composition}
            </span>

            <span>
              仮の撮影時間：
              {currentStop.shootingMinutes}分
            </span>
          </div>

          <p className="navigation-target-reason">
            {currentStop.reason}
          </p>
        </section>

        {/* 地図 */}

        <section className="navigation-map-section">
          <div className="navigation-section-header">
            <h2>撮影ルート</h2>

            <button
              type="button"
              className="navigation-gps-button"
              onClick={() => {
                setGpsEnabled(!gpsEnabled);

                if (gpsEnabled) {
                  setPosition(null);
                  setPositionIsFresh(false);
                  setGpsError("");
                }
              }}
            >
              {gpsEnabled
                ? "現在地取得を停止"
                : "現在地を取得"}
            </button>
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

          {gpsEnabled &&
            !positionIsFresh &&
            !gpsError && (
              <p className="navigation-note">
                現在地を取得しています...
              </p>
            )}

          {position && (
            <div className="navigation-gps-info">
              <strong>
                {positionIsFresh
                  ? "現在地取得済み"
                  : "最後に取得した位置情報"}
              </strong>

              <p>
                緯度：
                {position.latitude.toFixed(6)}
              </p>

              <p>
                経度：
                {position.longitude.toFixed(6)}
              </p>

              <p>
                位置精度：約
                {Math.round(position.accuracy)}m
              </p>

              <small>
                地図右下の現在地ボタンを押すと、
                取得した位置周辺の地図を表示できます。
              </small>
            </div>
          )}

          {gpsError && (
            <p className="navigation-error">
              {gpsError}
            </p>
          )}
        </section>

        {/* 移動手段比較 */}

        {phase === "moving" && (
          <section className="navigation-transport-section">
            <h2>移動手段</h2>

            <div className="navigation-transport-list">
              {availableModes.map((mode) => (
                <button
                  type="button"
                  key={mode}
                  className={`navigation-transport-option ${
                    selectedMode === mode
                      ? "selected"
                      : ""
                  }`}
                  aria-pressed={
                    selectedMode === mode
                  }
                  onClick={() =>
                    setSelectedMode(mode)
                  }
                >
                  <div>
                    <strong>{mode}</strong>

                    <small>
                      {currentLeg?.mode === mode
                        ? `仮の移動時間：${currentLeg.duration}分`
                        : "経路未取得"}
                    </small>
                  </div>

                  <RadioIndicator
                    selected={selectedMode === mode}
                  />
                </button>
              ))}
            </div>

            <p className="navigation-note">
              移動時間・空きポート・運行情報は
              バックエンド接続後に取得します。
            </p>
          </section>
        )}

        {/* 撮影中の案内 */}

        {phase === "shooting" && (
          <section className="navigation-shooting-card">
            <h2>撮影を楽しもう</h2>

            <p>
              撮影が終わったら、
              撮影完了ボタンを押してください。
            </p>

            <div className="navigation-shooting-composition">
              <span>撮影する構図</span>

              <strong>
                {currentStop.composition}
              </strong>
            </div>
          </section>
        )}

        {/* 撮影地点一覧 */}

        <section className="navigation-stops-section">
          <h2>撮影地点一覧</h2>

          {plan.stops.map((stop, index) => {
            const completed =
              completedStopIds.includes(stop.id);

            const active =
              index === currentIndex;

            return (
              <div
                key={stop.id}
                className={`navigation-stop-item ${
                  completed ? "completed" : ""
                } ${active ? "active" : ""}`}
              >
                <span className="navigation-stop-number">
                  {completed ? "✓" : index + 1}
                </span>

                <div className="navigation-stop-name">
                  <strong>{stop.name}</strong>
                  <small>{stop.composition}</small>
                </div>

                <span className="navigation-stop-status">
                  {completed
                    ? "完了"
                    : active
                    ? phase === "shooting"
                      ? "撮影中"
                      : "移動中"
                    : "未到着"}
                </span>
              </div>
            );
          })}
        </section>
      </div>

      {/* 下部固定ボタン */}

      <footer className="navigation-footer">
        {phase === "moving" && (
          <button
            type="button"
            className="navigation-replan-button"
            onClick={handleReplan}
          >
            撮影プランを再計算
          </button>
        )}

        <button
          type="button"
          className="navigation-primary-button"
          onClick={
            phase === "moving"
              ? handleArrival
              : handleShootingComplete
          }
        >
          {phase === "moving"
            ? "撮影地点に到着 →"
            : isLastStop
            ? "撮影完了・結果を見る →"
            : "撮影完了・次の地点へ →"}
        </button>
      </footer>

    </main>
  );
}
