// V-model (paper Fig. 2): the left side goes down from mission purpose to component design; the right side starts at build and configuration and goes up through component test, integration test,
// system verification and mission validation. Horizontal dashed lines join each design item with its matching evaluation.
// check point A (release mismatch, DT&E) is at integration test, B (configuration mismatch, OT&E) at mission validation.
// the Data tab (records per stage) and the seat card of the Shell tab (this seat's stage) use the same figure.
import { el, svg } from "./dom.js";

// side: l definition and design, b bottom, r integration and evaluation. row: 0 from the top. point: check point placed in that box (mismatch key of /api/ivv)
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
// testbed stages (stages in explain.yaml) → V-model box. DT&E is build server → integration test → system test → release, OT&E is operations (paper Fig. 1)
export const STAGE_BOX = { dev: "build", intake: "itest", ground_test: "sysv", release: "sysv", operations: "mval", space_link: "mval" };
// rows of check point A (point: approved baseline, build server, AIT test input, operations acceptance) → box holding that value. B's values sit at mission validation
export const POINT_BOX = { approval: "build", build: "build", ait: "itest", ops: "sysv" };
export const boxName = (key) => (V_BOXES.find((b) => b.key === key) || {}).name || key;
const ORDER = ["mission", "secreq", "iface", "comp", "build", "ctest", "itest", "sysv", "mval"];   // order the arrows follow
const LETTER = { dt: "A", ot: "B" };
const COLS = 17, SPAN = 5;
const LINK = ["Validate", "Verify", "Verify", ""];   // name of the horizontal dashed line per row (the bottom row has little room, so only the dashed line)

function place(b) {
  if (b.side === "l") return [1 + b.row, b.row];
  if (b.side === "r") return [COLS - SPAN + 1 - b.row, b.row];
  return [(COLS - SPAN) / 2 + 1, b.row];
}

// joins two neighbouring boxes with an arrow: up or down from the middle of their horizontal overlap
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

// opts: { lit: Set (box keys) boxes to colour strongly, tone: {dt, ot} colour of the check point markers (ok·diff·off), tip: {dt, ot} marker explanations,
//         mine: ["dt"|"ot"] check points for which this seat holds a value, held: Set (boxes with records), compact: names only (seat card),
//         notes: {box key: one line written below the box} (Data tab: testbed stage names and workflow counts),
//         picked: chosen box, onPick(key), onPoint(key) }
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
