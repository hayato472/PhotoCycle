
import { useState, lazy, Suspense } from "react";

import {
  useNavigate,
  useParams,
  useLocation,
} from "react-router-dom";

import { mockPlans } from "../mocks/mockPlans";

import "../styles/PlanDetailPage.css";

const PlanMap = lazy(
  () => import("../components/PlanMap")
);

const ShootingPreview3D = lazy(
  () => import("../components/ShootingPreview3D")
);

export default function PlanDetailPage() {
  const navigate = useNavigate();
  const location = useLocation();
  const { planId } = useParams();

  const [expandedStopId, setExpandedStopId] =
    useState<string | null>(null);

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

  function formatTime(offset: number) {
    if (
      !searchConditions?.date ||
      !searchConditions?.time
    ) {
      return `出発から${offset}分後`;
    }

    const departure = new Date(
      `${searchConditions.date}T${searchConditions.time}`
    );

    if (Number.isNaN(departure.getTime())) {
      return `出発から${offset}分後`;
    }

    departure.setMinutes(
      departure.getMinutes() + offset
    );

    return departure.toLocaleTimeString("ja-JP", {
      hour: "2-digit",
      minute: "2-digit",
      hour12: false,
    });
  }

  function handleStartNavigation() {
    navigate(`/movement/${plan!.id}`, {
      state: {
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

      <header className="plan-detail-header">
        <button
          type="button"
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

          <p>{plan.description}</p>

          <div className="plan-detail-summary">
            <span>
              所要時間：{plan.duration}分
            </span>

            <span>
              撮影：{plan.stops.length}地点
            </span>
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
          <h2>撮影スケジュール</h2>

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

            return (
              <div
                className="timeline-item"
                key={stop.id}
              >

                <div className="timeline-stop">

                  <div className="timeline-stop-header">
                    <span className="timeline-number">
                      {index + 1}
                    </span>

                    <div>
                      <span className="timeline-time">
                        {formatTime(stop.arrivalOffset)}
                      </span>

                      <h3>{stop.name}</h3>
                    </div>
                  </div>

                  <div className="timeline-stop-details">
                    <span>
                      構図：{stop.composition}
                    </span>

                    <span>
                      撮影時間：{stop.shootingMinutes}分
                    </span>
                  </div>

                  <p className="timeline-reason">
                    {stop.reason}
                  </p>

                  {/* 3D景色予想図の展開 */}

                  <button
                    type="button"
                    className={`timeline-3d-button ${
                      isExpanded ? "expanded" : ""
                    }`}
                    aria-expanded={isExpanded}
                    aria-controls={`preview-${stop.id}`}
                    onClick={() =>
                      togglePreview(stop.id)
                    }
                  >
                    <span>
                      {isExpanded
                        ? "3D景色予想図を閉じる"
                        : "3D景色予想図を確認"}
                    </span>

                    <span className="timeline-3d-arrow">
                      {isExpanded ? "−" : "＋"}
                    </span>
                  </button>

                  {isExpanded && (
                    <div
                      id={`preview-${stop.id}`}
                      className="timeline-3d-preview"
                    >
                      <div className="timeline-3d-preview-heading">
                        <div>
                          <span>SCENERY PREVIEW</span>
                          <h4>{stop.name}からの景色</h4>
                        </div>

                        <span className="timeline-3d-badge">
                          PLATEAU
                        </span>
                      </div>

                      <p className="timeline-3d-description">
                        撮影地点から見える建築物を
                        3D都市モデルで確認できます。
                      </p>

                      <Suspense
                        fallback={
                          <div className="timeline-3d-loading">
                            3D予想図を準備しています...
                          </div>
                        }
                      >
                        <ShootingPreview3D
                          stop={stop}
                        />
                      </Suspense>

                      <div className="timeline-3d-coordinates">
                        <span>
                          緯度：
                          {stop.latitude.toFixed(5)}
                        </span>

                        <span>
                          経度：
                          {stop.longitude.toFixed(5)}
                        </span>
                      </div>
                    </div>
                  )}

                </div>

                {nextLeg && (
                  <div className="timeline-leg">
                    <span>↓</span>

                    <span>{nextLeg.mode}</span>

                    <span>
                      約{nextLeg.duration}分
                    </span>
                  </div>
                )}

              </div>
            );
          })}
        </section>

        <p className="plan-detail-note">
          開発モード：撮影地点・時刻・移動時間は
          サンプルデータです。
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
