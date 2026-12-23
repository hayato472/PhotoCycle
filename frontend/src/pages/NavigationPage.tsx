
import { useState, useEffect, lazy, Suspense } from "react";
import {
  useNavigate,
  useParams,
  useLocation,
} from "react-router-dom";
import { mockPlans } from "../mocks/mockPlans";
import "../styles/NavigationPage.css";

const PlanMap = lazy(() => import("../components/PlanMap"));

type NavigationPhase = "moving" | "shooting";

type CurrentPosition = {
  latitude: number;
  longitude: number;
  accuracy: number;
};

export default function NavigationPage() {
  const navigate = useNavigate();
  const location = useLocation();
  const { planId } = useParams();

  const plan = mockPlans.find(
    (item) => item.id === planId
  );

  const searchConditions = location.state?.searchConditions
    ?? location.state;

  // 撮影進捗の管理

  const [currentIndex, setCurrentIndex] = useState(0);

  const [completedStopIds, setCompletedStopIds] =
    useState<string[]>([]);

  const [phase, setPhase] =
    useState<NavigationPhase>("moving");

  // 現在地の管理

  const [position, setPosition] =
    useState<CurrentPosition | null>(null);

  const [gpsError, setGpsError] = useState("");

  const [gpsEnabled, setGpsEnabled] = useState(false);

  // 移動手段の管理

  const [selectedMode, setSelectedMode] = useState<
    "徒歩" | "シェアサイクル" | "鉄道"
  >("徒歩");

  const [startedAt] = useState(
    () => new Date().toISOString()
  );

  const transportModes = [
    "徒歩",
    "シェアサイクル",
    "鉄道",
  ] as const;

  const availableModes = transportModes.filter((mode) => {
    if (mode === "徒歩") return true;
    if (mode === "シェアサイクル") {
      return searchConditions?.cycle !== false;
    }
    return searchConditions?.train !== false;
  });

  // GPSによる現在地の継続取得

  useEffect(() => {
    if (!gpsEnabled) return;

    if (!navigator.geolocation) {
      setGpsError("この端末では現在地を取得できません。");
      return;
    }

    const watchId = navigator.geolocation.watchPosition(
      (result) => {
        setPosition({
          latitude: result.coords.latitude,
          longitude: result.coords.longitude,
          accuracy: result.coords.accuracy,
        });

        setGpsError("");
      },
      (error) => {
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

  const completedCount = completedStopIds.length;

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

  function finishNavigation(ids: string[]) {
    navigate("/completion", {
      state: {
        planId: plan!.id,
        completedStopIds: ids,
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
      finishNavigation(completedStopIds);
    }
  }

  // 撮影地点への到着

  function handleArrival() {
    setPhase("shooting");
  }

  // 撮影完了

  function handleShootingComplete() {
    const nextCompletedIds = [
      ...completedStopIds,
      currentStop.id,
    ];

    setCompletedStopIds(nextCompletedIds);

    if (isLastStop) {
      finishNavigation(nextCompletedIds);
      return;
    }

    const nextStop = plan!.stops[currentIndex + 1];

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

    setCurrentIndex(currentIndex + 1);
    setPhase("moving");
  }

  return (
    <main className="navigation-page">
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
              style={{ width: `${progress}%` }}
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
              {String(currentIndex + 1).padStart(2, "0")}
            </strong>
          </div>

          <h2>{currentStop.name}</h2>

          <div className="navigation-target-details">
            <span>
              構図：{currentStop.composition}
            </span>

            <span>
              仮の撮影時間：{currentStop.shootingMinutes}分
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
            <PlanMap plan={plan} position={position} />
          </Suspense>

          {gpsEnabled && !position && !gpsError && (
            <p className="navigation-note">
              現在地を取得しています...
            </p>
          )}

          {position && (
            <div className="navigation-gps-info">
              <strong>現在地取得済み</strong>

              <p>
                緯度：{position.latitude.toFixed(6)}
              </p>

              <p>
                経度：{position.longitude.toFixed(6)}
              </p>

              <p>
                位置精度：約{Math.round(position.accuracy)}m
              </p>

              <small>
                地図右下の現在地ボタンを押すと、
  現在地周辺の地図を表示できます。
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
                  className={
                    `navigation-transport-option ${
                      selectedMode === mode
                        ? "selected"
                        : ""
                    }`
                  }
                  aria-pressed={selectedMode === mode}
                  onClick={() => setSelectedMode(mode)}
                >
                  <div>
                    <strong>{mode}</strong>

                    <small>
                      {currentLeg?.mode === mode
                        ? `仮の移動時間：${currentLeg.duration}分`
                        : "経路未取得"}
                    </small>
                  </div>

                  <span>
                    {selectedMode === mode ? "●" : "○"}
                  </span>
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
              <strong>{currentStop.composition}</strong>
            </div>
          </section>
        )}

        {/* 撮影地点一覧 */}

        <section className="navigation-stops-section">
          <h2>撮影地点一覧</h2>

          {plan.stops.map((stop, index) => {
            const completed =
              completedStopIds.includes(stop.id);

            const active = index === currentIndex;

            return (
              <div
                key={stop.id}
                className={
                  `navigation-stop-item ${
                    completed ? "completed" : ""
                  } ${active ? "active" : ""}`
                }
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
            onClick={() =>
              navigate(`/replan/${plan.id}`, {
                state: {
                  planId: plan.id,
                  currentIndex,
                  completedStopIds,
                  position,
                  startedAt,
                  searchConditions,
                },
              })
            }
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
