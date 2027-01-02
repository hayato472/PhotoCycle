export type Coverage = {
  visible_fraction: number;
  blocked_fraction: number;
  unknown_fraction: number;
  below_horizon_fraction: number;
  sample_count: number;
};

export function coverageText(value?: Coverage) {
  if (!value || !Number.isInteger(value.sample_count) || value.sample_count < 1) return;
  const parts = [value.visible_fraction, value.blocked_fraction,
    value.unknown_fraction, value.below_horizon_fraction];
  if (parts.some(v => !Number.isFinite(v) || v < 0 || v > 1) ||
      Math.abs(parts.reduce((a,b)=>a+b,0)-1)>1e-5) return;
  const labels = ["見える", "遮蔽", "判定不能", "地平線下"];
  return parts.map((v,i) => labels[i]+" "+(100*v).toFixed(1)+"%").join(" ｜ ");
}
