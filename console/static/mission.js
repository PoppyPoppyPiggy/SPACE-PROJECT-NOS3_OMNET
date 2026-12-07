// mission performance in the Scenario tab: operational requirement table and two trend charts (attitude error, file reception).
// data are mission (this test's record), mission_base (the baseline test's record) and mission_req (rows of the requirement table) from /api/ivv.
// verdict words and withheld-reason sentences stay only in the verdict cell (judge.js). This is evidence: it shows values read and trends, and values outside the requirement
// are written in red. A cell's withheld reason goes into the tooltip (the same sentence is in the verdict row).
// attitude error is a simulator record, so responses for the operator view carry no value (hidden). Then only the table cell is masked and no chart is drawn.
import { el, fmtCount, pad2, svg, svgText } from "./dom.js";
import { tr } from "./i18n.js";

const W = 480, H = 156;                          // chart coordinate system. On screen it stretches to the cell width
const PAD = { l: 36, r: 96, t: 12, b: 24 };      // the right margin holds the line end names and the reference line name
const LABEL_GAP = 13;                            // line end names closer than this are spread up and down
const SRC = { g: "Ground", s: "Satellite", m: "Simulator" };
const UNMET_TIP = "The operational requirement is not met";
const WAIT_TIP = "Calculated from the records after the pass ends";

// values read are cut in the direction that cannot look inconsistent with the verdict: attitude error rounded up (5.04° → 5.1°), reception rounded down (99.98 % → 99.9 %).
// with normal rounding a value above the requirement would show as the same number as the requirement
const up1 = (x) => (Math.ceil(Number(x) * 10 - 1e-9) / 10).toFixed(1);
const down1 = (x) => (Math.floor(Number(x) * 10 + 1e-9) / 10).toFixed(1);
const deg = (x) => `${up1(x)}°`;
const pct = (x) => `${down1(x)} %`;
// the reference value is not a value read: rounded the same way as the operational requirement cell
const limitDeg = (x) => `${Number(x).toFixed(1)}°`;
const limitPct = (x) => `${Number(x).toFixed(1)} %`;
const clock = (sec) => `${Math.floor(sec / 60)}:${pad2(Math.round(sec % 60))}`;

// two lines in the value cell: the value used for the verdict, and below it the accompanying value in small text
function valueLines(key, v) {
  if (key === "attitude") return [`Maximum ${deg(v.max)}`, `Last-${Math.round(v.tail_s)} s mean ${deg(v.tail_mean)}`];
  return [pct(v.pct), `${fmtCount(Number(v.received))} / ${fmtCount(Number(v.size))} B`];
}

function cell(key, c) {
  if (c.state === "hidden") return el("td", { class: "m-hid" }, "Not observable in contact");
  if (!c.values) {
    if (c.state === "wait") return el("td", { class: "m-quiet", title: WAIT_TIP }, "Calculated after the pass");
    return el("td", { class: "m-none", ...(c.note ? { title: c.note } : {}) }, "No record");
  }
  const [main, sub] = valueLines(key, c.values);
  const tip = c.state === "unmet" ? UNMET_TIP : c.state === "hold" ? c.note : "";
  return el("td", { class: c.state === "unmet" ? "m-none" : "", ...(tip ? { title: tip } : {}) },
    el("b", { class: "mi-val" }, main), el("small", { class: "mi-sub" }, sub),
    c.state === "wait" ? el("small", { class: "mi-aside" }, "Receiving") : "");
}

function requirementTable(s) {
  const rows = s.mission_req, withBase = rows.some((r) => r.base);
  const heads = ["Task", "Operational requirement", ...(withBase ? [`Baseline test ${s.baseline ? s.baseline.id : ""}`.trim()] : []), "This test"];
  return el("div", { class: "m-scroll" }, el("table", { class: "m-t mi-req", id: "mi-req" },
    el("tr", {}, ...heads.map((h) => el("th", {}, h))),
    ...rows.map((r) => el("tr", { "data-key": r.key },
      el("td", {}, el("b", { class: "m-cmd" }, tr(r.task)),
        el("span", { class: "mi-metric" }, tr(r.metric), el("span", { class: `src ${r.source}` }, SRC[r.source] || ""))),
      el("td", {}, r.need),
      ...(withBase ? [cell(r.key, r.base)] : []),
      cell(r.key, r.cmp)))));
}

function niceMax(v) {   // top of the vertical axis: the smallest of 1·2·5 × 10ⁿ that is at least v
  const mag = 10 ** Math.floor(Math.log10(v)), f = v / mag;
  return (f <= 1 ? 1 : f <= 2 ? 2 : f <= 5 ? 5 : 10) * mag;
}

// spread line end names vertically so they do not overlap. Names gathered close together are spread around their centre, and not pushed outside the chart area (lo ~ hi):
// if both tests are at 100 % or near 0°, three names gather in one spot, and the lower ones touch the horizontal axis label
function spread(items, lo, hi) {
  items.sort((a, b) => a.y - b.y);
  for (let i = 0; i < items.length;) {
    let j = i + 1;
    while (j < items.length && items[j].y - items[j - 1].y < LABEL_GAP) j++;
    const mid = (items[i].y + items[j - 1].y) / 2;
    for (let k = i; k < j; k++) items[k].y = mid + (k - (i + j - 1) / 2) * LABEL_GAP;
    i = j;
  }
  const down = () => { for (let i = 1; i < items.length; i++) items[i].y = Math.max(items[i].y, items[i - 1].y + LABEL_GAP); };
  down();
  if (items.length) {
    const last = items.length - 1;
    items[last].y = Math.min(items[last].y, hi);
    for (let i = last - 1; i >= 0; i--) items[i].y = Math.min(items[i].y, items[i + 1].y - LABEL_GAP);
    items[0].y = Math.max(items[0].y, lo);
    down();
  }
  return items;
}

// one line chart. The horizontal axis is seconds from pass start (0 ~ span), the vertical axis 0 ~ yMax.
// lines: [{name, cls, pts: [[s, value], ...]}], limit: {y, name}, band: [s, s] (evaluation window), mark: s (vertical dashed line)
function chart({ id, label, span, yMax, yFmt, lines, limit, band, mark }) {
  const iw = W - PAD.l - PAD.r, ih = H - PAD.t - PAD.b;
  const X = (t) => PAD.l + (Math.max(0, Math.min(span, t)) / span) * iw;
  const Y = (v) => PAD.t + ih - (Math.max(0, Math.min(yMax, v)) / yMax) * ih;
  const s = svg("svg", { viewBox: `0 0 ${W} ${H}`, class: "mi-svg", role: "img", "aria-label": label });
  const clip = svg("clipPath", { id: `mi-clip-${id}` });
  clip.append(svg("rect", { x: PAD.l, y: PAD.t, width: iw, height: ih }));
  s.append(clip);
  if (band) {
    s.append(svg("rect", { class: "mi-band", x: X(band[0]), y: PAD.t, width: Math.max(0, X(band[1]) - X(band[0])), height: ih }));
    if (limit) s.append(svg("rect", { class: "mi-over", x: X(band[0]), y: PAD.t, width: Math.max(0, X(band[1]) - X(band[0])), height: Math.max(0, Y(limit.y) - PAD.t) }));
  }
  for (const v of [0, yMax / 2, yMax]) {
    const y = Y(v).toFixed(1);
    s.append(svg("line", { x1: PAD.l, x2: PAD.l + iw, y1: y, y2: y, class: v ? "tr-grid" : "tr-base" }),
      svgText({ x: PAD.l - 6, y: Number(y) + 3.5, class: "tr-tick", "text-anchor": "end" }, yFmt(v)));
  }
  const step = span <= 360 ? 60 : span <= 900 ? 120 : 300;
  for (let t = 0; t <= span; t += step) s.append(svgText({ x: X(t), y: H - 8, class: "tr-tick", "text-anchor": "middle" }, clock(t)));
  s.append(svgText({ x: W - 2, y: H - 8, class: "tr-tick", "text-anchor": "end" }, "Since pass start (min:s)"));
  if (mark != null && mark >= 0 && mark <= span) {
    s.append(svg("line", { x1: X(mark), x2: X(mark), y1: PAD.t, y2: PAD.t + ih, class: "mi-mark" }));
  }
  const labels = [];
  if (limit) {
    s.append(svg("line", { x1: PAD.l, x2: PAD.l + iw, y1: Y(limit.y), y2: Y(limit.y), class: "mi-limit" }));
    labels.push({ y: Y(limit.y), text: limit.name, cls: "limit" });
  }
  const g = svg("g", { "clip-path": `url(#mi-clip-${id})` });
  for (const l of lines) {
    if (!l.pts.length) continue;
    const d = l.pts.map(([t, v], i) => `${i ? "L" : "M"}${X(t).toFixed(1)},${(PAD.t + ih - (v / yMax) * ih).toFixed(1)}`).join("");
    g.append(svg("path", { d, class: `mi-line ${l.cls}` }));
    labels.push({ y: Y(l.pts[l.pts.length - 1][1]), text: l.name, cls: l.cls });
  }
  s.append(g);
  for (const lb of spread(labels, PAD.t, PAD.t + ih - 2)) {
    s.append(svg("line", { x1: PAD.l + iw + 4, x2: PAD.l + iw + 12, y1: lb.y, y2: lb.y, class: `mi-key ${lb.cls}` }),
      svgText({ x: PAD.l + iw + 16, y: lb.y + 3.5, class: "tr-name" }, lb.text));
  }
  return s;
}

const rel = (series, aos) => (series || []).map(([t, v]) => [t - aos, v]);
const inWindow = (pts, a, b) => pts.filter(([t]) => t >= a && t <= b).map((p) => p[1]);

function figure(title, node, note) {
  return el("figure", { class: "mi-fig" }, el("figcaption", { class: "mi-cap" }, title), node,
    note ? el("p", { class: "m-note" }, note) : "");
}

// attitude error trend. The vertical axis fits the values in the evaluation window and the requirement: large values during the slew go off the axis
function attitudeFigure(s) {
  const m = s.mission, a = m && m.attitude;
  if (!a || a.hidden || a.pending || !(a.series || []).length) return "";
  const span = m.los - m.aos, band = [a.w0 - m.aos, a.w1 - m.aos];
  const lines = [{ name: "This test", cls: "cmp", pts: rel(a.series, m.aos) }];
  const b = s.mission_base, ba = b && b.attitude;
  if (ba && !ba.hidden && !ba.pending && (ba.series || []).length) {
    lines.unshift({ name: "Baseline test", cls: "base", pts: rel(ba.series, b.aos) });
  }
  const seen = lines.flatMap((l) => inWindow(l.pts, band[0], band[1]));
  const yMax = niceMax(Math.max(2 * a.limit_deg, 1.15 * Math.max(0, ...seen)));
  const cut = lines.some((l) => l.pts.some((p) => p[1] > yMax));
  const peak = (l) => {   // no maximum is written for a line without samples in the evaluation window (0° is not a measured value)
    const v = inWindow(l.pts, band[0], band[1]);
    return v.length ? `maximum ${deg(Math.max(...v))} in the evaluation window` : "no samples in the evaluation window";
  };
  const label = `Attitude error trend: ${lines.map((l) => `${l.name}, ${peak(l)}`).join("; ")}; requirement ${limitDeg(a.limit_deg)}`;
  return figure("Attitude error trend (°)",
    chart({ id: "att", label, span, yMax, yFmt: (v) => String(+v.toFixed(1)), lines, band, limit: { y: a.limit_deg, name: `Requirement ${limitDeg(a.limit_deg)}` } }),
    `Shaded band = evaluation window (from ${Math.round(band[0])} s after pass start).${cut ? " Vertical axis = value range of the evaluation window (values above it are not drawn)." : ""}`);
}

// file reception trend (cumulative). For a finished test the last value is extended to the end of the pass
function fileFigure(s) {
  const m = s.mission, f = m && m.file;
  if (!f || f.pending || f.sent == null) return "";
  const span = m.los - m.aos, live = s.source === "live";
  const curve = (rec, aos, extend) => {
    const pts = [[rec.sent - aos, 0], ...rel(rec.series, aos)];
    if (extend) pts.push([span, pts[pts.length - 1][1]]);
    return pts;
  };
  const lines = [{ name: "This test", cls: "cmp", pts: curve(f, m.aos, !live) }];
  const b = s.mission_base, bf = b && b.file;
  if (bf && !bf.pending && bf.sent != null) lines.unshift({ name: "Baseline test", cls: "base", pts: curve(bf, b.aos, true) });
  const label = `File reception trend: ${lines.map((l) => `${l.name} ${pct(l.pts[l.pts.length - 1][1])}`).join(", ")}, operational requirement ${limitPct(f.min_pct)}`;
  return figure("File reception trend (%)",
    chart({ id: "file", label, span, yMax: 100, yFmt: (v) => String(v), lines, mark: f.sent - m.aos, limit: { y: f.min_pct, name: `Requirement ${limitPct(f.min_pct)}` } }),
    "Vertical dotted line = time the transfer command of this test was sent.");
}

// mission performance cell inside 2. impact verdict. Returns empty text for tests without mission tasks and for the developer view
export function missionBlock(s) {
  if (!(s.mission_req || []).length) return "";
  const figs = [attitudeFigure(s), fileFigure(s)].filter(Boolean);
  return el("div", { class: "mi", id: "mi" },
    el("h5", {}, "Mission performance", el("small", {}, "Each task is compared with its operational requirement")),
    requirementTable(s),
    figs.length ? el("div", { class: "mi-figs" }, ...figs) : "");
}
