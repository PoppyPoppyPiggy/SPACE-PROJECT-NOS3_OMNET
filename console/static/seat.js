// seat screen of the Shell tab. Drawn in the same order for every seat (container).
//   seat card (above the shell): name, state, role, this seat's stage in the V-model and check points A·B, this seat's next actions (operator steps, attacker paths)
//   seat evidence (below the shell): values this seat holds at the check points, DB records, scenarios (wiki pages), packets sent and received
//   'just now' card (below the shell): result of what was just done
// text is taken as is from the server (/api/node/{node}/seat, /api/ivv, /api/wiki) and the model (explain.yaml).
// buttons only put commands into the shell. Only [Read settings] calls the console's read (handlers.readSettings). This file only draws the screen
// and does not call the server.

import { el, fmtCount, pad2, splitNote } from "./dom.js";
import { commandToken, flowWhy, stages } from "./explain.js";
import { impactMeter } from "./impact.js";
import { BADGE, CHECKPOINT, badge, dtTable, fmtSimTime, otTable, sentence } from "./judge.js";
import { OPS_SCENARIOS, SCENARIOS } from "./scenarios.js";
import { vmodel, POINT_BOX, STAGE_BOX, V_BOXES } from "./vmodel.js";
import { tr } from "./i18n.js";

const NEED_SHELL = "Available after the shell is opened";
const NO_CMD = "No delivery check command";

// last result → result word of a path to block. Only 'Blocked' with a drop record counts as blocked
const PATH_WORD = { "Pass": ["Block failed", "bad"], "Blocked": ["Blocked", "ok"] };
const pathWord = (outcome) => PATH_WORD[outcome] || ["Not checked", "off"];

export const seatClass = (seat) => (seat && seat.paths && seat.paths.length ? "m-seat atk" : "m-seat");   // seat: the server's seat content (null if none)

function button(label, cmd, open, handlers) {
  return el("button", { class: "small", ...(open ? {} : { disabled: "", title: NEED_SHELL }),
    onclick: () => handlers.type(cmd) }, label);
}

// command state seen from satellite reports. Whether the deadline passed is decided by the verdict (waiting means the deadline has not passed yet)
function reportWord(c, v) {
  const waiting = !v || v.label === "Waiting";
  const kind = c.report && c.report.kind;
  if (kind === "ok") return "Confirmed";
  if (kind === "reject") return "Rejected";
  if (waiting) return "Waiting";
  if (kind === "nochange") return "No processing record";
  return c.sent == null ? "Not sent" : "No response";
}

// while an operational test runs, the second stage row shows the send time and the state seen from satellite reports for each scheduled command
function sentLine(ivv) {
  const chains = ivv && ivv.active ? ivv.chains || [] : [];
  if (!chains.length) return null;
  const verdicts = (ivv.verdicts && ivv.verdicts.commands) || [];
  return el("small", { class: "m-sentline" }, ...chains.map((c, i) => {
    const t = fmtSimTime(c.sent, ivv.clock0, false);
    const status = reportWord(c, verdicts[i]);
    return el("span", { class: `m-sent ${status === "Confirmed" ? "done" : ""}` }, `#${c.index} ${t ? `sent ${t} · ` : ""}${status}`);
  }));
}

function stepItem(step, i, state, handlers) {
  const open = state.open;
  let btns;
  if (step.action === "read_settings") {
    // [Read settings] is a read done by the console, not a shell command, so it works without an open shell. Shown only when the read path is available
    btns = state.canRead && handlers.readSettings
      ? [el("button", { class: "small", id: "seat-read-settings", ...(state.reading ? { disabled: "" } : {}),
        onclick: () => handlers.readSettings() }, step.label || "Read settings")]
      : [];
  } else {
    btns = (step.buttons || []).map((b) => button(b.label, b.cmd, open, handlers));
  }
  const extra = i === 1 ? sentLine(state.ivv) : null;
  const said = step.action === "read_settings" && state.readNote
    ? el("small", { class: "m-readnote", id: "seat-read-note", role: "status" }, state.readNote) : "";
  return el("li", { class: i === state.step ? "now" : "" },
    el("div", {}, step.text, step.small ? el("small", {}, step.small) : "", extra || "", said),
    el("span", { class: "m-btns" }, ...btns));
}

// items to check in the Scenario tab when blocking fails. Same pairs as the seat card meaning (dt·impact·none)
const LOOK = { dt: "Mismatch verdict", impact: "Impact verdict" };

function pathRow(p, state, handlers) {
  const [word, tone] = p.last ? pathWord(p.last.outcome) : ["No result", "off"];
  const look = LOOK[p.touches];
  const act = p.cmd ? button("Try", p.cmd, state.open, handlers) : el("span", { class: "m-nocmd" }, NO_CMD);
  // the parenthetical note at the end of the impact sentence goes into title, not onto the row
  const [impact, note] = splitNote(p.impact);
  return el("div", { class: "m-path", title: `Policy flow ${p.flow}` }, act,
    el("div", {}, p.name, look ? el("span", { class: "m-look", title: "What to check in the Scenarios tab if blocking fails" }, look) : "",
      el("small", { ...(note ? { title: note } : {}) }, `If blocking fails: ${impact}`)),
    el("span", { class: `m-v ${tone}` }, tr(word)));
}

// ------------------------------------------------------------------ this seat's stage in the V-model
// stages are the stages in explain.yaml; their mapping to V-model boxes is STAGE_BOX in vmodel.js
const stageShort = (name) => String(name || "").replace(/\(.*\)$/, "").trim();

// seats that hold check point values. A's rows (point) are the DBs where the value is recorded (same as SPECS in ivv/ledger.py),
// B is the operations DB holding the approved mission profile and flight dynamics, which reads the settings before the pass
const DT_ROWS = { "dev-db": ["approval", "build"], "test-db": ["ait"], "ops-db": ["ops"] };
const OT_SEATS = ["ops-db", "jn-fds"];
const LETTER = { dt: "A", ot: "B" };

// check points for which this seat holds a value: ["dt"], ["ot"], ["dt", "ot"], []
export function seatPoints(node) {
  return [...(DT_ROWS[node] ? ["dt"] : []), ...(OT_SEATS.includes(node) ? ["ot"] : [])];
}

// stages this seat belongs to: stages of the normal operation connections starting or ending at this seat (stage of flows in explain.yaml)
export function seatStages(node, flows) {
  const out = new Set();
  for (const f of flows || []) {
    if (f.expect !== "allow" || (f.src !== node && f.dst !== node)) continue;
    const why = flowWhy(f.id);
    if (why && why.stage) out.add(why.stage);
  }
  return out;
}

// V-model (this seat's stages coloured) and one line below it. Check point markers take the current mismatch verdict colour; points for which this seat holds a value are filled
function stageBlock(view, state, handlers) {
  const mm = state.mismatch || {};
  const label = (key) => (mm[key] || {}).label || "Not checked";
  const byKey = new Map(stages().map((x) => [x.key, x]));
  const mine = [...view.stages].filter((k) => byKey.has(k) && STAGE_BOX[k]);
  const held = seatPoints(view.node);
  // boxes to colour: this seat's stages and the boxes holding the check point values this seat holds
  const lit = new Set([...mine.map((k) => STAGE_BOX[k]), ...(DT_ROWS[view.node] || []).map((pt) => POINT_BOX[pt]), ...(held.includes("ot") ? ["mval"] : [])]);
  const here = V_BOXES.filter((b) => lit.has(b.key)).map((b) => {
    const names = mine.filter((k) => STAGE_BOX[k] === b.key).map((k) => stageShort(byKey.get(k).name));
    return names.length ? `${b.name} (${names.join(" · ")})` : b.name;
  });
  const tail = held.length ? ` Holds the values of check point${held.length > 1 ? "s" : ""} ${held.map((k) => LETTER[k]).join(" · ")}.` : "";
  return el("div", { class: "seat-v" },
    vmodel({ compact: true, lit, mine: held, tone: { dt: BADGE[label("dt")] || "off", ot: BADGE[label("ot")] || "off" },
      tip: { dt: `${CHECKPOINT.dt.title}: ${tr(label("dt"))}`, ot: `${CHECKPOINT.ot.title}: ${tr(label("ot"))}` },
      onPoint: (key) => handlers.openCheck(key), label: "Stages of this seat in the V-model" }),
    el("p", { class: "seat-stage" }, here.length ? `Stages: ${here.join(", ")}.${tail}` : "In no stage, because it has no normal operations connection."));
}

// the list of paths to block is reference material, so it is folded (decided 2026-12-04). If any path failed to be blocked, the count is shown even when folded.
// the unfolded state is remembered per seat (kept when cards are redrawn after results change)
const pathsOpen = {};

function pathFold(node, seat, state, handlers) {
  const paths = seat.paths;
  const failed = paths.filter((p) => p.last && pathWord(p.last.outcome)[0] === "Block failed").length;
  const fold = el("details", { class: "seat-fold", ...(pathsOpen[node] ? { open: "" } : {}) },
    el("summary", {}, el("span", {}, `Paths to block: ${paths.length} (reference)`),
      failed ? el("span", { class: "m-v bad" }, `Block failed: ${failed}`) : ""),
    seat.paths_note ? el("p", { class: "m-note" }, seat.paths_note) : "",
    el("div", { class: "m-paths" }, ...paths.map((p) => pathRow(p, state, handlers))),
    el("div", {}, wikiLink("Controls and limits page", () => handlers.openWiki("Controls-and-Limits"))));
  fold.ontoggle = () => { pathsOpen[node] = fold.open; };
  return fold;
}

// ------------------------------------------------------------------ seat card (above the shell)
// view: { node, label, where, ip, status: {word, cls, raw} | null, sys: {what, does} | null, stages: Set, seat: server's seat content | null }
// state: { open, step, canRead, reading, readNote, ivv, mismatch, pages, db }
// handlers: { type(cmd), readSettings(), openWiki(page), openImpact(page), openJudge(), openCheck(key), openSeat(node), openDb() }
function head(view) {
  const seat = view.seat, sys = view.sys || {};
  const role = seat ? [seat.role, seat.note].filter(Boolean).join(" · ") : "";
  return el("header", { class: "seat-head" },
    el("div", { class: "seat-name" },
      role ? el("span", { class: "seat-role" }, role) : "",
      el("b", { title: [sys.what, view.node].filter(Boolean).join(" · ") }, view.label),
      view.status ? el("span", { class: `state ${view.status.cls}`, title: view.status.raw }, view.status.word) : ""),
    el("div", { class: "seat-where" }, view.where, view.ip ? el("span", { class: "mono" }, view.ip) : ""),
    el("p", { class: "seat-does" }, seat && seat.lede ? seat.lede : sentence(sys.does || sys.what || "")));
}

export function renderSeat(view, state, handlers) {
  const seat = view.seat || {};
  const kids = [head(view), stageBlock(view, state, handlers)];
  if ((seat.steps || []).length) kids.push(el("ol", { class: "m-steps" }, ...seat.steps.map((s, i) => stepItem(s, i, state, handlers))));
  if ((seat.paths || []).length) kids.push(pathFold(view.node, seat, state, handlers));
  if (seat.can_see) kids.push(el("div", { class: "m-can" }, seat.can_see));
  return kids;
}

// ------------------------------------------------------------------ seat evidence (below the shell)
const wikiLink = (text, onclick, cls = "") => el("button", { class: `link m-link ${cls}`.trim(), type: "button", onclick }, text);

// check point section: the same sentences (risk · comparison) as the Scenario tab's check point card, showing only the rows of values this seat holds
function pointBlock(key, view, state, handlers, last) {
  const box = (state.mismatch || {})[key];
  if (!box) return null;
  const cp = CHECKPOINT[key];
  const table = key === "dt" ? dtTable(box, DT_ROWS[view.node]) : otTable(box);
  const read = key === "ot" && state.canRead && handlers.readSettings
    ? el("button", { class: "small", type: "button", ...(state.reading ? { disabled: "" } : {}), onclick: () => handlers.readSettings() }, "Read settings") : "";
  // scenarios this check point identifies (the 'check point' row of the impact-by-scenario page). Scenarios performed at this seat are in the section below, so they are left out
  const letter = LETTER[key];
  const found = (state.pages || []).filter((p) => p.point === letter && (OPS_SCENARIOS[p.name] || {}).seat !== view.node);
  return el("section", { class: "seat-sec seat-point" },
    el("h5", {}, cp.title, badge(box.label)),
    el("dl", { class: "m-rce" },
      el("dt", {}, "Risk"), el("dd", {}, cp.risk),
      el("dt", {}, "Comparison"), el("dd", {}, cp.check, table, !table && box.note ? el("p", { class: "m-note" }, sentence(box.note)) : "",
        read, state.readNote && key === "ot" ? el("small", { class: "m-readnote", role: "status" }, state.readNote) : ""),
      ...(found.length ? [el("dt", { title: "Scenarios that this check point identifies" }, "Scenarios"), el("dd", { class: "seat-found" },
        ...found.map((p) => wikiLink(p.title, () => handlers.openImpact(p.name))))] : [])),
    // the link to another tab is placed only once, in the last check point section
    last ? el("div", {}, wikiLink("View all comparisons in the Scenarios tab", () => handlers.openJudge())) : "");
}

// scenarios performed at this seat (operational path): tactic · title (walkthrough page) · impact
function scenarioRow(p, handlers) {
  return el("li", {},
    el("span", { class: "seat-tac" }, tr(p.group || "")),
    wikiLink(p.title, () => handlers.openWiki(p.name), "seat-scn"),
    wikiLink("Impact assessment", () => handlers.openImpact(p.name)));
}

const FSW_SEAT = "jn-nos3";   // seat that connects the NOS3 satellite flight software to the network model: target of the flight software scenarios (scenarios 1 · 2)
const ATTACKER = "atk-it";    // attacker seat: carries scenarios 1 · 2 (flow, verdict and measured record per scenario) and the wiki's attack scenario index

// measured record of the impact indicator for the flight software scenarios (attack flow per scenario in the Scenario tab)
function flightScenarios(handlers) {
  return [el("h5", {}, "Flight software scenarios", el("span", { class: "seat-src" }, "Measured record")),
    el("p", { class: "m-note" }, "The target is the NOS3 flight software that this seat connects. It is the record of NOS3 tests run apart from the network model, not an observation of this run."),
    ...SCENARIOS.map((x) => el("div", { class: "seat-chain" },
      el("div", { class: "seat-chain-t" }, wikiLink(x.title, () => handlers.openWiki(x.page)),
        el("span", {}, x.scenario ? `${x.scenario} · ${x.dimension}` : x.dimension)), impactMeter(x))),
    el("div", {}, wikiLink("View the flow in the Scenarios tab", () => handlers.openJudge()))];
}

// attacker seat: carries scenarios 1 · 2 starting from this seat's compromise assumption (DT&E compromise), one scenario at a time.
// the chosen scenario's attack flow chart (the same chart as the Scenario tab: actions and conditions in tactic lanes, DT&E · OT&E check boxes and verdicts) and the impact indicator's measured record.
// the scenario choice is shared with the Scenario tab. Text comes from the builder files and measured records (this screen writes no new attack description)
function attackerScenarios(handlers) {
  const flows = handlers.flows ? handlers.flows() : [];
  if (!flows.length) return [];
  const id = handlers.pickedFlow(), flow = flows.find((f) => f.id === id) || flows[0];
  const rec = handlers.scenarioRecord(flow.id);
  return [el("h5", {}, "Scenarios 1 · 2", el("span", { class: "seat-src" }, "Attack flow · measured record")),
    el("div", { class: "m-seg seat-scn-pick", role: "group", "aria-label": "Select scenario" }, ...flows.map((f) => el("button", { type: "button",
      class: f.id === flow.id ? "on" : "", "aria-pressed": String(f.id === flow.id), onclick: () => handlers.pickScenario(f.id) }, f.name))),
    handlers.flowChart(flow.id) || "",
    rec && rec.conditions ? impactMeter(rec) : "",
    el("p", { class: "m-note" }, "The measured record is from NOS3 tests run apart from the network model, not an observation of this run."),
    el("div", { class: "seat-links" }, wikiLink("View in the Scenarios tab", () => handlers.openJudge()))];
}

// the wiki's attack scenario index: scenario pages per tactic. Pages in the attack flows of scenarios 1 · 2 are marked with a dot, check points with text
function tacticIndex(state, handlers) {
  const pages = state.pages || [], inFlow = state.flowPages || new Set();
  const rows = (state.tactics || []).map((t) => [t, pages.filter((p) => tr(p.group) === tr(t))]).filter(([, list]) => list.length);
  if (!rows.length) return [];
  return [el("h5", {}, "Attack scenarios", el("span", { class: "seat-src" }, "Wiki pages")),
    el("dl", { class: "seat-tactics" }, ...rows.flatMap(([t, list]) => [el("dt", {}, tr(t)), el("dd", {}, ...list.map((p) => {
      const seat = (OPS_SCENARIOS[p.name] || {}).seat;
      return el("span", { class: "seat-page" },
        inFlow.has(p.name) ? el("i", { class: "seat-inflow", title: "Action in the attack flows of scenarios 1 · 2" }) : "",
        wikiLink(p.title, () => handlers.openWiki(p.name)),
        p.point ? el("span", { class: "seat-pt", title: `Identified at check point ${p.point}` }, p.point) : "",
        seat && handlers.openSeat ? el("button", { class: "small quiet seat-go", type: "button", title: "Opens where this scenario is performed (its seat in the Shell tab)",
          onclick: () => handlers.openSeat(seat) }, handlers.name ? handlers.name(seat) : "Seat") : "");
    }))])),
    el("div", { class: "seat-links" }, wikiLink("Scenario index", () => handlers.openWiki("Attack-Scenarios")),
      wikiLink("Attack flow by scenario", () => handlers.openJudge()))];
}

function scenarioBlock(view, state, handlers) {
  const pages = state.pages || [];
  const here = pages.filter((p) => (OPS_SCENARIOS[p.name] || {}).seat === view.node);
  const kids = [
    ...(here.length ? [el("h5", {}, "Scenarios performed at this seat"), el("ul", { class: "seat-scens" }, ...here.map((p) => scenarioRow(p, handlers)))] : []),
    ...(view.node === FSW_SEAT ? flightScenarios(handlers) : []),
    ...(view.node === ATTACKER ? [...attackerScenarios(handlers), ...tacticIndex(state, handlers)] : []),
  ];
  return kids.length ? el("section", { class: "seat-sec seat-scen" }, ...kids) : null;
}

// ------------------------------------------------------------------ compromise assumption card
// a: one entry of COMPROMISES in scenarios.js. state: { seats: [{id, label}], current, pages, flowPages, mismatch, denied }
// handlers: { openWiki(page), openSeat(node), openCheck(key), openJudge(), openPolicy(), name(node) }
function pageLink(p, state, handlers) {
  const seat = (OPS_SCENARIOS[p.name] || {}).seat;
  return el("span", { class: "seat-page" },
    state.flowPages.has(p.name) ? el("i", { class: "seat-inflow", title: "Action in the attack flows of scenarios 1 · 2" }) : "",
    wikiLink(p.title, () => handlers.openWiki(p.name)),
    seat ? el("button", { class: "small quiet seat-go", type: "button", title: "Opens where this scenario is performed (its seat in the Shell tab)",
      onclick: () => handlers.openSeat(seat) }, handlers.name(seat)) : "");
}

export function renderAssume(a, state, handlers) {
  const mm = state.mismatch || {};
  const pages = a.pages.map((name) => (state.pages || []).find((p) => p.name === name)).filter(Boolean);
  const checks = a.points.map((key) => {
    const label = (mm[key] || {}).label || "Not checked";
    return el("button", { class: "af-check", type: "button", onclick: () => handlers.openCheck(key) },
      el("span", { class: `vm-pin still ${BADGE[label] || "off"}` }, el("i", {}, LETTER[key])),
      el("span", {}, CHECKPOINT[key].title.replace(/^[AB] · /, "")), el("span", { class: `m-v ${BADGE[label] || "off"}` }, tr(label)));
  });
  return [
    el("header", { class: "assume-head" }, el("span", { class: "seat-role" }, "Compromise assumption"), el("b", {}, a.name), el("span", { class: "assume-where" }, a.where)),
    el("dl", { class: "m-rce" },
      el("dt", {}, "Premise"), el("dd", {}, a.premise),
      el("dt", {}, "Goal"), el("dd", {}, a.goal),
      el("dt", {}, "Seats"), el("dd", { class: "assume-seats" }, ...state.seats.map((s) => el("button", {
        class: `small${s.id === state.current ? " on" : " quiet"}`, type: "button", "aria-pressed": String(s.id === state.current),
        onclick: () => handlers.openSeat(s.id) }, s.label))),
      el("dt", {}, "Scenarios"), el("dd", { class: "seat-found" }, ...(pages.length ? pages.map((p) => pageLink(p, state, handlers))
        : [el("span", { class: "m-quiet" }, "No scenario pages for this assumption.")])),
      el("dt", {}, "Identification"), el("dd", { class: "af-checks" }, ...checks,
        a.impact ? el("button", { class: "af-check", type: "button", onclick: () => handlers.openJudge() }, "Mission impact assessment (OT&E)") : "")),
    state.denied ? el("p", { class: "assume-ref" }, `Paths to block that start from this area: ${state.denied}, blocked by the network policy (reference). `,
      wikiLink("Network policy table", () => handlers.openPolicy())) : "",
  ];
}

// below the shell: check points, scenarios. Empty array if there is nothing to show
export function renderMore(view, state, handlers) {
  const keys = seatPoints(view.node);
  return [...keys.map((key, i) => pointBlock(key, view, state, handlers, i === keys.length - 1)), dbBlock(state.db, handlers),
    scenarioBlock(view, state, handlers)].filter(Boolean);
}

// DB seat: this DB's tables and row counts (that DB's card from /api/db). If it could not be read, the reason is shown.
// only the first phrase of the table description is shown; the full text goes into the tooltip
function dbBlock(db, handlers) {
  if (!db) return null;
  const rows = (db.tables || []).map((t) => el("li", {},
    el("code", {}, t.name), el("span", { class: "seat-db-what", title: t.comment || "" }, String(t.comment || "").split(/[:.(]/)[0].trim()),
    el("span", { class: "num" }, `${fmtCount(t.rows)} rows`)));
  return el("section", { class: "seat-sec seat-db" },
    el("h5", {}, "DB records"),
    db.ok === false ? el("p", { class: "m-note" }, sentence(`Could not read the DB (${db.error || "no response"})`)) : el("ul", { class: "seat-dbs" }, ...rows),
    handlers.openDb ? el("div", {}, wikiLink("View in the Data tab", () => handlers.openDb())) : "");
}

const APP_SEP = " · ";   // character separating the transport layer summary from the application content in the packet content column (console/server.py packet_info)

// ------------------------------------------------------------------ packets sent and received
// traffic: response of /api/node/{node} (peers, sent, recv). recent: recent packets with this seat as source or destination (oldest first).
// handlers: { name(id), proto(key), showPackets() }
export function renderFeed(view, traffic, recent, handlers) {
  const peers = ((traffic && traffic.peers) || []).slice(0, 3);
  const most = Math.max(1, ...peers.map((x) => x.sent + x.recv));
  const peerRows = peers.map((x) => el("li", {},
    el("span", { class: "peer-name", title: x.node }, handlers.name(x.node)),
    el("span", { class: "peer-bar" },
      el("i", { class: "sent", style: `width:${(100 * x.sent) / most}%` }),
      el("i", { class: "recv", style: `width:${(100 * x.recv) / most}%` })),
    el("span", { class: "num muted" }, `sent ${fmtCount(x.sent)} · received ${fmtCount(x.recv)}`)));
  // shows packets with parsed application content ("port … · content") and drop records. Transport layer rows are shown only when there are no such packets
  const told = recent.filter((p) => p.info.includes(APP_SEP) || p.proto === "drop" || p.proto === "icmp");
  // consecutive packets with the same content exchanged with the same peer are merged into one row with a count (so telemetry frames do not cover the list)
  const groups = [];
  for (const p of told.length ? told : recent) {
    const g = groups[groups.length - 1];
    if (g && g.p.src === p.src && g.p.dst === p.dst && g.p.proto === p.proto && g.p.info === p.info) { g.n++; g.p = p; }
    else groups.push({ p, n: 1 });
  }
  const rows = groups.slice(-4).reverse().map(({ p, n }) => {
    const out = p.src === view.node;
    return el("li", { class: p.proto === "drop" ? "drop" : "" },
      el("span", { class: "feed-dir", title: out ? "Sent" : "Received" }, out ? "→" : "←"),
      el("span", { class: "feed-peer", title: out ? p.dst || "" : p.src || "" }, handlers.name(out ? p.dst : p.src)),
      el("span", { class: `badge ${p.proto}` }, handlers.proto(p.proto)),
      el("span", { class: "feed-info", title: p.info }, p.info.includes(APP_SEP) ? p.info.slice(p.info.indexOf(APP_SEP) + APP_SEP.length) : p.info),
      el("span", { class: "feed-t" }, `${n > 1 ? `×${fmtCount(n)} · ` : ""}${p.t.toFixed(1)} s`));
  });
  const empty = !peerRows.length && !rows.length;
  return [
    el("h5", {}, "Packets sent and received"),
    empty ? el("p", { class: "muted conns-empty" }, "No packets captured.") : "",
    peerRows.length ? el("ul", { class: "peers" }, ...peerRows) : "",
    rows.length ? el("ol", { class: "feed" }, ...rows) : "",
    !empty ? el("div", {}, wikiLink("View in the Packets tab", () => handlers.showPackets())) : "",
  ].filter(Boolean);
}

const stage = (text, no = false) => el("span", { class: `st ${no ? "no" : ""}` }, text);
const chain = (...parts) => el("div", { class: "m-chain" }, ...parts.flatMap((p, i) => (i ? ["→", p] : [p])));

// whether the operator's last command is in the schedule: the start time of the newest connection is within 2 s of the latest 'ground send' of the judgment test
// (both in pcap simulation seconds). Otherwise that connection card is shown. With no connection at all, the latest sent chain; without that, 'no command sent'.
const SCHEDULED_WITHIN_S = 2;

// badge: for a comparison test the impact verdict (same colour as the Scenario tab), for a baseline test whether it can serve as a baseline instead of a verdict (waiting before the verdict deadline)
function verdictBadge(ivv, i, v) {
  if (!v) return "";
  const usable = Array.isArray(ivv.baseline_usable) ? ivv.baseline_usable : null;
  if (usable && v.label !== "Waiting") {
    return el("span", { class: `m-v ${usable[i] ? "ok" : "off"}` }, usable[i] ? "Baseline usable" : "Baseline not usable");
  }
  return el("span", { class: `m-v ${BADGE[v.label] || "off"}` }, tr(v.label));
}

function chainCard(ivv, i, handlers) {
  const c = ivv.chains[i], v = ((ivv.verdicts || {}).commands || [])[i];
  const tx = fmtSimTime(c.sent, ivv.clock0), rx = c.report ? fmtSimTime(c.report.t, ivv.clock0) : null;
  const tail = commandToken(c.command);
  const word = reportWord(c, v), ok = c.report && c.report.kind === "ok";
  return [
    el("div", { class: "t" }, el("b", {}, `Just now: command #${c.index} ${tail}`), verdictBadge(ivv, i, v)),
    chain(stage(`Ground send ${tx || "pending"}`, !tx), stage(ok ? `Satellite report: ${c.report.text || "received"}` : `Satellite report: ${word}`, !ok),
      stage(`Ground receive ${rx || "pending"}`, !rx)),
    el("div", {}, el("button", { class: "link m-link", onclick: () => handlers.openJudge(c.index) }, "View this command in the Scenarios tab")),
  ];
}

function operatorLast(conns, ivv, handlers) {
  const chains = ivv && ivv.active ? ivv.chains || [] : [];
  let latest = -1;   // latest sent chain
  chains.forEach((c, i) => {
    if (c.sent != null && (latest < 0 || c.sent > chains[latest].sent)) latest = i;
  });
  const newest = (conns || []).reduce((a, b) => (!a || b.last_t > a.last_t ? b : a), null);
  if (!newest) return latest >= 0 ? chainCard(ivv, latest, handlers) : [el("div", { class: "m-can" }, "No command sent")];
  if (latest >= 0 && Math.abs(newest.first_t - chains[latest].sent) <= SCHEDULED_WITHIN_S) return chainCard(ivv, latest, handlers);
  return [el("ol", { class: "conns" }, handlers.connCard(newest))];
}

const clock = (ageS) => {
  const d = new Date(Date.now() - ageS * 1000);
  return `${pad2(d.getHours())}:${pad2(d.getMinutes())}:${pad2(d.getSeconds())}`;
};

function attackerLast(seat, conns, handlers) {
  const byFlow = new Map((seat.paths || []).map((p) => [p.flow, p]));
  const hits = (conns || []).filter((c) => c.fields && byFlow.has(c.fields.flow_id));
  if (!hits.length) return null;
  const c = hits.reduce((a, b) => (b.age_s < a.age_s ? b : a));
  const f = c.fields, p = byFlow.get(f.flow_id), [word, tone] = pathWord(f.outcome);
  // the name is shown on screen; the container name shows on hover
  const sent = el("span", { class: "st", title: seat.node }, `${handlers.label || seat.node} sent ${clock(c.age_s)}`);
  let flow;
  if (f.outcome === "Blocked") flow = chain(sent, stage(f.where ? `${f.where} (block record)` : "Block record (location unknown)"), stage(`Not delivered to ${p.name}`, true));
  else if (f.outcome === "Pass") flow = chain(sent, stage(f.where ? `Passed ${f.where}` : "Passed (location unknown)"), stage(`Delivered to ${p.name}`));
  else flow = chain(sent, stage("Not checked", true));
  const meaning = seat.meaning[p.touches] || {};
  const line = meaning[word] ?? meaning[tr(word)];   // keys of the server sentences are result words (Blocked · Block failed). Translated keys are looked up too
  const why = f.outcome === "Not checked" ? `Evidence: ${tr(f.evidence || "Not checked")}` : line;
  return [
    el("div", { class: "t", title: `Policy flow ${p.flow}` }, el("b", {}, `Just now: ${p.name}`), el("span", { class: `m-v ${tone}` }, tr(word))),
    flow,
    el("div", {}, why || "", f.outcome === "Blocked"
      ? el("button", { class: "link m-link", onclick: () => handlers.showDrops(c.dst || "") }, " Raw block record") : ""),
  ];
}

// returns: array of nodes to fill the card. null if there is nothing to show (the card is hidden)
// handlers: { openJudge(i), showDrops(dst), connCard(c) }
export function renderLast(seat, conns, ivv, handlers) {
  if (!seat) return null;
  if (seat.paths && seat.paths.length) return attackerLast(seat, conns, handlers);
  return operatorLast(conns, ivv, handlers);
}
