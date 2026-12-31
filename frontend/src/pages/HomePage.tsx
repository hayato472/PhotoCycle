import { useNavigate } from "react-router-dom";
import { Aperture, ArrowRight, MapPin, MapPinned } from "lucide-react";
import "../styles/HomePage.css";

const compositions = [
  ["above", "建物の真上に", "ビルの真上に浮かぶ月"],
  ["between", "ビルの間に", "ビルの間からのぞく満月"],
  ["behind", "建物の背後に", "夕日を背にした街のシルエット"],
  ["beside", "タワーの横に", "タワーの横に並ぶ月"],
];

export default function HomePage() {
  const navigate = useNavigate();
  return (
    <main className="home-page">
      <header className="home-header">
        <span className="home-logo"><Aperture aria-hidden="true" size={28}/>PhotoCycle</span>
        <span><MapPin size={16} aria-hidden="true"/>横浜・みなとみらい</span>
      </header>
      <section className="home-hero">
        <img src="/images/hero.jpg" alt="日が沈む横浜の街並み" fetchPriority="high" />
        <div>
          <h1>街と空が重なる、<br/>その瞬間を撮ろう。</h1>
          <p>太陽や月をどこから、何時に撮るか。<br/>撮影スポットと巡る順番を決められます。</p>
          <button className="home-start-button" onClick={() => navigate("/search")}>
            撮影プランを作る <ArrowRight aria-hidden="true" size={21}/>
          </button>
          <button className="home-sample" onClick={() => navigate("/plans/balance")}>
            <MapPinned aria-hidden="true" size={18}/> 3Dでサンプルを見る
          </button>
        </div>
      </section>
      <section className="home-compositions">
        <h2>どんな構図で撮る？</h2>
        <div className="composition-grid">
          {compositions.map(([id, label, alt]) => (
            <figure key={id}>
              <img loading="lazy" decoding="async" fetchPriority="low" src={`/images/${id}.jpg`} alt={alt}/>
              <figcaption>{label}</figcaption>
            </figure>
          ))}
        </div>
        <p>写真は構図のイメージです。</p>
      </section>
    </main>
  );
}
