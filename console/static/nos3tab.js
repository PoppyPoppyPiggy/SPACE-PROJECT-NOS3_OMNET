// [NOS3] tab: shows, like traceroute, the chain by which operator commands reach the satellite and the chain by which satellite telemetry comes back.
// for each segment between nodes (mission control (MCS) → COSMOS → CryptoLib → ground station RF ⟿ satellite RF → satellite radio) it writes the count at the observation points, per second, ratio to the previous segment and loss;
// clicking a segment opens the rate trend, recent packets and graph path. Segment definitions (sender, receiver, view) are nos3_steps in explain.yaml
import { el, svg, fmtCount } from "./dom.js";
import { stepOf, commandPlain, telemetryPlain, viewBadge } from "./explain.js";

const RATIO_OK = 0.99;
const RATIO_WARN = 0.9;
const HISTORY = 60;            // counts kept per segment (every 3 s → 3 min)
const GROUP_ORDER = ["Power", "Position", "Attitude", "Communications", "cFE core services", "Data management", "Operations", "Payload", "Other"];
const history = new Map();     // "flow@observation point" → [{t, count, rate}]
let open = null;               // key of the unfolded segment
let CTX = null;

export function fmtAge(sec) {
  if (sec === null || sec === undefined) return "–";
  if (sec < 2) return "just now";
  if (sec < 120) return `${Math.round(sec)} s ago`;
  if (sec < 7200) return `${Math.round(sec / 60)} min ago`;
  return `${(sec / 3600).toFixed(1)} h ago`;
}

const pct = (r) => (r === null || r === undefined ? "–" : `${(100 * r).toFixed(r < 0.1 ? 1 : 0)}%`);
const keyOf = (h) => `${h.flow}@${h.site}`;

function ratioClass(r, expected) {
  if (r === null || r === undefined) return "";
  if (r >= RATIO_OK) return "ok";
  if (expected) return "info";
  return r >= RATIO_WARN ? "warn" : "bad";
}

function remember(hops) {
  const now = Date.now();
  for (const h of hops) {
    const k = keyOf(h);
    const list = history.get(k) || [];
    list.push({ t: now, count: h.count, rate: h.rate });
    while (list.length > HISTORY) list.shift();
    history.set(k, list);
  }
}

function spark(list) {
  const s = svg("svg", { viewBox: "0 0 120 28", class: "hop-spark", preserveAspectRatio: "none", "aria-hidden": "true" });
  if (!list || list.length < 2) return s;
  const max = Math.max(1, ...list.map((p) => p.rate));
  const pts = list.map((p, i) => `${((120 * i) / (list.length - 1)).toFixed(1)},${(26 - (24 * p.rate) / max).toFixed(1)}`).join(" ");
  s.append(svg("polygon", { class: "area", points: `0,28 ${pts} 120,28` }), svg("polyline", { points: pts }));
  return s;
}

function nodeRow(id, i) {
  const n = CTX.nodes[id] || { label: id };
  return el("li", { class: "chain-node" },
    el("button", { class: "chain-dot", title: "Show this node in the graph", onclick: () => CTX.selectNode(id) }, String(i)),
    el("div", {}, el("b", {}, n.label), el("span", { class: "mono muted" }, ` ${id}${n.ip ? ` · ${n.ip}` : ""}`)));
}

// one segment row: flow and protocol | view and observation point | total · per second · ratio to previous segment · loss · last
function linkRow(h, prev, step) {
  const k = keyOf(h);
  const loss = prev && prev.count > h.count ? prev.count - h.count : 0;
  const cls = h.count ? ratioClass(h.ratio, step.expected_drop) : "empty";
  const row = el("li", { class: `chain-link ${cls}${open === k ? " open" : ""}` },
    el("button", { class: "link-main", "aria-expanded": String(open === k), onclick: () => toggle(k, h, step) },
      el("span", { class: "link-flow", title: `Policy flow ${h.flow}` }, step.title),
      el("span", { class: "link-spec muted" }, step.spec || ""),
      el("span", { class: "link-obs" }, viewBadge(step.view), " ", CTX.siteLabel(h.site)),
      el("span", { class: "link-n" }, fmtCount(h.count)),
      el("span", { class: "link-rate" }, `${h.rate.toFixed(1)}/s`),
      el("span", { class: `link-ratio ${cls}`, title: step.expected_drop ? `Expected drop: ${step.expected_drop}` : "" },
        h.ratio === null || h.ratio === undefined ? "–" : pct(h.ratio)),
      el("span", { class: "link-loss" }, loss ? `−${fmtCount(loss)}` : "0"),
      el("span", { class: "link-age muted" }, fmtAge(h.age))));
  if (open === k) row.append(detail(h, prev, step));
  return row;
}

// space segment: between ground station RF and satellite RF. Loss is the difference between the two observation points (known only to the simulator)
function spaceRow(sent, got, up) {
  const lost = sent && got && sent.count > got.count ? sent.count - got.count : 0;
  const share = sent && sent.count ? got.count / sent.count : null;
  const r = CTX.range ? CTX.range() : null;
  const where = r ? `, current range ${fmtCount(r.km)} km${r.visible ? " (contact possible)" : " (below horizon)"}` : "";
  return el("li", { class: `chain-space${r && r.visible ? " live" : ""}` },
    el("span", {}, `⟿ Space link (S-band)${where}`),
    el("span", { class: "muted" }, viewBadge("sim"), ` delivered ${pct(share)}, lost ${fmtCount(lost)}`,
      up ? " (the satellite was below the horizon, or lost on the radio segment)" : " (outside the pass, or lost on the radio segment)"));
}

function detail(h, prev, step) {
  const recent = CTX.packetsOf(h.flow, h.site).slice(-8).reverse();
  const box = el("div", { class: "link-detail" },
    el("dl", { class: "ld-facts" },
      ...[["Stage", `${CTX.label(step.from)} → ${CTX.label(step.to)}`], ["Protocol", step.spec || "–"],
        ["Observation point", `${CTX.siteLabel(h.site)} (${h.site})`], ["Total", fmtCount(h.count)],
        ["Per s (last 10 s)", h.rate.toFixed(2)], ["vs previous stage", pct(h.ratio)],
        ["Loss", prev ? fmtCount(Math.max(0, prev.count - h.count)) : "–"], ["Last seen", fmtAge(h.age)]]
        .flatMap(([k, v]) => [el("dt", {}, k), el("dd", {}, v)])),
    el("div", { class: "ld-spark" }, el("small", { class: "muted" }, "Packets per second (last 3 min)"), spark(history.get(keyOf(h)))),
    el("div", { class: "ld-pkts" },
      el("small", { class: "muted" }, `Last ${recent.length} packets at this observation point (kept in the browser)`),
      recent.length
        ? el("ol", {}, ...recent.map((p) => el("li", {},
          el("button", { class: "linkish", onclick: () => CTX.openPacket(p.id) }, `${p.t.toFixed(3)} s`),
          el("span", { class: "mono small" }, p.info))))
        : el("p", { class: "muted small" }, "No packets kept. They accumulate while the simulation runs."),
      el("div", { class: "btns" },
        el("button", { class: "small", onclick: () => CTX.showPath(step.from, step.to) }, "Show path in graph"),
        el("button", { class: "small", onclick: () => CTX.filterPackets(h.flow, h.site, step.title) }, "Only this stage's packets"))));
  return box;
}

function toggle(k, h, step) {
  open = open === k ? null : k;
  if (open) CTX.showPath(step.from, step.to);
  else CTX.clearPath();
  render(CTX.last);
}

function chain(list, hops, up) {
  const items = [];
  let idx = 1;
  hops.forEach((h, i) => {
    const step = stepOf(h.flow, h.site) || { title: h.label, spec: "", from: null, to: null, view: "ground" };
    const prevStep = i ? stepOf(hops[i - 1].flow, hops[i - 1].site) || {} : null;
    // if the previous segment's receiver differs from this segment's sender, the gap between them is the space segment (ground station RF ⟿ satellite RF)
    if (prevStep && prevStep.to && step.from && prevStep.to !== step.from) {
      items.push(nodeRow(prevStep.to, idx++));
      items.push(spaceRow(hops[i - 1], h, up));
    }
    if (step.from) items.push(nodeRow(step.from, idx++));
    items.push(linkRow(h, i ? hops[i - 1] : null, step));
    if (i === hops.length - 1 && step.to) items.push(nodeRow(step.to, idx++));
  });
  list.replaceChildren(...items);
}

// numeric summary at the top
function summary(n) {
  const cmds = n.commands || [];
  const sent = cmds.filter((c) => c.via === "operator").length;
  const reached = cmds.filter((c) => c.delivered);
  const lat = reached.map((c) => c.latency_ms).filter((x) => x !== null && x !== undefined);
  const avg = lat.length ? Math.round(lat.reduce((a, b) => a + b, 0) / lat.length) : null;
  const [satTx, gsRx, cosmos] = n.down;
  const tile = (k, v, sub, cls = "") => el("div", { class: `n3-kpi ${cls}` }, el("b", {}, v), el("span", {}, k), sub ? el("small", {}, sub) : "");
  return [
    tile("Commands (recent)", fmtCount(cmds.length), `In-band ${sent} · out-of-band ${cmds.length - sent}`),
    tile("Delivered to satellite", `${reached.length}/${cmds.length}`, avg !== null ? `Mean delay ${fmtCount(avg)} ms` : "Delay –", reached.length < cmds.length ? "warn" : "ok"),
    tile("Telemetry sent by satellite", satTx ? fmtCount(satTx.count) : "–", "On-board observation (simulator)"),
    tile("Ground station received", gsRx ? fmtCount(gsRx.count) : "–", gsRx ? `vs satellite sent: ${pct(gsRx.ratio)}` : ""),
    tile("COSMOS received", cosmos ? fmtCount(cosmos.count) : "–", cosmos ? `vs ground station received: ${pct(cosmos.ratio)}` : "", cosmos && cosmos.ratio < RATIO_WARN ? "warn" : ""),
    tile("Frame loss", fmtCount((n.downlink && n.downlink.frame_gaps) || 0), "Space link during passes", (n.downlink && n.downlink.frame_gaps) ? "warn" : "ok"),
  ];
}

function commandRows(cmds, upHops) {
  if (!cmds.length) {
    return [el("tr", {}, el("td", { colspan: 5, class: "muted" }, "No commands observed. Send one with [Send NOOP command] or from the mission control (MCS) shell."))];
  }
  return cmds.map((c) => {
    const plain = commandPlain(c.name);
    const dots = el("span", { class: "hop-dots" }, ...upHops.map((h, i) =>
      // the dot text is the order of passing (1, 2, 3…). Segment names and policy flow codes go only into the tooltip
      el("i", { class: c.hops && c.hops[i] ? "on" : "", title: `${(stepOf(h.flow, h.site) || {}).title || CTX.siteLabel(h.site)}: ${c.hops && c.hops[i] ? "delivered" : "not delivered"} (policy flow ${h.flow})` }, String(i + 1))));
    return el("tr", {},
      el("td", { class: "num nowrap" }, `${c.t.toFixed(1)} s`),
      el("td", {}, el("div", { class: "mono" }, c.name), plain ? el("small", { class: "muted" }, plain) : ""),
      el("td", {}, el("span", { class: `chip v-${c.via === "operator" ? "active" : "staged"}`, title: c.via === "operator" ? "Mission control (MCS) shell or console → network model mission control network → COSMOS relay" : "Run in the COSMOS container with docker exec (outside the network model)" },
        c.via === "operator" ? "In-band" : "Out-of-band")),
      el("td", {}, dots),
      el("td", { class: "num nowrap" }, c.latency_ms !== null && c.latency_ms !== undefined ? `${fmtCount(c.latency_ms)} ms` : c.delivered ? "–" : "Not delivered"));
  });
}

function telemetryGroups(rows) {
  if (!rows.length) return [el("p", { class: "muted" }, "No telemetry received.")];
  const groups = new Map();
  for (const r of rows) {
    const p = telemetryPlain(r.name) || { name: r.name.split(" ").pop(), group: "Other", kind: "" };
    if (!groups.has(p.group)) groups.set(p.group, []);
    groups.get(p.group).push({ ...r, plain: p });
  }
  const order = [...groups.keys()].sort((a, b) => ((GROUP_ORDER.indexOf(a) + 99) % 99) - ((GROUP_ORDER.indexOf(b) + 99) % 99));
  return [el("table", { class: "status-table tlm-table" },
    el("thead", {}, el("tr", {}, el("th", {}, "Device"), el("th", {}, "Packet"), el("th", { class: "num" }, "Received"), el("th", { class: "num nowrap" }, "Loss"), el("th", { class: "nowrap" }, "Last received"))),
    el("tbody", {}, ...order.flatMap((g) => [
      el("tr", { class: "grp" }, el("td", { colspan: 5 }, g)),
      ...groups.get(g).map((r) => el("tr", {},
        el("td", {}, `${r.plain.name}${r.plain.kind ? ` · ${r.plain.kind}` : ""}`),
        el("td", { class: "mono small" }, `${r.name.split(" ").pop()} ${r.mid}`),
        el("td", { class: "num" }, fmtCount(r.count)),
        el("td", { class: `num ${r.gaps ? "gap" : ""}` }, fmtCount(r.gaps)),
        el("td", { class: "muted nowrap" }, fmtAge(r.age))))])))];
}

function render(n) {
  document.getElementById("nos3-kpis").replaceChildren(...summary(n));
  chain(document.getElementById("trace-up"), n.up, true);
  chain(document.getElementById("trace-down"), n.down, false);
  document.getElementById("nos3-cmds").replaceChildren(...commandRows(n.commands || [], n.up));
  document.getElementById("nos3-tlm").replaceChildren(...telemetryGroups(n.telemetry || []));
  document.getElementById("nos3-sync").replaceChildren(
    n.dictionary.tlm ? `Packet names: NOS3 COSMOS definitions (${n.dictionary.tlm} telemetry types, ${n.dictionary.cmd} command types). ` : "No COSMOS definitions: only MIDs are shown. ",
    "Times are simulation time (pcap). ", viewBadge("ground"), " = ground observation point · ", viewBadge("sim"), " = on-board observation point (not observable in real operations)");
}

// ctx: {nodes, label(id), siteLabel(site), packetsOf(flow, site), showPath(a, b), clearPath(), selectNode(id), openPacket(id), filterPackets(flow, site, title)}
export function renderNos3Tab(n, ctx) {
  CTX = ctx;
  CTX.last = n;
  remember([...n.up, ...n.down]);
  render(n);
}

// the rate trend accumulates even while the tab is not drawn
export function rememberNos3(n) {
  remember([...n.up, ...n.down]);
}
