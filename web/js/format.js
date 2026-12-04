export function compact(n, digits = 4) {
  if (!Number.isFinite(n)) return "–";
  const a = Math.abs(n);
  const rounded = +a.toPrecision(digits);
  const display = rounded >= 1e4 ? rounded : Math.round(a);
  const [divisor, unit] = display >= 1e12 ? [1e12, "万亿"]
    : display >= 1e8 ? [1e8, "亿"]
      : display >= 1e4 ? [1e4, "万"] : [1, ""];
  return (n < 0 && display ? "−" : "") + +(display / divisor).toFixed(3) + unit;
}

export const money = (n) => (Number.isFinite(n) ? (n < 0 ? "−" : "") + "¥" + compact(Math.abs(n), 3) : "–");
export const dollars = (n) => (Number.isFinite(n) ? (n < 0 ? "−" : "") + "¥" + int(Math.abs(n)) : "–");
export const int = (n) => (n == null ? "–" : Math.round(n).toLocaleString("en-US"));
export const pct = (x, d = 1) => (x == null ? "–" : (x * 100).toFixed(d) + "%");

export function yieldValue(y, v) {
  return y.unit === "cny" || y.unit === "usd" ? money(v) : compact(v);
}

export const popShort = (n) => compact(n);

export const esc = (s) =>
  String(s).replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" })[c]);
