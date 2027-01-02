import { useEffect, useState } from "react";
import { searchPlans } from "../service/livePlans";

import {
  useLocation,
  useNavigate,
} from "react-router-dom";
import "../styles/CalculatingPage.css";

// 新規検索時の計算項目

const searchStages = [
  {
    id: "celestial",
    icon: "☀",
    title: "太陽・月の位置を計算",
    description: "撮影日時の天体位置を調べます",
  },
  {
    id: "composition",
    icon: "◎",
    title: "撮影地点・構図の探索",
    description: "建物と太陽・月の位置関係を調べます",
  },
  {
    id: "routing",
    icon: "↝",
    title: "移動ルートの計算",
    description: "移動手段と撮影時間を考慮します",
  },
];

export default function CalculatingPage() {
  const navigate = useNavigate();
  const location = useLocation();

  const request = location.state;

  const [error, setError] = useState("");
  const [attempt, retry] = useState(0);
  useEffect(() => {
    let active = true;
    const controller = new AbortController();
    const timer = setTimeout(() => controller.abort(), 110000);
    const start = setTimeout(() => {
      searchPlans(request, controller.signal).then(state => {
        if (active) navigate("/plans", { state, replace: true });
      }).catch(err => {
        if (active) setError(controller.signal.aborted ? "時間がかかっています。条件を変えるか再試行してください。"
          : err instanceof TypeError ? "通信または応答の確認に失敗しました。" : err.message);
      }).finally(() => clearTimeout(timer));
    }, 0);
    return () => {
      active = false;
      clearTimeout(start);
      clearTimeout(timer);
      controller.abort();
    };
  }, [request, navigate, attempt]);

  function handleCancel() {
    navigate("/search", {state: request, replace: true});
  }

  return (
    <main className="calculating-page">

      {/* ヘッダー */}

      <header className="calculating-header">
        <span>PhotoCycle</span>
      </header>

      {error ? <div className="calculating-content" role="alert">
        <p>{error}</p>
        <button type="button" className="calculating-demo-button"
          onClick={() => {setError(""); retry(n => n+1)}}>再試行</button>
      </div> : <div className="calculating-content">
        {/* 天体アニメーション */}

        <div
          className="orbit-animation"
          aria-hidden="true"
        >
          <div className="orbit-outer" />

          <div className="orbit-inner">
            <div className="orbit-moon" />
          </div>

          <div className="orbit-sun" />
        </div>

        {/* タイトル */}

        <section className="calculating-intro">
          <h1>撮影プランを計算中</h1>
          <p>撮影時刻に間に合う地点を探しています</p>
        </section>

        {/* 計算項目 */}

        <div className="calculating-stages">
          {searchStages.map((stage) => (
            <div
              className="calculating-stage"
              key={stage.id}
            >
              <span
                className="stage-icon"
                aria-hidden="true"
              >
                {stage.icon}
              </span>

              <div className="stage-text">
                <h2>{stage.title}</h2>
                <p>{stage.description}</p>
              </div>
            </div>
          ))}
        </div>

      </div>}

      {/* 固定フッター */}

      <footer className="calculating-footer">
        <button
          type="button"
          className="calculating-cancel-button"
          onClick={handleCancel}
        >
          {error ? "条件を変更する" : "キャンセル"}
        </button>
      </footer>

    </main>
  );
}
