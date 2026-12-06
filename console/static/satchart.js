// [위성] 탭의 상태값 추이: 패스(텔레메트리가 이어서 들어온 구간) 하나를 골라 작은 선 그래프를 위아래로 둔다.
// 그래프마다 세로축은 하나다(단위가 같은 값끼리만 겹친다). 명령 수는 펼쳐 두고 전원·온도는 접어 두되,
// 접힌 줄에도 색 표시와 마지막 값을 써서 범례 겸 요약이 된다. 마우스를 올리면 그 시각의 값을 보인다.
// 자료는 /api/nos3/trends(console/satstatus.py Trends). 시각은 시뮬레이션 시각(pcap)이다.
import { el, svg, svgText, pad2 } from "./dom.js";

const H = 132;                                 // 그래프 높이(px)
const PAD = { l: 46, t: 10, b: 22 };           // 오른쪽 여백은 줄 끝 이름 길이로 정한다(chartSvg)
const MIN_SPAN = { V: 1, "°C": 4, 건: 4, msg: 4 };      // 값이 거의 평평해도 작은 흔들림을 크게 그리지 않는 최소 세로 폭
const BREAK_S = 30;                            // 점 사이가 이보다 멀면 선을 끊는다(못 받은 구간)
const LABEL_GAP_PX = 13;                       // 줄 끝 이름이 이보다 가까우면 위아래로 벌린다
const X_STEPS = [30, 60, 120, 300, 600, 1200, 1800, 3600];
const SERIES = ["var(--s1)", "var(--s2)"];     // 줄 색(dataviz 범주 1·2번, 두 화면 모두 검증)
const CHART_INSET_PX = 22;                     // 접는 칸(details)의 안쪽 여백(app.css .tr-chart)

const OPEN = { cmd: true };   // 처음에 펼칠 그래프. 여닫으면 기억한다
let SEG = null;               // 고른 패스 번호(null이면 늘 마지막 패스)
let SIG = "";                 // 마지막으로 그린 자료의 서명. 같으면 다시 그리지 않는다(마우스를 올린 상태가 유지된다)

export function simClock(t) {   // 시뮬레이션 초 → "1:02:05"(머리 줄 시뮬레이션 시계와 같은 꼴)
  const s = Math.max(0, Math.round(t));
  return `${Math.floor(s / 3600)}:${pad2(Math.floor((s % 3600) / 60))}:${pad2(s % 60)}`;
}

// 명령 수의 단위: 서버(console/satstatus.py CHARTS)가 보내는 "건"을 비교에 그대로 쓰고, 영문 서버의 "msg"도 받는다. 화면에는 "msg"
const isCount = (unit) => unit === "건" || unit === "msg";
const unitText = (unit) => (isCount(unit) ? "msg" : unit);
const fmtValue = (v, unit) => (isCount(unit) ? `${v} msg` : `${v.toFixed(unit === "V" ? 2 : 1)} ${unit}`);

function niceStep(span, n) {
  const raw = span / n, mag = 10 ** Math.floor(Math.log10(raw)), f = raw / mag;
  return (f < 1.5 ? 1 : f < 3 ? 2 : f < 7 ? 5 : 10) * mag;
}

// 고른 패스 안의 점. 명령 수(계단)는 바뀐 때만 점이 있으므로 패스 앞의 마지막 값(없으면 0)에서 시작해 패스 끝까지 잇는다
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

function valueAt(pts, t, step) {   // 계단이면 t 앞의 마지막 값, 아니면 가장 가까운 점(BREAK_S 안)
  if (!pts.length) return null;
  if (step) {
    const p = pts.filter(([x]) => x <= t).pop();
    return p ? p[1] : null;
  }
  let best = null;
  for (const p of pts) if (!best || Math.abs(p[0] - t) < Math.abs(best[0] - t)) best = p;
  return best && Math.abs(best[0] - t) <= BREAK_S ? best[1] : null;
}

function pathOf(pts, X, Y, step) {   // 계단(누적 수)은 바뀐 때만 점이 있으니 끊지 않는다
  let d = "";
  pts.forEach(([t, v], i) => {
    const x = X(t).toFixed(1), y = Y(v).toFixed(1);
    if (!i || (!step && t - pts[i - 1][0] > BREAK_S)) d += `M${x},${y}`;
    else d += step ? `H${x}V${y}` : `L${x},${y}`;
  });
  return d;
}

function spreadLabels(items) {   // 줄 끝 이름이 겹치지 않게 세로로 벌린다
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

// 줄 끝 이름의 대강 폭(11px 글꼴: 한글 11px, 그 밖 6.5px)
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
  for (let v = lo; v <= hi + ys / 2; v += ys) {   // 가로 눈금선과 값(옅게)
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

// 마우스를 올린 시각의 값: 세로선, 줄마다 점, 글 상자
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

// trends: /api/nos3/trends. 자료와 폭이 그대로면 다시 그리지 않는다
export function renderTrends(box, trends) {
  const width = box.clientWidth;
  if (!width) return;   // 탭이 보이지 않는다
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
