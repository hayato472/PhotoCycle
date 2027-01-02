import { jst } from "../service/livePlans";

import {
  useState,
  useEffect,
  useRef,
  lazy,
  Suspense,
} from "react";
import { useNavigate, useLocation } from "react-router-dom";

import type {
  CelestialPreference,
} from "../utils/celestialCamera";
import "../styles/SearchConditionPage.css";

import type {
  StartCoordinates,
} from "../components/StartLocationMap";

const StartLocationMap = lazy(
  () => import("../components/StartLocationMap")
);

const starts = [
  { name: "横浜港周辺（検証地点）", latitude: 35.45, longitude: 139.63 },
  { name: "桜木町駅周辺", latitude: 35.4509, longitude: 139.6311 },
  { name: "みなとみらい駅周辺", latitude: 35.4575, longitude: 139.6329 },
  { name: "馬車道駅周辺", latitude: 35.4502, longitude: 139.6363 },
];

type LocationType = "gps" | "search" | "map";

export default function SearchConditionPage() {
  const navigate = useNavigate();
  const location = useLocation();

  const previousConditions =
    location.state?.searchConditions ??
    location.state;

  const previousTarget = previousConditions?.targetBody;

  const [targetBody, setTargetBody] =
    useState<CelestialPreference>(
      previousTarget === "sun" ||
      previousTarget === "moon"
        ? previousTarget
        : "auto"
    );

  const targetOptions: {
    id: CelestialPreference;
    label: string;
    icon: string;
  }[] = [
    { id: "sun", label: "太陽", icon: "☀" },
    { id: "moon", label: "月", icon: "☾" },
    { id: "auto", label: "おまかせ", icon: "✧" },
  ];

  const [locationType, setLocationType] =
    useState<LocationType>(previousConditions?.locationType ?? "search");

  const [locationName, setLocationName] = useState<string>(previousConditions?.locationName ?? starts[0].name);

  const [gpsLocation, setGpsLocation] =
    useState<StartCoordinates | null>(previousConditions?.locationType === "gps" ? previousConditions.startLocation : null);

  const [mapLocation, setMapLocation] =
    useState<StartCoordinates | null>(previousConditions?.locationType === "map" ? previousConditions.startLocation : null);

  const [gpsLoading, setGpsLoading] =
    useState(false);

  const [gpsError, setGpsError] =
    useState("");

  const gpsRequestRef = useRef(0);

  useEffect(() => {
    return () => {
      gpsRequestRef.current += 1;
    };
  }, []);

  const startLocation =
    locationType === "gps"
      ? gpsLocation
      : locationType === "map"
        ? mapLocation
        : starts.find(p => p.name === locationName);

  const [cycle, setCycle] = useState<boolean>(previousConditions?.cycle ?? true);
  const localNow = jst();
  const later = jst(Date.now() + 90 * 60000);
  const [date, setDate] = useState<string>(previousConditions?.date ?? localNow.slice(0,10));
  const [time, setTime] = useState<string>(previousConditions?.time ?? localNow.slice(11));
  const [shotDate, setShotDate] = useState<string>(previousConditions?.shotDate ?? later.slice(0,10));
  const [shotTime, setShotTime] = useState<string>(previousConditions?.shotTime ?? later.slice(11));
  const [prepTime, setPrepTime] = useState<number>(previousConditions?.prepTime ?? 15);

  const locationOptions: {
    id: LocationType;
    label: string;
  }[] = [
    {
      id: "gps",
      label: "現在地を使用",
    },
    {
      id: "search",
      label: "駅・地点を選択",
    },
    {
      id: "map",
      label: "地図から選択",
    },
  ];

  function acquireCurrentLocation() {
    if (!navigator.geolocation) {
      setGpsError(
        "この端末では現在地を取得できません。"
      );
      return;
    }

    const requestId = ++gpsRequestRef.current;

    setGpsLoading(true);
    setGpsError("");
    setGpsLocation(null);

    navigator.geolocation.getCurrentPosition(
      (position) => {
        if (requestId !== gpsRequestRef.current) {
          return;
        }

        setGpsLocation({
          latitude: position.coords.latitude,
          longitude: position.coords.longitude,
          accuracy: position.coords.accuracy,
        });

        setGpsLoading(false);
      },

      (error) => {
        if (requestId !== gpsRequestRef.current) {
          return;
        }

        setGpsLoading(false);

        if (error.code === 1) {
          setGpsError(
            "位置情報の利用を許可してください。"
          );
        } else if (error.code === 3) {
          setGpsError(
            "現在地取得がタイムアウトしました。"
          );
        } else {
          setGpsError(
            "現在地を取得できませんでした。"
          );
        }
      },

      {
        enableHighAccuracy: true,
        timeout: 15000,
        maximumAge: 0,
      }
    );
  }

  return (
    <main className="search-page">

      {/* ヘッダー */}

      <header className="search-header">
        <button
          type="button"
          aria-label="ホームに戻る"
          onClick={() => navigate("/")}
        >
          ←
        </button>

        <h1>撮影条件の設定</h1>
      </header>

      <div className="search-content">


        {/* 撮影対象 */}

        <section className="search-section">
          <h2>何を撮りたい？</h2>

          <div className="celestial-options">
            {targetOptions.map((item) => (
              <button
                type="button"
                key={item.id}
                className={`celestial-option ${
                  targetBody === item.id
                    ? "selected"
                    : ""
                }`}
                aria-pressed={targetBody === item.id}
                onClick={() => setTargetBody(item.id)}
              >
                <span
                  className="celestial-option-icon"
                  aria-hidden="true"
                >
                  {item.icon}
                </span>

                <span>{item.label}</span>
              </button>
            ))}
          </div>
        </section>

        {/* 出発地点 */}

        <section className="search-section">
          <h2>出発地点</h2>

          <div className="location-options">
            {locationOptions.map((item) => (
              <button
                type="button"
                key={item.id}
                className={`location-option ${
                  locationType === item.id
                    ? "selected"
                    : ""
                }`}
                aria-pressed={
                  locationType === item.id
                }
                onClick={() =>
                  setLocationType(item.id)
                }
              >
                <span className="location-option-label">
                  {item.label}
                </span>

                <span
                  className="location-radio-icon"
                  aria-hidden="true"
                />
              </button>
            ))}
          </div>

          {locationType === "gps" && (
            <div className="start-location-panel">

              <button
                type="button"
                className="start-location-button"
                onClick={acquireCurrentLocation}
                disabled={gpsLoading}
                aria-busy={gpsLoading}
              >
                {gpsLoading
                  ? "現在地を取得中..."
                  : gpsLocation
                    ? "現在地を再取得"
                    : "◎ 現在地を取得"}
              </button>

              {gpsLocation && (
                <div
                  className="start-location-success"
                  role="status"
                >
                  <strong>現在地取得済み</strong>

                  <small>
                    位置精度：
                    約{Math.round(
                      gpsLocation.accuracy ?? 0
                    )}m
                  </small>

                  <small>
                    {gpsLocation.latitude.toFixed(5)}
                    {" / "}
                    {gpsLocation.longitude.toFixed(5)}
                  </small>
                </div>
              )}

              {gpsError && (
                <p
                  className="start-location-error"
                  role="alert"
                >
                  {gpsError}
                </p>
              )}

            </div>
          )}

          {locationType === "search" && (
            <select className="location-input" aria-label="出発地点" value={locationName}
              onChange={e => setLocationName(e.target.value)}>
              {starts.map(p => <option key={p.name}>{p.name}</option>)}
            </select>
          )}

          {locationType === "map" && (
            <div className="start-location-panel">

              <Suspense
                fallback={
                  <div className="start-map-loading">
                    地図を読み込んでいます...
                  </div>
                }
              >
                <StartLocationMap
                  selected={mapLocation}
                  onSelect={setMapLocation}
                />
              </Suspense>

              {mapLocation ? (
                <div className="start-location-success">
                  <strong>出発地点を選択済み</strong>

                  <small>
                    {mapLocation.latitude.toFixed(5)}
                    {" / "}
                    {mapLocation.longitude.toFixed(5)}
                  </small>
                </div>
              ) : (
                <p className="search-note">
                  地図をタップして出発地点を指定
                </p>
              )}

            </div>
          )}
        </section>

        {/* 移動手段 */}

        <section className="search-section">
          <h2>移動手段</h2>

          <div className="transport-options" style={{gridTemplateColumns: "repeat(2, minmax(0, 1fr))"}}>

            <button
              type="button"
              className="transport-option selected"
              disabled
            >
              <svg width="24" height="24" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true"><circle cx="13" cy="4" r="2" /><path d="m10 22 2-6-2-3 2-5 3 3 3 1M8 11l4-3m0 8 4 1 2 5" /></svg>
              <span>徒歩</span>
              <small>常に有効</small>
            </button>

            <button
              type="button"
              className={`transport-option ${
                cycle ? "selected" : ""
              }`}
              aria-pressed={cycle}
              onClick={() => setCycle(!cycle)}
            >
              <svg width="24" height="24" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true"><circle cx="5" cy="17" r="3.5" /><circle cx="19" cy="17" r="3.5" /><path d="m5 17 4-7 4 7H5m8 0 3-7 3 7M8 8h3m4 0h2" /></svg>
              <span>シェアサイクル</span>
              <small>{cycle ? "ON" : "OFF"}</small>
            </button>

          </div>
        </section>

        {/* 出発日時 */}

        <section className="search-section">
          <h2>出発日時（日本時間）</h2>

          <div className="datetime-options">
            <input
              type="date"
              aria-label="出発日"
              value={date}
              onChange={(e) =>
                setDate(e.target.value)
              }
            />

            <input
              type="time"
              aria-label="出発時刻"
              value={time}
              onChange={(e) =>
                setTime(e.target.value)
              }
            />
          </div>
        </section>

        <section className="search-section">
          <h2>撮影日時（日本時間）</h2>
          <div className="datetime-options">
            <input type="date" aria-label="撮影日" min={date} value={shotDate} onChange={e=>setShotDate(e.target.value)} />
            <input type="time" aria-label="撮影時刻" value={shotTime} onChange={e=>setShotTime(e.target.value)} />
          </div>
          <p className="search-note">横浜港周辺の撮影候補を検索します。移動と準備の時間を確保してください。</p>
        </section>

        {/* 撮影準備時間 */}

        <section className="search-section">
          <h2>撮影準備時間</h2>

          <div className="prep-options">
            {[5, 10, 15, 30].map((minutes) => (
              <button
                type="button"
                key={minutes}
                className={`prep-option ${
                  prepTime === minutes
                    ? "selected"
                    : ""
                }`}
                aria-pressed={
                  prepTime === minutes
                }
                onClick={() =>
                  setPrepTime(minutes)
                }
              >
                {minutes}分
              </button>
            ))}
          </div>

          <p className="search-note">
            撮影地点に到着してから
            撮影を始めるまでの準備時間
          </p>
        </section>

      </div>

      {/* 固定フッター */}

      <footer className="search-footer">
        <button
          type="button"
          className="search-submit-button"
          disabled={
            (locationType === "gps" ||
              locationType === "map") &&
            !startLocation
          }
          onClick={() => {
            navigate("/calculating", {
              state: {
                targetBody,
                locationType,
                locationName,
                startLocation,
                walk: true,
                cycle,
                train: false, shotDate, shotTime,
                date,
                time,
                prepTime,
              },
            });
          }}
        >
          撮影プランを検索　→
        </button>
      </footer>

    </main>
  );
}
