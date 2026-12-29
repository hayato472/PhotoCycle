import { useEffect, useState } from "react";
import { getObserverHeight } from "../service/elevationApi";
import { getAstronomyPosition, type CelestialBody } from "../service/astronomyApi";
import type { CelestialPreference } from "../utils/celestialCamera";
import type { Stop } from "../mocks/mockPlans";

type Visibility = { visible_fraction: number; unknown_fraction: number; inside_coverage: boolean; terrain_checked: boolean; weather_checked: boolean };

type State = { kind: "loading" } | { kind: "error"; message: string } | { kind: "ready"; body: CelestialBody; visibility: Visibility };

async function post<T>(path: string, body: object, signal: AbortSignal): Promise<T> {
    const response = await fetch(path, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body), signal });
    if (!response.ok) throw new Error(`API ${response.status}`);
    return response.json() as Promise<T>;
}



export default function CelestialVisibility({ stop, shootingDateTime, targetBody }: { stop: Stop; shootingDateTime: string | null; targetBody: CelestialPreference }) {
    const [state, setState] = useState<State>({ kind: "loading" });
    useEffect(() => {
        const controller = new AbortController();
        const load = async () => {
            setState({ kind: "loading" });
            if (!shootingDateTime || !Number.isFinite(Date.parse(shootingDateTime))) { setState({ kind: "error", message: "撮影日時を指定してください" }); return; }
            try {
                const height = await getObserverHeight(stop.latitude, stop.longitude, 1.5, controller.signal);
                if (height === null) throw new Error("標高データを取得できません");
                let body: CelestialBody = targetBody === "moon" ? "moon" : "sun";
                if (targetBody === "auto") {
                    const observer = { latitude: stop.latitude, longitude: stop.longitude, ellipsoid_height_m: height };
                    const sun = await getAstronomyPosition({ body: "sun", observer, datetime_value: shootingDateTime }, controller.signal);
                    const moon = await getAstronomyPosition({ body: "moon", observer, datetime_value: shootingDateTime }, controller.signal);
                    if (sun.altitude_deg >= 0 && sun.above_geometric_horizon !== false) body = "sun";
                    else if (moon.altitude_deg >= 0 && moon.above_geometric_horizon !== false) body = "moon";
                    else throw new Error("撮影時刻に太陽と月は地平線下です");
                }
                const base = { latitude: stop.latitude, longitude: stop.longitude, height_m: height, height_reference: "ellipsoid", body, quality: "standard" };
                const visibility = await post<Visibility>("/api/celestial-visibility/check", { ...base, datetime_value: shootingDateTime }, controller.signal);
                if (!Number.isFinite(visibility.visible_fraction) || !Number.isFinite(visibility.unknown_fraction)) throw new Error("可視率データが不正です");
                if (!controller.signal.aborted) setState({ kind: "ready", body, visibility });
            } catch (error) {
                if (!controller.signal.aborted) setState({ kind: "error", message: error instanceof Error ? error.message : "取得できません" });
            }

        };
        void load();
        return () => controller.abort();
    }, [stop.latitude, stop.longitude, shootingDateTime, targetBody]);
    if (state.kind === "loading") return <p>天体の可視率を計算中…</p>;
    if (state.kind === "error") return <p>指定日時の天体の可視率（モック地点の参考値）: {state.message}。ランドマークとの構図に対する可視率・候補時刻は未算出です。</p>;

    return (
        <section aria-label="指定日時の天体の可視率（モック地点の参考値）" style={{ marginTop: 12, padding: 12, border: "1px solid #888", borderRadius: 8 }}>
            <h3>指定日時の天体の可視率（モック地点の参考値）</h3>
            <p>{state.body === "sun" ? "太陽" : "月"}の可視率: {(state.visibility.visible_fraction * 100).toFixed(0)}%（不明: {(state.visibility.unknown_fraction * 100).toFixed(0)}%）</p>
            <p>ランドマークとの構図に対する可視率・候補時刻は未算出です。</p>
            <p>建物による遮蔽の推定です。地形・天候は考慮されません。連続した撮影を保証するものではありません。</p>
            {!state.visibility.inside_coverage && <p>建物データの対象範囲外です。</p>}
            </section>
    );

}