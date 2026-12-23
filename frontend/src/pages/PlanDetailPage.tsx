
import {
  useLocation,
  useNavigate,
  useParams,
} from "react-router-dom";
import { lazy, Suspense } from "react";
import { mockPlans } from "../mocks/mockPlans";
import "../styles/PlanDetailPage.css";

const PlanMap = lazy(() => import("../components/PlanMap"));

export default function PlanDetailPage() {
  const navigate = useNavigate();
  const location = useLocation();
  const { planId } = useParams();

  const plan = mockPlans.find(
    (item) => item.id === planId
  );

  const searchConditions = location.state;

  const departureDate = searchConditions?.date;
  const departureTime = searchConditions?.time;

  const departure = departureDate && departureTime
    ? new Date(`${departureDate}T${departureTime}:00`)
    : null;

  function formatTime(offset: number) {
    if (!departure || Number.isNaN(departure.getTime())) {
      return `出発から${offset}分`;
    }

    const time = new Date(
      departure.getTime() + offset * 60 * 1000
    );

    return time.toLocaleTimeString("ja-JP", {
      hour: "2-digit",
      minute: "2-digit",
    });
  }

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
        <section className="detail-overview">
          <h2>{plan.title}</h2>

          <p>{plan.description}</p>

          <div className="detail-summary">
            <div>
              <span>所要時間</span>
              <strong>{plan.duration}分</strong>
            </div>

            <div>
              <span>撮影地点</span>
              <strong>{plan.stops.length}地点</strong>
            </div>
          </div>

          <p className="detail-transport">
            {plan.transport}
          </p>
        </section>

        <p className="detail-dev-note">
          開発モード：サンプルプラン
        </p>

        <section className="detail-map-section">
          <div className="detail-section-header">
            <h2>撮影ルート</h2>

            <button
              type="button"
              className="detail-3d-button"
              disabled
            >
              3D表示
            </button>
          </div>

          <Suspense
            fallback={
              <div className="detail-map-placeholder">
                <p>地図を読み込んでいます...</p>
              </div>
            }
          >
            <PlanMap />
          </Suspense>
        </section>

        <section className="detail-timeline-section">
          <h2>撮影タイムライン</h2>

          <div className="detail-timeline">
            {plan.stops.map((stop, index) => {
              const leg = plan.legs.find(
                (item) => item.fromStopId === stop.id
              );

              return (
                <div
                  className="timeline-item"
                  key={stop.id}
                >
                  <div className="timeline-number">
                    {index + 1}
                  </div>

                  <div className="timeline-body">
                    <article className="timeline-card">
                      <div className="timeline-card-header">
                        <h3>{stop.name}</h3>

                        <span className="timeline-arrival">
                          {formatTime(stop.arrivalOffset)}
                        </span>
                      </div>

                      <span className="timeline-composition">
                        {stop.composition}
                      </span>

                      <div className="timeline-time">
                        <span>仮の撮影予定時間</span>

                        <strong>
                          {formatTime(stop.arrivalOffset)}
                          {" 〜 "}
                          {formatTime(
                            stop.arrivalOffset +
                            stop.shootingMinutes
                          )}
                        </strong>
                      </div>

                      <div className="timeline-reason">
                        <span>構図の候補</span>
                        <p>{stop.reason}</p>
                      </div>
                    </article>

                    {leg && (
                      <div className="timeline-leg">
                        <span>{leg.mode}</span>
                        <span>{leg.duration}分</span>
                      </div>
                    )}
                  </div>
                </div>
              );
            })}
          </div>
        </section>
      </div>

      <footer className="plan-detail-footer">
        <button
          type="button"
          className="detail-start-button"
          disabled
        >
          ナビゲーションを開始 →
        </button>
      </footer>
    </main>
  );
}
