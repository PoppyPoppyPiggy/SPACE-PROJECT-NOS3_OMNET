// [Data] tab: reads the business DBs of the three organisations along the stages of the V-model (paper Fig. 2). At the top are the V-model and records per stage (values of check points A and B),
// below them the records one workflow left as it moved from the DT&E cluster (development) → OT&E cluster (test) → mission operations (operations) (process flow),
// then the DB structure and the contents per DB. The screen only reads
import { el, svg, api, fmtCount } from "./dom.js";
import { dbValue, systemOf, stepFlows, dbLinks, flowWhy, stages } from "./explain.js";
import { BADGE, CHECKPOINT } from "./judge.js";
import { SCENARIOS } from "./scenarios.js";
import { vmodel, boxName, POINT_BOX, STAGE_BOX } from "./vmodel.js";
import { tr } from "./i18n.js";

const S = { dbs: null, trace: null, erd: null, ivv: null, box: null, openWf: null, node: null, table: null, rows: null, busy: false, msg: "", expand: new Set() };
let NODES = {};
let CTX = { flowById: () => null, showPath: () => {}, clearPath: () => {}, openCheck: () => {}, openScenario: () => {} };
const LANE_ORDER = ["test-db", "dev-db", "ops-db"];   // development DB in the middle: all references between DBs join neighbouring columns

// ctx: {flowById(id) → {src, dst, port, expect}, showPath(src, dst), clearPath(), openCheck(key) check point card of the Scenario tab, openScenario()}
export function setDataCtx(ctx) {
  CTX = { ...CTX, ...ctx };
}
// DB site value (site name) → site ID (colour class dj·gn·jn). Built from the model's zone metadata (zone_info).
// names not in the model are drawn as text without colour (a DB not yet re-seeded with sample data keeps old values)
let SITE_ID = null;
const siteClass = (name) => (SITE_ID && (SITE_ID.get(name) || SITE_ID.get(tr(name)))) || "";   // an old DB filled with Korean sample data holds Korean site names

async function loadSites() {
  if (SITE_ID) return;
  try {
    const info = (await api("/api/model")).zone_info || {};
    SITE_ID = new Map(Object.values(info).filter((z) => z.site && z.site_name).map((z) => [z.site_name, z.site]));
  } catch (e) {
    SITE_ID = null;   // read again next time. Records are drawn even without colour
  }
}

export function setDataNodes(nodes) {
  NODES = nodes;
}

// ---------------------------------------------------------------- value shapes
const ISO = /^\d{4}-\d\d-\d\dT\d\d:\d\d/;
const HEX64 = /^[0-9a-f]{64}$/;

const MONTHS = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"];

function fmtTime(iso) {
  const d = new Date(iso);
  if (Number.isNaN(d.getTime())) return iso;
  const p = (n) => String(n).padStart(2, "0");
  return `${MONTHS[d.getMonth()]} ${d.getDate()} ${p(d.getHours())}:${p(d.getMinutes())}`;
}

function cell(v) {
  if (v === null || v === undefined) return el("td", { class: "muted" }, "–");
  if (typeof v === "boolean") return el("td", {}, v ? "Yes" : "No");
  if (typeof v === "number") {
    const t = Math.abs(v) > 0 && Math.abs(v) < 0.001 ? v.toExponential(1) : fmtCount(v);
    return el("td", { class: "num" }, t);
  }
  const s = String(v);
  if (ISO.test(s)) return el("td", { class: "nowrap", title: s }, fmtTime(s));
  if (HEX64.test(s)) return el("td", { class: "mono digest", title: `Full hash: ${s}` }, `${s.slice(0, 10)}…`);
  const plain = dbValue(s);
  if (plain) return el("td", {}, el("span", { class: `chip v-${s.toLowerCase()}`, title: s }, plain));
  return el("td", {}, s);
}

// ---------------------------------------------------------------- V-model and records per stage
// business step (name recorded in the DB) → V-model box. Goes up the integration and evaluation side in time order:
// build and configuration (package registration) → integration test (test intake) → system verification (ground test, release baseline fixed, operations acceptance) → mission validation (operational configuration)
const STEP_BOX = {
  "Package registration": "build",
  "Test request sent": "itest", "Test request received": "itest", "Input file verification": "itest",
  "Test start": "sysv", "Test verdict": "sysv", "Result notice": "sysv", "Test result received": "sysv", "Approval": "sysv", "Rejection": "sysv", "Release": "sysv",
  "Handover to operations organisation": "sysv", "Release received": "sysv", "Release verification": "sysv", "Acceptance complete": "sysv", "Acceptance confirmation received": "sysv",
  "Operational configuration registration": "mval",
};
const POINT_NAME = { approval: "Approved baseline", build: "Build server", ait: "AIT test input", ops: "Release acceptance" };
const HELD = new Set(["mission", "build", "itest", "sysv", "mval"]);   // boxes with records in this testbed
const stageShort = (name) => String(name || "").replace(/\(.*\)$/, "").trim();
const shortHash = (h) => (typeof h === "string" && h.length > 12 ? `${h.slice(0, 4)}…${h.slice(-4)}` : String(h));

// box → names of the testbed stages corresponding to that box
function stagesOf(box) {
  return stages().filter((st) => STAGE_BOX[st.key] === box).map((st) => stageShort(st.name));
}

// V-model boxes reached per workflow: box → business steps recorded in that box
function reached(w) {
  const out = new Map();
  for (const e of w.events) {
    const box = STEP_BOX[e.step];
    if (!box) continue;
    if (!out.has(box)) out.set(box, []);
    out.get(box).push(e);
  }
  return out;
}

// one line written below a V-model box: the testbed stage name and the number of workflows recorded up to that stage
function boxNotes() {
  const flows = (S.trace && S.trace.workflows) || [];
  const notes = {};
  for (const box of ["build", "itest", "sysv", "mval"]) {
    const n = flows.filter((w) => reached(w).has(box)).length;
    notes[box] = [stagesOf(box).join(" · "), flows.length ? `${n} workflow${n === 1 ? "" : "s"}` : ""].filter(Boolean).join(" · ");
  }
  return notes;
}

const pin = (letter, tone) => el("span", { class: `vm-pin still ${tone}` }, el("i", {}, letter));
const blockHead = (letter, key, tone, label) => el("h4", {}, pin(letter, tone), CHECKPOINT[key].title.replace(/^[AB] · /, ""),
  el("button", { class: `m-v ${tone}`, type: "button", title: "Opens the check point card in the Scenarios tab", onclick: () => CTX.openCheck(key) }, tr(label)));

// check point A: joins the hashes recorded at each handover point from left to right (approved baseline → build server → AIT test input → operations acceptance)
function chainBlock(dt, tone, label) {
  const cards = (dt.rows || []).map((r) => {
    let word = "", cls = "";
    if (r.role === "baseline") word = "Baseline";
    else if (r.seen == null) { word = "Not read"; cls = "bad"; }
    else if (r.ref == null) word = "No baseline";
    else { word = r.ref === r.seen ? "Same" : "Different"; cls = r.ref === r.seen ? "ok" : "bad"; }
    const h = r.role === "baseline" ? r.ref : r.seen;
    return el("li", { class: `hc ${cls}`, title: h ? `Full hash: ${h}${r.role !== "baseline" && r.ref ? `\nBaseline: ${r.ref}` : ""}` : "" },
      el("b", {}, POINT_NAME[r.point] || r.point), el("span", { class: "hc-what" }, r.what || ""),
      h == null ? el("span", { class: "hc-none" }, "–") : el("code", {}, shortHash(h)),
      el("span", { class: "hc-cmp" }, word), el("small", {}, boxName(POINT_BOX[r.point] || "")));
  });
  return el("div", { class: "vblock" }, blockHead("A", "dt", tone, label), el("p", { class: "vs-note" }, `${CHECKPOINT.dt.check}.`),
    cards.length ? el("ol", { class: "hchain" }, ...cards) : el("p", { class: "vs-note" }, dt.note ? `${dt.note}.` : "No record has been read."));
}

// check point B: approved mission profile and the settings read from the equipment before the pass
function settingsBlock(ot, approved, tone, label) {
  const rows = (ot.rows || []).map((r) => {
    const u = r.unit || "", val = (v) => (v == null ? "–" : `${v}${u}`);
    const differs = r.seen != null && r.ref != null && (typeof r.ref === "number" && typeof r.seen === "number" && r.tol != null
      ? Math.abs(r.seen - r.ref) > r.tol : r.ref !== r.seen);
    return el("tr", {}, el("td", {}, r.name || r.item || ""), el("td", {}, r.ref_text || val(r.ref)),
      el("td", { class: r.seen == null || differs ? "bad" : "" }, r.seen == null ? "Not read" : (r.seen_text || val(r.seen))),
      el("td", { class: `vs-cmp ${r.seen == null || differs ? "bad" : "ok"}` }, r.seen == null ? "" : differs ? "Different" : "Same"));
  });
  const lead = [approved.profile ? `Approved mission profile ${approved.profile}` : "", approved.configuration ? `operational configuration ${approved.configuration}` : ""].filter(Boolean).join(", ");
  return el("div", { class: "vblock" }, blockHead("B", "ot", tone, label), el("p", { class: "vs-note" }, `${CHECKPOINT.ot.check}.`),
    lead ? el("p", { class: "vs-lead" }, lead) : "",
    rows.length ? el("table", { class: "vs-t" }, el("thead", {}, el("tr", {}, ...["Item", "Approved profile", "Setting before pass", "Comparison"].map((h) => el("th", {}, h)))), el("tbody", {}, ...rows))
      : el("p", { class: "vs-note" }, ot.note ? `${ot.note}.`.replace(/\.\.$/, ".") : "No record of the settings read before the pass."));
}

// mission purpose (operational need) ↔ mission validation: operational requirements and the measured records of scenarios 1 · 2
function requirementBlock() {
  const fmt = (x, v) => `${v.toFixed(1)}${x.unit === "%" ? " %" : x.unit}`;
  const runs = (x, name) => ((x.conditions.find((c) => c.name === name) || {}).runs || []).map((v) => fmt(x, v)).join(" · ");
  const rows = SCENARIOS.map((x) => el("tr", {}, el("td", {}, el("b", {}, x.metric), el("small", {}, x.dimension)),
    el("td", { ...(x.basisNote ? { title: x.basisNote } : {}) }, x.basis),
    el("td", {}, runs(x, "정상")), el("td", { class: "bad" }, runs(x, "공격"))));
  return el("div", { class: "vblock" }, el("h4", {}, "Operational requirements and measured records", el("button", { class: "link m-link", type: "button", onclick: () => CTX.openScenario() }, "View in the Scenarios tab")),
    el("p", { class: "vs-note" }, "Mission validation compares the operational requirements of the mission objective with measured values. The measured values are the record of NOS3 tests run apart from the network model."),
    el("table", { class: "vs-t" }, el("thead", {}, el("tr", {}, ...["Indicator", "Operational requirement", "Normal condition", "Attack condition"].map((h) => el("th", {}, h)))), el("tbody", {}, ...rows)));
}

// progress per workflow: how far each workflow is recorded among the V-model integration and evaluation stages. Rejected workflows are marked at that stage
function progressBlock() {
  const flows = (S.trace && S.trace.workflows) || [];
  if (!flows.length) return "";
  const cols = ["build", "itest", "sysv", "mval"];
  const rows = flows.map((w) => {
    const at = reached(w), first = w.events[0];
    return el("tr", { onclick: () => openWorkflow(w.workflow_id) }, el("th", { scope: "row" }, el("code", {}, w.workflow_id), el("small", {}, first ? first.detail : "")),
      ...cols.map((box) => {
        const steps = at.get(box) || [], stop = steps.find((e) => e.step === "Rejection");
        if (!steps.length) return el("td", { class: "pg none" }, "–");
        return el("td", { class: `pg ${stop ? "stop" : "done"}`, title: steps.map((e) => `${fmtTime(e.at)} ${tr(e.step)}`).join("\n") },
          el("i", { "aria-hidden": "true" }), stop ? "Rejected" : `${steps.length} step${steps.length === 1 ? "" : "s"}`);
      }));
  });
  return el("div", { class: "vblock" }, el("h4", {}, "Progress by workflow"),
    el("div", { class: "m-scroll" }, el("table", { class: "vs-t pg-t" }, el("thead", {}, el("tr", {}, el("th", {}, "Workflow"), ...cols.map((box) => el("th", {}, boxName(box))))),
      el("tbody", {}, ...rows))));
}

// clicking a progress row unfolds that workflow in the process flow and goes there
function openWorkflow(id) {
  S.openWf = id;
  render();
  const box = document.getElementById(`wf-${id}`);
  if (box) box.scrollIntoView({ block: "start", behavior: "smooth" });
}

function pick(box) {
  S.box = S.box === box ? null : box;
  render();
}

function vSection() {
  const mm = (S.ivv && S.ivv.mismatch) || {}, dt = mm.dt || {}, ot = mm.ot || {};
  const approved = (S.ivv && S.ivv.unit && S.ivv.unit.approved) || {};
  const label = (key) => (mm[key] || {}).label || "Not checked";
  const tone = { dt: BADGE[label("dt")] || "off", ot: BADGE[label("ot")] || "off" };
  const tip = { dt: `${CHECKPOINT.dt.title}: ${tr(label("dt"))}`, ot: `${CHECKPOINT.ot.title}: ${tr(label("ot"))}` };
  return el("section", { class: "vsec" },
    vmodel({ held: HELD, tone, tip, picked: S.box, onPick: pick, onPoint: (key) => CTX.openCheck(key), notes: boxNotes(),
      label: "V-model: click a stage to highlight it in the process flow" }),
    chainBlock(dt, tone.dt, label("dt")),
    settingsBlock(ot, approved, tone.ot, label("ot")),
    requirementBlock(),
    progressBlock());
}

// ---------------------------------------------------------------- process flow (workflow tracking)
// joins the stages one workflow passed from top to bottom. Stage = one circle, circle colour = performing organisation. For each stage, what was recorded in the DB and
// the packet flow that stage creates on the network (source → destination, protocol and port, what that connection does).
// stages that compare the hashes of check point A (release mismatch) get a marker (the same points as the Scenario tab table)
const CHECK_AT = {
  "Input file verification": "Point where the hash of the AIT test input is compared with the approved baseline",
  "Release": "Point where the approved baseline is fixed",
  "Release verification": "Point where the release manifest hash is compared at release acceptance",
};
const ORG = { dj: "Development organisation", gn: "Manufacturing and test organisation", jn: "Operations organisation" };   // site ID → organisation (band header)

function flowLine([id, f]) {
  const why = flowWhy(id);
  const name = (n) => (NODES[n] ? (NODES[n].label || n) : n);
  return el("li", {},
    el("button", { class: "prc-flow", title: `Policy flow ${id} (click to show the path in the graph)`,
      onmouseenter: () => CTX.showPath(f.src, f.dst), onmouseleave: () => CTX.clearPath(), onclick: () => CTX.showPath(f.src, f.dst) },
    el("span", { class: "prc-route" }, `${name(f.src)} → ${name(f.dst)}`),
    el("span", { class: "prc-port" }, `${f.proto ? String(f.proto).toUpperCase() : "Port"} ${f.port}`)),
    why && why.why ? el("span", { class: "prc-why" }, why.why) : "");
}

function stepNode(e) {
  const flows = stepFlows(e.step).map((id) => [id, CTX.flowById(id)]).filter(([, f]) => f);
  const check = CHECK_AT[e.step];
  const box = STEP_BOX[e.step];
  return el("li", { class: `prc-step site-${siteClass(e.site) || "x"}${S.box && box !== S.box ? " dim" : ""}` },
    el("span", { class: "prc-node", "aria-hidden": "true" }),
    el("div", { class: "prc-main" },
      el("div", { class: "prc-head" }, el("b", { class: "prc-name" }, tr(e.step)),
        box ? el("span", { class: "prc-v", title: "V-model stage" }, boxName(box)) : "",
        check ? el("span", { class: "prc-check", title: check }, "Check point A") : "",
        el("time", { class: "prc-time" }, fmtTime(e.at))),
      e.detail ? el("p", { class: "prc-detail" }, e.detail) : "",
      flows.length ? el("ul", { class: "prc-flows", "aria-label": "Packet flows of this step" }, ...flows.map(flowLine))
        : el("p", { class: "prc-none" }, "No packets cross the network in this step")));
}

function processFlow(events) {
  const items = [];
  let last = null;
  for (const e of events) {
    if (e.site !== last) {   // band header where the performing organisation changes: that is where a handover happens
      const id = siteClass(e.site);
      items.push(el("li", { class: `prc-band site-${id || "x"}` }, el("span", { class: `site ${id}` }, tr(e.site)), ORG[id] ? el("span", { class: "prc-org" }, ORG[id]) : ""));
      last = e.site;
    }
    items.push(stepNode(e));
  }
  return el("ol", { class: "prc" }, ...items);
}

function traceView() {
  const flows = (S.trace && S.trace.workflows) || [];
  if (!flows.length) {
    return el("p", { class: "muted" }, "No workflow records. Add them with [Insert sample data] below.");
  }
  return el("div", { class: "wf-list" }, ...flows.map((w, i) => {
    const last = w.events[w.events.length - 1];
    const first = w.events[0];
    return el("details", { class: "wf", id: `wf-${w.workflow_id}`, ...((S.openWf ? S.openWf === w.workflow_id : i === 0) ? { open: "" } : {}) },
      el("summary", {},
        el("b", { class: "mono" }, w.workflow_id),
        el("span", { class: "wf-what" }, first ? first.detail : ""),
        el("span", { class: "wf-path" }, ...w.sites.flatMap((s, k) => [k ? el("i", { class: "arrow" }, "→") : "", el("span", { class: `site ${siteClass(s)}` }, tr(s))])),
        el("span", { class: "wf-last" }, `Last step: ${tr(last.step)}`)),
      processFlow(w.events));
  }));
}

// ---------------------------------------------------------------- ERD (DB structure and references between DBs)
// tables are boxes, foreign keys within a DB are solid lines, references between DBs (numbers, hashes) are dashed. Dashed lines carry the policy flow that transports the value.
// boxes show only primary key, foreign key and cross-DB reference columns; clicking unfolds all columns
function erdView() {
  if (!S.erd) return el("p", { class: "muted" }, "Reading the DB structure…");
  const dbs = LANE_ORDER.map((n) => S.erd.dbs.find((d) => d.node === n)).filter(Boolean);
  if (!dbs.some((d) => d.tables.length)) return el("p", { class: "muted" }, "No tables. Add them with [Insert sample data] below.");
  const linked = new Set();   // "db.table.column" entries used for references between DBs
  for (const l of dbLinks()) { linked.add(l.from); linked.add(l.to); }
  const wrap = el("div", { class: "erd" });
  const lanes = dbs.map((d) => {
    const fkCols = new Set(d.fks.flatMap((f) => f.cols.map((c) => `${f.from}.${c}`)));
    const lane = el("div", { class: "erd-lane" }, el("div", { class: "erd-db" }, el("b", {}, d.label), el("small", { class: "muted mono" }, d.node)));
    for (const t of d.tables) {
      const all = S.expand.has(`${d.node}.${t.name}`);
      const cols = t.columns.filter((c) => all || c.pk || fkCols.has(`${t.name}.${c.name}`) || linked.has(`${d.node}.${t.name}.${c.name}`));
      const hidden = t.columns.length - cols.length;
      lane.append(el("button", { class: "erd-table", "data-key": `${d.node}.${t.name}`, title: t.comment || t.name,
        onclick: () => { const k = `${d.node}.${t.name}`; S.expand.has(k) ? S.expand.delete(k) : S.expand.add(k); render(); } },
        el("div", { class: "erd-tname" }, el("b", {}, t.name), el("small", {}, t.comment || "")),
        ...cols.map((c) => el("div", { class: "erd-col", "data-key": `${d.node}.${t.name}.${c.name}`, title: `${c.comment || ""} (${c.type})` },
          el("span", { class: "erd-tags" }, c.pk ? el("i", { class: "pk" }, "PK") : "", fkCols.has(`${t.name}.${c.name}`) ? el("i", { class: "fk" }, "FK") : "",
            linked.has(`${d.node}.${t.name}.${c.name}`) ? el("i", { class: "xr", title: "Column matched by this value with the DB of another organisation" }, "XR") : ""),
          el("span", { class: "mono" }, c.name), el("small", { class: "muted" }, c.comment || ""))),
        hidden ? el("div", { class: "erd-more muted" }, `+${hidden} more column${hidden === 1 ? "" : "s"}`) : ""));
    }
    return lane;
  });
  const edges = svg("svg", { class: "erd-edges", "aria-hidden": "true" });
  wrap.append(...lanes, edges);
  requestAnimationFrame(() => drawErdEdges(wrap, edges, dbs));
  const legend = el("ul", { class: "erd-legend" }, ...dbLinks().map((l, k) => {
    const f = CTX.flowById(l.flow);
    return el("li", { title: `Policy flow ${l.flow}`, onmouseenter: () => f && CTX.showPath(f.src, f.dst), onmouseleave: () => CTX.clearPath() },
      el("b", { class: "flow-chip" }, String(k + 1)), el("span", {}, l.what),
      el("small", { class: "mono muted" }, `${l.from.replace(/^(\w+)-db\./, "$1:")} → ${l.to.replace(/^(\w+)-db\./, "$1:")}`));
  }));
  return el("div", {}, wrap, legend, el("p", { class: "muted small" },
    "Solid line = foreign key within the same DB. Dashed line = columns matched with the DB of another organisation by number or hash (there is no direct link between DBs). Dashed line number = the network path that carries the value (hover to show it in the graph)."));
}

function drawErdEdges(wrap, edges, dbs) {
  const box = wrap.getBoundingClientRect();
  edges.setAttribute("width", box.width);
  edges.setAttribute("height", wrap.scrollHeight);
  const at = (key) => {
    const n = wrap.querySelector(`.erd-col[data-key="${CSS.escape(key)}"]`) || wrap.querySelector(`.erd-table[data-key="${CSS.escape(key.split(".").slice(0, 2).join("."))}"]`);
    if (!n) return null;
    const r = n.getBoundingClientRect();
    return { l: r.left - box.left, r: r.right - box.left, y: r.top - box.top + r.height / 2 };
  };
  const kids = [];
  dbs.forEach((d) => d.fks.forEach((f, i) => {   // same DB: join by going around outside the left of the box
    const a = at(`${d.node}.${f.from}.${f.cols[0]}`), b = at(`${d.node}.${f.to}.${f.ref[0]}`);
    if (!a || !b) return;
    const off = 8 + (i % 4) * 4;
    kids.push(svg("path", { class: "erd-fk", d: `M${a.l},${a.y} C${a.l - off * 2},${a.y} ${b.l - off * 2},${b.y} ${b.l},${b.y}` }));
  }));
  dbLinks().forEach((l, k) => {   // between DBs: between facing sides of neighbouring columns
    const a = at(l.from), b = at(l.to);
    if (!a || !b) return;
    const [p, q] = a.l < b.l ? [a, b] : [b, a];
    const x1 = p.r, x2 = q.l, mx = (x1 + x2) / 2;
    const path = svg("path", { class: "erd-xr", d: `M${x1},${p.y} C${mx},${p.y} ${mx},${q.y} ${x2},${q.y}` });
    const f = CTX.flowById(l.flow);
    const tag = svg("g", { class: "erd-xr-tag", transform: `translate(${mx},${(p.y + q.y) / 2})` });
    const num = String(k + 1);
    const w = num.length * 7 + 10;   // only the legend number on the line. What it joins is in the legend below and the tooltip
    tag.append(svg("rect", { x: -w / 2, y: -8, width: w, height: 16, rx: 8 }));
    const t = svg("text", { "text-anchor": "middle", y: 4 });
    t.textContent = num;
    const tip = svg("title");
    tip.textContent = `${l.what}: ${l.from} → ${l.to} (policy flow ${l.flow})`;
    tag.append(t, tip);
    if (f) {
      tag.addEventListener("mouseenter", () => CTX.showPath(f.src, f.dst));
      tag.addEventListener("mouseleave", () => CTX.clearPath());
    }
    kids.push(path, tag);
  });
  edges.replaceChildren(...kids);
}

// ---------------------------------------------------------------- DB cards, tables, rows
function dbCards() {
  if (!S.dbs) return el("p", { class: "muted" }, "Reading the DBs…");
  return el("div", { class: "db-cards" }, ...S.dbs.map((d) => {
    const rows = d.tables.reduce((a, t) => a + (t.rows || 0), 0);
    const about = systemOf(NODES[d.node]);
    return el("button", { class: `db-card${S.node === d.node ? " on" : ""}${d.ok ? "" : " bad"}`, onclick: () => pickDb(d.node) },
      el("b", {}, d.label),
      el("span", { class: "muted" }, `${d.zone} · ${d.ip}`),
      el("span", { class: "db-about" }, about ? about.does.split(".")[0] : ""),
      d.ok ? el("span", { class: "db-count" }, `${d.tables.length} table${d.tables.length === 1 ? "" : "s"} · ${fmtCount(rows)} rows`)
        : el("span", { class: "db-err" }, `Read failed: ${d.error}`));
  }));
}

function tableList() {
  const d = S.dbs && S.dbs.find((x) => x.node === S.node);
  if (!d) return el("p", { class: "muted" }, "Select a DB above.");
  if (!d.tables.length) return el("p", { class: "muted" }, `${d.label} has no tables yet.`);
  return el("ul", { class: "tbl-list" }, ...d.tables.map((t) => el("li", {},
    el("button", { class: S.table === t.name ? "on" : "", onclick: () => pickTable(t.name) },
      el("span", { class: "tbl-what" }, t.comment || t.name),
      el("small", { class: "mono muted" }, t.name),
      el("span", { class: "tbl-n" }, `${fmtCount(t.rows || 0)} rows`)))));
}

function rowsView() {
  if (!S.table) return "";
  if (!S.rows) return el("p", { class: "muted" }, "Reading…");
  if (S.rows.error) return el("p", { class: "db-err" }, S.rows.error);
  const cols = S.rows.columns || [];
  const t = (S.dbs.find((x) => x.node === S.node) || { tables: [] }).tables.find((x) => x.name === S.table) || {};
  return el("section", { class: "rows-view" },
    el("h4", {}, t.comment || S.table),
    el("p", { class: "muted small" }, `${S.table} · ${fmtCount(S.rows.total)} rows in total${S.rows.total > S.rows.rows.length ? `, first ${S.rows.rows.length} shown` : ""}`),
    el("div", { class: "rows-scroll" },
      el("table", { class: "status-table rows" },
        el("thead", {}, el("tr", {}, ...cols.map((c) => el("th", { title: `${c.name} (${c.type})` }, c.comment || c.name)))),
        el("tbody", {}, ...S.rows.rows.map((r) => el("tr", {}, ...cols.map((c) => cell(r[c.name]))))))));
}

function seedBox() {
  const empty = S.dbs && S.dbs.every((d) => d.ok && !d.tables.length);
  return el("section", { class: `seed${empty ? " empty" : ""}` },
    el("div", {},
      el("b", {}, "Sample workflow data"),
      el("p", { class: "muted small" }, "Writes three workflows to the three DBs. Flight software 1.3.2 (in operation) and 1.4.0 (awaiting operation) go as far as acceptance by the operations organisation, and antenna pointing table 0.9.0 is rejected after failing its test. ",
        "Running it again gives the same result. It writes to the DBs directly, so no packets appear in the network model.")),
    el("button", { class: empty ? "primary" : "", onclick: seed, ...(S.busy ? { disabled: "" } : {}) }, S.busy ? "Writing…" : "Insert sample data"),
    S.msg ? el("p", { class: "small seed-msg" }, S.msg) : "");
}

function render() {
  const root = document.getElementById("data-body");
  if (!root) return;
  root.replaceChildren(
    el("p", { class: "tab-intro" }, "Shows the business DB records of the three organisations by V-model stage. This tab only reads the DBs; only [Insert sample data] writes to them."),
    el("h3", {}, "V-model and records by stage"),
    vSection(),
    el("h3", {}, "Process flow", S.box ? el("span", { class: "prc-filter" }, `Highlighting the ${boxName(S.box)} stage`,
      el("button", { class: "small quiet", type: "button", onclick: () => pick(S.box) }, "Show all")) : ""),
    el("p", { class: "muted small" }, "Circle = step, circle colour = performing organisation. Lines under a step = packet flows of that step (source → destination, protocol and port)."),
    traceView(),
    el("h3", {}, "DB structure (ERD) and references between DBs"),
    erdView(),
    el("h3", {}, "Contents by DB"),
    dbCards(),
    tableList(),
    rowsView(),
    seedBox());
}

// ---------------------------------------------------------------- loading
export async function loadData() {
  try {
    const [dbs, trace, erd, ivv] = await Promise.all([api("/api/db"), api("/api/db/trace"), api("/api/db/erd"),
      api("/api/ivv?view=operator").catch(() => null), loadSites()]);   // draw the rest even if the check point values were not received
    S.ivv = ivv && ivv.mismatch ? ivv : null;
    S.dbs = dbs.dbs || [];
    S.trace = trace;
    S.erd = erd;
    if (!S.node && S.dbs.length) S.node = S.dbs[0].node;
  } catch (e) {
    S.dbs = [];
    S.msg = "The DB list was not received from the console server.";
  }
  render();
}

async function pickDb(node) {
  S.node = node;
  S.table = null;
  S.rows = null;
  render();
}

async function pickTable(name) {
  S.table = name;
  S.rows = null;
  render();
  try {
    S.rows = await api(`/api/db/${encodeURIComponent(S.node)}/${encodeURIComponent(name)}`);
  } catch (e) {
    S.rows = { error: "Could not read." };
  }
  render();
}

// open this DB directly from another tab (node details)
export async function openDb(node) {
  S.node = node;
  S.table = null;
  S.rows = null;
  await loadData();
}

async function seed() {
  S.busy = true;
  S.msg = "";
  render();
  try {
    const r = await api("/api/db/seed", { method: "POST" });
    const bad = r.results.filter((x) => !x.ok);
    S.msg = bad.length ? `DBs not written: ${bad.map((x) => `${(NODES[x.node] && NODES[x.node].label) || x.node} (${x.message})`).join(", ")}` : "Written to the three DBs.";
  } catch (e) {
    S.msg = "Could not connect to the console server.";
  }
  S.busy = false;
  await loadData();
}
