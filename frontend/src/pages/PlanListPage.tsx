
import { useState } from "react";
import { useLocation, useNavigate } from "react-router-dom";
import { mockPlans } from "../mocks/mockPlans";
import "../styles/PlanListPage.css";

export default function PlanListPage() {
  const navigate = useNavigate();
  const location = useLocation();

  const [selectedPlanId, setSelectedPlanId] = useState(
    mockPlans.find((plan) => plan.id === location.state?.selectedPlanId)?.id ?? mockPlans[0].id
  );

  const selectedPlan = mockPlans.find(
    (plan) => plan.id === selectedPlanId
  );

  return (
    <main className="plan-list-page">
      <header className="plan-list-header">
        <button
          type="button"
          onClick={() => navigate("/search", { state: location.state })}
          aria-label="撮影条件の設定に戻る"
        >
          ←
        </button>

        <h1>プランを選ぶ</h1>
        <span className="step-index">2 / 3</span>
      </header>

      <div className="plan-list-content">

        <p className="plan-list-note">
          横浜のサンプルです。時間と撮影地点を比べて、1つ選んでください。
        </p>

        <div className="plan-cards">
          {mockPlans.map((plan) => (
            <button
              type="button"
              key={plan.id}
              className={`plan-card ${
                selectedPlanId === plan.id ? "selected" : ""
              }`}
              aria-pressed={selectedPlanId === plan.id}
              onClick={() => setSelectedPlanId(plan.id)}
            >
              <div className="plan-card-header">
                <h2>{plan.title}</h2>

                <span
                  className="plan-select-icon"
                  aria-hidden="true"
                />
              </div>

              <p className="plan-card-description">
                {plan.description}
              </p>

              <div className="plan-summary">
                <span>所要時間：{plan.duration}分</span>
                <span>撮影：{plan.stops.length}地点</span>
              </div>

              <p className="plan-transport">
                {plan.transport}
              </p>

              <div className="plan-stops">
                {plan.stops.map((stop, index) => (
                  <div
                    className="plan-stop"
                    key={stop.id}
                  >
                    <span className="plan-stop-number">
                      {index + 1}
                    </span>

                    <span className="plan-stop-name">
                      {stop.name}
                    </span>

                    <span className="plan-composition">
                      {stop.composition}
                    </span>
                  </div>
                ))}
              </div>
            </button>
          ))}
        </div>

        <button
          type="button"
          className="plan-change-button"
          onClick={() => navigate("/search", { state: location.state })}
        >
          撮影条件を変更する
        </button>
      </div>

      <footer className="plan-list-footer">
        <button
          type="button"
          className="plan-detail-button"
          disabled={!selectedPlan}
          onClick={() => {
            if (!selectedPlan) return;

            void navigate(`/plans/${selectedPlan.id}`, {
              state: location.state,
            });
          }}
        >
          「{selectedPlan?.title}」の詳細を見る →
        </button>
      </footer>
    </main>
  );
}
