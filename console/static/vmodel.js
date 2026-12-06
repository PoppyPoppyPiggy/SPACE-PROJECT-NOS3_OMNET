// V모델(논문 그림 2): 왼쪽은 임무 목적에서 구성요소 설계로 내려가고, 오른쪽은 빌드·구성에서 시작해 구성요소 시험, 통합시험,
// 체계 검증, 임무 타당성 확인으로 올라간다. 가로 점선은 설계 항목과 그에 대응하는 평가를 잇는다.
// 대조 지점 A(배포본 불일치, DT&E)는 통합시험에, B(운용 설정 불일치, OT&E)는 임무 타당성 확인에 있다.
// 데이터 탭(단계별 기록)과 셸 탭의 자리 카드(이 자리의 단계)가 같은 그림을 쓴다.
import { el, svg } from "./dom.js";

// side: l 정의·설계, b 바닥, r 통합·평가. row: 위에서부터 0. point: 그 상자에 놓인 대조 지점(/api/ivv의 mismatch 열쇠)
export const V_BOXES = [
  { key: "mission", side: "l", row: 0, name: "Mission objectives", sub: "Operational needs" },
  { key: "secreq", side: "l", row: 1, name: "Security requirements", sub: "System and software" },
  { key: "iface", side: "l", row: 2, name: "Interface design", sub: "Architecture" },
  { key: "comp", side: "l", row: 3, name: "Component design", sub: "Detailed design" },
  { key: "build", side: "b", row: 4, name: "Build and configuration", sub: "Release baseline" },
  { key: "ctest", side: "r", row: 3, name: "Component test", sub: "Function and security" },
  { key: "itest", side: "r", row: 2, name: "Integration test", sub: "Interfaces and security", point: "dt" },
  { key: "sysv", side: "r", row: 1, name: "System verification", sub: "Requirements compliance" },
  { key: "mval", side: "r", row: 0, name: "Mission validation", sub: "Operational suitability", point: "ot" },
];
// 테스트베드의 단계(explain.yaml stages) → V모델의 상자. DT&E는 빌드 서버 → 통합시험 → 체계 시험 → 배포, OT&E는 운용이다(논문 그림 1)
export const STAGE_BOX = { dev: "build", intake: "itest", ground_test: "sysv", release: "sysv", operations: "mval", space_link: "mval" };
// 대조 지점 A의 행(point: 승인본·빌드 서버·AIT 시험 입력·운용 인수) → 그 값이 놓이는 상자. B의 값은 임무 타당성 확인에 놓인다
export const POINT_BOX = { approval: "build", build: "build", ait: "itest", ops: "sysv" };
export const boxName = (key) => (V_BOXES.find((b) => b.key === key) || {}).name || key;
const ORDER = ["mission", "secreq", "iface", "comp", "build", "ctest", "itest", "sysv", "mval"];   // 화살표가 잇는 차례
const LETTER = { dt: "A", ot: "B" };
const COLS = 17, SPAN = 5;
const LINK = ["Validate", "Verify", "Verify", ""];   // 행마다 가로 점선의 이름(맨 아래 행은 자리가 좁아 점선만 둔다)

function place(b) {
  if (b.side === "l") return [1 + b.row, b.row];
  if (b.side === "r") return [COLS - SPAN + 1 - b.row, b.row];
  return [(COLS - SPAN) / 2 + 1, b.row];
}

// 이웃한 두 상자를 화살표로 잇는다: 가로로 겹치는 구간의 가운데에서 위아래로
function arrows(wrap, layer) {
  const box = wrap.getBoundingClientRect();
  if (!box.width) return;
  layer.setAttribute("width", box.width);
  layer.setAttribute("height", box.height);
  const id = `vm-arrow-${Math.random().toString(36).slice(2, 8)}`;
  const defs = svg("defs");
  const m = svg("marker", { id, viewBox: "0 0 8 8", refX: "7", refY: "4", markerWidth: "6", markerHeight: "6", orient: "auto-start-reverse" });
  m.append(svg("path", { d: "M0,0 L8,4 L0,8 Z", class: "vm-tip" }));
  defs.append(m);
  const kids = [defs];
  const rect = (key) => {
    const e = wrap.querySelector(`[data-vm="${key}"]`);
    if (!e) return null;
    const r = e.getBoundingClientRect();
    return { l: r.left - box.left, r: r.right - box.left, t: r.top - box.top, b: r.bottom - box.top };
  };
  for (let i = 0; i + 1 < ORDER.length; i++) {
    const a = rect(ORDER[i]), b = rect(ORDER[i + 1]);
    if (!a || !b) continue;
    const x = (Math.max(a.l, b.l) + Math.min(a.r, b.r)) / 2;
    const down = b.t > a.t;
    kids.push(svg("path", { class: "vm-arm", d: down ? `M${x},${a.b} V${b.t}` : `M${x},${a.t} V${b.b}`, "marker-end": `url(#${id})` }));
  }
  layer.replaceChildren(...kids);
}

// opts: { lit: Set(상자 열쇠) 짙게 칠할 상자, tone: {dt, ot} 대조 지점 표지의 색(ok·diff·off), tip: {dt, ot} 표지의 풀이,
//         mine: ["dt"|"ot"] 이 자리가 값을 보유한 대조 지점, held: Set(기록이 있는 상자), compact: 이름만(자리 카드),
//         notes: {상자 열쇠: 상자 아래에 적는 한 줄}(데이터 탭: 테스트베드의 단계 이름과 업무 수),
//         picked: 고른 상자, onPick(열쇠), onPoint(열쇠) }
export function vmodel(opts = {}) {
  const lit = opts.lit || new Set(), tone = opts.tone || {}, tip = opts.tip || {}, mine = opts.mine || [], held = opts.held || null;
  const layer = svg("svg", { class: "vm-arms", "aria-hidden": "true" });
  const kids = [];
  for (const b of V_BOXES) {
    const [col, row] = place(b);
    const cls = ["vm-box", b.side === "b" ? "base" : "", lit.has(b.key) ? "on" : "", opts.picked === b.key ? "picked" : "",
      held && !held.has(b.key) ? "none" : ""].filter(Boolean).join(" ");
    const pin = b.point ? el(opts.onPoint ? "button" : "span", { class: `vm-pin ${tone[b.point] || "off"}${mine.includes(b.point) ? " mine" : ""}`,
      ...(opts.onPoint ? { type: "button", onclick: (e) => { e.stopPropagation(); opts.onPoint(b.point); } } : {}),
      ...(tip[b.point] ? { title: tip[b.point], "aria-label": tip[b.point] } : {}) }, el("i", {}, LETTER[b.point])) : "";
    const note = !opts.compact && opts.notes && opts.notes[b.key];
    const body = [el("b", {}, b.name), opts.compact ? "" : el("small", {}, b.sub), note ? el("small", { class: "vm-note" }, note) : "", pin];
    const at = { class: cls, "data-vm": b.key, style: `grid-column:${col} / span ${SPAN};grid-row:${row + 1}`,
      ...(held && !held.has(b.key) ? { title: "This testbed has no record for this stage" } : {}) };
    kids.push(opts.onPick && (!held || held.has(b.key))
      ? el("div", { ...at, role: "button", tabindex: "0", "aria-pressed": String(opts.picked === b.key),
        onclick: () => opts.onPick(b.key), onkeydown: (e) => { if (e.key === "Enter" || e.key === " ") { e.preventDefault(); opts.onPick(b.key); } } }, ...body)
      : el("div", at, ...body));
  }
  for (let row = 0; row < 4; row++) {
    kids.push(el("div", { class: "vm-gap", style: `grid-column:${SPAN + 1 + row} / ${COLS - SPAN + 1 - row};grid-row:${row + 1}`, "aria-hidden": "true" },
      LINK[row] ? el("span", {}, LINK[row]) : ""));
  }
  const grid = el("div", { class: `vm${opts.compact ? " compact" : ""}`, role: "group", "aria-label": opts.label || "V-model" }, ...kids, layer);
  new ResizeObserver(() => arrows(grid, layer)).observe(grid);
  if (opts.compact) return grid;
  return el("div", { class: "vm-wrap" },
    el("div", { class: "vm-heads", "aria-hidden": "true" }, el("span", {}, "Definition and design"), el("span", {}, "Integration and evaluation")), grid);
}
