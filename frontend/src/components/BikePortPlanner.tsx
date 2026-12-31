import { useState } from "react";
import { ArrowRight, Bike, Check, MapPin, RefreshCw } from "lucide-react";
import type { BikeProvider, PortChoice, ProviderOptions, Purpose } from "../service/bikeshareApi";
import { providerNames } from "../service/bikeshareApi";
import type { BikeJourney } from "../utils/mobilityJourney";
import { availabilityText, distanceLabel, isUsable, recommendPair, validPair } from "../utils/mobilityJourney";

const formatter = new Intl.DateTimeFormat("ja-JP", {
  timeZone: "Asia/Tokyo", hour: "2-digit", minute: "2-digit", second: "2-digit", hourCycle: "h23",
});
function reportedAt(value: string | null | undefined) {
  return value && Number.isFinite(Date.parse(value)) ? formatter.format(new Date(value)) : "不明";
}
export function PortSummary({ port, purpose, now }: { port: PortChoice; purpose: Purpose; now: number }) {
  const status = port.station.status;
  const usable = isUsable(port, purpose, now);
  return <div className="mob-port-summary">
    <span className="mob-port-role">{purpose === "rent" ? "貸出" : "返却"}</span>
    <div className="mob-port-info">
      <strong>{port.station.information.name}</strong>
      <div className="mob-port-details">
        <span className={usable ? "mob-good" : "mob-unknown"}>
          {purpose === "rent" ? (status?.num_bikes_available ?? "不明") + " 台" : (status?.num_docks_available ?? "不明") + " 枠"}
          {!usable && "（取得値）"}
        </span>
        <span>直線 {distanceLabel(port.distance_m)}</span>
      </div>
      <small>{availabilityText(port, purpose, now)} · ポート報告 {reportedAt(status?.station_reported_at_utc)}</small>
    </div>
  </div>;
}
function PortSelect({ ports, value, purpose, now, onChange }: {
  ports: PortChoice[]; value: string; purpose: Purpose; now: number; onChange: (key: string) => void;
}) {
  return <select aria-label={purpose === "rent" ? "貸出ポート" : "返却ポート"} value={value}
    onChange={event => onChange(event.target.value)}>
    <option value="">ポートを選択</option>
    {ports.map(p => <option key={p.station.station_key} value={p.station.station_key} disabled={!isUsable(p, purpose, now)}>
      {p.station.information.name} · {distanceLabel(p.distance_m)} · {purpose === "rent" ? p.station.status?.num_bikes_available ?? "?" : p.station.status?.num_docks_available ?? "?"}{purpose === "rent" ? "台" : "枠"}
    </option>)}
  </select>;
}
function ProviderCard({ option, now, selected, onSelect, busy }: {
  option: ProviderOptions; now: number; selected: BikeJourney | null; onSelect: (journey: BikeJourney) => void; busy: boolean;
}) {
  const best = recommendPair(option, now);
  const [rentKey, setRentKey] = useState("");
  const [returnKey, setReturnKey] = useState("");
  const rent = option.rent.find(p => p.station.station_key === rentKey) ??
    (selected?.provider === option.provider ? option.rent.find(p => p.station.station_key === selected.rent.station.station_key) : undefined) ?? best?.rent;
  const drop = option.drop.find(p => p.station.station_key === returnKey) ??
    (selected?.provider === option.provider ? option.drop.find(p => p.station.station_key === selected.drop.station.station_key) : undefined) ?? best?.drop;
  const chosen = selected?.provider === option.provider &&
    selected.rent.station.station_key === rent?.station.station_key && selected.drop.station.station_key === drop?.station.station_key;
  const eligible = rent && drop && validPair(rent, drop, now);
  return <article className={"mob-provider " + (chosen ? "is-selected" : "")}>
    <div className="mob-provider-header">
      <div className={"mob-provider-mark " + option.provider}><Bike size={19}/></div>
      <div><h3>{providerNames[option.provider]}</h3>
        <small>貸出 {option.rent.length}件 · 返却 {option.drop.length}件</small></div>
      {chosen && <Check size={21} className="mob-good" aria-label="選択中"/>}
    </div>
    {option.partial && <p className="mob-warning">{option.errors.length ? option.errors.join(" / ") : "一部情報を取得できませんでした。"}</p>}
    {!best && !rent && !drop && <p className="mob-note">{option.partial ? "ポートの有無を確定できません。" : "現在の条件で組み合わせ可能なポートがありません。検索範囲を変更するか更新してください。"}</p>}
    {rent && <PortSummary port={rent} purpose="rent" now={now}/>}
    {drop && <PortSummary port={drop} purpose="return" now={now}/>}
    {(option.rent.length > 0 || option.drop.length > 0) && <details className="mob-provider-details">
      <summary>ポートを個別に選ぶ</summary>
      {option.rent.length > 0 && <div className="mob-port-control">
        <PortSelect ports={option.rent} value={rent?.station.station_key ?? ""} purpose="rent" now={now} onChange={setRentKey}/>
      </div>}
      {option.drop.length > 0 && <div className="mob-port-control">
        <PortSelect ports={option.drop} value={drop?.station.station_key ?? ""} purpose="return" now={now} onChange={setReturnKey}/>
      </div>}
    </details>}
    {rent && drop && rent.station.station_key === drop.station.station_key &&
      <p className="mob-warning">貸出と返却は異なるポートを選んでください。</p>}
    {rent && drop && <button className="mob-secondary mob-full" type="button" disabled={busy || !eligible}
      onClick={() => onSelect({ provider: option.provider, rent, drop })}>
      {chosen ? "このポートで案内を選択済み" : "この組み合わせで案内"}{chosen ? <Check size={16}/> : <MapPin size={16}/>}
    </button>}
  </article>;
}
export default function BikePortPlanner({ options, now, pending, error, radius, setRadius, refresh, selected,
  rentedProvider, onSelect, onChangeReturn, ready }: {
  options: ProviderOptions[]; now: number; pending: boolean; error: string; radius: number;
  setRadius: (radius: number) => void; refresh: () => void; selected: BikeJourney | null;
  rentedProvider: BikeProvider | null; onSelect: (journey: BikeJourney) => void;
  onChangeReturn: (port: PortChoice) => void; ready: boolean;
}) {
  return <section className="mob-bike-planner" aria-label="シェアサイクル候補">
    <div className="mob-section-head">
      <div><h2>{rentedProvider ? "返却先の変更" : "事業者とポートを選ぶ"}</h2>
        <p>{rentedProvider ? providerNames[rentedProvider] + " の返却先のみ" : "貸出・返却を同じ事業者で比較"}</p></div>
      <button type="button" className="mob-icon-button" disabled={pending || !ready} onClick={refresh}
        aria-label="ポート情報を更新"><RefreshCw size={19} className={pending ? "mob-spin" : ""}/></button>
    </div>
    <div className="mob-radius">
      <label htmlFor="mob-radius">周辺検索</label>
      <select id="mob-radius" value={radius} disabled={pending || !ready} onChange={e => setRadius(Number(e.target.value))}>
        <option value={300}>300 m</option><option value={500}>500 m</option>
        <option value={800}>800 m</option><option value={1500}>1.5 km</option><option value={3000}>3 km</option>
      </select>
    </div>
    {!ready && <p className="mob-warning">GPSまたは地図から出発地点の座標を指定してください。</p>}
    {pending && <p role="status" className="mob-note">ポート情報を取得しています…</p>}
    {error && <p className="mob-warning" role="alert">{error}</p>}
    {!rentedProvider && options.length > 0 && <div className="mob-compare-grid" aria-label="事業者別の候補比較">
      {options.map(option => {
        const pair = recommendPair(option, now);
        return <button key={option.provider} type="button" className={"mob-compare-card " + option.provider}
          disabled={!pair || pending} onClick={() => pair && onSelect(pair)}>
          <strong>{providerNames[option.provider]}</strong>
          {pair ? <>
            <span>{pair.rent.station.status?.num_bikes_available ?? "不明"} 台 / {pair.drop.station.status?.num_docks_available ?? "不明"} 枠</span>
            <small>貸出側＋返却側 直線 {distanceLabel(pair.rent.distance_m + pair.drop.distance_m)}</small>
            <b>近いポートで案内 <ArrowRight size={13}/></b>
          </> : <><small>{option.partial ? "情報を確認できません" : "有効な組み合わせなし"}</small><b>候補を下で確認</b></>}
        </button>;
      })}
    </div>}
    {!rentedProvider && options.map(option =>
      <ProviderCard key={option.provider} option={option} now={now} selected={selected} onSelect={onSelect} busy={pending}/>)}
    {rentedProvider && options.filter(o => o.provider === rentedProvider).map(option =>
      <div className="mob-provider" key={option.provider}>
        {option.partial && <p className="mob-warning">{option.errors.join(" / ") || "一部情報が取得できません"}</p>}
        {option.drop.length === 0 && <p className="mob-note">{option.partial ? "返却ポートの有無を確定できません。" : "空きのある返却ポートが見つかりません。"}</p>}
        {option.drop.filter(p => p.station.station_key !== selected?.drop.station.station_key).map(p =>
          <div className="mob-alternative" key={p.station.station_key}>
            <PortSummary port={p} purpose="return" now={now}/>
            <button className="mob-secondary" type="button" disabled={pending || !isUsable(p, "return", now)}
              onClick={() => onChangeReturn(p)}>返却先に変更</button>
          </div>)}
      </div>)}
    <p className="mob-note">空き状況は取得時点の情報です。予約・返却枠の確保は行いません。実際の利用は各事業者のアプリで確認してください。距離は道路距離ではなく直線距離です。</p>
  </section>;
}
