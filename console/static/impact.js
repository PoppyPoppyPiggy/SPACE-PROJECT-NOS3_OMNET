// 임무 영향 평가(측정 기록)의 조건별 막대. 시나리오 탭의 칸과 위키 탭의 '측정 결과' 칸이 함께 쓴다.
// 한 줄 = 조건 하나(정상, 공격, 공격·대응). 채운 막대는 두 회차의 평균, 세로 눈금 두 개는 회차별 값, 노란 선은 허용 기준이다.
import { el, svg } from "./dom.js";

const W = 100, H = 10;   // 막대 좌표계(가로는 scale에 맞춰 늘어난다)

const shown = (v, s) => `${v.toFixed(1)}${s.unit === "%" ? " %" : s.unit}`;
const at = (v, s) => Math.max(0, Math.min(W, (v / s.scale) * W));

function track(c, s) {
  const g = svg("svg", { class: "ai-track", viewBox: `0 0 ${W} ${H}`, preserveAspectRatio: "none", "aria-hidden": "true" });
  const mean = c.runs.reduce((a, b) => a + b, 0) / c.runs.length;
  g.append(svg("rect", { class: `ai-fill ${c.tone}`, x: 0, y: 2, width: at(mean, s), height: H - 4 }));
  for (const v of c.runs) g.append(svg("rect", { class: "ai-run", x: Math.min(W - 0.6, at(v, s)), y: 0, width: 0.6, height: H }));
  if (s.limit !== null && s.limit !== undefined) g.append(svg("rect", { class: "ai-limit", x: at(s.limit, s), y: 0, width: 0.5, height: H }));
  return g;
}

export function impactBars(s) {
  const limited = s.limit !== null && s.limit !== undefined;
  return el("div", { class: "ai-bars", role: "table", "aria-label": `${s.metric} 조건별 측정값` },
    el("div", { class: "ai-cap" },
      el("span", {}, `${s.metric} · ${s.stat} · 1회차와 2회차`),
      el("span", { class: `ai-basis${limited ? " limited" : ""}`, ...(s.basisNote ? { title: s.basisNote } : {}) }, s.basis)),
    ...s.conditions.map((c) => el("div", { class: "ai-cond", role: "row" },
      el("span", { class: "ai-cname", role: "cell" }, c.name),
      el("span", { class: "ai-cell", role: "cell" }, track(c, s)),
      el("span", { class: "ai-cval", role: "cell" }, c.runs.map((v) => shown(v, s)).join(" · ")))));
}
