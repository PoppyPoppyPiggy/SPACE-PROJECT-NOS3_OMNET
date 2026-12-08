// SOS control console front end. Server: console/server.py

import { $, el, svg, api, withToken, wsUrl, TOKEN, pad2, splitNote, fmtCount, fmtBytes, loadPref, savePref, setText, copyButton } from "./dom.js";
import { createGraph } from "./graph.js";
import { setExplain, systemOf, levelOf, systemCard, glossaryList, viewBadge, flowWhy, principle, stages, stepOf,
  spartaOfFlow, spartaChip, spartaSource } from "./explain.js";
import { renderSat } from "./sat.js";
import { renderNos3Tab, rememberNos3 } from "./nos3tab.js";
import { loadData, openDb, setDataNodes, setDataCtx } from "./datatab.js";
import { renderJudge, sentence, setJudgeFocus } from "./judge.js";
import { SCENARIOS, OPS_SCENARIOS, SCENARIO_INDEX, COMPROMISES, scenarioUrl } from "./scenarios.js";
import { impactPlot, impactRead } from "./impact.js";
import { showAttackFlow, markFlowChecks, setFlowCtx, flowPages, flowPagesNow, flowList, pickedFlow, pickFlow, flowChart } from "./attackflow.js";
import { renderSeat, renderLast, renderMore, renderFeed, renderAssume, seatClass, seatStages } from "./seat.js";
import { initWiki, openWiki, openImpact, setWikiCtx, refreshWikiObs, leaveWiki, wikiPages, wikiTactics } from "./wiki.js";
import { tr } from "./i18n.js";

// protocol colours used to tint links and move dots. Values are the --p-* tokens in app.css and are read again when the theme changes
const PROTO_TOKEN = { http: "http", pg: "pg", ccsds: "ot", modbus: "ot", acu: "ot", nos3: "nos3", drop: "drop" };
let protoColors = {};

function protoColor(proto) {
  const key = PROTO_TOKEN[proto] || "other";
  if (!protoColors[key]) protoColors[key] = getComputedStyle(document.documentElement).getPropertyValue(`--p-${key}`).trim() || "#8a99ab";
  return protoColors[key];
}

const PROTO_LABEL = {
  http: "HTTP", pg: "PostgreSQL", ccsds: "CCSDS", modbus: "Modbus", acu: "ACU", tcp: "TCP", icmp: "ICMP",
  arp: "ARP", drop: "Drop", other: "IP", nos3: "NOS3", udp: "UDP",
};

const MAX_PACKETS = 4000;   // number of packets the browser keeps
const PACKET_TRIM = 500;    // when it overflows, drop this many, oldest first
const MAX_ROWS = 500;       // number of rows drawn in the packet table

let MODEL = null;      // /api/model
const NODES = {};      // node ID → node
let packets = [];
let paused = false;
let selectedPkt = null;
const flowResults = {};   // flow ID → last result
// the screen uses the SoT's Korean name (label); the ID stays in tooltips and the shell prompt
const L = (id) => (id && NODES[id] && NODES[id].label) || id || "?";
// policy flow the packet belongs to (looked up with the return marker ↩ removed). The code goes only in title, not in visible text
const flowOfPacket = (p) => (p.flow ? MODEL.flows.find((f) => f.id === p.flow.replace("↩", "")) || null : null);
const flowKindWord = (f) => (f.expect === "deny" ? "path to block" : "normal operations connection");
const ZONE = (z) => (MODEL && MODEL.zones && MODEL.zones[z]) || z || "";
const SITE = (k) => (MODEL.pcaps[k] || L(k));
const isEndHost = (n) => n.role === "host" || n.role === "server";

// ------------------------------------------------------------------ events (control alarm list)
const EVENTS = [];
const EV_MAX = 60, EV_SHOW = 8;
let evTotal = 0;
const dropBurst = new Map();   // firewall → {n, last, text, item}: drops within 5 s are grouped into one row

function pushEvent(level, text, key) {
  const now = new Date();
  const item = { level, text, at: `${pad2(now.getHours())}:${pad2(now.getMinutes())}:${pad2(now.getSeconds())}`, key };
  EVENTS.unshift(item);
  if (EVENTS.length > EV_MAX) EVENTS.pop();
  evTotal++;
  renderEvents();
  return item;
}

function renderEvents() {
  $("#ev-count").textContent = fmtCount(evTotal);
  $("#ev-list").replaceChildren(...EVENTS.slice(0, EV_SHOW).map((e) => el("li", { class: `ev ${e.level}` },
    el("span", { class: "ev-at" }, e.at), el("span", { class: "ev-text" }, e.text))));
  // "just now" header: one line of the latest event (visible even when the number strip is folded)
  const now = EVENTS[0], nowText = $("#now-text");
  if (now && nowText) {
    nowText.textContent = now.text;
    $("#status-now").dataset.level = now.level || "";
  }
}

// fold/unfold the control status board. The three-line (hamburger) button and the event row fold and unfold together. Unfolded by default; the choice is kept in localStorage.
// when folded, only a state lamp and word per tile remain to the right of the event row (setTile updates the summary cell together with the tile)
function setupStatusStrip() {
  const btn = $("#status-now"), menu = $("#board-menu"), kpis = $("#kpis"), mini = $("#board-mini");
  if (!btn || !kpis) return;
  if (mini) {
    mini.replaceChildren(...[...kpis.querySelectorAll(".pv")].map((tile) => el("span", {
      class: `mini-chip${tile.classList.contains("hidden") ? " hidden" : ""}`, "data-for": tile.id, "data-state": tile.dataset.state || "off" },
    el("i", { "aria-hidden": "true" }), tile.querySelector(".pv-label").textContent, el("b", {}, tile.querySelector(".pv-val").textContent))));
  }
  let open = true;
  try { open = localStorage.getItem("postureOpen") !== "0"; } catch (_) { /* private window etc.: leave it unfolded */ }
  const apply = () => {
    kpis.classList.toggle("collapsed", !open);
    $("#status-strip").classList.toggle("folded", !open);
    for (const b of [btn, menu]) if (b) b.setAttribute("aria-expanded", String(open));
    if (menu) menu.setAttribute("aria-label", open ? "Collapse status board" : "Expand status board");
  };
  apply();
  const toggle = () => {
    open = !open;
    apply();
    try { localStorage.setItem("postureOpen", open ? "1" : "0"); } catch (_) { /* the screen works even if it cannot be saved */ }
  };
  btn.onclick = toggle;
  if (menu) menu.onclick = toggle;
}

function noteDrop(p) {
  const fw = (p.sites || [])[0] || "?";
  const now = Date.now();
  const b = dropBurst.get(fw);
  const what = `${L(p.src)} → ${L(p.dst)}`;
  if (isFirewall(fw)) {
    const d = new Date(now);
    LAST_DROP = { at: `${pad2(d.getHours())}:${pad2(d.getMinutes())}:${pad2(d.getSeconds())}`, fw: L(fw), what };
  }
  if (b && now - b.last < 5000) {
    b.n++;
    b.last = now;
    b.item.text = `${L(fw)} blocked ${b.n} · last ${what}`;
    renderEvents();
    return;
  }
  dropBurst.set(fw, { n: 1, last: now, item: pushEvent("bad", `${L(fw)} blocked · ${what}`) });
}

// ------------------------------------------------------------------ network graph
let GRAPH = null;   // graph drawn by graph.js (created after /api/model is received)

function openShellTab(node) {
  openShell(node);
  tab("shells");
}

function showNodePackets(node) {
  $("#f-node").value = node;
  renderPackets();
  tab("packets");
}

// ------------------------------------------------------------------ packets
// kind filter: maps protocols to the groups chosen on screen. Counts are taken within the packets the browser keeps
// idle frames: TM frames without telemetry. They are most of the frames the ground station receives and keep appearing on the satellite side even without a pass,
// so they would cover the list and are hidden by default (shown when turned on)
const KINDS = [
  ["http", "HTTP"], ["pg", "PostgreSQL"], ["ot", "OT equipment"], ["nos3", "NOS3"], ["idle", "NOS3 idle frames"],
  ["drop", "Firewall drops"], ["tcp", "Other TCP"], ["ip", "Other UDP/IP"], ["icmp", "ICMP"], ["arp", "ARP"],
];
const DEFAULT_KINDS = KINDS.map(([k]) => k).filter((k) => k !== "arp" && k !== "idle");
const kindOn = new Set(DEFAULT_KINDS);
let pausedNew = 0;   // number of packets received since pausing

function filterKey(proto) {
  if (proto === "ccsds" || proto === "modbus" || proto === "acu") return "ot";
  if (proto === "udp" || proto === "other") return "ip";
  return proto;
}

const kindOf = (p) => (p.idle ? "idle" : filterKey(p.proto));

function renderKinds() {
  const counts = {};
  for (const p of packets) counts[kindOf(p)] = (counts[kindOf(p)] || 0) + 1;
  $("#f-kinds").replaceChildren(...KINDS.map(([key, label]) => el("button", {
    class: `kind${kindOn.has(key) ? " on" : ""}`, "aria-pressed": String(kindOn.has(key)),
    onclick: () => {
      if (kindOn.has(key)) kindOn.delete(key);
      else kindOn.add(key);
      renderKinds();
      renderPackets();
    },
  }, label, el("span", { class: "n" }, fmtCount(counts[key] || 0)))));
  if (kindOn.size < DEFAULT_KINDS.length) {
    $("#f-kinds").append(el("button", { class: "kind reset", onclick: () => {
      DEFAULT_KINDS.forEach((k) => kindOn.add(k));
      renderKinds();
      renderPackets();
    } }, "Reset"));
  }
}

// show only blocked packets. If text is given, filter further by that firewall name
function showDrops(text = "") {
  kindOn.clear();
  kindOn.add("drop");
  $("#f-site").value = "";
  $("#f-node").value = "";
  $("#f-text").value = text;
  renderKinds();
  renderPackets();
  tab("packets");
}

// packets received per second (last 60 s). The small chart in the header shows whether the network is alive
const RATE = new Array(60).fill(0);
let rateNow = 0;
let RATE_TEXT = "0/s";

function tickRate() {
  RATE.push(rateNow);
  RATE.shift();
  RATE_TEXT = `${fmtCount(rateNow)}/s`;
  rateNow = 0;
  renderNetTile();
  const max = Math.max(4, ...RATE);
  const pts = RATE.map((v, i) => `${i},${(22 - (19 * v) / max).toFixed(1)}`).join(" ");
  $("#spark").replaceChildren(svg("polygon", { class: "area", points: `0,24 ${pts} 59,24` }), svg("polyline", { points: pts }));
}

let pktFlow = null;   // filter carried over from the NOS3 segment {flow, site, title}. Kept separate from the search box

function renderPktFlow() {
  const box = $("#f-pktflow");
  box.hidden = !pktFlow;
  box.replaceChildren(...(pktFlow ? [
    el("span", { class: "chip", title: `Policy flow ${pktFlow.flow} · ${MODEL.pcaps[pktFlow.site] || pktFlow.site}` }, `This stage only: ${pktFlow.title}`),
    el("button", { class: "small", onclick: () => { pktFlow = null; renderPktFlow(); renderPackets(); } }, "Clear")] : []));
}

function matches(p) {
  if (pktFlow && !((p.flow || "").replace("↩", "") === pktFlow.flow && p.sites.includes(pktFlow.site))) return false;
  const site = $("#f-site").value, node = $("#f-node").value, text = $("#f-text").value.trim().toLowerCase();
  if (!kindOn.has(kindOf(p))) return false;
  if (site && !p.sites.includes(site)) return false;
  if (node && p.src !== node && p.dst !== node) return false;
  if (text && !`${p.flow || ""} ${p.info} ${p.src} ${p.dst} ${L(p.src)} ${L(p.dst)}`.toLowerCase().includes(text)) {
    return false;
  }
  return true;
}

// two-line row: source → destination and flow ID on top, content below. Content is not cut off even in a narrow panel
function packetRow(p) {
  const pf = flowOfPacket(p);
  const tr = el("tr", { "data-id": p.id, onclick: () => showPacket(p.id), class: p.proto === "drop" ? "drop" : "",
    onmouseenter: () => GRAPH && GRAPH.showPath(p.src, p.dst, p.proto === "drop" ? "bad" : "idle", p.path),
    onmouseleave: () => GRAPH && GRAPH.clearPath() },
    el("td", { class: "t", title: `#${p.id}` }, p.t.toFixed(3)),
    el("td", { class: "main" },
      el("div", { class: "route", title: `${p.src || "?"} → ${p.dst || "?"}${p.flow ? ` · policy flow ${p.flow.replace("↩", "")}` : ""}` },
        `${L(p.src)} → ${L(p.dst)}`, pf && pf.expect === "deny" ? el("span", { class: "denytag" }, "Path to block") : ""),
      el("div", { class: "info", title: p.info }, p.info)),
    el("td", {}, el("span", { class: `badge ${p.proto}` }, PROTO_LABEL[p.proto] || p.proto)),
    el("td", { class: "site", title: p.sites.join(", ") }, p.sites.map(SITE).join(", ")));
  if (p.id === selectedPkt) tr.classList.add("sel");
  return tr;
}

function renderPackets() {
  const body = $("#pkt-body");
  body.innerHTML = "";
  for (const p of packets.filter(matches).slice(-MAX_ROWS)) body.append(packetRow(p));
  stickBottom();
}

function stickBottom() {
  const wrap = $("#pkt-wrap");
  if (!paused) wrap.scrollTop = wrap.scrollHeight;
}

// incoming packets are collected and drawn at once every PKT_FLUSH_MS. During a pass the space link frames alone are hundreds per second,
// and making a table row and graph motion for each packet froze the screen (2026-11-25)
const PKT_FLUSH_MS = 200;
const GRAPH_PER_FLUSH = 40;   // number of packets animated on the graph at once (all blocked packets). The rest go only to the table and counts
const byId = new Map();       // packet ID → packet (finds "seen" directly)
let pktQueue = [];
let pktFlushTimer = null;

function addPacket(p) {
  pktQueue.push(p);
  rateNow++;
  if (!pktFlushTimer) pktFlushTimer = setTimeout(flushPackets, PKT_FLUSH_MS);
}

function rememberPackets(list) {
  for (const p of list) {
    packets.push(p);
    byId.set(p.id, p);
  }
  if (packets.length > MAX_PACKETS) {
    for (const old of packets.splice(0, packets.length - (MAX_PACKETS - PACKET_TRIM))) byId.delete(old.id);
  }
}

function flushPackets() {
  pktFlushTimer = null;
  const batch = pktQueue;
  pktQueue = [];
  rememberPackets(batch);
  if (SEAT_NODE && batch.some((p) => p.src === SEAT_NODE || p.dst === SEAT_NODE)) drawSeatFeed();
  for (const p of batch) if (p.proto === "drop") noteDrop(p);
  if (GRAPH) batch.forEach((p, i) => { if (p.proto === "drop" || i >= batch.length - GRAPH_PER_FLUSH) GRAPH.packet(p); });
  if (paused) {
    pausedNew += batch.length;
    $("#btn-pause").textContent = `Resume (${fmtCount(pausedNew)} new)`;
    return;
  }
  const rows = batch.filter(matches).slice(-MAX_ROWS).map(packetRow);
  if (!rows.length) return;
  const body = $("#pkt-body");
  body.append(...rows);
  while (body.children.length > MAX_ROWS) body.firstChild.remove();
  stickBottom();
}

function packetHeadline(p) {
  const facts = [["Packet", `#${p.id}`], ["Simulation time", `${p.t.toFixed(6)} s`], ["Source → destination", `${L(p.src)} → ${L(p.dst)}`],
    ["Observation point", p.sites.map(SITE).join(", ")]];
  if (p.len) facts.push(["Length", `${p.len} B`]);
  const pf = flowOfPacket(p);
  if (pf) {
    const route = `${L(pf.src)} → ${L(pf.dst)} · ${flowKindWord(pf)}`;
    facts.push(["Policy flow", el("span", { title: `Policy flow ${pf.id}` }, route)]);
  }
  const techs = p.flow ? spartaOfFlow(p.flow) : [];
  if (techs.length) facts.push(["Corresponding attack techniques", el("span", { class: "sparta-tags" }, ...techs.map((t) => spartaChip(t.id, true)))]);
  return el("dl", { class: "pkt-facts" }, ...facts.flatMap(([k, v]) => [el("dt", {}, k), el("dd", {}, v)]));
}

async function showPacket(id) {
  selectedPkt = id;
  document.querySelectorAll("#pkt-body tr").forEach((tr) => tr.classList.toggle("sel", +tr.dataset.id === id));
  const d = await api(`/api/packet/${id}`);
  const box = $("#pkt-detail");
  box.innerHTML = "";
  if (d.error) {
    box.append(el("div", { class: "muted" }, d.error));
    return;
  }
  const p = packets.find((x) => x.id === id);
  if (p) box.append(packetHeadline(p));
  for (const layer of d.layers) {
    const rows = layer.fields.map(([k, v]) => el("tr", {}, el("td", {}, k), el("td", {}, v)));
    box.append(el("details", { open: "" }, el("summary", {}, layer.name), el("table", {}, ...rows)));
  }
  box.append(el("pre", {}, d.hex.join("\n")));
}

// ------------------------------------------------------------------ flows
// grouping: the satellite's life-cycle stages (explain.yaml stages·flows: development → test intake → ground test → release → operations → space link).
// each stage shows its normal operation connections (allowed) and paths to block (blocked) together. Flows without a description are roughly grouped by scope.
// flow numbers (F·O·S·C·N…) are not shown as screen text, only in tooltips
let flowCat = "";    // empty means all
const flowBusy = new Set();   // flows waiting for a result
const shownVerdict = {};      // flow ID → last drawn result text (briefly highlights changed cells)
const flowFlash = new Map();  // flow ID → {at, breach}: when the result text changed. Redrawing does not cut the highlight; it continues for the remaining time
const FLASH_MS = 1600;        // time the highlight lasts. Slightly longer than .changed (0.9 s) and .breach (1.4 s) in app.css
let flowQuiet = true;         // before the first status response: results already present are not highlighted as 'changed'
let rerunning = false;        // [Resend failed only] is running
let runningAll = false;       // [Send all] is running. While one runs, the other is locked

const flowRoute = (f) => `${L(f.src)} → ${L(f.dst)}`;
const flowPort = (f) => `${f.proto ? String(f.proto).toUpperCase() : "Port"} ${f.port}`;
const flowTitle = (f) => `Policy flow ${f.id} · ${f.src} → ${f.dst} :${f.port}`;

function flowCatOf(f) {
  const w = flowWhy(f.id);
  if (w) return w.stage;
  return f.scope === "space-pass" ? "space_link" : f.scope === "nos3" || f.expect === "deny" ? "operations" : "dev";
}

const flowCats = () => stages().map((s) => [s.key, s.name]);

const flowStatus = (f) => (flowResults[f.id] || {}).status || "none";

// tone is the colour used when drawing the path on the graph
function flowVerdict(f, r) {
  if (!r) return { text: "No result", cls: "", tone: "idle" };
  if (r.status === "SKIP") return { text: "Skipped", cls: "SKIP", tone: "idle" };
  const pass = r.status === "PASS";
  const text = f.expect === "deny" ? (pass ? "Blocked" : "Block failed") : (pass ? "Connected" : "Connection failed");
  return { text, cls: pass ? "PASS" : "FAIL", tone: pass ? "ok" : "bad" };
}

// flows ordered by stage (within a stage, policy file order). The 'first place' in the summary sentence is also chosen in this order
function flowOrder() {
  const order = flowCats().map(([k]) => k);
  const at = (f) => { const i = order.indexOf(flowCatOf(f)); return i < 0 ? order.length : i; };
  return [...MODEL.flows].sort((a, b) => at(a) - at(b));
}

// the graph's 'block failed / connection failed' marks. They appear only after sending
function renderVerdict() {
  if (!GRAPH) return;
  const failed = MODEL.flows.filter((f) => flowStatus(f) === "FAIL");
  GRAPH.setFailed(new Set(failed.flatMap((f) => [f.src, f.dst])));
}

// whether the network policy table (folded section at the bottom of the Scenario tab) is unfolded. When folded, the node's 'when normal / if abnormal' and per-node policy connections are hidden.
// the user finds out what is blocked by trying it in the shell. The choice is remembered
let POLICY_OPEN = false;

function onPolicyToggle(remember) {
  POLICY_OPEN = $("#policy-fold").open;
  if (remember) savePref("dt_policy", POLICY_OPEN ? "1" : "0");
  refreshNodeDetail();
}

// one or two sentences in the policy table header: [tone, sentence] pairs. Uses only result words (blocked, block failed, connection failed) so as not to overlap the Scenario tab's verdict words.
// blocked and block failed count only flows sent with a result (PASS, FAIL). Skipped produced no result, so it falls under 'paths not checked yet'
function flowSummaryLines() {
  const flows = flowOrder();
  const deny = flows.filter((f) => f.expect === "deny"), allow = flows.filter((f) => f.expect !== "deny");
  const has = (f, ...st) => st.includes(flowStatus(f));
  const where = (list) => `${flowRoute(list[0])}${list.length > 1 ? ` and ${list.length - 1} more` : ""}`;
  const lines = [];
  const breached = deny.filter((f) => has(f, "FAIL"));
  // the first line is what the path means: which check point or verdict it leads to when blocking fails (touches in explain.yaml)
  const touch = (k) => deny.filter((f) => (flowWhy(f.id) || {}).touches === k).length;
  lines.push(["idle", `Of the ${deny.length} paths to block, ${touch("dt")} become comparison targets for release mismatch (A) if blocking fails. `
    + `${touch("impact")} are checked in the impact verdict as unplanned commands, and ${touch("none")} only through block records.`]);
  if (!deny.some((f) => has(f, "PASS", "FAIL"))) {
    lines.push(["idle", observedDropsText()]);   // if no path was tested, state what the firewall actually recorded in this run
  } else if (breached.length) {
    lines.push(["bad", `Block failed: ${where(breached)}.`]);
  } else {
    lines.push(["ok", "All tested paths to block were blocked."]);
    const k = deny.filter((f) => has(f, "none", "SKIP")).length;
    if (k) lines.push(["idle", `Paths not checked yet: ${k}.`]);
  }
  const down = allow.filter((f) => has(f, "FAIL"));
  if (down.length) lines.push(["bad", `Normal operations connection failed: ${where(down)}.`]);
  return lines;
}

function renderFlowSummary() {
  const allow = MODEL.flows.filter((f) => f.expect !== "deny").length, deny = MODEL.flows.length - allow;
  $("#policy-sum").textContent = `Network policy table (normal operations connections ${allow}, paths to block ${deny}): checks only whether traffic crosses network boundaries. Operational impact is covered by the impact verdict above`;
  const lines = flowSummaryLines();
  const box = $("#flow-summary"), key = lines.map((x) => x.join(" ")).join("|");
  if (box.dataset.key !== key) {   // leave the same wording as is (so aria-live does not read the same sentence again)
    box.dataset.key = key;
    box.replaceChildren(...lines.map(([tone, text]) => el("span", { class: `fs ${tone}` }, text)));
  }
  $("#btn-rerun-failed").disabled = rerunning || runningAll || !MODEL.flows.some((f) => flowStatus(f) === "FAIL");
  $("#btn-all").disabled = runningAll || rerunning;
  const cats = [["", "All"], ...flowCats()].map(([key, label]) => {
    const list = MODEL.flows.filter((f) => !key || flowCatOf(f) === key);
    const failed = (deny) => list.filter((f) => (f.expect === "deny") === deny && flowStatus(f) === "FAIL").length;
    const breached = failed(true), down = failed(false);
    return el("button", { class: `kind${flowCat === key ? " on" : ""}`, "aria-pressed": String(flowCat === key),
      onclick: () => { flowCat = key; renderFlows(); } },
    label, el("span", { class: "n" }, String(list.length)),
    breached ? el("span", { class: "n fail" }, `Block failed ${breached}`) : "", down ? el("span", { class: "n fail" }, `Connection failed ${down}`) : "");
  });
  $("#flow-cats").replaceChildren(...cats);
  if (!$("#principle-list").childElementCount) {
    $("#principle-list").replaceChildren(...["1", "2", "3", "4", "5"].map((k) => principle(k)).filter(Boolean)
      .map((pr, i) => el("li", {}, el("b", {}, pr.name), `: ${pr.plain}`)));
  }
}

// where to look in the Scenario tab when a path to block fails to be blocked (flows.<id>.touches in explain.yaml)
const TOUCH = {
  dt: ["Check point A", "If blocking fails, the hash is compared at release mismatch (A) of the mismatch verdict"],
  impact: ["Impact verdict", "If blocking fails, the impact verdict checks whether unplanned commands were sent"],
  none: ["Nothing to compare", "This path does not change the release or the operational configuration. It is checked only through block records"],
};
function touchTag(key) {
  const t = TOUCH[key];
  return t ? el("span", { class: `touch ${key}`, title: t[1] }, t[0]) : "";
}

// SPARTA technique tags a path to block blocks (used by the cards of the network policy table)
function spartaTags(flowId) {
  const techs = spartaOfFlow(flowId);
  return techs.length ? [el("span", { class: "sparta-tags", title: `Corresponding attack techniques (${spartaSource()})` },
    el("span", { class: "sp-label" }, "SPARTA"), ...techs.map((t) => spartaChip(t.id)))] : [];
}

// if the result text changed, record when, and while still highlighting return {age(ms), breach}. No highlight before the first status response.
// no highlight for a return to 'no result yet' (a new run clears results): 47 blinking at once is noise
function flowFlashOf(f, v) {
  if (!v.cls) {
    flowFlash.delete(f.id);
  } else if (!flowQuiet && f.id in shownVerdict && shownVerdict[f.id] !== v.text) {
    flowFlash.set(f.id, { at: performance.now(), breach: f.expect === "deny" && v.cls === "FAIL" });
  }
  shownVerdict[f.id] = v.text;
  const fl = flowFlash.get(f.id);
  if (!fl) return null;
  const age = performance.now() - fl.at;
  if (age >= FLASH_MS) {
    flowFlash.delete(f.id);
    return null;
  }
  return { age, breach: fl.breach };
}

// a highlight that runs once continues in a redrawn cell: it starts advanced by the elapsed time
function flashed(node, cls, fl) {
  if (!fl) return node;
  node.classList.add(cls);
  node.style.animationDelay = `-${Math.round(fl.age)}ms`;
  return node;
}

// result word chip. Always uses a word so it does not rely on colour alone (blocked, connected / block failed, connection failed / no result yet, skipped). title = evidence not shown as a row
const flowChip = (v, fl, title = "") => flashed(el("span", { class: `pf-chip ${v.cls || "IDLE"}`, ...(title ? { title } : {}) }, v.text), "changed", fl);

// [Send]: each button gets a name saying which connection it is (the visible text comes before the name)
function sendButton(f) {
  const busy = flowBusy.has(f.id);
  return el("button", { class: "pf-send", "data-send": f.id, "aria-label": `${busy ? "Sending" : "Send"}: ${flowRoute(f)}`,
    onclick: () => runFlow(f.id), ...(busy ? { disabled: "" } : {}) },
  busy ? "Sending…" : "Send");
}

// evidence: send time and duration, plus a short plain phrase per result. The raw command output (mixed with node IDs and flow numbers)
// is not shown as screen text, only in title. Skipped was not sent, so 'sent' and duration are not written.
// NOS3 flows (scope nos3) are not sent; they are judged by whether real NOS3 traffic appeared in the observation-point pcap (live_ot/tools/flows.py):
// only whether it shows in the observation-point record, without 'sent' or duration (NOS3 flows are all normal operation connections)
const EVIDENCE_WORD = { "Block failed": "the receiver replied", "Connection failed": "not delivered", "Skipped": "could not send" };

function evidenceText(f, r, v) {
  if (f.scope === "nos3") {
    if (r.status === "SKIP") return `Evidence: ${r.at} · not checked`;
    return `Evidence: ${r.at}, ${r.status === "PASS" ? "seen" : "not seen"} in observation point records`;
  }
  const head = r.status === "SKIP" ? `Evidence: ${r.at}` : `Evidence: sent ${r.at}, ${r.seconds} s`;
  const word = EVIDENCE_WORD[v.text];
  return `${head}${word ? ` · ${word}` : ""}`;
}

function evidenceLine(tag, f, r, v) {
  if (!r) return tag === "span" ? el("span", { class: "pc-ev" }) : "";
  return el(tag, { class: tag === "span" ? "pc-ev" : "pf-ev", ...(r.output ? { title: r.output } : {}) }, evidenceText(f, r, v));
}

// one normal operation connection row: source → destination (port), reason, result chip, [Send]. An evidence row is added only for connection failed or skipped;
// when connected, the evidence goes into the chip's title (evidence on every row would make the quiet rows long)
function allowRow(f, { r, v, fl }) {
  const why = flowWhy(f.id), passed = !!r && r.status === "PASS";
  return el("div", { class: `pf-row ${v.cls || "IDLE"}`, title: flowTitle(f), ...(flowBusy.has(f.id) ? { "aria-busy": "true" } : {}),
    onmouseenter: () => hoverPath(f), onmouseleave: leavePath },
  el("div", { class: "pf-route" }, flowRoute(f), " ", el("span", { class: "pf-port mono" }, flowPort(f))),
  why ? el("small", { class: "pf-why" }, why.why) : "",
  flowChip(v, fl, passed ? evidenceText(f, r, v) : ""), sendButton(f), passed ? "" : evidenceLine("div", f, r, v));
}

// the parenthesis at the end of the impact text (a note on how visible it is) is attached smaller than the header
function impactLine(text) {
  const [head, note] = splitNote(text);
  return el("p", { class: "pc-impact" }, head, ...(note ? [el("span", { class: "pc-note" }, note)] : []));
}

// path-to-block card: impact if blocking fails (header) → reason (principle, SPARTA) → path → result chip and one evidence line, [Send].
// the flow description (why) goes only into the path row's title: the same facts as the path and principle are not written again as a sentence
function denyCard(f, { r, v, fl }) {
  const why = flowWhy(f.id) || {};
  const pr = why.p ? principle(why.p) : null;
  const card = el("div", { class: `pc-card ${v.cls || "IDLE"}`, title: flowTitle(f), ...(flowBusy.has(f.id) ? { "aria-busy": "true" } : {}),
    onmouseenter: () => hoverPath(f), onmouseleave: leavePath },
  el("div", { class: "pc-eyebrow" }, "Impact if blocking fails"),
  impactLine(why.impact || why.why || flowRoute(f)),
  el("div", { class: "pc-reason" },
    pr ? el("span", { class: "principle", title: pr.plain }, `Principle ${why.p} · ${pr.name}`) : "", touchTag(why.touches), ...spartaTags(f.id)),
  el("div", { class: "pc-path", ...(why.why ? { title: why.why } : {}) }, `${flowRoute(f)} · ${flowPort(f)}`),
  el("div", { class: "pc-result" }, flowChip(v, fl), evidenceLine("span", f, r, v), sendButton(f)));
  return fl && fl.breach ? flashed(card, "breach", fl) : card;
}

// [Send] to give focus back to after redrawing {id, ring}. It is disabled while sending and cannot take focus, so focus is returned after the result arrives.
// ring = show the focus outline only when reached by keyboard (after a mouse click, focus without outline)
let flowFocus = null;

function renderFlows() {
  renderFlowSummary();
  const box = $("#flow-list"), active = document.activeElement;
  if (active && box.contains(active) && active.dataset.send) flowFocus = { id: active.dataset.send, ring: active.matches(":focus-visible") };
  else if (active && active !== document.body) flowFocus = null;   // focus was moved elsewhere
  // results and highlights are counted for all flows regardless of filtering (so changes made while hidden do not blink all at once later)
  const state = new Map(MODEL.flows.map((f) => {
    const r = flowResults[f.id], v = flowVerdict(f, r);
    return [f.id, { r, v, fl: flowFlashOf(f, v) }];
  }));
  const keys = [...new Set([...flowCats().map(([k]) => k), ...MODEL.flows.map(flowCatOf)])];
  const sections = [];
  for (const key of keys) {
    if (flowCat && key !== flowCat) continue;
    const flows = MODEL.flows.filter((f) => flowCatOf(f) === key);
    if (!flows.length) continue;
    const st = stages().find((s) => s.key === key);
    const allow = flows.filter((f) => f.expect !== "deny"), deny = flows.filter((f) => f.expect === "deny");
    sections.push(el("section", { class: "pf-stage" },   // heading order: stage (h4) → normal operation connections / paths to block (h5)
      el("header", { class: "pf-stage-head" }, el("h4", {}, st ? st.name : key), st && st.plain ? el("p", {}, st.plain) : ""),
      allow.length ? el("div", { class: "pf-group" }, el("h5", {}, "Normal operations connections"), ...allow.map((f) => allowRow(f, state.get(f.id)))) : "",
      deny.length ? el("div", { class: "pf-group deny" }, el("h5", {}, "Paths to block"), ...deny.map((f) => denyCard(f, state.get(f.id)))) : ""));
  }
  box.replaceChildren(...(sections.length ? sections : [el("p", { class: "muted pad" }, "This stage has no policy flows.")]));
  box.onmouseleave = leavePath;   // redrawing rows loses the old rows' mouseleave: clear the mouse path when leaving the list
  const again = flowFocus && box.querySelector(`[data-send="${flowFocus.id}"]`);
  if (again && !again.disabled) {
    again.focus({ preventScroll: true, focusVisible: flowFocus.ring });
    flowFocus = null;
  }
}

// 'mission impact assessment (measured record)' section of the Scenario tab: change in mission performance measured in the flight software scenarios (console/static/scenarios.js).
// only the scenario chosen in the scenario group is shown (scenarios 1 · 2 are split). If the flows were not received, everything is shown.
// one item = round instrument of that scenario's impact indicator (console/static/impact.js) + state word + value read + one sentence. This is a record, not an observation of this run.
let IMPACT_FLOW = "";   // id of the flow (scenario) chosen in the scenario group
function markImpactFlow(id) {
  if (!id || id === IMPACT_FLOW) return;
  IMPACT_FLOW = id;
  renderAttackImpact();
}

// results workbook uploaded by the user (/api/impact). If present, its measurements, per-strength values and requirement checks are shown instead of the stored record.
let IMPACT_IMPORT = null;
// if there is an imported result, its measurements are put on the scenario (indicator, value read, per-strength table). Otherwise the stored record (scenarios.js).
function impactScenarios() {
  if (!IMPACT_IMPORT || !IMPACT_IMPORT.by_page) return SCENARIOS;
  return SCENARIOS.map((s) => {
    const m = IMPACT_IMPORT.by_page[s.page];
    return m ? { ...s, conditions: m.conditions, impact: m.impact || s.impact, rows: m.rows } : s;
  });
}

// table of measurements per strength (only in imported results). The first row is the column names, the first cell the condition.
function impactRowsTable(rows) {
  const [head, ...body] = rows;
  return el("table", { class: "ai-rows" },
    el("thead", {}, el("tr", {}, ...head.map((h, i) => el("th", { class: i ? "num" : "cond" }, tr(h))))),
    el("tbody", {}, ...body.map((r) => el("tr", {}, ...r.map((c, i) => el(i ? "td" : "th", { class: i ? "num" : "cond" }, tr(c)))))));
}

function renderAttackImpact() {
  const box = $("#attack-impact-list"), sec = $("#attack-impact");
  if (!box || !sec || !SCENARIOS.length) return;
  const all = impactScenarios(), mine = all.filter((s) => s.flow === IMPACT_FLOW);
  const shown = mine.length ? mine : all;   // only the chosen scenario. If none is chosen (flows not received), everything
  // when scenarios are shown split, the scenario name is in the selection bar and the verdict marker is in the OT&E check box of the attack flow chart, so the item header (name and marker) is not written
  const split = mine.length === 1;
  box.replaceChildren(...shown.map((s) => {
    const url = scenarioUrl(s.page);
    const more = url
      ? el("a", { class: "ai-more", href: url, target: "_blank", rel: "noopener noreferrer", onclick: (e) => { e.preventDefault(); tab("wiki"); openImpact(s.page); } }, "View wiki page")
      : el("span", { class: "ai-more muted", title: `docs/wiki/${s.page}.md` }, "Wiki page");
    return el("li", { class: "ai-item", ...(s.flow ? { "data-flow": s.flow } : {}), ...(s.sparta ? { title: `SPARTA ${s.sparta.join(", ")}` } : {}) },
      s.conditions ? impactPlot(s) : "",
      el("div", { class: "ai-body" },
        split ? "" : el("div", { class: "ai-head" }, el("b", {}, s.scenario ? `${s.scenario}: ${s.dimension}` : s.title),
          s.chip ? el("span", { class: "pf-chip FAIL" }, s.chip) : ""),
        s.conditions ? impactRead(s) : ""),
      el("p", { class: "ai-impact" }, s.impact),
      s.rows ? impactRowsTable(s.rows) : "",
      more);
  }));
  renderImpactSource();
  renderImpactChecks(shown);
  const idx = $("#attack-impact-index"), idxUrl = scenarioUrl(SCENARIO_INDEX);
  if (idx) {
    if (idxUrl) { idx.href = idxUrl; idx.hidden = false; } else idx.hidden = true;
    idx.onclick = (e) => { e.preventDefault(); showWiki(SCENARIO_INDEX); };   // opens in the Wiki tab inside the console
  }
  sec.hidden = false;
}

// source of the imported result (file name, time) and the 'back to stored record' button. Without an imported result, states that the stored record is used.
function renderImpactSource() {
  const src = $("#ai-src"), revert = $("#ai-revert");
  if (src) {
    src.textContent = IMPACT_IMPORT
      ? `Imported results: ${IMPACT_IMPORT.filename || "workbook"}${IMPACT_IMPORT.generated ? ` · ${IMPACT_IMPORT.generated.replace("T", " ")}` : ""}`
      : "Showing the stored record. Importing a results workbook replaces it with the measured values.";
  }
  if (revert) revert.hidden = !IMPACT_IMPORT;
}

// requirement check (only for imported results): met or not and one sentence per item of the shown scenario. Hidden while viewing the stored record.
function renderImpactChecks(shown) {
  const box = $("#ai-checks");
  if (!box) return;
  const every = (IMPACT_IMPORT && IMPACT_IMPORT.checks) || [];
  const pages = new Set(shown.map((s) => s.page));
  // if an item names a scenario page (page), pick only those of the shown scenario (old-format results are all shown)
  const checks = every.some((c) => c.page) ? every.filter((c) => pages.has(c.page)) : every;
  if (!checks.length) {
    box.hidden = true;
    box.replaceChildren();
    return;
  }
  const det = el("details", { class: "ai-checks-fold" },
    el("summary", {}, `${checks.filter((c) => c.ok).length} of ${checks.length} requirements met`),
    el("ul", { class: "ai-check-list" }, ...checks.map((c) =>
      el("li", { class: c.ok ? "ok" : "ng" },
        el("span", { class: "ai-check-mark", "aria-hidden": "true" }, c.ok ? "✓" : "✗"),
        el("span", { class: "ai-check-title" }, c.title),
        el("span", { class: "ai-check-detail" }, c.detail)))));
  det.open = checks.some((c) => !c.ok);
  box.replaceChildren(det);
  box.hidden = false;
}

// import results workbook (choose file → the server reads it into measurements and checks). Reading, not running.
function setupImpactImport() {
  const file = $("#ai-file"), revert = $("#ai-revert"), src = $("#ai-src");
  if (file) {
    file.onchange = async () => {
      const f = file.files && file.files[0];
      if (!f) return;
      if (src) src.textContent = `Reading ${f.name}…`;
      try {
        const buf = await f.arrayBuffer();
        const r = await fetch(`/api/impact/import?name=${encodeURIComponent(f.name)}`,
          { method: "POST", headers: { "X-DT-Token": TOKEN, "Content-Type": "application/octet-stream" }, body: buf });
        const out = await r.json();
        if (!out.ok) { if (src) src.textContent = `Import failed: ${out.error || r.status}`; return; }
        IMPACT_IMPORT = out;
        renderAttackImpact();
      } catch (e) {
        if (src) src.textContent = `Import failed: ${e.message}`;
      } finally {
        file.value = "";
      }
    };
  }
  if (revert) {
    revert.onclick = async () => {
      try { await fetch("/api/impact/clear", { method: "POST", headers: { "X-DT-Token": TOKEN } }); } catch { /* back to the stored record */ }
      IMPACT_IMPORT = null;
      renderAttackImpact();
    };
  }
}

// when the page opens and the server still holds an imported result, keep showing it.
async function loadImpactImport() {
  try {
    const r = await api("/api/impact");
    IMPACT_IMPORT = (r && r.import) || null;
  } catch { IMPACT_IMPORT = null; }
  renderAttackImpact();
}

// ------------------------------------------------------------------ Scenario tab
// receives /api/ivv and draws the Scenario tab. Every 2 s while the tab is visible, every 5 s while hidden and a test runs, otherwise every 30 s (one timer).
// notices are compared on every receive even when the tab is hidden: if the verdict word differs from last time, one line appears in 'just now'
const JUDGE = { test: "", view: "operator", runPending: false, runError: "", busy: false, seen: new Map(), runTimer: 0, loop: 0, okAt: "" };
const judgeTabOpen = () => $("#tab-judge").classList.contains("active");

function judgeNotify(s) {
  const scope = `${s.test}|${s.view}`;
  const now = new Date(), hhmm = `${pad2(now.getHours())}:${pad2(now.getMinutes())}`;
  const line = (label, text) => `${hhmm} ${label}: ${text}`;
  // a baseline test has no baseline to compare, so its verdict is always verdict withheld: instead of a verdict, report per command only whether it can serve as a baseline (not a caution)
  const usable = Array.isArray(s.baseline_usable) ? s.baseline_usable : null;
  const items = (s.verdicts.commands || []).map((v, i) => {
    const n = (s.chains[i] || {}).index;
    const shown = usable && v.label !== "Waiting"
      ? { label: usable[i] ? "Baseline usable" : "Baseline not usable", text: "" } : v;
    return [`${s.test}-${n}`, shown, `Command #${n}`];
  });
  if (s.verdicts.state && !usable) items.push([`${s.test}-state`, s.verdicts.state, "State check"]);
  const plain = new Set(usable ? items.map(([key]) => key) : []);   // the baseline availability row is not a caution
  // verdicts of the mission tasks (attitude control · data delivery) are reported in baseline tests too: whether the operational requirement is met
  for (const v of s.verdicts.mission || []) items.push([`${s.test}-mission-${v.key}`, v, v.task]);
  const first = !JUDGE.seen.has(scope);
  const seen = JUDGE.seen.get(scope) || new Map();
  for (const [key, v, name] of items) {
    const sig = `${v.label}|${v.text}`;
    if (!first && seen.get(key) !== sig && v.label !== "Waiting") {
      const level = plain.has(key) ? "info" : v.label === "Impact confirmed" || v.label === "Requirement not met" ? "bad" : v.label === "Verdict withheld" ? "warn" : "info";
      pushEvent(level, line(tr(name), `${tr(v.label)}. ${sentence(v.text || "")}`).trim(), `judge-${key}`);
    }
    seen.set(key, sig);
  }
  JUDGE.seen.set(scope, seen);   // a verdict seen for the first time is not reported (so stale verdicts do not pour in each time the tab opens)
}

let JUDGE_LAST = null;

function drawJudge(s) {
  if (!judgeTabOpen()) return;
  renderJudge(s, { onView: judgeView, onTest: judgeTest, onRun: judgeRun },
    { runPending: JUDGE.runPending, runError: JUDGE.runError, stale: JUDGE.stale || "" });
}

async function pollJudge() {
  if (JUDGE.busy) return;
  JUDGE.busy = true;
  try {
    for (;;) {
      const asked = `${JUDGE.test}|${JUDGE.view}`;
      let s = null;
      try {
        s = await api(`/api/ivv?test=${encodeURIComponent(JUDGE.test)}&view=${encodeURIComponent(JUDGE.view)}`);
      } catch (_) {
        JUDGE.stale = JUDGE.okAt;
        if (!JUDGE_LAST) drawJudge({ available: false }); else drawJudge(JUDGE_LAST);
        return;
      }
      if (asked !== `${JUDGE.test}|${JUDGE.view}`) continue;   // the test or view changed meanwhile: fetch again right away
      if (s.error && !s.tests) {
        if (JUDGE.test) {   // a test that no longer exists was still selected
          JUDGE.test = "";
          continue;
        }
        JUDGE.stale = JUDGE.okAt;
        drawJudge({ available: true, tests: [], error: s.error, source: "none", view: JUDGE.view });
        return;
      }
      JUDGE.stale = "";
      JUDGE.okAt = new Date().toTimeString().slice(0, 8);
      if (s.active) {   // once the test is seen running, the response now locks the button
        JUDGE.runPending = false;
        clearTimeout(JUDGE.runTimer);
      }
      JUDGE_LAST = s;
      renderCheckTile();
      markFlowChecks();   // check point markers of the scenario flow
      refreshWikiObs();   // check point table of the observation section
      if (s.verdicts) judgeNotify(s);
      drawJudge(s);
      return;
    }
  } finally {
    JUDGE.busy = false;
  }
}

async function judgeLoop() {
  await pollJudge();
  const wikiOpen = $("#tab-wiki").classList.contains("active");   // the observation section uses the check point values
  const wait = judgeTabOpen() ? 2000 : (JUDGE_LAST && JUDGE_LAST.active) || wikiOpen ? 5000 : 30000;
  clearTimeout(JUDGE.loop);   // always keep only one timer
  JUDGE.loop = setTimeout(judgeLoop, wait);
}

function judgeView(v) {
  JUDGE.view = v;
  pollJudge();
}

function judgeTest(t) {
  JUDGE.test = t;
  JUDGE.runError = "";
  pollJudge();
}

async function judgeRun() {
  const test = (JUDGE_LAST && JUDGE_LAST.test) || JUDGE.test;
  if (!test || JUDGE.runPending) return;
  JUDGE.runPending = true;
  JUDGE.runError = "";
  drawJudge(JUDGE_LAST);
  try {
    const r = await api(`/api/ivv/run/${encodeURIComponent(test)}`, { method: "POST" });
    if (r.error) {
      JUDGE.runPending = false;
      JUDGE.runError = r.error;
    } else {
      JUDGE.runTimer = setTimeout(() => { JUDGE.runPending = false; drawJudge(JUDGE_LAST); }, 30000);   // so the button is not locked forever even if the runner dies at once
    }
  } catch (_) {
    JUDGE.runPending = false;
    JUDGE.runError = "Could not start the test";
  }
  drawJudge(JUDGE_LAST);
  if (!JUDGE.runError) pollJudge();
}

// redraw once when flow results change
const failSeen = new Set();
function flowsChanged() {
  for (const f of MODEL.flows) {
    const r = flowResults[f.id];
    const key = r ? `${f.id}@${r.at}` : null;
    if (r && r.status === "FAIL" && !failSeen.has(key)) {
      failSeen.add(key);
      pushEvent("bad", `${f.expect === "deny" ? "Path to block was not blocked" : "Normal operations connection failed"}: ${L(f.src)} → ${L(f.dst)}`);
    }
  }
  renderFlows();
  renderVerdict();
}

// graph path: clicking one [Send] shows that path while sending; when the result arrives it stays in the result colour briefly (PATH_HOLD_MS) and is then cleared.
// what to draw: the hovered row (in the pinned colour if that row's path is pinned) > the most recently pinned path > nothing.
// when several are sent together each path has its own timer and clears only its own path. [Send all] draws no paths (47 at once is noise)
const PATH_HOLD_MS = 2000;
const pathPins = new Map();   // flow ID → {f, tone, timer}. Map keeps insertion order, so the last is the most recent
let pathHover = null;         // flow of the hovered row
let pathScenario = null;      // path {src, dst} of the operational path scenario open in the Wiki tab (shown when there is no other path)

function drawPath() {
  if (!GRAPH) return;
  const pins = [...pathPins.values()];
  const own = pathHover && pathPins.get(pathHover.id);
  const p = own || (pathHover && { f: pathHover, tone: flowVerdict(pathHover, flowResults[pathHover.id]).tone }) || pins[pins.length - 1]
    || (pathScenario && { f: pathScenario, tone: "idle" });
  if (p) GRAPH.showPath(p.f.src, p.f.dst, p.tone);
  else GRAPH.clearPath();
}

function pinPath(f, tone, holdMs = 0) {
  const old = pathPins.get(f.id);
  if (old) clearTimeout(old.timer);
  pathPins.delete(f.id);   // remove and re-insert so it becomes the most recent
  const pin = { f, tone, timer: 0 };
  if (holdMs) {
    pin.timer = setTimeout(() => {
      if (pathPins.get(f.id) !== pin) return;   // the same flow was sent again meanwhile: the new pin takes over
      pathPins.delete(f.id);
      drawPath();   // only its own path is removed. If there is a hovered row or another pinned path, that is redrawn
    }, holdMs);
  }
  pathPins.set(f.id, pin);
  drawPath();
}

function hoverPath(f) {
  pathHover = f;
  drawPath();
}

function leavePath() {
  pathHover = null;
  drawPath();
}

async function runFlow(id) {
  const f = MODEL.flows.find((x) => x.id === id);
  flowBusy.add(id);
  renderFlows();
  if (f) pinPath(f, "idle");   // show the path while sending
  let r = null;
  try {
    r = await api(`/api/flow/${id}`, { method: "POST" });
  } catch (_) {
    r = null;   // no server response
  } finally {
    flowBusy.delete(id);
  }
  const ok = !!(r && r.status);
  if (ok) flowResults[id] = r;   // an error response ({error}) or no response is not kept as a result; only one event line is left
  else if (f) pushEvent("warn", `Send failed: ${flowRoute(f)}`);
  flowsChanged();
  refreshNodeDetail();
  if (f) pinPath(f, ok ? flowVerdict(f, r).tone : "idle", PATH_HOLD_MS);   // keep briefly in the result colour, then clear
}

async function runAllFlows() {
  const btn = $("#btn-all");
  runningAll = true;
  btn.disabled = true;
  btn.textContent = "Sending…";
  MODEL.flows.forEach((f) => flowBusy.add(f.id));
  renderFlows();   // all buttons to 'sending…', and lock [Resend failed only]
  let ok = false;
  try {
    const r = await api("/api/flows/all", { method: "POST" });
    if (r && Array.isArray(r.results)) {
      r.results.forEach((x) => (flowResults[x.id] = x));
      ok = true;
    }
  } catch (_) {
    /* no server response: only one event line is left below */
  } finally {
    flowBusy.clear();
    runningAll = false;
    btn.textContent = "Send all";
  }
  if (!ok) pushEvent("warn", "Send all failed");
  flowsChanged();   // results land only as the chip highlight (.changed), without paths
}

async function rerunFailed() {
  const btn = $("#btn-rerun-failed");
  const failed = MODEL.flows.filter((f) => flowStatus(f) === "FAIL").map((f) => f.id);
  rerunning = true;
  btn.disabled = true;
  $("#btn-all").disabled = true;   // lock [Send all] while resending
  try {
    for (let i = 0; i < failed.length; i++) {
      btn.textContent = `Resending ${i + 1}/${failed.length}`;
      await runFlow(failed[i]);
    }
  } finally {
    rerunning = false;
    btn.textContent = "Resend failed";
  }
  flowsChanged();
}

// drops per firewall in this run. Clicking shows that firewall's dropped packets
let dropsKey = "";
let DROPS = {};   // node ID → drops in this run (/api/status)

// a drop by a zone boundary firewall and a frame not forwarded by the ground station antenna and RF because it is outside the pass mean different things
const isFirewall = (id) => !!NODES[id] && NODES[id].type === "DtFirewall";
function dropSplit(drops = DROPS) {
  const fw = Object.entries(drops).filter(([k, n]) => isFirewall(k) && n > 0).sort((a, b) => b[1] - a[1]);
  const rf = Object.entries(drops).filter(([k, n]) => !isFirewall(k) && n > 0);
  const sum = (list) => list.reduce((a, [, n]) => a + n, 0);
  return { fw, rf, fwTotal: sum(fw), rfTotal: sum(rf) };
}

function observedDropsText() {
  const { fw, fwTotal } = dropSplit();
  if (!fwTotal) return "No firewall block records in this run.";
  return `Firewall blocks in this run: ${fmtCount(fwTotal)} (${fw.map(([k, n]) => `${L(k)} ${fmtCount(n)}`).join(", ")}).`;
}

function renderDrops(s) {
  const drops = Object.entries(s.drops || {}).sort((a, b) => b[1] - a[1]);
  const key = JSON.stringify(drops);
  if (key === dropsKey) return;
  dropsKey = key;
  DROPS = s.drops || {};
  renderGuardTile();
  if (MODEL) renderFlowSummary();   // the summary sentence states the drop record
  const box = $("#fw-drops");
  box.classList.toggle("hidden", !drops.length);
  box.replaceChildren(el("span", { class: "muted" }, "Blocks by firewall"), ...drops.map(([k, n]) => el("button", {
    class: "kind", title: isFirewall(k) ? "Show packets blocked by this firewall" : "Show packets not forwarded because they were outside the pass", onclick: () => showDrops(L(k)),
  }, isFirewall(k) ? L(k) : `${L(k)} (not forwarded outside the pass)`, el("span", { class: `n${isFirewall(k) ? " fail" : ""}` }, fmtCount(n)))));
}

const LOOP_INTERVAL_S = 1.5;   // interval (s) for repeatedly sending business traffic

async function toggleLoop() {
  const running = $("#btn-loop").textContent.includes("Stop");
  const interval = LOOP_INTERVAL_S;
  await api(`/api/loop/${running ? "stop" : "start"}`, { method: "POST", body: JSON.stringify({ interval }) });
  poll();
}

// ------------------------------------------------------------------ shell
const shells = {};   // node ID → { term, ws, box, btn, fit }

function openShell(node) {
  if (shells[node]) {
    activateShell(node);
    return;
  }
  const area = $("#shell-area");
  area.classList.remove("hidden");
  $("#shell-conns").classList.remove("hidden");
  const box = el("div", { class: "term" });
  area.append(box);
  const term = new Terminal({
    fontFamily: "Cascadia Mono, D2Coding, Consolas, monospace", fontSize: 13, cursorBlink: true,
    theme: { background: "#070c12", foreground: "#d4dde7", cursor: "#4da3ff" }, scrollback: 5000,
  });
  const fit = new FitAddon.FitAddon();
  term.loadAddon(fit);
  term.open(box);
  const ws = new WebSocket(wsUrl(`/ws/shell/${node}`));
  ws.binaryType = "arraybuffer";
  const send = (msg) => {
    if (ws.readyState === WebSocket.OPEN) ws.send(JSON.stringify(msg));
  };
  ws.onmessage = (e) => term.write(new Uint8Array(e.data));
  ws.onclose = () => term.write("\r\n\x1b[90m[shell connection closed]\x1b[0m\r\n");
  term.onData((d) => send({ type: "input", data: d }));
  const resize = () => {
    try {
      fit.fit();
    } catch (_) { /* leave as is if the size cannot be measured */ }
    send({ type: "resize", cols: term.cols, rows: term.rows });
  };
  ws.onopen = resize;
  ws.addEventListener("open", () => { if (SEAT_NODE === node) showSeat(node); });   // once open, the seat card button is released
  ws.addEventListener("close", () => { if (SEAT_NODE === node) showSeat(node); });
  new ResizeObserver(resize).observe(box);
  const closeBtn = el("span", { class: "x", onclick: (e) => { e.stopPropagation(); closeShell(node); } }, "×");
  const btn = el("button", { onclick: () => activateShell(node), title: node }, L(node), closeBtn);
  $("#shell-tabs").append(btn);
  shells[node] = { term, ws, box, btn, fit };
  activateShell(node);
}

// node commands (/api/node/…/commands): policy flows that container starts, manual device commands, network check commands.
// only tools in the container, with real addresses. Copy and paste into the shell (placeholders such as <IP> are edited by hand)
const quickCache = {};
const CMD_GROUPS = [["flow", "Normal operations connections"], ["net", "Network checks"], ["tool", "Equipment commands · direct send"]];

async function loadCommands(node) {
  if (!(node in quickCache)) {
    try {
      quickCache[node] = (await api(`/api/node/${encodeURIComponent(node)}/commands`)).commands || [];
    } catch (e) {
      quickCache[node] = [];
    }
  }
  return quickCache[node];
}

// one command row: [Copy] · command text (clicking puts it into the shell if there is one) · description. With onType, clicking the text puts it into the shell
function commandRow(c, onType) {
  const code = el("code", { class: "cmd-text", title: onType ? "Type into shell" : c.cmd }, c.cmd);
  if (onType) {
    code.classList.add("typeable");
    code.onclick = () => onType(c.cmd);
  }
  // the server removed policy flow numbers from the description and put them in flows. Numbers show on hover, and "→ destination" shows as the node name
  const arrow = /^→ (\S+)$/.exec(c.why || "");
  const attrs = { class: "cmd-why" };
  if ((c.flows || []).length) attrs.title = `Policy flow ${c.flows.join(", ")}`;
  const why = el("span", attrs, arrow ? `→ ${L(arrow[1])}` : c.why);
  return el("div", { class: `cmd-row ${c.kind}` }, copyButton(c.cmd), code, why);
}

// draw commands grouped by kind
function commandGroups(cmds, onType) {
  const out = [];
  for (const [kind, label] of CMD_GROUPS) {
    const list = cmds.filter((c) => c.kind === kind);
    if (!list.length) continue;
    out.push(el("div", { class: "cmd-group" },
      el("div", { class: "cmd-group-head" }, label),
      ...list.map((c) => commandRow(c, onType))));
  }
  return out;
}

// quick command row above the shell
async function showQuickCommands(node) {
  const box = $("#quick-cmds");
  const cmds = await loadCommands(node);
  box.classList.toggle("hidden", !cmds.length);
  box.replaceChildren(...commandGroups(cmds, (cmd) => typeIntoShell(node, cmd)));
}

function typeIntoShell(node, cmd) {
  const sh = shells[node];
  if (!sh || sh.ws.readyState !== WebSocket.OPEN) return;
  sh.ws.send(JSON.stringify({ type: "input", data: cmd }));
  sh.term.focus();
}

function activateShell(node) {
  for (const [k, s] of Object.entries(shells)) {
    s.box.classList.toggle("active", k === node);
    s.btn.classList.toggle("active", k === node);
  }
  ACTIVE_SHELL = node;
  $("#shell-node").value = node;
  for (const id of ["#shell-conns", "#shell-area"]) $(id).classList.remove("hidden");
  showQuickCommands(node);
  showSeat(node);
  refreshShellConns();
  // fit the size after the terminal becomes visible
  setTimeout(() => {
    try {
      shells[node].fit.fit();
      shells[node].term.focus();
    } catch (_) { /* nothing to do if the shell closed meanwhile */ }
  }, 30);
}

function closeShell(node) {
  const s = shells[node];
  if (!s) return;
  s.ws.close();
  s.term.dispose();
  s.box.remove();
  s.btn.remove();
  delete shells[node];
  const rest = Object.keys(shells);
  if (rest.length) activateShell(rest[0]);
  else {
    ACTIVE_SHELL = null;
    $("#quick-cmds").classList.add("hidden");
    $("#shell-conns").classList.add("hidden");
    $("#shell-area").classList.add("hidden");
    showSeat($("#shell-node").value);
  }
}

// ------------------------------------------------------------------ outgoing connections
// outgoing connections of a node and their results (conns of /api/node). Decided only from packets seen at observation points and firewall drop records.
// the same list appears below the shell and in node details
let ACTIVE_SHELL = null;   // node ID of the shell currently viewed

// result → tone. Uses the five fields from the server (c.fields, console/result.py) as is. Pass green, blocked red, not checked grey.
const OUTCOME_TONE = { "Pass": "go", "Blocked": "stop" };

function ago(sec) {
  if (sec < 5) return "just now";
  if (sec < 60) return `${Math.round(sec)} s ago`;
  return `${Math.round(sec / 60)} min ago`;
}

// one connection = one result card. Large result text (pass/blocked/not checked) and location, flow, evidence, meaning.
// numbers (packets sent and received) are folded below — so "what happened" is read first, not numbers.
function connCard(c) {
  const f = c.fields || {};
  const tone = OUTCOME_TONE[f.outcome] || "";
  const pathTone = tone === "stop" ? "bad" : tone === "go" ? "ok" : "idle";
  // from text the server gives as "F0a · source → destination · protocol", move the leading code into title
  const flowM = /^([FNOSC]\d{1,2}[a-e]?) · (.*)$/.exec(f.flow || "");
  const flowText = flowM ? flowM[2] : f.flow && !f.flow.includes("→") ? `→ ${f.flow}` : f.flow;
  const lines = [];
  if (f.where) lines.push(el("div", { class: "conn-where" }, "Location: ", el("b", {}, f.where)));
  if (flowText) lines.push(el("div", { class: "conn-flow", ...(flowM ? { title: `Policy flow ${flowM[1]}` } : {}) }, "Flow: ", flowText));
  if (f.evidence) {
    lines.push(f.outcome === "Blocked"
      // drop evidence links to the raw source (drop record, packet) on click
      ? el("button", { class: "conn-ev link", onclick: () => showDrops(c.dst || "") }, `Evidence: ${f.evidence}`)
      : el("div", { class: "conn-ev" }, `Evidence: ${f.evidence}`));
  }
  if (f.meaning) lines.push(el("div", { class: "conn-meaning" }, `Meaning: ${f.meaning}`));
  return el("li", { class: `conn ${tone}`,
    onmouseenter: () => c.dst && GRAPH && GRAPH.showPath(ACTIVE_SHELL || NODE_DETAIL, c.dst, pathTone),
    onmouseleave: () => GRAPH && GRAPH.clearPath() },
  el("div", { class: "conn-head" },
    el("b", { class: `outcome ${tone}` }, tr(f.outcome || c.result)),
    el("span", { class: "conn-age" }, ago(c.age_s))),
  ...lines,
  el("details", { class: "conn-nums" },
    el("summary", {}, `Packets: ${fmtCount(c.sent)} sent · ${fmtCount(c.recv)} received`),
    el("div", { class: "muted" },
      c.sites && c.sites.length ? `Observation points passed: ${c.sites.map(SITE).join(" → ")}` : "No observation point record")));
}

function connList(rows) {
  if (!rows.length) {
    return el("p", { class: "muted conns-empty" }, "No outgoing connections from this node yet. They are shown when commands are run in the shell.");
  }
  return el("ol", { class: "conns" }, ...rows.map(connCard));
}

function connSection(rows) {
  return [el("h5", {}, "Outgoing connections"), connList(rows)];
}

// called every 1.5 s. Seats with an open shell refresh every time, seats without one every fourth time (6 s)
let seatTick = 0;

async function refreshShellConns() {
  const node = ACTIVE_SHELL || SEAT_NODE;
  if (!node || !$("#tab-shells").classList.contains("active")) return;
  if (!ACTIVE_SHELL && ++seatTick % 4) return;
  try {
    const d = await api(`/api/node/${encodeURIComponent(node)}`);
    if (node !== (ACTIVE_SHELL || SEAT_NODE)) return;
    if (ACTIVE_SHELL) $("#shell-conns").replaceChildren(el("h5", {}, `Outgoing connections of ${L(node)}`), connList(d.conns || []));
    SEAT_TRAFFIC = d;
    drawSeatFeed();
    updateSeat(node, d.conns || []);
  } catch (_) { /* fetch again next time */ }
}

// ------------------------------------------------------------------ seat screen of the Shell tab
// every container is a seat. Above the shell: seat card (name, state, role, stage strip, next actions). Below the shell: result of what was just done, values
// this seat holds at the check points, this seat's scenarios, this seat's traffic. Operator and attacker seat content comes from the server (/api/node/{node}/seat)
let SEAT_NODE = null;   // node whose seat card is currently shown
let seatKey = "";       // last drawn content. Not redrawn if the same (so it does not flicker while the mouse is over a button)
let lastKey = "";
let moreKey = "";
let SEAT_TRAFFIC = null;   // this seat's /api/node response (peers)
let WIKI_PAGES = null;     // wiki page list (scenario titles, tactics, check points). Fetched once
const SEAT_DB = { at: 0, dbs: [] };   // /api/db response used by DB seats (tables and record counts). Not fetched again for 30 s

async function seatDb(node) {
  if (!node.endsWith("-db")) return null;
  if (Date.now() - SEAT_DB.at > 30000) {
    SEAT_DB.dbs = (await api("/api/db")).dbs || [];
    SEAT_DB.at = Date.now();
  }
  return SEAT_DB.dbs.find((d) => d.node === node) || null;
}
let feedTimer = 0;

// before, during, after the pass: 0 before, 1 during, 2 after (sent, waiting for the satellite report)
function seatStep(ivv) {
  const dt = SPACE ? (performance.now() - spaceAt) / 1000 : 0;
  if (SPACE && SPACE.passes.some((p) => p.aos <= dt && dt < p.los)) return 1;
  const chains = ivv && ivv.active ? ivv.chains || [] : [];
  return chains.some((c) => c.sent != null && !c.report) ? 2 : 0;
}

function openJudgeRow(cmdIndex) {
  setJudgeFocus(cmdIndex);   // the command row keeps .focus even when the verdict table is redrawn
  tab("judge");
  setTimeout(() => {
    const row = document.querySelector("#m-chains tr.focus");
    if (row) row.scrollIntoView({ block: "nearest" });
  }, 400);
}

// chooses a seat (does not open the shell). If that seat's shell is open it is shown, otherwise the shells of other seats are hidden
// (falls back to the button on the Shell tab row). The shell on screen always belongs to the same seat as the seat card
function selectSeat(node) {
  if (!NODES[node]) return;
  $("#shell-node").value = node;
  if (shells[node]) return activateShell(node);
  for (const sh of Object.values(shells)) {
    sh.box.classList.remove("active");
    sh.btn.classList.remove("active");
  }
  ACTIVE_SHELL = null;
  for (const id of ["#quick-cmds", "#shell-conns", "#shell-area"]) $(id).classList.add("hidden");
  return showSeat(node);
}

// ------------------------------------------------------------------ compromise assumption
// the area the attacker is assumed to hold already (COMPROMISES in scenarios.js). Choosing one shows the assumption card above the seat card,
// marks that area on the graph, and moves to the assumption's default seat if the current seat is outside the area. Pressing the same button again turns it off
let ASSUME = "";        // key of the chosen assumption ("" = none)
let assumeKey = "";     // last drawn content of the assumption card

const assumed = () => COMPROMISES.find((a) => a.key === ASSUME) || null;
const siteOf = (id) => ((MODEL.zone_info || {})[(NODES[id] || {}).zone] || {}).site || "";
// whether the node belongs to the area of that assumption
function inAssumed(a, id) {
  const n = NODES[id];
  if (!n) return false;
  if (a.zone) return n.zone === a.zone;
  return siteOf(id) === a.site && !(a.skip || []).includes(n.zone);
}

function drawAssumeBar() {
  $("#assume-bar").replaceChildren(el("span", { class: "assume-label" }, "Compromise assumption"),
    ...COMPROMISES.map((a) => el("button", { class: `small${a.key === ASSUME ? " on" : ""}`, type: "button", "aria-pressed": String(a.key === ASSUME),
      title: `${a.where}. ${a.premise}`, onclick: () => setAssume(a.key === ASSUME ? "" : a.key) }, a.name)));
}

function setAssume(key) {
  ASSUME = key;
  assumeKey = "";
  drawAssumeBar();
  const a = assumed();
  if (GRAPH) GRAPH.setBreach(a);
  if (a && !inAssumed(a, SEAT_NODE)) selectSeat(a.seat);   // when the seat changes, the seat refresh also draws the assumption card
  else drawAssume();
}

function drawAssume() {
  const box = $("#assume-card"), a = assumed();
  box.classList.toggle("hidden", !a);
  if (!a) return;
  const seats = Object.values(NODES).filter((n) => n.realization === "docker" && inAssumed(a, n.id)).map((n) => ({ id: n.id, label: n.label || n.id }));
  const state = { seats, current: SEAT_NODE, pages: WIKI_PAGES || [], flowPages: flowPagesNow(),
    mismatch: (JUDGE_LAST && JUDGE_LAST.mismatch) || null,
    denied: MODEL.flows.filter((f) => f.expect !== "allow" && inAssumed(a, f.src)).length };
  const k = JSON.stringify([a.key, state.current, state.pages.length, state.flowPages.size, state.mismatch && [state.mismatch.dt.label, state.mismatch.ot.label]]);
  if (k === assumeKey) return;
  assumeKey = k;
  box.replaceChildren(...renderAssume(a, state, { openWiki: showWiki, openSeat: selectSeat, openCheck, openJudge: () => tab("judge"),
    openPolicy: () => { tab("judge"); const fold = $("#policy-fold"); fold.open = true; fold.scrollIntoView({ block: "start", behavior: "smooth" }); }, name: L }));
}

// go to a seat in the Shell tab from another tab (the wiki's 'where performed' row)
function openSeat(node) {
  selectSeat(node);
  tab("shells");
}

// container state word (same wording as the state column of the Nodes tab): running · no network connection · off · no container
function containerState(node) {
  const st = LAST_STATUS;
  if (!st || !st.containers) return null;
  const raw = st.containers[node] || "None";
  if (!raw.startsWith("Up")) return { word: raw === "None" ? "No container" : "Off", cls: "bad", raw: tr(raw) };
  return st.wired && st.wired[node] ? { word: "Running", cls: "ok", raw } : { word: "Not connected", cls: "warn", raw };
}

async function showSeat(node) {
  SEAT_NODE = node || null;
  seatKey = lastKey = moreKey = "";
  SEAT_TRAFFIC = null;
  if ($("#tab-shells").classList.contains("active") && GRAPH) GRAPH.select(SEAT_NODE);
  if (!node) return updateSeat(null, []);
  let conns = [];
  try {
    const d = await api(`/api/node/${encodeURIComponent(node)}`);
    if (node !== SEAT_NODE) return null;
    SEAT_TRAFFIC = d;
    conns = d.conns || [];
  } catch (_) { /* the connection result is fetched next time */ }
  drawSeatFeed();
  return updateSeat(node, conns);
}

// [Read settings]: not a shell command; the console reads and keeps the flight dynamics pointing azimuth offset (works with the shell closed).
// shows the result sentence briefly, fetches the verdict state again and reflects it in the OT&E box of the Scenario tab
const SEAT_READ = { busy: false, note: "", failed: false, timer: 0 };   // failed: the read request itself failed (only then does the wiki observation section show a sentence)

async function seatReadSettings() {
  if (SEAT_READ.busy) return;
  SEAT_READ.busy = true;
  SEAT_READ.note = "";
  SEAT_READ.failed = false;
  clearTimeout(SEAT_READ.timer);
  if (SEAT_NODE) showSeat(SEAT_NODE);
  let note, failed = false;
  try {
    const r = await api("/api/ivv/read-settings", { method: "POST" });
    failed = !!r.error;
    if (r.error) note = sentence(r.error);
    else if (r.pointing_bias_deg == null) note = "Could not read the pointing azimuth error. It is shown as 'Not read' in operational configuration mismatch (B) on the Scenarios tab.";
    else note = "Read the pointing azimuth error. It is shown in operational configuration mismatch (B) on the Scenarios tab.";
  } catch (_) {
    note = "Could not read the settings (no response from the console server).";
    failed = true;
  }
  SEAT_READ.busy = false;
  SEAT_READ.note = note;
  SEAT_READ.failed = failed;
  SEAT_READ.timer = setTimeout(() => {
    SEAT_READ.note = "";
    SEAT_READ.failed = false;
    if (SEAT_NODE) showSeat(SEAT_NODE);
    refreshWikiObs();
  }, 8000);
  pollJudge();
  refreshWikiObs();
  if (SEAT_NODE) showSeat(SEAT_NODE);
}

// recent packets with this seat as source or destination (ARP and idle frames excluded). Searched from the end of the packets the browser keeps
function seatPackets(node, n = 60) {
  const out = [];
  for (let i = packets.length - 1; i >= 0 && out.length < n; i--) {
    const p = packets[i];
    if ((p.src === node || p.dst === node) && p.proto !== "arp" && !p.idle) out.unshift(p);
  }
  return out;
}

// this seat's traffic. Redrawn at most twice per second even when packets pour in
function drawSeatFeed() {
  if (feedTimer) return;
  feedTimer = setTimeout(() => {
    feedTimer = 0;
    const box = $("#seat-feed"), node = SEAT_NODE;
    if (!node || !$("#tab-shells").classList.contains("active")) return;
    box.classList.remove("hidden");
    box.replaceChildren(...renderFeed({ node }, SEAT_TRAFFIC, seatPackets(node),
      { name: L, proto: (k) => PROTO_LABEL[k] || k, showPackets: () => showNodePackets(node) }));
  }, 500);
}

// draws the sections below the shell (check points, DB, scenarios). Choosing a scenario at the attacker seat redraws with the same content
let seatMoreArgs = null;
function drawSeatMore(view, state, handlers) {
  seatMoreArgs = [view, state, handlers];
  const more = $("#seat-more"), kids = renderMore(view, state, handlers);
  more.classList.toggle("hidden", !kids.length);
  more.replaceChildren(...kids);
}

async function updateSeat(node, conns) {
  if (node !== SEAT_NODE) return;
  const card = $("#seat-card"), last = $("#seat-last"), more = $("#seat-more");
  const n = node ? NODES[node] : null;
  let seat = null, ivv = null, db = null;
  try {
    seat = node ? (await api(`/api/node/${encodeURIComponent(node)}/seat`)).seat : null;
    db = node ? await seatDb(node) : null;
    // verdicts and values of check points A and B, command progress at the operator seat. If a test is chosen in the Scenario tab, the same test is read
    ivv = node ? await api(`/api/ivv?view=operator${JUDGE.test ? `&test=${encodeURIComponent(JUDGE.test)}` : ""}`) : null;
    if (!WIKI_PAGES) {
      const pages = await wikiPages();
      if (pages.length) WIKI_PAGES = pages;   // if not received, fetch again next time
    }
    await flowPages();   // wiki pages in the attack flow of each scenario (shown by the attacker seat's index). Fetched only once
  } catch (_) { /* if not received, leave as is */ return; }
  if (node !== SEAT_NODE) return;
  // if the check point tile of the control status board is older than this response, refresh the tile too (so verdicts do not differ on the same screen)
  const seen = ivv && ivv.mismatch, shown = JUDGE_LAST && JUDGE_LAST.mismatch;
  if (JUDGE.view === "operator" && seen && shown && (seen.dt.label !== shown.dt.label || seen.ot.label !== shown.ot.label)) pollJudge();
  for (const box of [card, more]) box.classList.toggle("hidden", !n);
  if (!n) {
    for (const box of [last, $("#seat-feed")]) box.classList.add("hidden");
    seatKey = lastKey = moreKey = "";
    return;
  }
  drawAssume();   // assumption card: follows the current seat and the check point verdicts
  const open = !!shells[node] && shells[node].ws.readyState === WebSocket.OPEN;
  const view = { node, label: L(node), where: ZONE(n.zone), ip: n.ip || "", status: containerState(node), sys: systemOf(n),
    stages: seatStages(node, MODEL.flows), seat };
  const operator = !!(seat && !seat.paths.length);
  const state = { open, step: seatStep(ivv), canRead: !!(ivv && ivv.can_read_settings === true), reading: SEAT_READ.busy,
    readNote: SEAT_READ.note, ivv: operator ? ivv : null, mismatch: (ivv && ivv.mismatch) || null, pages: WIKI_PAGES || [],
    tactics: wikiTactics(), flowPages: flowPagesNow(), db };
  const handlers = { type: (cmd) => typeIntoShell(node, cmd), readSettings: seatReadSettings, openWiki: showWiki,
    openImpact: (page) => { tab("wiki"); openImpact(page); }, openJudge: () => tab("judge"), openCheck, openSeat, name: L,
    openDb: node.endsWith("-db") ? () => { openDb(node); tab("data"); } : null,
    // scenarios 1 · 2 of the attacker seat: flow chart (attackflow.js) and measured record (imported values if present). The scenario choice is shared with the Scenario tab
    flows: flowList, pickedFlow, flowChart,
    pickScenario: (id) => { pickFlow(id); if (seatMoreArgs) { moreKey = ""; drawSeatMore(...seatMoreArgs); } },
    scenarioRecord: (id) => impactScenarios().find((x) => x.flow === id) || null };
  const k = JSON.stringify([seat, view.status, [...view.stages], open, state.step, state.canRead, state.reading, state.readNote,
    state.mismatch && [state.mismatch.dt.label, state.mismatch.ot.label], operator && ivv.chains, operator && ivv.verdicts && ivv.verdicts.commands]);
  if (k !== seatKey) {
    seatKey = k;
    card.className = seatClass(seat);
    card.replaceChildren(...renderSeat(view, state, handlers));
  }
  const mk = JSON.stringify([node, state.mismatch, state.canRead, state.reading, state.readNote, state.pages.length, state.flowPages.size, db,
    pickedFlow(), IMPACT_IMPORT && IMPACT_IMPORT.generated]);
  if (mk !== moreKey) {
    moreKey = mk;
    drawSeatMore(view, state, handlers);
  }
  const kids = seat ? renderLast(seat, conns, state.ivv, { openJudge: openJudgeRow, showDrops, connCard, label: L(node) }) : null;
  const lk = JSON.stringify([conns.map((c) => [c.fields, c.first_t, c.last_t]), operator && ivv.chains, operator && ivv.verdicts && ivv.verdicts.commands]);
  last.classList.toggle("hidden", !kids);
  if (kids && lk !== lastKey) {
    lastKey = lk;
    last.replaceChildren(...kids);
  }
}

// ------------------------------------------------------------------ status, Wireshark
function renderNodes(status) {
  const rows = [];
  let lastSite = null;
  for (const n of MODEL.nodes.filter((x) => x.realization === "docker")) {
    // when the cluster (site) changes, insert a group row; the zone cell shows only the level name without the cluster name
    const site = (MODEL.zone_info && MODEL.zone_info[n.zone] && MODEL.zone_info[n.zone].site_name) || "";
    if (site !== lastSite) {
      rows.push(el("tr", { class: "grp" }, el("td", { colspan: 7 }, site || "Other")));
      lastSite = site;
    }
    const zoneFull = ZONE(n.zone);
    const zone = site && zoneFull.startsWith(`${site} · `) ? zoneFull.slice(site.length + 3) : zoneFull;
    const st = status ? status.containers[n.id] || "None" : "";
    const up = st.startsWith("Up");
    const wired = status ? status.wired[n.id] : false;
    const traffic = (status && status.traffic && status.traffic[n.id]) || [0, 0];
    let state = "Checking";
    let cls = "";
    if (status) {
      state = up ? "Running" : st === "None" ? "No container" : "Off";   // the raw docker status text shows on hover
      cls = up ? "ok" : "bad";
      if (up && !wired) {
        state = "Not connected";
        cls = "warn";
      }
    }
    rows.push(el("tr", { class: NODE_DETAIL === n.id ? "sel" : "" },
      el("td", { title: n.id }, L(n.id)),
      el("td", {}, zone),
      el("td", { class: "mono" }, n.ip || ""),
      el("td", {}, el("span", { class: `state ${cls}`, title: tr(st) }, state)),
      el("td", { class: "num" }, fmtCount(traffic[0])),
      el("td", { class: "num" }, fmtCount(traffic[1])),
      el("td", { class: "btns" },
        el("button", { onclick: () => openNodeDetail(n.id) }, "Details"),
        el("button", { onclick: () => openShellTab(n.id) }, "Shell"),
        el("button", { onclick: () => showNodePackets(n.id) }, "Packets"))));
  }
  $("#nodes-body").replaceChildren(...rows);
}

// ------------------------------------------------------------------ node details (traffic per container)
// packets the console saw in observation-point pcaps, counted per node (/api/node). The same packet is counted once
let NODE_DETAIL = null;   // open node ID


function trafficCell(c) {
  return c ? `${fmtCount(c[0])} (${fmtBytes(c[1])})` : "–";
}

function renderNodeDetail(d) {
  const n = NODES[d.node];
  const box = $("#node-detail");
  const protos = [...new Set([...Object.keys(d.sent), ...Object.keys(d.recv)])].sort();
  const trafficRows = protos.map((p) => el("tr", {},
    el("td", {}, el("span", { class: `badge ${p}` }, PROTO_LABEL[p] || p)),
    el("td", { class: "num" }, trafficCell(d.sent[p])),
    el("td", { class: "num" }, trafficCell(d.recv[p]))));
  const most = Math.max(1, ...d.peers.map((x) => x.sent + x.recv));
  const peerRows = d.peers.map((x) => el("li", {},
    el("span", { class: "peer-name", title: NODES[x.node] ? x.node : "Address outside the model" },
      L(x.node), NODES[x.node] ? "" : el("i", { class: "peer-outside" }, " (outside model)")),
    el("span", { class: "peer-bar" },
      el("i", { class: "sent", style: `width:${(100 * x.sent) / most}%` }),
      el("i", { class: "recv", style: `width:${(100 * x.recv) / most}%` })),
    el("span", { class: "num muted" }, `Sent ${fmtCount(x.sent)} · received ${fmtCount(x.recv)}`)));
  const flowRows = d.flows.map((f) => {
    const out = f.src === d.node;
    const v = flowVerdict(f, f.result);
    return el("tr", { title: `Policy flow ${f.id}`, onmouseenter: () => GRAPH && GRAPH.showPath(f.src, f.dst, v.tone), onmouseleave: () => GRAPH && GRAPH.clearPath() },
      el("td", {}, out ? `→ ${L(f.dst)}` : `← ${L(f.src)}`),
      el("td", { class: "mono" }, f.port),
      el("td", {}, el("span", { class: `expect ${f.expect}` }, f.expect === "allow" ? "Allow" : "Block")),
      el("td", {}, el("span", { class: `res ${v.cls}` }, v.text)),
      el("td", { class: "btns" }, el("button", { onclick: () => runFlow(f.id) }, "Send")));
  });
  const facts = n ? [["Address", n.ip], ["MAC", n.mac], ["Gateway", n.gateway], ["TAP", n.tap]].filter(([, v]) => v) : [];
  const docker = n && n.realization === "docker";
  const span = d.first_t === null ? "" : `Observed span: simulation ${d.first_t.toFixed(0)}–${d.last_t.toFixed(0)} s`;
  const zoneLevel = n && MODEL.zone_info && MODEL.zone_info[n.zone] ? MODEL.zone_info[n.zone].level : null;
  box.replaceChildren(
    el("header", {},
      el("div", {},
        el("h4", {}, L(d.node)),
        // the design document's function description (mixed English and abbreviations) is not shown as text, only on hover
        el("div", { class: "muted", title: (n && n.function) || "" }, el("span", { class: "mono" }, d.node),
          `, ${[n && ZONE(n.zone), docker ? "real container" : "INET simulation"].filter(Boolean).join(", ")}`)),
      el("div", { class: "btns" },
        ...(docker ? [el("button", { onclick: () => openShellTab(d.node) }, "Open shell")] : []),
        ...(n && isEndHost(n) ? [el("button", { onclick: () => showNodePackets(d.node) }, "Node packets")] : []),
        ...(d.node.endsWith("-db") && docker ? [el("button", { onclick: () => { openDb(d.node); tab("data"); } }, "View DB content")] : []),
        el("button", { onclick: closeNodeDetail, "aria-label": "Close node details" }, "Close"))),
    ...[systemCard(n, zoneLevel, POLICY_OPEN)].filter(Boolean),
    ...(facts.length ? [el("dl", { class: "node-facts" }, ...facts.flatMap(([k, v]) => [el("dt", {}, k), el("dd", {}, v)]))] : []),
    ...(docker ? nodeCommandSection(d.node) : []),   // things to try: placed before the summary and table (action first)
    ...connSection(d.conns || []),
    ...(span ? [el("p", { class: "muted detail-span" }, span)] : []),
    protos.length
      ? el("table", { class: "status-table traffic" },
        el("thead", {}, el("tr", {}, el("th", {}, "Type"), el("th", {}, "Sent"), el("th", {}, "Received"))),
        el("tbody", {}, ...trafficRows))
      : el("p", { class: "muted" }, "No packets of this node at the observation points yet. Start the simulation and run commands in the shell."),
    ...(peerRows.length ? [el("h5", {}, "Peers"), el("ul", { class: "peers" }, ...peerRows)] : []),
    ...(POLICY_OPEN && flowRows.length ? [el("h5", {}, "Connections of this node in the network policy table"),
      el("table", { class: "status-table" }, el("tbody", {}, ...flowRows))] : []),
    ...nos3Section(d.node));
}

// NOS3 segment in node details: figures of the NOS3 link segments this node sends or receives (same values as the NOS3 tab)
function nos3Section(node) {
  if (!NOS3) return [];
  const hops = [...NOS3.up.map((h) => [h, "Uplink"]), ...NOS3.down.map((h) => [h, "Downlink"])]
    .map(([h, dir]) => [h, dir, stepOf(h.flow, h.site)]).filter(([, , st]) => st && (st.from === node || st.to === node));
  if (!hops.length) return [];
  const pctOf = (r) => (r === null || r === undefined ? "–" : `${(100 * r).toFixed(r < 0.1 ? 1 : 0)}%`);
  return [el("h5", {}, "NOS3 link stages"),
    el("table", { class: "status-table" },
      el("thead", {}, el("tr", {}, el("th", {}, "Stage"), el("th", {}, "Observation point"), el("th", { class: "num" }, "Total"), el("th", { class: "num" }, "Per s"), el("th", { class: "num" }, "vs previous stage"))),
      el("tbody", {}, ...hops.map(([h, dir, st]) => el("tr", { title: `Policy flow ${h.flow}` },
        el("td", {}, `${dir} · ${st.title}`, el("small", { class: "muted", style: "display:block" }, st.spec || "")),
        el("td", {}, viewBadge(st.view), ` ${MODEL.pcaps[h.site] || h.site}`),
        el("td", { class: "num" }, fmtCount(h.count)),
        el("td", { class: "num" }, h.rate.toFixed(1)),
        el("td", { class: "num" }, pctOf(h.ratio)))))),
    el("div", { class: "btns", style: "margin-top:6px" }, el("button", { class: "small", onclick: () => tab("nos3") }, "View the full path in the NOS3 tab"))];
}

// command area of node details: commands to copy and paste into the shell (flows, network, devices). Browsable without a shell
function nodeCommandSection(node) {
  const cmds = quickCache[node];
  if (cmds === undefined) return [el("h5", {}, "Shell commands"), el("p", { class: "muted" }, "Loading commands…")];
  if (!cmds.length) return [];
  const onType = shells[node] && shells[node].ws.readyState === WebSocket.OPEN ? (cmd) => typeIntoShell(node, cmd) : null;
  return [el("h5", {}, "Shell commands"),
    el("div", { class: "cmd-box" }, ...commandGroups(cmds, onType))];
}

async function refreshNodeDetail() {
  if (!NODE_DETAIL) return;
  const d = await api(`/api/node/${encodeURIComponent(NODE_DETAIL)}`);
  if (d.node === NODE_DETAIL) renderNodeDetail(d);
}

function openNodeDetail(node) {
  NODE_DETAIL = node;
  if (GRAPH) GRAPH.select(node);
  $("#node-detail").classList.remove("hidden");
  tab("nodes");
  refreshNodeDetail();
  if (NODES[node] && NODES[node].realization === "docker") loadCommands(node).then(() => NODE_DETAIL === node && refreshNodeDetail());
}

function closeNodeDetail() {
  NODE_DETAIL = null;
  if (GRAPH) GRAPH.select(null);
  $("#node-detail").classList.add("hidden");
}

// control status tile. state: ok (normal) · seen (observed) · warn · bad · off (colour), value: state word, sub: one sentence
// one tile: state colour, state word, one sentence. If value is an array, its elements go into the word cell (A and B markers of the check points).
// the folded summary cell (#board-mini) is kept in line with the same state and word
function setTile(sel, state, value, sub = "", words = "") {
  const box = $(sel);
  if (!box) return;
  box.dataset.state = state || "off";
  const val = box.querySelector(".pv-val"), text = Array.isArray(value) ? words : value;
  if (Array.isArray(value)) {
    if (val.dataset.sig !== words) { val.dataset.sig = words; val.replaceChildren(...value); }
  } else setText(val, value);   // highlight only when the state word changes
  const line = box.querySelector(".pv-sub");
  if (line.textContent !== sub) line.textContent = sub;   // numbers in the sentence change constantly, so they are not highlighted
  const chip = document.querySelector(`.mini-chip[data-for="${box.id}"]`);
  if (chip) {
    chip.dataset.state = state || "off";
    chip.classList.toggle("hidden", box.classList.contains("hidden"));
    const b = chip.querySelector("b");
    if (b.textContent !== text) b.textContent = text;
  }
}

let LAST_STATUS = null;    // last /api/status
let TAP_SIZE = {};         // observation point → previous pcap size
let TAP_ACTIVE = new Set(); // observation points that recorded packets since the last status request
let WS_DOWN = false;       // whether the packet connection to the console server is lost
let LAST_DROP = null;      // latest drop the screen saw {at, fw, what}

// M&S network: whether packets of real containers go through the modelled network
function renderNetTile() {
  const s = LAST_STATUS;
  if (!s) return;
  const total = Object.keys(s.containers).length;
  const up = Object.values(s.containers).filter((v) => v.startsWith("Up")).length;
  const wired = Object.values(s.wired).filter(Boolean).length;
  const taps = Object.keys(s.pcaps || {}).length;
  const st = simState(s);
  let state = "ok", word = "Real packets passing";
  if (WS_DOWN) [state, word] = ["bad", "Packet feed lost"];
  else if (up < total) [state, word] = [up ? "warn" : "bad", `Containers stopped: ${total - up}`];
  else if (wired < total) [state, word] = ["bad", `Not connected: ${total - wired}`];
  else if (st.key !== "running") [state, word] = [st.key === "off" ? "off" : "warn", st.text];
  const sub = st.key === "running"
    ? `Containers ${wired}/${total} connected · observation points ${TAP_ACTIVE.size}/${taps} receiving · ${RATE_TEXT}`
    : `Containers ${wired}/${total} connected · packets are not passing the network · total ${fmtCount(s.packets)}`;
  setTile("#pv-net", state, word, sub);
}

// boundary control: what the firewall dropped. A drop means the control worked (observed); only block failed is a danger
function renderGuardTile() {
  const { fw, fwTotal } = dropSplit();
  const breached = MODEL ? MODEL.flows.filter((f) => f.expect === "deny" && flowStatus(f) === "FAIL") : [];
  if (breached.length) {
    setTile("#pv-guard", "bad", `Block failed: ${breached.length}`, `${flowRoute(breached[0])}${breached.length > 1 ? ` and ${breached.length - 1} more` : ""}`);
  } else if (fwTotal) {
    const last = LAST_DROP ? `Last ${LAST_DROP.at} ${LAST_DROP.fw} · ${LAST_DROP.what}` : fw.map(([k, n]) => `${L(k)} ${fmtCount(n)}`).join(", ");
    setTile("#pv-guard", "seen", `Blocked ${fmtCount(fwTotal)}`, `Firewalls ${fw.length} · ${last}`);
  } else {
    setTile("#pv-guard", "off", "No block records", "No connection outside the allow rules was observed");
  }
}

// check points: two mismatch verdicts (A release, B operational settings)
function renderCheckTile() {
  const m = JUDGE_LAST && JUDGE_LAST.mismatch;
  if (!m) return setTile("#pv-check", "off", tr("Not checked"), "No comparison result received yet");
  const a = (m.dt || {}).label || "Not checked", b = (m.ot || {}).label || "Not checked";
  const state = a === "Mismatch" || b === "Mismatch" ? "bad" : a === "Match" && b === "Match" ? "ok" : a === "Match" || b === "Match" ? "seen" : "off";
  const ap = (JUDGE_LAST.unit || {}).approved || {};
  // word cell: per A and B a marker (same shape as the V-model marker, colour = that verdict) and the verdict word
  const tone = { "Match": "ok", "Mismatch": "diff" };
  const pair = (letter, word) => el("span", { class: "pv-pair" }, el("span", { class: `vm-pin still ${tone[word] || "off"}` }, el("i", {}, letter)), tr(word));
  setTile("#pv-check", state, [pair("A", a), pair("B", b)], ap.release ? `Approved baseline ${ap.release} · mission profile ${ap.profile}` : "", `A ${tr(a)} · B ${tr(b)}`);
}

function renderLoopTile(loop) {
  if (loop.running) setTile("#pv-loop", loop.fail > loop.ok ? "warn" : "ok", "Sending", `Succeeded ${fmtCount(loop.ok)} · failed ${fmtCount(loop.fail)}`);
  else setTile("#pv-loop", "off", "Off", "Normal operations connections are not being sent repeatedly");
}

// ------------------------------------------------------------------ simulation clock
// a live process alone does not tell: if the time limit was reached (Qtenv dialog) or ▶▶ was not pressed, the network is stopped
function fmtClock(sec) {
  const t = Math.max(0, Math.floor(sec));
  return `${Math.floor(t / 3600)}:${pad2(Math.floor((t % 3600) / 60))}:${pad2(t % 60)}`;
}

function simState(s) {
  const c = s.sim_clock || {};
  if (!s.sim) return { key: "off", cls: "bad", text: "Simulation off", hint: s.sim_block ? "" : "Start it with [Start M&S simulation]" };
  if (c.limit && c.t >= c.limit - 0.5) {
    return { key: "ended", cls: "warn", text: "Simulation ended",
      hint: `Reached the time limit ${fmtClock(c.limit)}. Close the dialog in the M&S window and start again` };
  }
  if (typeof c.idle_s === "number" && c.idle_s > c.idle_limit_s) {
    return { key: "stalled", cls: "warn", text: "Simulation stalled",
      hint: `No new packets for ${Math.round(c.idle_s)} s. ${s.sim === "Qtenv" ? "Press ▶▶ (Fast) in the M&S window" : "This run has no window, so check sim.log in the run folder"}` };
  }
  return { key: "running", cls: "ok", text: `Simulation running (${s.sim === "Qtenv" ? "M&S window" : "no window"})`, hint: "" };
}

let simStartUntil = 0;   // time (ms) until which both buttons stay locked after pressing start. Released when s.sim appears in the status
let simAttemptMsg = "";   // reason start was refused or failed. Cleared on the next attempt or state change
let simNoticeKey = null;

// shows the reason it cannot start next to the button, and locks both start buttons meanwhile
function renderSimNotice(s) {
  const key = `${s.sim || ""}|${s.sim_block || ""}`;
  if (simNoticeKey !== null && simNoticeKey !== key) simAttemptMsg = "";
  simNoticeKey = key;
  const blocked = !s.sim && s.sim_block ? s.sim_block : "";
  if (s.sim) simStartUntil = 0;
  const starting = !s.sim && Date.now() < simStartUntil;   // so pressing twice does not start two
  const msg = s.sim ? "" : simAttemptMsg || (starting ? "Starting…" : blocked);
  const notice = $("#sim-notice");
  notice.textContent = msg;
  notice.hidden = !msg;
  for (const b of [$("#btn-qtenv"), $("#btn-sim-start")]) {
    b.dataset.title ??= b.title;
    b.disabled = !!blocked || starting;
    b.title = blocked || b.dataset.title;
  }
}

let SIM_KEY = "running";   // simulation state (running·stalled·ended·off). The space segment strip picks its note from it
let SIM_T = 0;             // last simulation time received (s). The wiki observation section measures the time since the last frame
let simSeen = null;

function renderSimClock(s) {
  const st = simState(s);
  SIM_KEY = st.key;
  if (simSeen !== null && simSeen !== st.key) pushEvent(st.key === "running" ? "ok" : "warn", st.text);
  simSeen = st.key;
  const c = s.sim_clock || {};
  SIM_T = c.t || 0;
  $("#simclock").className = `simclock ${st.cls}`;
  $("#sim-state").textContent = st.text;
  $("#sim-time").textContent = c.limit ? `${fmtClock(c.t)} / ${fmtClock(c.limit)}` : fmtClock(c.t || 0);
  $("#sim-bar").firstElementChild.style.width = c.limit ? `${Math.min(100, (100 * c.t) / c.limit)}%` : "0";
  $("#sim-bar").classList.toggle("hidden", !c.limit);
  $("#sim-hint").textContent = st.hint;
  $("#btn-sim-stop").hidden = !s.sim;
  $("#btn-qtenv").hidden = $("#btn-sim-start").hidden = !!s.sim;
  renderSimNotice(s);
  const warn = $("#flow-warn");
  warn.textContent = st.key === "running" ? "" : `${st.text}: connections cannot pass the network model, so send results now are not valid. ${st.hint}`;
  warn.classList.toggle("hidden", st.key === "running");
  return st;
}

function renderChips(s) {
  // if an observation point's pcap grew since the last request, that observation point is recording packets
  const active = new Set();
  for (const [k, size] of Object.entries(s.pcaps || {})) {
    if (k in TAP_SIZE && size > TAP_SIZE[k]) active.add(k);
    TAP_SIZE[k] = size;
  }
  TAP_ACTIVE = active;
  LAST_STATUS = s;
  WS_DOWN = false;
  renderNetTile();
  renderGuardTile();
  renderCheckTile();
  renderLoopTile(s.loop);
}

const runText = (run) => run || "No run record";

let flowKey = "";   // check whether the results from the server changed

async function poll() {
  try {
    const s = await api("/api/status");
    renderChips(s);
    renderSimClock(s);
    $("#btn-loop").textContent = s.loop.running ? "Stop business traffic" : "Start business traffic";
    $("#run").textContent = runText(s.run);
    renderNodes(s);
    refreshNodeDetail();
    renderDrops(s);
    renderKinds();
    if (GRAPH) GRAPH.setStatus(s);
    const key = JSON.stringify(s.flow_results);
    if (key !== flowKey) {
      flowKey = key;
      for (const id of Object.keys(flowResults)) delete flowResults[id];   // when the run changes, the server clears its counts
      Object.assign(flowResults, s.flow_results);
      flowsChanged();
    }
    flowQuiet = false;   // the first response brought results already present. From now on changed result chips are highlighted
  } catch (e) {
    $("#simclock").className = "simclock bad";
    $("#sim-state").textContent = "No response from the console server";
    $("#sim-hint").textContent = "Check that console/run.sh is running";
  }
}

function tab(name) {
  if (name === "flows") name = "judge";   // name from when it was the Policy tab
  document.querySelectorAll(".tabs button").forEach((b) => b.classList.toggle("active", b.dataset.tab === name));
  document.querySelectorAll(".tab").forEach((t) => t.classList.toggle("active", t.id === `tab-${name}`));
  if (name === "judge") {
    showAttackFlow();
    renderFlows();
    clearTimeout(JUDGE.loop);   // drop the slow timer used while hidden and continue right away on a 2 s cycle
    judgeLoop();
  }
  if (name === "nos3") pollNos3();
  if (name === "sat") {
    drawSat();
    pollTrends();
  }
  if (name === "data") loadData();
  if (name === "wiki") {
    openWiki();
    clearTimeout(JUDGE.loop);   // the observation section uses the check point values: drop the slow timer and continue on a 5 s cycle
    judgeLoop();
  } else leaveWiki();
  if (name === "shells") {
    const open = Object.entries(shells).find(([, s]) => s.box.classList.contains("active"));
    if (open) activateShell(open[0]);   // if the shell is open, this side also fetches the seat card once
    else showSeat($("#shell-node").value);
  } else if (GRAPH) GRAPH.select(NODE_DETAIL);   // clear the seat the Shell tab marked on the graph
}

// opens the Scenario tab and goes to a check point card (dt = A, ot = B). Cards are drawn after /api/ivv arrives, so wait briefly before looking
function openCheck(key) {
  tab("judge");
  let tries = 0;
  const go = () => {
    const box = document.getElementById(`m-box-${key}`);
    if (box) box.scrollIntoView({ block: "center", behavior: "smooth" });
    else if (++tries < 10) setTimeout(go, 200);
  };
  go();
}

// opens the Wiki tab and shows one page (and a position in it)
function showWiki(page, anchor) {
  tab("wiki");
  openWiki(page, anchor);
}

// ------------------------------------------------------------------ space segment (elevation strip)
// the server (/api/space) gives elevation samples and passes computed with the same orbit formula as the FDS container. Times are seconds relative to the moment received.
// fetched every 5 s; in between, the "now" line and the remaining time move by the time elapsed since receipt
let SPACE = null;    // last /api/space received (null without a scenario)
let spaceAt = 0;     // performance.now() at the moment received
let spaceWall = 0;   // wall clock at the moment received (Date.now())

const NOS3_OFFSET_OK_S = 0.1; // normal if the NOS3 time difference is below this


function fmtDur(sec) {
  const s = Math.max(0, Math.round(sec)), h = Math.floor(s / 3600), m = Math.floor((s % 3600) / 60);
  return h ? `${h}:${pad2(m)}:${pad2(s % 60)}` : `${m}:${pad2(s % 60)}`;
}

function elevationAt(t) {   // samples are joined by straight lines
  const tr = SPACE.track;
  for (let i = 1; i < tr.length; i++) {
    if (tr[i][0] >= t) {
      const [ta, ea] = tr[i - 1], [tb, eb] = tr[i];
      return ea + ((eb - ea) * (t - ta)) / (tb - ta);
    }
  }
  return tr[tr.length - 1][1];
}

async function pollSpace() {
  try {
    const s = await api("/api/space");
    SPACE = s.available ? s : null;
    spaceAt = performance.now();
    spaceWall = Date.now();
  } catch (e) {
    SPACE = null;
  }
  $("#pass").classList.toggle("hidden", !SPACE);
  $("#contact").classList.toggle("hidden", !SPACE);
  if (SPACE && !$("#pass-view").childElementCount) $("#pass-view").append(viewBadge("ground"));
  if (!$("#sat-status-view").childElementCount) $("#sat-status-view").append(viewBadge("sat"));
  $("#tab-btn-sat").classList.toggle("hidden", !SPACE);
  renderSpace();
  refreshWikiObs();   // pass and antenna pointing for the wiki tab's observation section
}

function drawSat() {
  if (!$("#tab-sat").classList.contains("active")) return;
  const dt = SPACE ? (performance.now() - spaceAt) / 1000 : 0;
  renderSat({ health: $("#sat-health"), now: $("#sat-now"), sky: $("#sat-sky"), map: $("#sat-map"), status: $("#sat-status"),
    trends: $("#sat-trends") },
  { sp: SPACE, dt, nowMs: spaceWall + dt * 1000, clock, dayClock, status: NOS3 && NOS3.status, trends: TRENDS,
    simOn: SIM_KEY === "running" });
}

// telemetry trends and GPS track of the Satellite tab (/api/nos3/trends). Fetched only while the tab is visible
let TRENDS = null;
async function pollTrends() {
  if (!NOS3 || !$("#tab-sat").classList.contains("active")) return;
  try {
    const r = await api("/api/nos3/trends");
    TRENDS = r.available ? r : null;
  } catch (e) {
    return;
  }
  drawSat();
}

// to the next pass (experiment management operation): moves only the orbit time. NOS3 is realigned by follow over about 40 s
async function skipToNextPass() {
  const b = $("#btn-next-pass");
  b.disabled = true;
  try {
    const r = await api("/api/space/next-pass", { method: "POST" });
    if (r.ok) pushEvent("info", `Skipped to the next pass · orbit time +${Math.round(r.skipped_s / 60)} min · contact starts in about ${r.aos_in_s} s`);
    else pushEvent("bad", `Could not skip to the next pass: ${r.error}`);
    await pollSpace();
  } finally {
    b.disabled = false;
  }
}

function renderSpace() {
  drawSat();
  if (!SPACE) return;
  const dt = (performance.now() - spaceAt) / 1000;
  const cur = SPACE.passes.find((p) => p.aos <= dt && dt < p.los);
  const next = SPACE.passes.find((p) => p.aos > dt);
  const elNow = elevationAt(dt).toFixed(1);
  const far = !cur && !next ? SPACE.next_far : null;
  let label, big, radio;
  if (cur) {
    label = "In contact · ends in";
    big = fmtDur(cur.los - dt);
    radio = `In contact, elevation ${elNow}°`;
  } else if (next) {
    label = `Until next pass ${clock(next.aos).slice(0, 5)}`;
    big = fmtDur(next.aos - dt);
    radio = "Below horizon";
  } else if (far) {
    label = `Next pass ${dayClock(far.aos)}`;
    big = fmtLong(far.aos - dt);
    radio = "Below horizon";
  } else {
    label = "Next pass";
    big = "None within 36 h";
    radio = "Below horizon";
  }
  // to the next pass: only when there is no pass, the next pass is more than 2 minutes away, the simulation is running, and the running model supports changing the orbit time.
  // hidden while a judgment test runs (it would break the pass geometry shared with the baseline test; the server also refuses with 409)
  const waitS = next ? next.aos - dt : far ? far.aos - dt : null;
  const judging = !!(JUDGE_LAST && JUDGE_LAST.active);
  $("#btn-next-pass").classList.toggle("hidden",
    !SPACE.can_skip || !!cur || SIM_KEY !== "running" || waitS === null || waitS <= 120 || judging);
  const live = !!cur;
  if (passSeen !== null && passSeen !== live) {
    pushEvent(live ? "info" : "note", live ? `Satellite contact started (AOS) · maximum elevation ${cur.max_el}° expected` : "Satellite contact ended (LOS)");
  }
  passSeen = live;
  $("#pass").classList.toggle("live", !!cur);
  $("#contact").classList.toggle("live", !!cur);
  $("#contact-label").textContent = label;
  $("#contact-time").textContent = big;
  renderPassText(dt, elNow);
  if (GRAPH) GRAPH.setRadio(!!cur, radio);
  drawStrip(dt);
  drawSky(dt);
  renderNos3(SPACE.nos3);
}

let passSeen = null;

// relative seconds → "11/19 02:14" ("02:14" if today)
function dayClock(t) {
  const d = new Date(spaceWall + t * 1000), today = new Date();
  const hm = `${pad2(d.getHours())}:${pad2(d.getMinutes())}`;
  return d.toDateString() === today.toDateString() ? hm : `${d.getMonth() + 1}/${d.getDate()} ${hm}`;
}

function fmtLong(sec) {   // "8 h 42 min", "42 min"
  const m = Math.round(sec / 60), h = Math.floor(m / 60);
  return h ? `${h} h ${m % 60} min` : `${m} min`;
}

function clock(t) {   // relative seconds → wall clock time of this browser
  const d = new Date(spaceWall + t * 1000);
  return `${pad2(d.getHours())}:${pad2(d.getMinutes())}:${pad2(d.getSeconds())}`;
}

// ---- pass strip and sky map (strip and polar taken from the mock-up 2026-11-29-console-ivv.html). Times are seconds relative to the moment received
const STRIP_H = 162, STRIP_NEAR_BEFORE_S = 1800, STRIP_NEAR_AFTER_S = 9000;
let STRIP_COLORS = null, STRIP_COLORS_THEME = null;

function stripColors() {   // read again when the theme changes
  const theme = document.documentElement.dataset.theme || "dark";
  if (STRIP_COLORS && STRIP_COLORS_THEME === theme) return STRIP_COLORS;
  const cs = getComputedStyle(document.documentElement), v = (n) => cs.getPropertyValue(n).trim();
  STRIP_COLORS_THEME = theme;
  STRIP_COLORS = { sky: v("--sky"), ground: v("--ground"), star: v("--star"), line: v("--steel"), faint: v("--faint"),
    rule: v("--rule"), ink: v("--ink"), cyan: v("--standby") };
  return STRIP_COLORS;
}

function spanText(s) {   // "2 h 5 min"
  const h = Math.floor(s / 3600), m = Math.round(s / 60) % 60;
  return `${h ? `${h} h ` : ""}${m} min`;
}

function stripStars(w, h, C) {   // fixed seed, so it is the same every time it is drawn
  let seed = 11, out = "";
  const r = () => { seed = (seed * 9301 + 49297) % 233280; return seed / 233280; };
  for (let i = 0; i < 46; i++) {
    const x = r() * w, y = 4 + r() * (h - 12), k = r();
    out += `<circle cx="${x.toFixed(1)}" cy="${y.toFixed(1)}" r="${(0.5 + k * 0.8).toFixed(2)}" fill="${C.star}" opacity="${(0.18 + k * 0.45).toFixed(2)}"/>`;
  }
  return out;
}

function satGlyph(x, y, C) {
  return `<g transform="translate(${x.toFixed(1)} ${y.toFixed(1)}) rotate(-24)"><rect x="-2.4" y="-2.4" width="4.8" height="4.8" fill="${C.ink}"/>` +
    `<rect x="-9" y="-1.5" width="5.2" height="3" fill="${C.cyan}"/><rect x="3.8" y="-1.5" width="5.2" height="3" fill="${C.cyan}"/></g>`;
}

function stripRuns(pts, thr) {   // spans where the elevation is at least thr (edges interpolated linearly)
  const out = [];
  let cur = null;
  const cross = (o, q) => [o[0] + ((q[0] - o[0]) * (thr - o[1])) / (q[1] - o[1]), thr];
  for (let i = 0; i < pts.length; i++) {
    const q = pts[i], up = q[1] >= thr;
    if (up && !cur) {
      cur = [];
      if (i > 0) cur.push(cross(pts[i - 1], q));
    }
    if (up) cur.push(q);
    if (!up && cur) {
      cur.push(cross(pts[i - 1], q));
      out.push(cur);
      cur = null;
    }
  }
  if (cur) out.push(cur);
  return out;
}

function stripTrack(pts, X, Y, C, mask) {
  const d = (r) => r.map((q, i) => `${i ? "L" : "M"}${X(q[0]).toFixed(1)} ${Y(q[1]).toFixed(1)}`).join("");
  let out = `<path d="${d(pts)}" fill="none" stroke="${C.faint}" stroke-width="1.2" stroke-dasharray="3 4"/>`;
  for (const r of stripRuns(pts, 0)) out += `<path d="${d(r)}" fill="none" stroke="${C.faint}" stroke-width="1.4"/>`;
  const ym = Y(mask).toFixed(1);
  for (const r of stripRuns(pts, mask)) {
    out += `<path d="${d(r)}L${X(r[r.length - 1][0]).toFixed(1)} ${ym}L${X(r[0][0]).toFixed(1)} ${ym}Z" fill="${C.cyan}" fill-opacity=".18"/>`;
    out += `<path d="${d(r)}" fill="none" stroke="${C.cyan}" stroke-width="2"/>`;
  }
  return out;
}

// strip drawing: one near window (now −30 min to +2 h 30 min). If the next pass is outside it, break and add 15 min around that pass after "N h M min skipped"
function drawStrip(dt) {
  const box = $("#pass-track"), C = stripColors();
  const W = Math.max(240, Math.round(box.clientWidth)), H = STRIP_H, top = 22, yH = 110, yG = 138, yAx = 156;
  const mask = SPACE.mask;
  const Y = (e) => (e >= 0 ? yH - (yH - top) * Math.sqrt(Math.min(90, e) / 90) : yH + (yG - yH) * Math.min(1, -e / 90));
  const target = SPACE.next || SPACE.next_far;
  const ft = SPACE.far_track && SPACE.far_track.length ? SPACE.far_track : null;
  const a0 = dt - STRIP_NEAR_BEFORE_S;
  let a1 = dt + STRIP_NEAR_AFTER_S;
  // if the far pass touches or overlaps the end of the near window, join into one window without a break
  const joined = !!ft && ft[0][0] <= a1;
  const far = !!ft && !joined && !!target;
  let near = SPACE.track;
  if (joined) {
    a1 = Math.max(a1, ft[ft.length - 1][0]);
    const lastT = near[near.length - 1][0];
    near = near.concat(ft.filter(([t]) => t > lastT));
  }
  const brk = far ? 34 : 0, wB = far ? Math.round(W * 0.2) : 0, wA = W - 20 - brk - wB;
  const XA = (t) => 10 + ((t - a0) / (a1 - a0)) * wA;
  const b0 = far ? target.aos - 900 : 0, b1 = far ? target.los + 900 : 1;
  const XB = (t) => 10 + wA + brk + ((t - b0) / (b1 - b0)) * wB;
  const hm = (t) => dayClock(t);
  let g = `<rect width="${W}" height="${yH}" fill="${C.sky}"/>${stripStars(W, yH, C)}`;
  g += `<rect y="${yH}" width="${W}" height="${H - yH}" fill="${C.ground}"/>`;
  const ym = Y(mask);
  g += `<line x1="0" x2="${W}" y1="${ym}" y2="${ym}" stroke="${C.line}" stroke-opacity=".35" stroke-dasharray="2 4"/>`;
  g += `<text x="${W - 6}" y="${ym - 4}" text-anchor="end" font-size="10.5" fill="${C.faint}">Mask ${mask}°</text>`;
  const hx = 10 + wA + brk / 2;
  g += `<line x1="0" x2="${far ? hx - 9 : W}" y1="${yH}" y2="${yH}" stroke="${C.line}" stroke-opacity=".6"/>`;
  if (far) {
    g += `<line x1="${hx + 9}" x2="${W}" y1="${yH}" y2="${yH}" stroke="${C.line}" stroke-opacity=".6"/>`;
    g += `<path d="M${hx - 9} ${yH + 6}l6 -12M${hx + 3} ${yH + 6}l6 -12" stroke="${C.line}" stroke-opacity=".8"/>`;
    g += `<text x="${hx}" y="${yAx}" text-anchor="middle" font-size="10.5" fill="${C.faint}">${spanText(b0 - a1)} omitted</text>`;   // the far section starts 15 min before the pass
  }
  g += `<text x="6" y="${yH - 5}" font-size="10.5" fill="${C.faint}">Horizon</text>`;
  g += stripTrack(near.filter(([t]) => t >= a0 && t <= a1), XA, Y, C, mask);
  if (far) g += stripTrack(ft.filter(([t]) => t >= b0 && t <= b1), XB, Y, C, mask);
  const all = SPACE.passes.slice();
  if (target && !all.some((p) => p.aos === target.aos)) all.push(target);
  for (const p of all) {
    const inA = p.los > a0 && p.aos < a1, inB = far && p.aos === target.aos;
    if (!inA && !inB) continue;
    const X = inA ? XA : XB, x = X((p.aos + p.los) / 2), y = Y(p.max_el);
    g += `<text x="${x.toFixed(1)}" y="${(y - 8).toFixed(1)}" text-anchor="middle" font-size="11" font-weight="600" fill="${C.ink}">${hm(p.aos)}</text>`;
    g += `<text x="${x.toFixed(1)}" y="${(y - 21).toFixed(1)}" text-anchor="middle" font-size="10.5" fill="${C.cyan}">Max ${p.max_el}°</text>`;
  }
  const wallS = spaceWall / 1000;
  for (let t = Math.ceil((wallS + a0) / 3600) * 3600 - wallS; t <= a1; t += 3600) {   // wall clock hour ticks
    const x = XA(t);
    if (x < 30 || x > wA + 10) continue;
    g += `<line x1="${x}" x2="${x}" y1="${yG}" y2="${yG + 4}" stroke="${C.faint}"/><text x="${x}" y="${yAx}" text-anchor="middle" font-size="10.5" fill="${C.faint}">${clock(t).slice(0, 5)}</text>`;
  }
  const nx = XA(dt);
  g += `<line x1="${nx}" x2="${nx}" y1="8" y2="${yG}" stroke="${C.ink}" stroke-opacity=".55"/>`;
  g += `<text x="${nx + 5}" y="${yG - 6}" font-size="11" font-weight="600" fill="${C.ink}">Now ${clock(dt).slice(0, 5)}</text>`;
  g += satGlyph(nx, Y(elevationAt(dt)), C);
  box.setAttribute("viewBox", `0 0 ${W} ${H}`);
  box.innerHTML = g;
}

// sky map: the path the satellite takes in the current pass, or else the next pass, drawn on the ground station's sky
function drawSky(dt) {
  const box = $("#pass-sky"), C = stripColors(), cap = $("#pass-sky-cap"), p = SPACE.sky_pass;
  if (!p || !SPACE.sky || SPACE.sky.length < 2) {
    box.innerHTML = "";
    cap.textContent = "";
    return;
  }
  const S = 120, cx = 60, cy = 58, R = 48;
  box.setAttribute("viewBox", `0 0 ${S} ${S}`);
  let g = "";
  for (const e of [0, 30, 60]) g += `<circle cx="${cx}" cy="${cy}" r="${((R * (90 - e)) / 90).toFixed(1)}" fill="none" stroke="${C.rule}"/>`;
  g += `<path d="M${cx} ${cy - R}V${cy + R}M${cx - R} ${cy}H${cx + R}" stroke="${C.rule}"/>`;
  for (const [t, x, y] of [["N", cx, cy - R - 3], ["E", cx + R + 6, cy + 3], ["S", cx, cy + R + 11], ["W", cx - R - 6, cy + 3]]) {
    g += `<text x="${x}" y="${y}" text-anchor="middle" font-size="9.5" fill="${C.faint}">${t}</text>`;
  }
  const P = (az, el) => {
    const r = (R * (90 - el)) / 90, a = (az * Math.PI) / 180;
    return [cx + r * Math.sin(a), cy - r * Math.cos(a)];
  };
  const pts = SPACE.sky.map(([, az, el]) => P(az, el));
  g += `<path d="${pts.map((q, i) => `${i ? "L" : "M"}${q[0].toFixed(1)} ${q[1].toFixed(1)}`).join("")}" fill="none" stroke="${C.cyan}" stroke-width="1.8"/>`;
  g += `<circle cx="${pts[0][0].toFixed(1)}" cy="${pts[0][1].toFixed(1)}" r="2.6" fill="${C.sky}" stroke="${C.cyan}"/>`;
  const e = pts[pts.length - 1], d = pts[pts.length - 2];
  const ang = (Math.atan2(e[1] - d[1], e[0] - d[0]) * 180) / Math.PI;
  g += `<path d="M0 -3 L6 0 L0 3Z" fill="${C.cyan}" transform="translate(${e[0].toFixed(1)} ${e[1].toFixed(1)}) rotate(${ang.toFixed(0)})"/>`;
  const live = p.aos <= dt && dt < p.los;
  if (live) {
    let k = SPACE.sky.findIndex(([t]) => t >= dt);
    if (k < 0) k = pts.length - 1;
    const q = pts[k];
    g += `<g transform="scale(.8) translate(${q[0] / 0.8 - q[0]} ${q[1] / 0.8 - q[1]})">${satGlyph(q[0], q[1], C)}</g>`;
  }
  g += `<circle cx="${cx}" cy="${cy}" r="2" fill="${C.ink}"/>`;
  box.innerHTML = g;
  cap.textContent = live ? "Satellite track of the current pass" : "Satellite track of the next pass";
}

// text on the left: satellite track (azimuths of AOS, maximum elevation, LOS) and current elevation. The remaining time is shown by the pass clock in the top bar
function renderPassText(dt, elNow) {
  const p = SPACE.sky_pass, w = SPACE.sky_words;
  $("#pass-site").textContent = SPACE.site;
  $("#pass-track").setAttribute("aria-label", `Satellite elevation over time as seen from ${SPACE.site}. The part above the horizon is the pass`);
  if (p && w) {
    const live = p.aos <= dt && dt < p.los;
    $("#pass-main").textContent = `Maximum elevation ${p.max_el}°`;
    $("#pass-sub").textContent = `Azimuth ${w.rise} → ${w.peak} → ${w.set} · ${live ? "" : `AOS ${dayClock(p.aos)} · `}LOS ${clock(p.los)}`;
  } else {
    $("#pass-main").textContent = "No pass within 36 h";
    $("#pass-sub").textContent = "";
  }
  // one-line note: shown only when one of the conditions below holds
  // the orbit clock is set once at the first ▶▶ (DtOrbitMobility) and then follows the wall clock. Resuming after a pause does not realign it
  const notes = [];
  if (SIM_KEY === "stalled") notes.push("Orbit time keeps following real time even when the simulation stalls");
  else if (SIM_KEY !== "running") notes.push("In a new run, contact starts about 90 s after ▶▶ is first pressed");
  // follow turns on NOS3 telemetry only if the maximum elevation exceeds the mask angle + 3°. Lower passes connect only the space link briefly
  if (p && !(p.aos <= dt && dt < p.los) && p.max_el < SPACE.mask + 3) {
    notes.push(`Low-elevation pass: the maximum elevation does not exceed ${SPACE.mask + 3}°, so NOS3 telemetry is not turned on`);
  }
  $("#pass-note").textContent = notes.join(". ");
  $("#pass-note").classList.toggle("hidden", !notes.length);
  $(".pass-read").title = `${SPACE.site} · mask angle ${SPACE.mask}° · altitude ${SPACE.orbit.altitude_km} km`;
  const e = Number(elNow);
  $("#pass-now").textContent = e < 0 ? `Current elevation ${elNow}° (below horizon)`
    : e < SPACE.mask ? `Current elevation ${elNow}° (below mask angle ${SPACE.mask}°)` : `Current elevation ${elNow}°`;
}

// satellite link (NOS3) tile: sync state as the word, time difference, 42 orbit and follow on one line below.
// packets not forwarded by the ground station antenna and RF because they were outside the pass are also written here (different from firewall drops)
function renderNos3(n) {
  $("#pv-link").classList.toggle("hidden", !n);
  if (!n) return;
  const hasOffset = typeof n.offset === "number";
  const offsetOk = hasOffset && Math.abs(n.offset) < NOS3_OFFSET_OK_S;
  const orbit = n.synced_epoch ? "42 orbit synced" : n.follow ? "42 orbit resyncing" : "42 orbit mismatch";
  const ok = offsetOk && n.synced_epoch && n.follow;
  const offset = hasOffset ? `Clock offset ${n.offset >= 0 ? "+" : ""}${n.offset.toFixed(3)} s` : "Clock offset unknown";
  const { rfTotal } = dropSplit();
  setTile("#pv-link", ok ? "ok" : "warn", ok ? "Synced" : n.synced_epoch ? "Check clock offset" : orbit,
    `${offset} · ${orbit} · Follow ${n.follow ? "on" : "off"}${rfTotal ? ` · not forwarded outside the pass: ${fmtCount(rfTotal)}` : ""}`);
}

// glossary: words on the screen in plain language (glossary in explain.yaml)
function toggleGlossary(open) {
  const box = $("#glossary");
  const show = open === undefined ? box.classList.contains("hidden") : open;
  box.classList.toggle("hidden", !show);
  if (show) {
    $("#gl-list").replaceChildren(...glossaryList($("#gl-search").value));
    $("#gl-search").focus();
  }
}

// light and dark screen. Dark (control room) by default; the choice is remembered
function setTheme(theme, remember) {
  document.documentElement.dataset.theme = theme;
  $("#btn-theme").textContent = theme === "dark" ? "Light" : "Dark";
  protoColors = {};
  if (remember) savePref("dt_theme", theme);
}

// ------------------------------------------------------------------ start


// in a wide window the graph is shown alongside, in a narrow window (panel next to Qtenv) it is off. The choice is remembered. Also set by ?view=full·panel
function setGraph(on, remember) {
  document.body.classList.toggle("panel-mode", !on);
  $("#btn-topo").classList.toggle("on", on);
  $("#btn-topo").setAttribute("aria-pressed", String(on));
  if (remember) savePref("dt_graph", on ? "1" : "0");
}

const toggleGraph = () => setGraph(document.body.classList.contains("panel-mode"), true);

function setupGraphToggle() {
  const view = new URLSearchParams(location.search).get("view"), saved = loadPref("dt_graph");
  let on = saved === null ? window.innerWidth >= 1200 : saved === "1";
  if (view === "full") on = true;
  if (view === "panel") on = false;
  setGraph(on, false);
  $("#btn-topo").onclick = toggleGraph;
}

function fillSelects() {
  for (const [k, label] of Object.entries(MODEL.pcaps)) $("#f-site").append(el("option", { value: k }, label));
  for (const n of MODEL.nodes.filter(isEndHost)) $("#f-node").append(el("option", { value: n.id }, L(n.id)));
  // seat choice: grouped by cluster (same as the Nodes tab groups). The container name shows on hover
  const groups = new Map();
  for (const n of MODEL.nodes.filter((x) => x.realization === "docker")) {
    const site = (MODEL.zone_info && MODEL.zone_info[n.zone] && MODEL.zone_info[n.zone].site_name) || "Other";
    if (!groups.has(site)) groups.set(site, el("optgroup", { label: site }));
    groups.get(site).append(el("option", { value: n.id, title: n.id }, L(n.id)));
  }
  $("#shell-node").append(...groups.values());
  const first = Object.keys((MODEL.explain && MODEL.explain.seats) || {}).find((id) => NODES[id]);   // operator seats
  if (first) $("#shell-node").value = first;
  drawAssumeBar();
}

function togglePause() {
  paused = !paused;
  pausedNew = 0;
  $("#btn-pause").textContent = paused ? "Resume" : "Pause";
  $("#btn-pause").classList.toggle("on", paused);
  if (!paused) renderPackets();
}

// shortcuts: 1–8 tabs, g graph, / packet search, space pause, Esc close details. Not active in input fields or the shell
const TAB_KEYS = ["packets", "judge", "nodes", "sat", "nos3", "data", "shells", "wiki"];

function onShortcut(e) {
  const target = document.activeElement;
  const typing = target && (/^(INPUT|SELECT|TEXTAREA)$/.test(target.tagName) || target.closest(".xterm"));
  if (typing) {
    if (e.key === "Escape" && !target.closest(".xterm")) target.blur();
    return;
  }
  if (e.ctrlKey || e.metaKey || e.altKey) return;
  if (e.key === "/") {
    e.preventDefault();
    tab("packets");
    $("#f-text").focus();
  } else if (e.key === " " && $("#tab-packets").classList.contains("active") && !(target && target.closest("button"))) {
    e.preventDefault();
    togglePause();
  } else if (e.key === "Escape") {
    if (!$("#glossary").classList.contains("hidden")) toggleGlossary(false);
    else closeNodeDetail();
  } else if (e.key === "?") {
    e.preventDefault();   // so a ? character is not typed into the search box on open
    toggleGlossary();
  } else if (e.key === "g") {
    toggleGraph();
  } else if (/^[1-8]$/.test(e.key)) {
    const name = TAB_KEYS[+e.key - 1];
    if (!document.querySelector(`.tabs [data-tab="${name}"]`).classList.contains("hidden")) tab(name);
  }
}

async function startSim(ui) {
  simAttemptMsg = "";
  simStartUntil = Date.now() + 15000;   // while waiting for the response and up to 15 s after 200 (released earlier if s.sim appears)
  for (const b of [$("#btn-qtenv"), $("#btn-sim-start")]) b.disabled = true;
  $("#sim-notice").textContent = "Starting…";
  $("#sim-notice").hidden = false;
  const r = await api("/api/sim/start", { method: "POST", body: JSON.stringify({ ui }) });
  simAttemptMsg = r.error || "";
  if (r.error) simStartUntil = 0;   // on refusal or failure, show the reason and allow pressing again
  poll();
}

function bindControls() {
  ["#f-site", "#f-node", "#f-text"].forEach((s) => $(s).addEventListener("input", renderPackets));
  $("#btn-pause").onclick = togglePause;
  $("#btn-rerun-failed").onclick = rerunFailed;
  $("#btn-next-pass").onclick = skipToNextPass;
  document.addEventListener("keydown", onShortcut);
  $("#btn-clear").onclick = () => {
    packets = [];
    byId.clear();
    renderPackets();
  };
  $("#btn-shell").onclick = () => openShell($("#shell-node").value);
  $("#shell-node").onchange = () => selectSeat($("#shell-node").value);
  $("#btn-all").onclick = runAllFlows;
  $("#btn-loop").onclick = toggleLoop;
  $("#btn-help").onclick = () => toggleGlossary();
  $("#ev-toggle").onclick = () => {
    const open = $("#evlog").classList.toggle("closed");
    $("#ev-toggle").setAttribute("aria-expanded", String(!open));
  };
  $("#gl-close").onclick = () => toggleGlossary(false);
  $("#gl-search").addEventListener("input", () => $("#gl-list").replaceChildren(...glossaryList($("#gl-search").value)));
  $("#btn-theme").onclick = () => setTheme(document.documentElement.dataset.theme === "dark" ? "light" : "dark", true);
  $("#pv-guard").onclick = () => showDrops();
  $("#pv-check").onclick = () => tab("judge");
  setupStatusStrip();
  $("#policy-fold").addEventListener("toggle", () => onPolicyToggle(true));
  $("#pcap-all").href = withToken("/pcap/all.pcap");
  $("#btn-sim-start").onclick = () => startSim("Cmdenv");
  $("#btn-qtenv").onclick = () => startSim("Qtenv");
  $("#btn-sim-stop").onclick = () => {
    if (confirm("Stop the simulation? Communication between containers will be cut.")) api("/api/sim/stop", { method: "POST" });
  };
}

function connectPackets() {
  const ws = new WebSocket(wsUrl("/ws/packets"));
  ws.onmessage = (e) => {
    const m = JSON.parse(e.data);
    switch (m.type) {
      case "hello":
        packets = [];
        byId.clear();
        pktQueue = [];
        rememberPackets(m.backlog);
        renderPackets();
        break;
      case "pkt":
        addPacket(m.pkt);
        break;
      case "seen": {   // a packet already in the list was also seen at another observation point
        const p = byId.get(m.id) || pktQueue.find((x) => x.id === m.id);
        if (p && !p.sites.includes(m.site)) p.sites.push(m.site);
        break;
      }
      case "flow":
        flowResults[m.result.id] = m.result;
        flowBusy.delete(m.result.id);
        flowsChanged();
        break;
      case "run":
        $("#run").textContent = runText(m.run);
        break;
    }
  };
  ws.onclose = () => {
    WS_DOWN = true;
    renderNetTile();
  };
}

// ------------------------------------------------------------------ NOS3 link
// count per segment (console.yaml nos3:) at the observation points. Left rail width = arrival ratio relative to the first segment, so the loss location shows as width
let NOS3 = null;
const NOS3_ACTION_LABEL = {
  noop: "Send NOOP command",
  enable_tm: "Turn on telemetry output",
  cosmos_status: "COSMOS reception count",
  sync: "Measure clock and orbit offset",
};
const NOS3_ACTION_HELP = {
  noop: "Checks whether a command arrives at the satellite. The satellite only records the reception, without any action",
  enable_tm: "Turns on telemetry output on the satellite. The ground station receives only during a pass",
  cosmos_status: "Counts the telemetry received by COSMOS by type",
  sync: "Measures the clock and orbit difference between the NOS3 satellite and the network model",
};
function setupNos3Actions(actions) {
  const box = $("#nos3-actions");
  if (box.childElementCount) return;
  for (const action of actions) {
    box.append(el("button", { "data-action": action, title: NOS3_ACTION_HELP[action] || "", onclick: () => runNos3Action(action) },
      NOS3_ACTION_LABEL[action] || action));
  }
}

async function runNos3Action(action) {
  const btn = document.querySelector(`#nos3-actions [data-action="${action}"]`);
  const label = NOS3_ACTION_LABEL[action] || action;
  btn.disabled = true;
  btn.textContent = "Running…";
  const out = $("#nos3-output");
  try {
    const r = await api("/api/nos3/action", { method: "POST", body: JSON.stringify({ action }) });
    const now = new Date();
    out.replaceChildren(
      el("div", { class: `nos3-output-head ${r.ok ? "ok" : "bad"}` },
        `${label}: ${r.ok ? "done" : "failed"} (${pad2(now.getHours())}:${pad2(now.getMinutes())}:${pad2(now.getSeconds())})`),
      el("pre", {}, r.output || r.error || "(no output)"));
  } catch (e) {
    out.replaceChildren(el("div", { class: "nos3-output-head bad" }, `${label}: no response from the console server`));
  }
  out.classList.remove("hidden");
  btn.disabled = false;
  btn.textContent = label;
  pollNos3();
}

// newly seen commands become events. The first list received (past records) is not reported
const cmdSeen = new Map();   // "time name" → arrived or not
let cmdPrimed = false;
function noteCommands(cmds) {
  for (const c of cmds) {
    const k = `${c.t} ${c.name}`;
    const was = cmdSeen.get(k);
    if (cmdPrimed && was === undefined) {
      pushEvent("info", `${c.via === "operator" ? "In-band" : "Out-of-band"} command ${c.name}${c.delivered ? ` · delivered to satellite ${fmtCount(c.latency_ms || 0)} ms` : ""}`);
    } else if (cmdPrimed && was === false && c.delivered) {
      pushEvent("ok", `Command ${c.name} delivered to satellite · ${fmtCount(c.latency_ms || 0)} ms`);
    }
    cmdSeen.set(k, c.delivered);
  }
  cmdPrimed = true;
}

// used by the NOS3 tab to move to and from the graph and packet tabs
const NOS3_CTX = {
  nodes: NODES,
  label: (id) => L(id),
  siteLabel: (site) => MODEL.pcaps[site] || site,
  packetsOf: (flow, site) => packets.filter((p) => (p.flow || "").replace("↩", "") === flow && p.sites.includes(site)),
  showPath: (a, b) => GRAPH && a && b && GRAPH.showPath(a, b, "idle"),
  clearPath: () => GRAPH && GRAPH.clearPath(),
  selectNode: (id) => GRAPH && GRAPH.select(id),
  openPacket: (id) => { tab("packets"); showPacket(id); },
  // the search box is not touched; a separate filter by policy flow and observation point is applied (shown as a chip, cleared with [Clear])
  filterPackets: (flow, site, title) => {
    pktFlow = { flow, site, title: title || "this stage" };
    $("#f-site").value = "";
    tab("packets");
    renderPktFlow();
    renderPackets();
  },
  range: () => (SPACE ? { km: SPACE.range_km, visible: SPACE.visible } : null),
};

async function pollNos3() {
  try {
    const n = await api("/api/nos3");
    NOS3 = n.available ? n : null;
  } catch (e) {
    return;
  }
  $("#tab-btn-nos3").classList.toggle("hidden", !NOS3);
  refreshWikiObs();   // command and frame traffic for the wiki tab's observation section
  if (!NOS3) return;
  setupNos3Actions(NOS3.actions);
  noteCommands(NOS3.commands || []);
  drawSat();   // satellite telemetry may have changed
  if (!$("#tab-nos3").classList.contains("active")) {   // when not visible, do not draw; only accumulate the rate trend
    rememberNos3(NOS3);
    return;
  }
  renderNos3Tab(NOS3, NOS3_CTX);
}

async function main() {
  if (!TOKEN) {
    document.body.innerHTML = "<p style='padding:20px'>The address has no token. Open the address printed in the terminal that started the server.</p>";
    return;
  }
  setTheme(loadPref("dt_theme") === "light" ? "light" : "dark", false);
  MODEL = await api("/api/model");
  $("#title").textContent = MODEL.title || "SOS";
  document.title = $("#title").textContent;
  MODEL.nodes.forEach((n) => (NODES[n.id] = n));
  setExplain(MODEL.explain);
  setDataNodes(NODES);
  setFlowCtx({
    openWiki: (page) => showWiki(page),
    openCheck: openCheck,
    mismatch: () => (JUDGE_LAST && JUDGE_LAST.mismatch) || null,
    onPick: markImpactFlow,
    // verdict marker attached to the OT&E check box (mission impact assessment) of the attack flow chart: the one from that scenario's measured record
    verdict: (id) => { const s = impactScenarios().find((x) => x.flow === id); return s && s.chip ? el("span", { class: "pf-chip FAIL" }, s.chip) : ""; },
  });
  setWikiCtx({
    ops: (page) => OPS_SCENARIOS[page] || null,
    measured: (page) => SCENARIOS.find((x) => x.page === page) || null,
    space: () => ({ sp: SPACE, dt: SPACE ? (performance.now() - spaceAt) / 1000 : 0 }),
    nos3: () => NOS3,
    judge: () => JUDGE_LAST,
    simOn: () => SIM_KEY === "running",
    simT: () => SIM_T,
    clock, dayClock,
    siteLabel: (s) => MODEL.pcaps[s] || s,
    readSettings: seatReadSettings,
    reading: () => SEAT_READ.busy,
    readNote: () => (SEAT_READ.failed ? SEAT_READ.note : ""),
    pin: (src, dst) => { pathScenario = { src, dst }; drawPath(); },
    unpin: () => { pathScenario = null; drawPath(); },
    openSeat,
  });
  setDataCtx({
    flowById: (id) => MODEL.flows.find((f) => f.id === id) || null,
    showPath: (a, b) => GRAPH && GRAPH.showPath(a, b, "idle"),
    clearPath: () => GRAPH && GRAPH.clearPath(),
    openCheck: openCheck,
    openScenario: () => tab("judge"),
  });
  try {
    GRAPH = createGraph($("#graph"), MODEL, {
      onSelect: (id) => (id ? openNodeDetail(id) : closeNodeDetail()),
      describe: (id) => systemOf(NODES[id]),
      zoneTitle: (zid) => {
        const info = MODEL.zone_info && MODEL.zone_info[zid];
        const lv = info && levelOf(info.level);
        return [MODEL.zones[zid] || zid, lv && `${lv.name}: ${lv.about}`].filter(Boolean).join("\n");
      },
      colorOf: protoColor,
    });
  } catch (e) {   // the rest of the console works even if the graph is not drawn
    console.error(e);
    $("#graph").replaceChildren(el("p", { class: "muted pad" }, `Could not draw the network graph: ${e.message}`));
  }
  fillSelects();
  $("#btn-all").title = `Sends the ${MODEL.flows.length} connections of the network policy table one by one (NOS3 connections are checked by observed packets, and space link connections are sent only during a pass)`;
  $("#policy-fold").open = loadPref("dt_policy") === "1";
  onPolicyToggle(false);
  renderAttackImpact();
  setupImpactImport();
  loadImpactImport();
  renderKinds();
  flowsChanged();

  document.querySelectorAll(".tabs button").forEach((b) => (b.onclick = () => tab(b.dataset.tab)));
  initWiki();
  setupGraphToggle();
  renderNodes(null);
  bindControls();
  connectPackets();
  poll();
  setInterval(poll, 3000);
  pollSpace();
  setInterval(pollSpace, 5000);
  pollNos3();
  setInterval(pollNos3, 3000);
  judgeLoop();
  setInterval(renderSpace, 1000);
  setInterval(pollTrends, 5000);
  setInterval(tickRate, 1000);
  setInterval(refreshShellConns, 1500);
  window.addEventListener("resize", renderSpace);
}
main();
