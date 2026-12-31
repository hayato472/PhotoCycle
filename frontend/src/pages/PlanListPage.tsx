
import { useState } from "react";
import { useLocation, useNavigate } from "react-router-dom";
import { mockPlans, type Plan } from "../mocks/mockPlans";
import "../styles/PlanListPage.css";
import { formatStopTime } from "../utils/shootingDateTime";

export default function PlanListPage() {
  const navigate = useNavigate();
  const location = useLocation();

  const real = location.state?.resultSource === "scored";
  const plans: Plan[] = real ? (location.state.plans ?? []) : mockPlans;
  const [selectedPlanId, setSelectedPlanId] = useState(
    plans.find((plan) => plan.id === location.state?.selectedPlanId)?.id ?? plans[0]?.id
  );

  const selectedPlan = plans.find(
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
          {real ? "指定時刻から2時間以内の撮影候補。撮影スコアと徒歩の概算時間で比較しています。" : "横浜のサンプルです。時間と撮影地点を比べて、1つ選んでください。"}
        </p>

        <div className="plan-cards">
          {plans.map((plan) => (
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
                {plan.scoreAverage !== undefined && <span>平均 {plan.scoreAverage.toFixed(1)} / 100</span>}
              </div>

              <p className="plan-transport">
                {plan.transport}{plan.totalWalkMinutes !== undefined && " · 約" + plan.totalWalkMinutes + "分歩く"}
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
                      {stop.name}{stop.shootingDateTimeUtc && <small style={{ display: "block", color: "#b8bdc5", fontSize: 12 }}>{formatStopTime(stop.shootingDateTimeUtc)}</small>}
                    </span>

                    <span className="plan-composition">
                      {stop.score === undefined ? stop.composition : stop.score.toFixed(1) + "点"}
                    </span>
                  </div>
                ))}
              </div>
            </button>
          ))}
        </div>

        {real && !plans.length && <p className="plan-list-note">この条件で到達可能な候補が見つかりませんでした。日時・出発地点・準備時間を変えて検索してください。</p>}
        {real && plans.some(p => p.stops.some(s => s.weatherAvailable === false)) && <p className="plan-list-note">一部のスコアには気象情報が含まれません（気象未取得の満点は85点）。</p>}
        {real && <p className="plan-list-note">5分間隔の近似評価。候補の絞り込み・移動時間の概算のため、全候補の最適解や撮影成功を保証しません。</p>}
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
              state: { ...location.state, activePlan: selectedPlan, plans, resultSource: real ? "scored" : "sample" },
            });
          }}
        >
          {selectedPlan ? "「" + selectedPlan.title + "」の詳細を見る →" : "候補なし"}
        </button>
      </footer>
    </main>
  );
}
