// 시나리오 탭의 임무 성능: 운용 요구조건 표와 추이 그래프 둘(자세오차, 파일 수신율).
// 자료는 /api/ivv의 mission(이 시험의 기록) · mission_base(기준 시험의 기록) · mission_req(요구조건 표의 행)이다.
// 판정 낱말과 유보 사유 문장은 판정 칸(judge.js)에만 둔다. 여기는 근거다: 읽은 값과 추이를 보이고, 요구조건을 벗어난 값은
// 붉게 쓴다. 칸의 유보 사유는 툴팁에 둔다(같은 문장이 판정 줄에 있다).
// 자세오차는 시뮬레이터 기록이라 운용자 관점의 응답에는 값이 없다(hidden). 그때는 표의 칸만 가리고 그래프를 그리지 않는다.
import { el, fmtCount, pad2, svg, svgText } from "./dom.js";
import { tr } from "./i18n.js";

const W = 480, H = 156;                          // 그래프 좌표계. 화면에서는 칸 폭에 맞춰 늘어난다
const PAD = { l: 36, r: 96, t: 12, b: 24 };      // 오른쪽 여백에는 줄 끝 이름과 기준선 이름이 들어간다
const LABEL_GAP = 13;                            // 줄 끝 이름이 이보다 가까우면 위아래로 벌린다
const SRC = { g: "Ground", s: "Satellite", m: "Simulator" };
const UNMET_TIP = "The operational requirement is not met";
const WAIT_TIP = "Calculated from the records after the pass ends";

// 읽은 값은 판정과 어긋나 보이지 않는 쪽으로 자른다: 자세오차는 올림(5.04° → 5.1°), 수신율은 내림(99.98 % → 99.9 %).
// 반올림하면 허용 기준을 넘은 값이 기준과 같은 숫자로 보인다
const up1 = (x) => (Math.ceil(Number(x) * 10 - 1e-9) / 10).toFixed(1);
const down1 = (x) => (Math.floor(Number(x) * 10 + 1e-9) / 10).toFixed(1);
const deg = (x) => `${up1(x)}°`;
const pct = (x) => `${down1(x)} %`;
// 기준값은 읽은 값이 아니다: 운용 요구조건 칸과 같게 반올림해 쓴다
const limitDeg = (x) => `${Number(x).toFixed(1)}°`;
const limitPct = (x) => `${Number(x).toFixed(1)} %`;
const clock = (sec) => `${Math.floor(sec / 60)}:${pad2(Math.round(sec % 60))}`;

// 값 칸의 두 줄: 판정에 쓰는 값, 그 아래 작은 글씨로 딸린 값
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

function niceMax(v) {   // 세로축 끝: 1·2·5 × 10ⁿ 가운데 v 이상인 가장 작은 값
  const mag = 10 ** Math.floor(Math.log10(v)), f = v / mag;
  return (f <= 1 ? 1 : f <= 2 ? 2 : f <= 5 ? 5 : 10) * mag;
}

// 줄 끝 이름이 겹치지 않게 세로로 벌린다. 가까이 모인 이름들은 그 가운데를 중심으로 벌리고, 그래프 영역(lo ~ hi) 밖으로
// 내보내지 않는다: 두 시험이 모두 100 %이거나 0°에 가까우면 이름 셋이 한 자리에 모이고, 아래쪽은 가로축 설명과 닿는다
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

// 선 그래프 하나. 가로축은 교신 시작부터의 초(0 ~ span), 세로축은 0 ~ yMax다.
// lines: [{name, cls, pts: [[초, 값], ...]}], limit: {y, name}, band: [초, 초](평가 구간), mark: 초(세로 점선)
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

// 자세오차 추이. 세로축은 평가 구간의 값과 허용 기준에 맞춘다: 선회 구간의 큰 값은 축 밖으로 나간다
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
  const peak = (l) => {   // 평가 구간에 표본이 없는 줄에는 최대값을 적지 않는다(0°는 측정한 값이 아니다)
    const v = inWindow(l.pts, band[0], band[1]);
    return v.length ? `maximum ${deg(Math.max(...v))} in the evaluation window` : "no samples in the evaluation window";
  };
  const label = `Attitude error trend: ${lines.map((l) => `${l.name}, ${peak(l)}`).join("; ")}; requirement ${limitDeg(a.limit_deg)}`;
  return figure("Attitude error trend (°)",
    chart({ id: "att", label, span, yMax, yFmt: (v) => String(+v.toFixed(1)), lines, band, limit: { y: a.limit_deg, name: `Requirement ${limitDeg(a.limit_deg)}` } }),
    `Shaded band = evaluation window (from ${Math.round(band[0])} s after pass start).${cut ? " Vertical axis = value range of the evaluation window (values above it are not drawn)." : ""}`);
}

// 파일 수신율 추이(누적). 끝난 시험은 마지막 값을 교신 끝까지 잇는다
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

// 2. 영향 판정 안의 임무 성능 칸. 임무 과업이 없는 시험과 개발 담당자 관점에서는 빈 글자를 돌려준다
export function missionBlock(s) {
  if (!(s.mission_req || []).length) return "";
  const figs = [attitudeFigure(s), fileFigure(s)].filter(Boolean);
  return el("div", { class: "mi", id: "mi" },
    el("h5", {}, "Mission performance", el("small", {}, "Each task is compared with its operational requirement")),
    requirementTable(s),
    figs.length ? el("div", { class: "mi-figs" }, ...figs) : "");
}
