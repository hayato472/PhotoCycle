
import { useState } from "react";
import {
  useNavigate,
  useLocation,
} from "react-router-dom";
import { mockPlans } from "../mocks/mockPlans";
import "../styles/PlanListPage.css";

export default function PlanListPage() {
  const navigate = useNavigate();
  const location = useLocation();

  const [selectedPlanId, setSelectedPlanId] =
    useState(mockPlans[0].id);

  const selectedPlan = mockPlans.find(
    (plan) => plan.id === selectedPlanId
  );

  return (
    <main className="plan-list-page">

      {/* ヘッダー */}

      <header className="plan-list-header">
        <button
          type="button"
          aria-label="撮影条件設定に戻る"
          onClick={() =>
            navigate("/search", {
              state: location.state,
            })
          }
        >
          ←
        </button>

        <h1>撮影プラン</h1>
      </header>

      {/* メインコンテンツ */}

      <div className="plan-list-content">
        <p className="plan-list-description">
          あなたに合った撮影プランを選ぼう。
        </p>

        <p className="plan-dev-note">
          開発モード：サンプルデータを表示しています
        </p>

        <div className="plan-list">
          {mockPlans.map((plan) => (
            <button
              type="button"
              key={plan.id}
              className={`plan-card ${
                selectedPlanId === plan.id
                  ? "selected"
                  : ""
              }`}
              aria-pressed={
                selectedPlanId === plan.id
              }
              onClick={() =>
                setSelectedPlanId(plan.id)
              }
            >

              {/* プラン名・選択状態 */}

              <div className="plan-card-header">
                <h2>{plan.title}</h2>

                <span className="plan-select-icon" />
              </div>

              <p className="plan-card-description">
                {plan.description}
              </p>

              {/* 所要時間・撮影地点数 */}

              <div className="plan-summary">
                <span>
                  所要時間：{plan.duration}分
                </span>

                <span>
                  撮影：{plan.stops.length}地点
                </span>
              </div>

              {/* 移動手段 */}

              <p className="plan-transport">
                {plan.transport}
              </p>

              {/* 撮影地点一覧 */}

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

                    <span className="plan-stop-composition">
                      {stop.composition}
                    </span>
                  </div>
                ))}
              </div>

            </button>
          ))}
        </div>
      </div>

      {/* 固定フッター */}

      <footer className="plan-list-footer">
        <button
          type="button"
          className="plan-change-button"
          onClick={() =>
            navigate("/search", {
              state: location.state,
            })
          }
        >
          撮影条件を変更する
        </button>

        <button
          type="button"
          className="plan-detail-button"
          disabled={!selectedPlan}
          onClick={() => {
            if (!selectedPlan) return;

            navigate(`/plans/${selectedPlan.id}`, {
              state: location.state,
            });
          }}
        >
          選択したプランの詳細を見る →
        </button>
      </footer>

    </main>
  );
}
