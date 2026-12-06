// 임무 영향 평가(측정 기록)의 그림: 영향성 지표의 원형 계기와 그 옆의 읽은 값. 선 하나가 회차 하나다.
// 시나리오 탭의 칸, 위키 탭의 '측정 결과' 칸, 셸 탭의 자리 화면이 함께 쓴다.
//   target: 각도 지표(자세오차). 가운데가 목표 자세, 반지름이 오차다. 노란 점선 원이 허용 기준이고 그 바깥은 기준을 넘는 영역이다.
//   ring:   비율 지표(파일 수신율). 한 바퀴가 100 %다. 12시에서 시계 방향으로 수신율만큼 호를 그린다.
import { el, svg, svgText } from "./dom.js";
import { tr } from "./i18n.js";

const shown = (v, s) => `${v.toFixed(1)}${s.unit === "%" ? " %" : s.unit}`;
const runsText = (c, s) => c.runs.map((v) => shown(v, s)).join(" · ");
const limited = (s) => s.limit !== null && s.limit !== undefined;
// 크게 적는 조건: 운용 요구조건을 벗어난 조건(없으면 마지막 조건)
const lead = (s) => s.conditions.find((c) => c.tone === "bad") || s.conditions[s.conditions.length - 1];

// ------------------------------------------------------------------ 원형 계기
const S = 168, C = S / 2, R = 66;   // 그림 좌표계(화면의 픽셀과 같다), 가운데, 눈금 끝의 반지름

const plotLabel = (s) => `${s.metric} by condition: ${s.conditions.map((c) => `${tr(c.name)} ${runsText(c, s)}`).join(", ")}${s.basis ? `, ${s.basis}` : ""}`;
// 그림의 틀: 읽는 법은 툴팁에, 조건별 값은 화면 낭독기용 이름에 둔다
function frame(s, how) {
  const g = svg("svg", { class: "ai-plot", viewBox: `0 0 ${S} ${S}`, role: "img", "aria-label": plotLabel(s) });
  const tip = svg("title");
  tip.textContent = how;
  g.append(tip);
  return g;
}
const circle = (cls, r, more = {}) => svg("circle", { class: cls, cx: C, cy: C, r: r.toFixed(2), ...more });

function targetPlot(s) {
  const rad = (v) => Math.max(0, Math.min(R, (v / s.scale) * R));
  const g = frame(s, "The centre is the target value and the radius of a circle is the measured value. Each circle is one run.");
  if (limited(s)) g.append(circle("ai-over", R), circle("ai-within", rad(s.limit)));
  g.append(svg("line", { class: "tr-grid", x1: C - R, x2: C + R, y1: C, y2: C }), svg("line", { class: "tr-grid", x1: C, x2: C, y1: C - R, y2: C + R }));
  const step = s.scale <= 12 ? 2 : s.scale <= 25 ? 5 : s.scale <= 60 ? 10 : 25;
  for (let v = step; v < s.scale; v += step) g.append(circle("tr-grid", rad(v)));
  g.append(circle("tr-base", R));
  // 크게 적는 조건은 가운데에서 그 원까지 바늘을 긋는다: 반지름이 값이라는 것을 보인다. 가운데의 원들이 바늘 위에 오게 먼저 긋는다
  const first = lead(s), tip = rad(Math.max(...first.runs)), k = Math.SQRT1_2;
  g.append(svg("line", { class: `ai-hand ${first.tone}`, x1: C, y1: C, x2: (C + tip * k).toFixed(2), y2: (C - tip * k).toFixed(2) }));
  for (const c of s.conditions) for (const v of c.runs) g.append(circle(`ai-lap ${c.tone}`, Math.max(1, rad(v))));
  for (const v of first.runs) g.append(svg("circle", { class: `ai-dot ${first.tone}`, cx: (C + rad(v) * k).toFixed(2), cy: (C - rad(v) * k).toFixed(2), r: 2.5 }));
  if (limited(s)) {
    g.append(circle("ai-need", rad(s.limit)),
      svgText({ class: "tr-tick ai-scale need", x: C, y: C - rad(s.limit) - 5, "text-anchor": "middle" }, `${s.limit}${s.unit}`));
  }
  // 눈금 값은 세로축 아래쪽에, 선 위에 겹쳐 적는다(글자 둘레는 바탕색으로 지운다)
  for (let v = step; v < s.scale; v += step) g.append(svgText({ class: "tr-tick ai-scale", x: C, y: C + rad(v) + 4, "text-anchor": "middle" }, `${v}${s.unit}`));
  return g;
}

function ringPlot(s) {
  const g = frame(s, "A full turn is 100 %. Each arc is the measured value of one run.");
  // 바깥에서 안으로: 크게 적는 조건, 그다음 나머지 조건. 조건마다 회차 둘
  const first = lead(s), order = [first, ...s.conditions.filter((c) => c !== first).reverse()];
  let r = R;
  for (const c of order) {
    const w = c === first ? 6 : 3;   // 크게 적는 조건의 호를 굵게 그린다
    for (const v of c.runs) {
      const mid = r - w / 2, turn = { transform: `rotate(-90 ${C} ${C})`, pathLength: 100, "stroke-width": w };
      g.append(circle("ai-arc track", mid, { "stroke-width": w }),
        circle(`ai-arc ${c.tone}`, mid, { ...turn, "stroke-dasharray": `${Math.max(0, Math.min(100, (v / s.scale) * 100)).toFixed(2)} 100` }));
      r -= w + 2;
    }
    r -= 3;
  }
  // 눈금: 12시가 0, 시계 방향으로 25 · 50 · 75
  for (const [q, text] of [[0, `0 ${s.unit}`], [1, "25"], [2, "50"], [3, "75"]]) {
    const a = (q * Math.PI) / 2, dx = Math.sin(a), dy = -Math.cos(a);
    g.append(svg("line", { class: "tr-base", x1: C + dx * (R + 2), y1: C + dy * (R + 2), x2: C + dx * (R + 6), y2: C + dy * (R + 6) }),
      svgText({ class: "tr-tick", x: C + dx * (R + 9), y: C + dy * (R + 9) + (q === 0 ? 0 : q === 2 ? 9 : 4), "text-anchor": q === 1 ? "start" : q === 3 ? "end" : "middle" }, text));
  }
  return g;
}

export function impactPlot(s) {
  return s.plot === "ring" ? ringPlot(s) : targetPlot(s);
}

// 계기 옆의 읽은 값: 운용 요구조건을 벗어난 조건을 크게, 나머지 조건과 비교 기준을 그 아래에 적는다
export function impactRead(s) {
  const first = lead(s);
  const sw = (c) => el("i", { class: `ai-sw ${c.tone}`, "aria-hidden": "true" });
  return el("div", { class: "ai-read" },
    el("span", { class: "ai-metric" }, `Impact indicator · ${s.metric} · ${s.stat}`),
    el("b", { class: "ai-hero" }, runsText(first, s)),
    el("span", { class: "ai-lead" }, sw(first), `${tr(first.name)} · run 1 and run 2`),
    el("dl", { class: "ai-key" }, ...s.conditions.filter((c) => c !== first).flatMap((c) => [
      el("dt", {}, sw(c), tr(c.name)), el("dd", {}, runsText(c, s))])),
    el("span", { class: `ai-basis${limited(s) ? " limited" : ""}`, ...(s.basisNote ? { title: s.basisNote } : {}) }, s.basis));
}

// 계기와 읽은 값을 나란히 둔 묶음(위키 탭의 '측정 결과' 칸, 셸 탭의 자리 화면)
export function impactMeter(s) {
  return el("div", { class: "ai-meter" }, impactPlot(s), impactRead(s));
}
