// plain explanations (sot/ot_target/explain.yaml → explain of /api/model). Reads the same source as the Qtenv tooltips
import { el } from "./dom.js";
import { tr } from "./i18n.js";
import { NOS3_APPS } from "./nos3_apps.js";                         // console-only dictionaries (outside explain.yaml). The server explain
import { VIEWS, NOS3_COMMANDS, DB_VALUES } from "./plain_text.js";  // lacks these keys, so the EX defaults below remain (setExplain merges at top level)

let EX = { levels: {}, roles: {}, systems: {}, glossary: [], nos3_steps: {}, nos3_commands: NOS3_COMMANDS, nos3_apps: NOS3_APPS, db_values: DB_VALUES,
  views: VIEWS, principles: {}, stages: [], flows: {}, db_links: [], workflow_steps: {},
  sparta: { tactics: {}, techniques: {}, flows: {}, attacks: [] } };

export function setExplain(e) {
  EX = { ...EX, ...(e || {}) };
}

// node explanation: per node if present, otherwise the default per role
export function systemOf(node) {
  if (!node) return null;
  return EX.systems[node.id] || EX.roles[node.role] || null;
}

// Purdue level explanation. level is a number (3.5 etc.)
export function levelOf(level) {
  if (level === undefined || level === null) return null;
  return EX.levels[String(Number(level))] || null;
}

export function stepOf(flow, site) {
  return EX.nos3_steps[`${flow}@${site}`] || null;
}

// command name: the token before the arguments in "TARGET COMMAND with ARGS …", or the last token if there are no arguments (same as command_token in console/nos3_link.py)
export function commandToken(line) {
  return String(line || "").split(" with ")[0].split(" ").pop();
}

// Korean name of a NOS3 command, e.g. "TO TO_ENABLE_OUTPUT" → "turn on telemetry output". Uses the longest matching suffix
export function commandPlain(name) {
  const tail = commandToken(name);
  let best = "";
  for (const key of Object.keys(EX.nos3_commands)) {
    if ((tail === key || tail.endsWith(`_${key}`)) && key.length > best.length) best = key;
  }
  return best ? EX.nos3_commands[best] : null;
}

// NOS3 telemetry → {name, group, kind}. Finds the device from the leading part of the packet name ("CFS CFE_ES_HKPACKET")
export function telemetryPlain(name) {
  const [target = "", packet = ""] = String(name || "").split(" ");
  const keys = Object.keys(EX.nos3_apps).sort((a, b) => b.length - a.length);
  const key = keys.find((k) => packet.startsWith(k)) || keys.find((k) => target === k || target.startsWith(k));
  const app = key ? EX.nos3_apps[key] : null;
  const kind = /DATA/.test(packet) ? "data" : /HK/.test(packet) ? "HK" : "";
  return app ? { name: app.name, group: app.group, kind } : null;
}

// plain words for DB values, e.g. "STAGED" → "awaiting operations". Unknown values stay as they are
export function dbValue(v) {
  return typeof v === "string" && EX.db_values[v] ? EX.db_values[v] : null;
}

export function glossary() {
  return EX.glossary || [];
}

// dotted underline and explanation tooltip on a term. Text only if the term is not in the glossary.
// word = Korean term in the glossary (explain.yaml), label = screen text, en = term to look up when the glossary is in English (case-insensitive)
export function term(word, label = word, en = label) {
  const parts = (x) => [String(x.term), ...String(x.term).split(" / ")];
  const key = String(en).toLowerCase();
  const list = EX.glossary || [];
  const g = list.find((x) => parts(x).includes(word)) || list.find((x) => parts(x).some((p) => p.toLowerCase() === key));
  return g ? el("abbr", { class: "term", title: g.plain, tabindex: "0" }, label) : document.createTextNode(label);
}

// "this system" card: what · function · Purdue level. With withExpect it also adds what the policy expects (normal state · what to check if abnormal).
// what is expected reveals blocked targets in advance, so it is shown only when the network policy table is unfolded
export function systemCard(node, zoneLevel, withExpect = false) {
  const s = systemOf(node);
  if (!s) return null;
  const lv = levelOf(zoneLevel);
  const row = (k, v, cls) => el("div", { class: `sys-row ${cls}` }, el("dt", {}, k), el("dd", {}, v));
  return el("section", { class: "sys-card" },
    el("div", { class: "sys-what" }, s.what),
    el("dl", {},
      row("Function", s.does, "does"),
      ...(lv ? [row("Purdue level", `${lv.name}: ${lv.about}`, "where")] : []),
      ...(withExpect ? [row("Normal state", s.normal, "normal"), row("Check when abnormal", s.watch, "watch")] : [])));
}

// glossary drawer
export function glossaryList(filter = "") {
  const q = filter.trim();
  const ql = q.toLowerCase();
  const items = glossary().filter((g) => !q || String(g.term).toLowerCase().includes(ql) || String(g.plain).toLowerCase().includes(ql));
  if (!items.length) return [el("p", { class: "muted" }, "No matching term.")];
  return items.map((g) => el("div", { class: "gl-item" }, el("dt", {}, g.term), el("dd", {}, g.plain)));
}

// view badge: who can know this value in reality (ground: ground station · sim: simulator only · sat: satellite report)
export function viewBadge(key) {
  const v = EX.views[key];
  if (!v) return document.createTextNode("");
  return el("span", { class: `view-badge v-${key}`, title: v.plain }, v.name);
}

// supply chain basis of a policy flow: {stage, why, p (blocking principle number)}
export function flowWhy(id) {
  return EX.flows[id] || null;
}

export function principle(p) {
  return EX.principles[String(p)] || null;
}

export function stages() {
  return EX.stages || [];
}

// business step name → policy flow IDs that step uses
export function stepFlows(step) {
  return EX.workflow_steps[step] || [];
}

export function dbLinks() {
  return EX.db_links || [];
}

// acceptance check items (comparison positions of check point A): [{point, stage, flow, left, right, plain}]
export function acceptance() {
  return EX.acceptance || [];
}

// SPARTA (list of space attack tactics and techniques) mapping. technique number → {id, en, ko, tactic}
export function spartaTech(id) {
  const sp = EX.sparta || {};
  const t = (sp.techniques || {})[id];
  if (!t) return null;
  return { id, en: t.en, ko: t.ko, tactic: tr((sp.tactics || {})[id.split("-")[0]] || "") };
}

// SPARTA techniques a blocked flow blocks
export function spartaOfFlow(flowId) {
  return (((EX.sparta || {}).flows || {})[flowId] || []).map(spartaTech).filter(Boolean);
}

export function spartaSource() {
  return (EX.sparta || {}).source || "SPARTA";
}

// technique tag: tactic · number. Clicking opens the SPARTA technique page in a new tab
export function spartaChip(id, withName = false) {
  const t = spartaTech(id);
  if (!t) return document.createTextNode("");
  // SPARTA URLs of sub-techniques (IA-0001.02) use a slash instead of the dot (/technique/IA-0001/02/). The dotted form opens an error page (checked 2026-11-25)
  const url = String((EX.sparta || {}).url || "").replace("{id}", id.replace(".", "/"));
  return el("a", { class: "sparta-chip", href: url, target: "_blank", rel: "noopener noreferrer",
    title: `SPARTA ${id} · ${t.tactic}\n${t.en}` },
  el("span", { class: "sp-tac" }, t.tactic), el("b", {}, id), withName ? el("span", { class: "sp-name" }, t.en) : "");
}
