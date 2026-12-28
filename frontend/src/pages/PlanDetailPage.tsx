
import {
  useState,
  lazy,
  Suspense,
} from "react";

import {
  useNavigate,
  useParams,
  useLocation,
} from "react-router-dom";

import { mockPlans } from "../mocks/mockPlans";

import {
  getShootingDateTime,
} from "../utils/shootingDateTime";

import "../styles/PlanDetailPage.css";

const PlanMap = lazy(
  () => import("../components/PlanMap")
);

const ShootingPreview3D = lazy(
  () => import("../components/ShootingPreview3D")
);

const SceneryThumbnailGenerator = lazy(
  () => import("../components/SceneryThumbnailGenerator")
);

export default function PlanDetailPage() {
  const location = useLocation();
  const { planId } = useParams();

  const searchConditions =
    location.state?.searchConditions ??
    location.state;

  const pageKey = [
    planId,
    searchConditions?.date,
    searchConditions?.time,
  ].join(":");

  return (
    <PlanDetailContent key={pageKey} />
  );
}

function PlanDetailContent() {
  const navigate = useNavigate();
  const location = useLocation();
  const { planId } = useParams();

  const [expandedStopId, setExpandedStopId] =
    useState<string | null>(null);

  const [sceneryImages, setSceneryImages] =
    useState<Record<string, string>>({});

  const [sceneryErrors, setSceneryErrors] =
    useState<Record<string, string>>({});

  const plan = mockPlans.find(
    (item) => item.id === planId
  );

  const searchConditions =
    location.state?.searchConditions ??
    location.state;

  if (!plan) {
    return (
      <main className="plan-detail-page">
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

  function handleSceneryCapture(
    stopId: string,
    imageUrl: string
  ) {
    setSceneryImages((previous) => ({
      ...previous,
      [stopId]: imageUrl,
    }));

    setSceneryErrors((previous) => {
      const next = { ...previous };
      delete next[stopId];
      return next;
    });
  }

  function handleSceneryError(
    stopId: string,
    message: string
  ) {
    setSceneryErrors((previous) => ({
      ...previous,
      [stopId]: message,
    }));
  }

  function formatTime(offset: number) {
    const shootingDateTime =
      getShootingDateTime(
        searchConditions,
        offset
      );

    if (!shootingDateTime) {
      return `出発から${offset}分後`;
    }

    return new Date(
      shootingDateTime
    ).toLocaleTimeString("ja-JP", {
      timeZone: "Asia/Tokyo",
      hour: "2-digit",
      minute: "2-digit",
      hour12: false,
    });
  }

  function handleStartNavigation() {
    navigate(`/movement/${plan!.id}`, {
      state: {
        planId: plan!.id,
        activePlan: plan,
        searchConditions,
        completedStopIds: [],
        shootingRecords: [],
        currentIndex: 0,
        phase: "moving",
        startedAt: new Date().toISOString(),
      },
    });
  }

  function togglePreview(stopId: string) {
    setExpandedStopId((current) =>
      current === stopId ? null : stopId
    );
  }

  return (
    <main className="plan-detail-page">

      {/* バックグラウンド静止画生成 */}

      {expandedStopId === null && (
        <Suspense fallback={null}>
          <SceneryThumbnailGenerator
            key={[
              plan.id,
              searchConditions?.date,
              searchConditions?.time,
            ].join(":")}
            stops={plan.stops}
            searchConditions={searchConditions}
            onCapture={handleSceneryCapture}
            onError={handleSceneryError}
          />
        </Suspense>
      )}

      {/* ヘッダー */}

      <header className="plan-detail-header">
        <button
          type="button"
          className="plan-detail-back-button"
          aria-label="プラン一覧に戻る"
          onClick={() =>
            navigate("/plans", {
              state: searchConditions,
            })
          }
        >
          ←
        </button>

        <h1>撮影プラン詳細</h1>
      </header>

      <div className="plan-detail-content">

        {/* プラン概要 */}

        <section className="plan-detail-overview">

          <h2>{plan.title}</h2>

          <div className="plan-detail-summary">
            <span>{plan.duration} min</span>
            <span>{plan.stops.length} spots</span>
          </div>

          <p className="plan-detail-transport">
            {plan.transport}
          </p>

        </section>

        {/* 撮影ルート */}

        <section className="plan-detail-map-section">

          <h2>撮影ルート</h2>

          <Suspense
            fallback={
              <div className="plan-map-placeholder">
                地図を読み込んでいます...
              </div>
            }
          >
            <PlanMap plan={plan} />
          </Suspense>

        </section>

        {/* 撮影スケジュール */}

        <section className="plan-detail-timeline">

          <div className="schedule-section-header">
            <h2>撮影スケジュール</h2>

            <span>
              {plan.stops.length} SPOTS
            </span>
          </div>

          <div className="schedule-card-list">

            {plan.stops.map((stop, index) => {
              const nextStop = plan.stops[index + 1];

              const nextLeg = nextStop
                ? plan.legs.find(
                    (leg) =>
                      leg.fromStopId === stop.id &&
                      leg.toStopId === nextStop.id
                  )
                : undefined;

              const isExpanded =
                expandedStopId === stop.id;

              const imageUrl =
                sceneryImages[stop.id];

              const imageError =
                sceneryErrors[stop.id];

              const shootingDateTime =
                getShootingDateTime(
                  searchConditions,
                  stop.arrivalOffset
                );

              return (
                <div
                  className="schedule-item"
                  key={stop.id}
                >

                  <article
                    className={`schedule-card ${
                      isExpanded ? "is-expanded" : ""
                    }`}
                  >

                    {/* 景色予想図カード */}

                    <button
                      type="button"
                      className="schedule-card-trigger"
                      aria-expanded={isExpanded}
                      aria-controls={`details-${stop.id}`}
                      onClick={() =>
                        togglePreview(stop.id)
                      }
                    >

                      <div className="schedule-card-image">

                        {imageUrl ? (
                          <img
                            src={imageUrl}
                            alt={`${stop.name}の撮影予定日時における3D景観予想図`}
                          />
                        ) : (
                          <div className="schedule-preview-placeholder">

                            <svg
                              width="38"
                              height="38"
                              viewBox="0 0 24 24"
                              fill="none"
                              stroke="currentColor"
                              strokeWidth="1.2"
                              aria-hidden="true"
                            >
                              <path d="M3 21V10h5v11" />
                              <path d="M8 21V3h8v18" />
                              <path d="M16 21V7h5v14" />
                              <path d="M2 21h20" />
                              <path d="M11 7h2" />
                              <path d="M11 11h2" />
                              <path d="M11 15h2" />
                            </svg>

                            <span>
                              {imageError
                                ? "予想図を取得できませんでした"
                                : expandedStopId !== null
                                  ? "画像生成を一時停止中"
                                  : "3D予想図を生成中..."}
                            </span>

                          </div>
                        )}

                        {/* 撮影地点番号 */}

                        <span className="schedule-card-number">
                          {String(index + 1).padStart(2, "0")}
                        </span>

                        {/* 画像下部の情報 */}

                        <div className="schedule-card-caption">

                          <strong>{stop.name}</strong>

                          <div className="schedule-card-caption-right">

                            <span className="schedule-card-time">
                              {formatTime(stop.arrivalOffset)}
                            </span>

                            <svg
                              className={`schedule-card-chevron ${
                                isExpanded ? "is-expanded" : ""
                              }`}
                              width="20"
                              height="20"
                              viewBox="0 0 24 24"
                              fill="none"
                              stroke="currentColor"
                              strokeWidth="1.8"
                              aria-hidden="true"
                            >
                              <path d="m6 9 6 6 6-6" />
                            </svg>

                          </div>

                        </div>

                      </div>

                    </button>

                    {/* タップ時のみ表示する詳細 */}

                    {isExpanded && (
                      <div
                        id={`details-${stop.id}`}
                        className="schedule-card-details"
                      >

                        <Suspense
                          fallback={
                            <div className="timeline-3d-loading">
                              3D予想図を読み込んでいます...
                            </div>
                          }
                        >
                          <ShootingPreview3D
                            key={[
                              stop.id,
                              shootingDateTime,
                            ].join(":")}
                            stop={stop}
                            shootingDateTime={
                              shootingDateTime
                            }
                          />
                        </Suspense>

                        {/* 撮影情報 */}

                        <div className="schedule-detail-grid">

                          <div className="schedule-detail-cell">
                            <span>撮影予定</span>

                            <strong>
                              {formatTime(stop.arrivalOffset)}
                            </strong>
                          </div>

                          <div className="schedule-detail-cell">
                            <span>撮影時間</span>

                            <strong>
                              {stop.shootingMinutes}分
                            </strong>
                          </div>

                          <div className="schedule-detail-cell">
                            <span>構図</span>

                            <strong>
                              {stop.composition}
                            </strong>
                          </div>

                          <div className="schedule-detail-cell">
                            <span>都市モデル</span>

                            <strong>PLATEAU</strong>
                          </div>

                        </div>

                        {/* 撮影地点の選定理由 */}

                        <div className="schedule-detail-reason">
                          <h4>撮影ポイント</h4>
                          <p>{stop.reason}</p>
                        </div>

                        {/* 座標 */}

                        <div className="schedule-detail-coordinates">

                          <span>
                            緯度 {stop.latitude.toFixed(5)}
                          </span>

                          <span>
                            経度 {stop.longitude.toFixed(5)}
                          </span>

                        </div>

                      </div>
                    )}

                  </article>

                  {/* 地点間の移動 */}

                  {nextLeg && (
                    <div className="schedule-leg">

                      <span className="schedule-leg-line" />

                      <div className="schedule-leg-info">

                        {nextLeg.mode === "徒歩" && (
                          <svg
                            width="19"
                            height="19"
                            viewBox="0 0 24 24"
                            fill="none"
                            stroke="currentColor"
                            strokeWidth="1.6"
                            aria-hidden="true"
                          >
                            <circle cx="13" cy="4" r="2" />
                            <path d="m7 21 4-7 3 3 2 4" />
                            <path d="m6 12 4-5 4 1 3 4 3 1" />
                            <path d="m10 7 1 7" />
                          </svg>
                        )}

                        {nextLeg.mode === "シェアサイクル" && (
                          <svg
                            width="21"
                            height="21"
                            viewBox="0 0 24 24"
                            fill="none"
                            stroke="currentColor"
                            strokeWidth="1.6"
                            aria-hidden="true"
                          >
                            <circle cx="5" cy="17" r="4" />
                            <circle cx="19" cy="17" r="4" />
                            <path d="m5 17 5-9 5 9H5" />
                            <path d="m15 17 4-9" />
                            <path d="M16 8h4" />
                            <path d="M8 8h4" />
                          </svg>
                        )}

                        {nextLeg.mode === "鉄道" && (
                          <svg
                            width="20"
                            height="20"
                            viewBox="0 0 24 24"
                            fill="none"
                            stroke="currentColor"
                            strokeWidth="1.6"
                            aria-hidden="true"
                          >
                            <rect
                              x="5"
                              y="3"
                              width="14"
                              height="16"
                              rx="4"
                            />
                            <path d="M5 11h14" />
                            <path d="M12 3v8" />
                            <path d="m8 19-2 3" />
                            <path d="m16 19 2 3" />
                            <circle cx="9" cy="15" r="1" />
                            <circle cx="15" cy="15" r="1" />
                          </svg>
                        )}

                        <span>{nextLeg.mode}</span>

                        <strong>
                          {nextLeg.duration} min
                        </strong>

                      </div>

                      <span className="schedule-leg-line" />

                    </div>
                  )}

                </div>
              );
            })}

          </div>

        </section>

        <p className="plan-detail-note">
          開発用サンプルプラン・建築物モデルによる予想図
        </p>

      </div>

      {/* 固定フッター */}

      <footer className="plan-detail-footer">

        <button
          type="button"
          className="plan-detail-start-button"
          onClick={handleStartNavigation}
        >
          目的地に向かう →
        </button>

      </footer>

    </main>
  );
}
