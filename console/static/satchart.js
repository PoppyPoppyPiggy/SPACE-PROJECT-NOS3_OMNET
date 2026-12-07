// status value trends of the [Satellite] tab: choose one pass (span of continuous telemetry) and stack small line charts vertically.
// one vertical axis per chart (only values with the same unit share one). Command counts are unfolded and power and temperature folded,
// but folded rows still show the colour marker and last value, so they serve as legend and summary. Hovering shows the values at that time.
// data come from /api/nos3/trends (console/satstatus.py Trends). Times are simulation times (pcap).
import { el, svg, svgText, pad2 } from "./dom.js";

const H = 132;                                 // chart height (px)
const PAD = { l: 46, t: 10, b: 22 };           // the right margin is set by the length of the line end names (chartSvg)
const MIN_SPAN = { V: 1, "°C": 4, 건: 4, msg: 4 };      // minimum vertical range so small jitter is not drawn large when the values are almost flat
const BREAK_S = 30;                            // break the line where points are farther apart than this (span not received)
const LABEL_GAP_PX = 13;                       // line end names closer than this are spread up and down
const X_STEPS = [30, 60, 120, 300, 600, 1200, 1800, 3600];
const SERIES = ["var(--s1)", "var(--s2)"];     // line colours (dataviz categories 1 and 2, checked on both screens)
const CHART_INSET_PX = 22;                     // inner padding of the folding cell (details) (app.css .tr-chart)

const OPEN = { cmd: true };   // charts unfolded at first. Opening and closing is remembered
let SEG = null;               // chosen pass number (null means always the last pass)
let SIG = "";                 // signature of the last drawn data. Not redrawn if the same (the hover state is kept)

export function simClock(t) {   // simulation seconds → "1:02:05" (same form as the simulation clock in the header row)
  const s = Math.max(0, Math.round(t));
  return `${Math.floor(s / 3600)}:${pad2(Math.floor((s % 3600) / 60))}:${pad2(s % 60)}`;
}

// unit of command counts: the "건" sent by the server (console/satstatus.py CHARTS) is used as is for comparison, and "msg" from an English server is accepted too. The screen shows "msg"
const isCount = (unit) => unit === "건" || unit === "msg";
const unitText = (unit) => (isCount(unit) ? "msg" : unit);
const fmtValue = (v, unit) => (isCount(unit) ? `${v} msg` : `${v.toFixed(unit === "V" ? 2 : 1)} ${unit}`);

function niceStep(span, n) {
  const raw = span / n, mag = 10 ** Math.floor(Math.log10(raw)), f = raw / mag;
  return (f < 1.5 ? 1 : f < 3 ? 2 : f < 7 ? 5 : 10) * mag;
}

// points within the chosen pass. Command counts (steps) have points only when they change, so the line starts at the last value before the pass (0 if none) and runs to the end of the pass
function linesIn(c, seg) {
  return c.lines.map((l, i) => {
    let pts = l.points.filter(([t]) => t >= seg.t0 && t <= seg.t1);
    if (c.step) {
      const before = l.points.filter(([t]) => t < seg.t0).pop();
      if (!pts.length || pts[0][0] > seg.t0) pts = [[seg.t0, before ? before[1] : 0], ...pts];
      pts = [...pts, [seg.t1, pts[pts.length - 1][1]]];
    }
    return { ...l, pts, color: SERIES[i % SERIES.length] };
  });
}

function valueAt(pts, t, step) {   // for steps the last value before t, otherwise the nearest point (within BREAK_S)
  if (!pts.length) return null;
  if (step) {
    const p = pts.filter(([x]) => x <= t).pop();
    return p ? p[1] : null;
  }
  let best = null;
  for (const p of pts) if (!best || Math.abs(p[0] - t) < Math.abs(best[0] - t)) best = p;
  return best && Math.abs(best[0] - t) <= BREAK_S ? best[1] : null;
}

function pathOf(pts, X, Y, step) {   // steps (cumulative counts) have points only when they change, so they are not broken
  let d = "";
  pts.forEach(([t, v], i) => {
    const x = X(t).toFixed(1), y = Y(v).toFixed(1);
    if (!i || (!step && t - pts[i - 1][0] > BREAK_S)) d += `M${x},${y}`;
    else d += step ? `H${x}V${y}` : `L${x},${y}`;
  });
  return d;
}

function spreadLabels(items) {   // spread line end names vertically so they do not overlap
  items.sort((a, b) => a.y - b.y);
  for (let i = 1; i < items.length; i++) {
    if (items[i].y - items[i - 1].y < LABEL_GAP_PX) {
      const mid = (items[i].y + items[i - 1].y) / 2;
      items[i - 1].y = mid - LABEL_GAP_PX / 2;
      items[i].y = mid + LABEL_GAP_PX / 2;
    }
  }
  return items;
}

// rough width of the line end names (11px font: Hangul 11px, others 6.5px)
const nameWidth = (text) => [...text].reduce((w, ch) => w + (ch.charCodeAt(0) > 0x2e80 ? 11 : 6.5), 0);

function chartSvg(c, seg, lines, W) {
  const right = 20 + Math.max(...lines.map((l) => nameWidth(l.label)));
  const iw = W - PAD.l - right, ih = H - PAD.t - PAD.b;
  const t0 = seg.t0, t1 = Math.max(seg.t1, seg.t0 + 10);
  const vals = lines.flatMap((l) => l.pts.map((p) => p[1]));
  let lo = Math.min(...vals), hi = Math.max(...vals);
  const span = MIN_SPAN[c.unit] || 1;
  if (c.step) lo = Math.min(0, lo);
  if (hi - lo < span) {
    const mid = c.step ? lo + span / 2 : (hi + lo) / 2;
    [lo, hi] = [mid - span / 2, mid + span / 2];
  }
  const ys = niceStep(hi - lo, 3);
  [lo, hi] = [Math.floor(lo / ys) * ys, Math.ceil(hi / ys) * ys];
  const X = (t) => PAD.l + ((t - t0) / (t1 - t0)) * iw;
  const Y = (v) => PAD.t + ih - ((v - lo) / (hi - lo || 1)) * ih;
  const s = svg("svg", { viewBox: `0 0 ${W} ${H}`, width: W, height: H, class: "tr-svg", role: "img",
    "aria-label": `${c.title}: ${lines.map((l) => `${l.label} ${l.pts.length ? fmtValue(l.pts[l.pts.length - 1][1], c.unit) : "no value"}`).join(", ")}` });
  for (let v = lo; v <= hi + ys / 2; v += ys) {   // horizontal grid lines and values (faint)
    const y = Y(v).toFixed(1);
    s.append(svg("line", { x1: PAD.l, x2: PAD.l + iw, y1: y, y2: y, class: v === lo ? "tr-base" : "tr-grid" }),
      svgText({ x: PAD.l - 6, y: Number(y) + 3.5, class: "tr-tick", "text-anchor": "end" },
        isCount(c.unit) ? String(Math.round(v)) : `${+v.toFixed(2)}`));
  }
  const xs = X_STEPS.find((st) => (t1 - t0) / st <= 5) || 7200;
  for (let t = Math.ceil(t0 / xs) * xs; t <= t1; t += xs) {
    s.append(svgText({ x: X(t), y: H - 6, class: "tr-tick", "text-anchor": "middle" }, simClock(t)));
  }
  s.append(svgText({ x: 4, y: PAD.t + 4, class: "tr-unit" }, unitText(c.unit)));
  const labels = [];
  for (const l of lines) {
    if (!l.pts.length) continue;
    s.append(svg("path", { d: pathOf(l.pts, X, Y, c.step), class: "tr-line", style: `stroke:${l.color}` }));
    const last = l.pts[l.pts.length - 1];
    labels.push({ y: Y(last[1]), text: l.label, color: l.color });
  }
  for (const lb of spreadLabels(labels)) {
    s.append(svg("line", { x1: PAD.l + iw + 3, x2: PAD.l + iw + 11, y1: lb.y, y2: lb.y, style: `stroke:${lb.color}`, class: "tr-key-line" }),
      svgText({ x: PAD.l + iw + 14, y: lb.y + 3.5, class: "tr-name" }, lb.text));
  }
  return { node: s, X, Y, t0, t1, iw };
}

// values at the hovered time: vertical line, a dot per line, text box
function attachHover(wrap, c, lines, g) {
  const cross = svg("line", { y1: PAD.t, y2: H - PAD.b, class: "tr-cross hidden" });
  const dots = lines.map((l) => svg("circle", { r: 4, class: "tr-dot hidden", style: `fill:${l.color}` }));
  const tip = el("div", { class: "tr-tip hidden", role: "status" });
  const hit = svg("rect", { x: PAD.l, y: 0, width: g.iw, height: H, class: "tr-hit" });
  g.node.append(cross, ...dots, hit);
  wrap.append(tip);
  const show = (clientX) => {
    const box = g.node.getBoundingClientRect();
    const x = Math.max(PAD.l, Math.min(PAD.l + g.iw, ((clientX - box.left) / box.width) * Number(g.node.getAttribute("width"))));
    const t = g.t0 + ((x - PAD.l) / g.iw) * (g.t1 - g.t0);
    cross.setAttribute("x1", x);
    cross.setAttribute("x2", x);
    cross.classList.remove("hidden");
    const rows = lines.map((l, i) => {
      const v = valueAt(l.pts, t, c.step);
      dots[i].classList.toggle("hidden", v === null);
      if (v !== null) {
        dots[i].setAttribute("cx", x);
        dots[i].setAttribute("cy", g.Y(v));
      }
      return el("div", {}, el("i", { class: "tr-swatch", style: `background:${l.color}` }), `${l.label} `,
        el("b", {}, v === null ? "not received" : fmtValue(v, c.unit)));
    });
    tip.replaceChildren(el("div", { class: "tr-tip-t" }, simClock(t)), ...rows);
    tip.classList.remove("hidden");
    tip.style.left = `${Math.min(x + 10, Number(g.node.getAttribute("width")) - 150)}px`;
  };
  const hide = () => {
    cross.classList.add("hidden");
    dots.forEach((d) => d.classList.add("hidden"));
    tip.classList.add("hidden");
  };
  hit.addEventListener("pointermove", (e) => show(e.clientX));
  hit.addEventListener("pointerleave", hide);
}

function chartBlock(c, seg, width) {
  const lines = linesIn(c, seg);
  const keys = lines.map((l) => el("span", { class: "tr-key" }, el("i", { class: "tr-swatch", style: `background:${l.color}` }),
    `${l.label} `, el("b", {}, l.pts.length ? fmtValue(l.pts[l.pts.length - 1][1], c.unit) : "–")));
  const box = el("details", { class: "tr-chart", "data-key": c.key },
    el("summary", {}, el("span", { class: "tr-title" }, c.title), el("span", { class: "tr-keys" }, ...keys)));
  if (OPEN[c.key]) box.open = true;
  box.addEventListener("toggle", () => (OPEN[c.key] = box.open));
  if (!lines.some((l) => l.pts.length)) {
    box.append(el("p", { class: "muted small" }, "No values in this pass."));
    return box;
  }
  const g = chartSvg(c, seg, lines, width);
  const wrap = el("div", { class: "tr-plot" }, g.node);
  attachHover(wrap, c, lines, g);
  box.append(wrap, el("p", { class: "tr-about" }, c.about));
  return box;
}

function segLabel(s, i) {
  const hm = (t) => simClock(t).slice(0, -3);
  return `Pass ${i + 1} (${hm(s.t0)}–${hm(s.t1)})`;
}

// trends: /api/nos3/trends. Not redrawn if the data and width are unchanged
export function renderTrends(box, trends) {
  const width = box.clientWidth;
  if (!width) return;   // the tab is not visible
  const segs = (trends && trends.segments) || [];
  const sig = JSON.stringify([width, SEG, segs, (trends && trends.charts || []).map((c) => c.lines.map((l) => l.points.length + ":" + (l.points.at(-1) || []).join(",")))]);
  if (sig === SIG) return;
  SIG = sig;
  if (!segs.length) {
    box.replaceChildren(el("p", { class: "sat-empty" }, "No telemetry received during a pass."));
    return;
  }
  const pick = SEG !== null && SEG < segs.length ? SEG : segs.length - 1;
  const seg = segs[pick];
  const kids = [];
  if (segs.length > 1) {
    kids.push(el("div", { class: "tr-segs", role: "group", "aria-label": "Select pass" },
      ...segs.map((s, i) => el("button", { class: `small${i === pick ? " on" : ""}`, "aria-pressed": String(i === pick),
        onclick: () => { SEG = i === segs.length - 1 ? null : i; renderTrends(box, trends); } }, segLabel(s, i)))));
  } else {
    kids.push(el("p", { class: "tr-one muted small" }, `${segLabel(seg, 0)}: received values`));
  }
  kids.push(...trends.charts.map((c) => chartBlock(c, seg, width - CHART_INSET_PX)));
  box.replaceChildren(...kids);
}
