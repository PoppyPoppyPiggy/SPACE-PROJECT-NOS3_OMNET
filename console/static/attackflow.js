// Attack flow of the scenario tab: draws the per-scenario flows made from Attack Flow Builder files (.afb) in the form of the paper figure.
// There is one flow per scenario (Scenario 1 attitude control, Scenario 2 data delivery). If there are several, pick one in the selection bar (#scn-bar) at the top of the scenario group.
// The picked scenario applies both to this panel (attack flow) and to the mission impact assessment panel below (app.js, onPick).
// Chart: one horizontal lane per tactic; the middle column holds actions and conditions in flow order, the right column the boxes that check those conditions.
//   Check point A of DT&E gets the current mismatch verdict, the mission impact assessment of OT&E gets the verdict mark of the measured record. The flow's final condition is the resulting state.
//   Asset boxes are not shown (as in the paper figure). All box text is what the server read from the builder files (/api/attack-flow).
// No attack procedures are in the files or on the screen.
import { el, api, withToken, loadPref, savePref } from "./dom.js";
import { tr } from "./i18n.js";

const BUILDER = "https://center-for-threat-informed-defense.github.io/attack-flow/ui/";
// mismatch verdict a check point box (number A·B) points to: mismatch key of /api/ivv
const CHECK_KEY = { A: "dt", B: "ot" };
const CHECK_TONE = { "Match": "ok", "Mismatch": "diff" };
const MAIN = new Set(["action", "condition", "operator"]);   // boxes placed in the middle column

let FLOWS = null;       // list of flows received (received once)
let picked = loadPref("dt_scn") || "";   // id of the picked flow (scenario). Remembered in the browser
let CTX = { openWiki: () => {}, openCheck: () => {}, mismatch: () => null, onPick: () => {}, verdict: () => "" };

// ctx: { openWiki(page), openCheck(key), mismatch() → mismatch of /api/ivv | null, onPick(flow id): when the shown flow is decided,
//        verdict(flow id) → verdict mark for the mission impact assessment box (from the measured record) | "" }
export function setFlowCtx(ctx) {
  CTX = { ...CTX, ...ctx };
}

const fileUrl = (name) => withToken(`/api/attack-flow/${encodeURIComponent(name)}`);
const byPos = (a, b) => a.y - b.y || a.x - b.x;

// ------------------------------------------------------------------ flow chart
// order of the middle column: follows the links from the first box to the end. Boxes not reached are appended in order of vertical coordinate
function mainOrder(flow) {
  const main = flow.nodes.filter((n) => MAIN.has(n.kind)), byId = new Map(main.map((n) => [n.id, n]));
  const next = new Map(), entered = new Set();
  for (const l of flow.links) {
    if (!byId.has(l.src) || !byId.has(l.dst)) continue;
    entered.add(l.dst);
    if (!next.has(l.src)) next.set(l.src, l.dst);
  }
  const order = [], seen = new Set();
  for (let n = main.filter((x) => !entered.has(x.id)).sort(byPos)[0]; n && !seen.has(n.id); n = byId.get(next.get(n.id))) {
    order.push(n);
    seen.add(n.id);
  }
  return order.concat(main.filter((n) => !seen.has(n.id)).sort(byPos));
}

// tactic lanes: an action goes in its tactic's lane, a condition in the lane of the preceding action. A new lane each time the tactic changes
function laneSplit(order) {
  const lanes = [];
  for (const n of order) {
    let lane = lanes[lanes.length - 1];
    if (n.kind === "action") {
      const key = n.tactic_id || n.tactic || "";
      if (lane && lane.key === null) Object.assign(lane, { key, id: n.tactic_id || "", name: n.tactic || "" });   // first lane of a flow that starts with a condition
      else if (!lane || lane.key !== key) lanes.push(lane = { key, id: n.tactic_id || "", name: n.tactic || "", nodes: [] });
    } else if (!lane) {
      lanes.push(lane = { key: null, id: "", name: "", nodes: [] });
    }
    lane.nodes.push(n);
  }
  return lanes;
}

// middle column box a check box (builder detection) points to: the line linking check → condition (accepted even if linked the other way)
function checkTargets(flow, ids) {
  const at = new Map();
  for (const c of flow.nodes.filter((n) => n.kind === "detection")) {
    const l = flow.links.find((x) => (x.src === c.id && ids.has(x.dst)) || (x.dst === c.id && ids.has(x.src)));
    if (!l) continue;
    const target = l.src === c.id ? l.dst : l.src;
    if (!at.has(target)) at.set(target, []);
    at.get(target).push(c);
  }
  return at;
}

// moves the final parenthesis to a second line: "Attitude error … held (at 30° bias …)" → ["Attitude error … held", "at 30° bias …"]
function splitTail(text) {
  const m = String(text).match(/^(.+?)\s*\(([^()]+)\)\s*$/);
  return m ? [m[1], m[2]] : [String(text), ""];
}

// middle column box. An action shows its name and SPARTA technique number; if there is a wiki page, clicking opens it
function mainBox(n, end) {
  if (n.kind === "action") {
    const body = [el("b", {}, n.name), n.technique_id ? el("small", { ...(n.technique ? { title: n.technique } : {}) }, n.technique_id) : ""];
    return n.page
      ? el("button", { class: "fc-box act", type: "button", title: n.text ? `${n.text}\n(Go to wiki page)` : "Go to wiki page", onclick: () => CTX.openWiki(n.page) }, ...body)
      : el("div", { class: "fc-box act", ...(n.text ? { title: n.text } : {}) }, ...body);
  }
  if (end) {
    const [lead, tail] = splitTail(n.name);
    return el("div", { class: "fc-box cond end" }, el("b", {}, lead), tail ? el("small", {}, tail) : "");
  }
  return el("div", { class: `fc-box ${n.kind === "operator" ? "op" : "cond"}` }, n.name);
}

// right column check box: test and evaluation stage (parenthesis at the end of the name), name, description. A box numbered A·B = check point: gets the current mismatch verdict as mark and word,
// and clicking goes to the check point card. Any other box = mission impact assessment of OT&E: gets the verdict mark of the measured record
function checkBox(n, flowId) {
  const stage = (n.name.match(/\(([^()]+)\)\s*$/) || [])[1] || "";
  const bare = n.name.replace(/^(?:대조 지점 [A-Z] · |Check point [A-Z]: )/, "").replace(/\s*\([^()]+\)\s*$/, "");
  // read on one line with the test and evaluation stage before it: "DT&E release mismatch", "OT&E mission impact assessment" (left as is if it starts with the abbreviation)
  const label = stage && /^[A-Z][a-z]/.test(bare) ? bare.charAt(0).toLowerCase() + bare.slice(1) : bare;
  const name = el("span", {}, stage ? el("b", {}, stage) : "", stage ? " " : "", label);
  const text = n.text ? el("small", {}, n.text) : "";
  const key = CHECK_KEY[n.ident];
  if (key) {
    const word = ((CTX.mismatch() || {})[key] || {}).label || "Not checked", tone = CHECK_TONE[word] || "off";
    return el("button", { class: "fc-check", type: "button", title: "Go to check point card", onclick: () => CTX.openCheck(key) },
      el("span", { class: `vm-pin still ${tone}`, "data-check": key, title: `Check point ${n.ident}` }, el("i", {}, n.ident)),
      el("span", { class: "fc-check-head" }, name, el("span", { class: `m-v ${tone}`, "data-check-word": key }, tr(word))), text);
  }
  return el("div", { class: "fc-check" }, el("span", { class: "fc-check-head" }, name, CTX.verdict(flowId) || ""), text);
}

// one chart: per lane a band (full width of the tactic lane) → tactic name → middle box → check box. Row numbers of lanes and boxes are written explicitly
function chart(flow) {
  const order = mainOrder(flow);
  if (!order.length) return el("p", { class: "m-note" }, "The builder file has no actions or conditions.");
  const at = checkTargets(flow, new Set(order.map((n) => n.id))), lanes = laneSplit(order);
  const last = order[order.length - 1], endId = last.kind === "condition" ? last.id : "";
  const bands = [], cells = [];
  let row = 1, k = 0;
  lanes.forEach((lane, li) => {
    const span = lane.nodes.length, rows = `grid-row: ${row} / span ${span}`;
    bands.push(el("div", { class: `fc-band${li % 2 ? " alt" : ""}`, style: rows }));
    cells.push(el("div", { class: "fc-lane", style: rows }, el("b", {}, tr(lane.name) || lane.id), lane.id && lane.name ? el("small", {}, lane.id) : ""));
    lane.nodes.forEach((n, i) => {
      const edge = `${i === 0 ? " top" : ""}${i === span - 1 ? " bottom" : ""}`;
      cells.push(el("div", { class: `fc-cell${edge}${k === 0 ? " first" : ""}${k === order.length - 1 ? " last" : ""}`, style: `grid-row: ${row + i}` },
        mainBox(n, n.id === endId)));
      const checks = at.get(n.id) || [];
      if (checks.length) cells.push(el("div", { class: `fc-side${edge}`, style: `grid-row: ${row + i}` }, ...checks.map((c) => checkBox(c, flow.id))));
      k += 1;
    });
    row += span;
  });
  return el("div", { class: "fc", role: "group", "aria-label": `${flow.name} attack flow` }, ...bands, ...cells);
}

function legend() {
  const item = (cls, text) => el("span", {}, el("i", { class: cls, "aria-hidden": "true" }), text);
  return el("div", { class: "fc-legend" }, item("act", "Action"), item("cond", "Condition"), item("end", "Resulting state"), item("check", "Check"), item("dash", "Check of a condition"));
}

// ------------------------------------------------------------------ panels in the tab
function fileLinks(flow) {
  const f = flow.files || {};
  const link = (name, text, tip) => el("a", { class: "af-file", href: fileUrl(name), title: tip, download: name }, text);
  return el("div", { class: "af-files" },
    f.afb ? link(f.afb, "Builder file (.afb)", "Open with File › Open File in Attack Flow Builder") : "",
    f.stix ? link(f.stix, "STIX bundle (.json)", "Attack Flow STIX 2.1 bundle exported with Export STIX File in the builder") : "",
    el("a", { class: "af-file ext", href: BUILDER, target: "_blank", rel: "noopener noreferrer", title: "Attack Flow Builder by MITRE CTID (external site)" }, "Open Attack Flow Builder"));
}

// scenario selection bar (#scn-bar): attached to the top of the scenario group. Picking switches the attack flow and the mission impact assessment to that scenario.
// false if there is only one flow or the screen has no selection bar (the panel head then carries buttons or the name the old way)
function bar(flow) {
  const box = document.getElementById("scn-bar");
  if (!box) return false;
  if (FLOWS.length < 2) { box.hidden = true; box.replaceChildren(); return false; }
  box.replaceChildren(el("div", { class: "m-seg", role: "group", "aria-label": "Select scenario" }, ...FLOWS.map((x) => el("button", { type: "button",
    class: x.id === flow.id ? "on" : "", "aria-pressed": String(x.id === flow.id), onclick: () => pick(x.id) }, x.name))));
  box.hidden = false;
  return true;
}

// switches the scenario. If the mission impact assessment panel was being read, adjusts the scroll so its head stays in place (chart height differs per scenario)
function pick(id) {
  const tab = document.getElementById("tab-judge"), below = document.getElementById("attack-impact");
  const before = tab && below && !below.hidden ? below.getBoundingClientRect().top : null;
  const reading = before !== null && before < tab.getBoundingClientRect().bottom - 80;
  picked = id;
  savePref("dt_scn", id);
  draw();
  if (reading) tab.scrollTop += below.getBoundingClientRect().top - before;
}

// with a selection bar, only the panel title is written. Without one, with several flows scenario buttons go next to the title; with one, that flow's name is the title
function head(flow, hasBar) {
  if (hasBar) return el("div", { class: "af-head" }, el("h3", { id: "scn-flow-h" }, "Attack flow"));
  if (FLOWS.length > 1) {
    return el("div", { class: "af-head" }, el("h3", { id: "scn-flow-h" }, "Attack flow by scenario"),
      el("div", { class: "m-seg", role: "group", "aria-label": "Select scenario" }, ...FLOWS.map((x) => el("button", { type: "button",
        class: x.id === flow.id ? "on" : "", "aria-pressed": String(x.id === flow.id), onclick: () => pick(x.id) }, x.name))));
  }
  const [lead, ...rest] = flow.name.split(": ");
  return el("div", { class: "af-head" }, el("h3", { id: "scn-flow-h" }, ...(rest.length ? [lead, el("small", {}, rest.join(": "))] : [flow.name])));
}

function build(flow, hasBar) {
  if (flow.error) return [head(flow, hasBar), el("p", { class: "m-note" }, `Could not read the builder file (${flow.error}).`)];
  return [head(flow, hasBar), flow.description ? el("p", { class: "af-desc" }, flow.description) : "", chart(flow), legend(), fileLinks(flow)];
}

function draw() {
  const sec = document.getElementById("scn-flow");
  if (!sec || !FLOWS) return;
  const flow = FLOWS.find((f) => f.id === picked) || FLOWS[0];
  if (!flow) { sec.hidden = true; return; }
  sec.replaceChildren(...build(flow, bar(flow)));
  sec.hidden = false;
  CTX.onPick(flow.id);
}

// matches the check point marks and words to the current mismatch verdict
export function markFlowChecks() {
  const sec = document.getElementById("scn-flow");
  if (!sec || sec.hidden) return;
  const mm = CTX.mismatch();
  for (const pin of sec.querySelectorAll(".vm-pin[data-check]")) {
    const label = ((mm || {})[pin.dataset.check] || {}).label || "Not checked";
    pin.className = `vm-pin still ${CHECK_TONE[label] || "off"}`;
  }
  for (const word of sec.querySelectorAll("[data-check-word]")) {
    const label = ((mm || {})[word.dataset.checkWord] || {}).label || "Not checked";
    word.className = `m-v ${CHECK_TONE[label] || "off"}`;
    word.textContent = tr(label);
  }
}

// flows are received only once. If that fails, retries from 30 s later (does not keep asking an old server without this path)
let failedAt = 0;
async function load() {
  if (FLOWS) return true;
  if (failedAt && Date.now() - failedAt < 30000) return false;
  try {
    FLOWS = (await api("/api/attack-flow")).flows || [];
  } catch (_) {
    failedAt = Date.now();
    return false;
  }
  return true;
}

// called when the scenario tab opens
export async function showAttackFlow() {
  const first = !FLOWS;
  if (!(await load())) return;
  if (first || !document.querySelector("#scn-flow .af-head")) draw();
  else markFlowChecks();
}

// ------------------------------------------------------------------ used by other screens (attacker seat in the shell tab)
// flows received (empty list if not yet received), id of the picked flow (first flow if none), picking (same as the scenario tab's selection), chart and legend
export const flowList = () => FLOWS || [];
export function pickedFlow() {
  const list = flowList();
  return (list.find((f) => f.id === picked) || list[0] || {}).id || "";
}
export function pickFlow(id) {
  picked = id;
  savePref("dt_scn", id);
  if (document.querySelector("#scn-flow .af-head")) draw();   // if the scenario tab is drawn, matches it to the same scenario
  else CTX.onPick(id);
}
export function flowChart(flowId) {
  const flow = flowList().find((f) => f.id === flowId);
  return flow && !flow.error ? el("div", { class: "fc-wrap" }, chart(flow), legend()) : null;
}

// wiki page names the flows' actions point to (union over all scenarios). Empty set if not yet received
export function flowPagesNow() {
  return new Set((FLOWS || []).flatMap((flow) => flow.nodes.map((n) => n.page).filter(Boolean)));
}

export async function flowPages() {
  await load();
  return flowPagesNow();
}
