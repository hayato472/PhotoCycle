export type Mode = "detail" | "balanced" | "light";
export type Fault = "context" | "render" | "setup" | "data";

export const profiles = {
  detail:   { scale: 1,    cache: 72, overflow: 16, error: 12 },
  balanced: { scale: 0.85, cache: 48, overflow: 12, error: 20 },
  light:    { scale: 0.75, cache: 32, overflow: 8,  error: 28 },
};

export const messages = {
  context: "端末の3D描画が中断されました",
  render: "建物や空の描画に失敗しました",
  setup: "3D画面を初期化できませんでした",
  data: "両区の都市モデルを取得できませんでした",
};

export function nextMode(mode: Mode, fault: Fault): Mode | null {
  // loadDistrict has already attempted both manifests on data failure.
  if (fault === "data" || mode === "light") return null;
  if (mode === "detail" && fault !== "context") return "balanced";
  return "light";
}

export function oncePerViewer(handle: (fault: Fault) => void) {
  let handled = false;
  return (fault: Fault) => {
    if (handled) return;
    handled = true;
    handle(fault);
  };
}
