
import { useNavigate } from "react-router-dom";
import "../styles/HomePage.css";

const compositions = [
  { id: "above", label: "真上", image: "/images/above.jpg" },
  { id: "between", label: "間", image: "/images/between.jpg" },
  { id: "behind", label: "背後", image: "/images/behind.jpg" },
  { id: "beside", label: "横", image: "/images/beside.jpg" },
];

export default function HomePage() {
  const navigate = useNavigate();

  return (
    <main className="home-page">

      {/* ロゴ */}
      <header className="home-header">
        <span className="home-logo">PhotoCycle</span>
      </header>

      <div className="home-content">

        {/* キャッチコピー */}
        <section className="home-intro">
          <h1>
            まだ見ぬ絶景を、
            <br />
            撮りに行こう。
          </h1>
        </section>

        {/* メイン画像 */}
        <section className="home-hero">
          <img
            src="/images/hero.jpg"
            alt="太陽と横浜の街並みの撮影イメージ"
          />
          <span className="image-caption">
            撮影イメージ
          </span>
        </section>

        <p className="home-description">
          太陽と月、街並みが重なる特別な瞬間を。
        </p>

        {/* 4種類の撮影構図 */}
        <section className="home-compositions">
          <h2>出会える4つの構図</h2>

          <div className="composition-grid">
            {compositions.map((item) => (
              <div
                className="composition-card"
                key={item.id}
              >
                <img
                  src={item.image}
                  alt={`${item.label}の撮影イメージ`}
                />
                <span>{item.label}</span>
              </div>
            ))}
          </div>

          <p className="composition-caption">
            撮影イメージ
          </p>
        </section>

        {/* 対応地域 */}
        <section className="home-region">
          <span>対応地域</span>
          <strong>横浜・みなとみらい</strong>
        </section>

      </div>

      {/* 撮影プラン作成ボタン */}
      <footer className="home-footer">
        <button
          type="button"
          className="home-start-button"
          onClick={() => navigate("/search")}
        >
          撮影プランを作成
          <span>→</span>
        </button>
      </footer>

    </main>
  );
}
