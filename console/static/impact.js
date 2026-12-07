// figures of the mission impact assessment (measured record): the round instrument of the impact indicator and the values read beside it. One line per run.
// shared by the Scenario tab section, the 'measured result' section of the Wiki tab, and the seat screen of the Shell tab.
//   target: angle indicator (attitude error). The centre is the target attitude, the radius is the error. The yellow dashed circle is the requirement; outside it is the area beyond the requirement.
//   ring:   ratio indicator (file reception). One full turn is 100 %. An arc is drawn clockwise from 12 o'clock for the reception ratio.
import { el, svg, svgText } from "./dom.js";
import { tr } from "./i18n.js";

const shown = (v, s) => `${v.toFixed(1)}${s.unit === "%" ? " %" : s.unit}`;
const runsText = (c, s) => c.runs.map((v) => shown(v, s)).join(" · ");
const limited = (s) => s.limit !== null && s.limit !== undefined;
// condition written large: the condition outside the operational requirement (the last condition if none)
const lead = (s) => s.conditions.find((c) => c.tone === "bad") || s.conditions[s.conditions.length - 1];

// ------------------------------------------------------------------ round instrument
const S = 168, C = S / 2, R = 66;   // figure coordinate system (same as screen pixels), centre, radius at the tick ends

const plotLabel = (s) => `${s.metric} by condition: ${s.conditions.map((c) => `${tr(c.name)} ${runsText(c, s)}`).join(", ")}${s.basis ? `, ${s.basis}` : ""}`;
// figure frame: how to read it goes in the tooltip, values per condition in the screen reader name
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
  // for the condition written large, a needle is drawn from the centre to its circle: shows that the radius is the value. Drawn first so the circles at the centre sit on top of the needle
  const first = lead(s), tip = rad(Math.max(...first.runs)), k = Math.SQRT1_2;
  g.append(svg("line", { class: `ai-hand ${first.tone}`, x1: C, y1: C, x2: (C + tip * k).toFixed(2), y2: (C - tip * k).toFixed(2) }));
  for (const c of s.conditions) for (const v of c.runs) g.append(circle(`ai-lap ${c.tone}`, Math.max(1, rad(v))));
  for (const v of first.runs) g.append(svg("circle", { class: `ai-dot ${first.tone}`, cx: (C + rad(v) * k).toFixed(2), cy: (C - rad(v) * k).toFixed(2), r: 2.5 }));
  if (limited(s)) {
    g.append(circle("ai-need", rad(s.limit)),
      svgText({ class: "tr-tick ai-scale need", x: C, y: C - rad(s.limit) - 5, "text-anchor": "middle" }, `${s.limit}${s.unit}`));
  }
  // tick values are written below on the vertical axis, over the line (the background colour clears around the text)
  for (let v = step; v < s.scale; v += step) g.append(svgText({ class: "tr-tick ai-scale", x: C, y: C + rad(v) + 4, "text-anchor": "middle" }, `${v}${s.unit}`));
  return g;
}

function ringPlot(s) {
  const g = frame(s, "A full turn is 100 %. Each arc is the measured value of one run.");
  // from outside in: the condition written large, then the other conditions. Two runs per condition
  const first = lead(s), order = [first, ...s.conditions.filter((c) => c !== first).reverse()];
  let r = R;
  for (const c of order) {
    const w = c === first ? 6 : 3;   // the arc of the condition written large is drawn thick
    for (const v of c.runs) {
      const mid = r - w / 2, turn = { transform: `rotate(-90 ${C} ${C})`, pathLength: 100, "stroke-width": w };
      g.append(circle("ai-arc track", mid, { "stroke-width": w }),
        circle(`ai-arc ${c.tone}`, mid, { ...turn, "stroke-dasharray": `${Math.max(0, Math.min(100, (v / s.scale) * 100)).toFixed(2)} 100` }));
      r -= w + 2;
    }
    r -= 3;
  }
  // ticks: 12 o'clock is 0, clockwise 25 · 50 · 75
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

// values read beside the instrument: the condition outside the operational requirement large, the other conditions and the reference below it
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

// group with the instrument and the values read side by side (the 'measured result' section of the Wiki tab, the seat screen of the Shell tab)
export function impactMeter(s) {
  return el("div", { class: "ai-meter" }, impactPlot(s), impactRead(s));
}
