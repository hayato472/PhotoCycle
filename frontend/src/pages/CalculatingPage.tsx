
import { useLocation, useNavigate } from "react-router-dom";
import "../styles/CalculatingPage.css";

const stages = [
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
    title: "最適な移動ルートの計算",
    description: "移動手段と撮影時間を考慮します",
  },
];

export default function CalculatingPage() {
  const navigate = useNavigate();
  const location = useLocation();

  return (
    <main className="calculating-page">
      <header className="calculating-header">
        <span>PhotoCycle</span>
      </header>

      <div className="calculating-content">
        <div className="orbit-animation" aria-hidden="true">
          <div className="orbit-outer" />

          <div className="orbit-inner">
            <div className="orbit-moon" />
          </div>

          <div className="orbit-sun" />
        </div>

        <section className="calculating-intro">
          <h1>撮影プランを計算中</h1>
          <p>特別な瞬間を探しています</p>
        </section>

        <div className="calculating-stages">
          {stages.map((stage) => (
            <div className="calculating-stage" key={stage.id}>
              <span className="stage-icon">
                {stage.icon}
              </span>

              <div className="stage-text">
                <h2>{stage.title}</h2>
                <p>{stage.description}</p>
              </div>
            </div>
          ))}
        </div>

        {import.meta.env.DEV && (
          <>
            <p className="calculating-note">
              開発モード：計算APIは未接続です
            </p>

            <button
              type="button"
              className="calculating-demo-button"
              onClick={() =>
                navigate("/plans", {
                  state: location.state,
                })
              }
            >
              サンプルプランを表示 →
            </button>
          </>
        )}
      </div>

      <footer className="calculating-footer">
        <button
          type="button"
          className="calculating-cancel-button"
          onClick={() => navigate("/search")}
        >
          キャンセル
        </button>
      </footer>
    </main>
  );
}
