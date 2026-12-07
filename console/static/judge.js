// Scenario tab: draws the /api/ivv response as the verdict screen of one test (mismatch verdict · impact verdict)
// numbers do not lead: a verdict row is badge + item name + sentence, and figures go into the evidence row.
import { $, el } from "./dom.js";
import { commandPlain, commandToken, telemetryPlain } from "./explain.js";
import { missionBlock } from "./mission.js";
import { tr } from "./i18n.js";

const VIEWS = [["developer", "Developer"], ["operator", "Operator · in contact"], ["analyst", "Post-pass analyst"]];
export const BADGE = { "일치": "ok", "관측 범위 내 차이 없음": "ok", "불일치": "diff", "영향 확인": "bad", "판정 유보": "hold",
  "요구조건 충족": "ok", "요구조건 미충족": "bad" };
const NO_CLOCK = "The run start time is unknown, so times are shown relative to the run start";
const NO_EVENT = "The test definition names no corresponding event";
const WITHHELD = "Too close in time to another command sent to the same app to tell whether this is the processing record of this command";
// reason the on-board processing cell was left empty (proc_cause): cell text and tooltip
const PROC_CAUSE = {
  near: ["Ambiguous", WITHHELD],
  clock: ["Ambiguous", "The output time does not match the satellite reception time, so the processing record was not used"],
  unread: ["Not read", "The on-board processing record could not be read"],
};
export const badge = (label) => el("span", { class: `m-v ${BADGE[label] || "off"}` }, tr(label));
export const sentence = (t) => (!t || /[.!?]$/.test(t) ? t : `${t}.`);

const foldOpen = {};   // whether folded sections were unfolded (kept across redraws)

const p2 = (n) => String(n).padStart(2, "0");

// simulation seconds → time text. Local time if clock0 (wall clock at simulation second 0) is known, otherwise time measured from run start
export function fmtSimTime(t, clock0, ms = true) {
  if (t == null || !Number.isFinite(t)) return null;
  if (clock0 != null) {
    const w = clock0 + t, whole = Math.floor(w);   // seconds and milliseconds taken from the same wall clock value
    const d = new Date(whole * 1000);
    const frac = ms ? `.${String(Math.min(999, Math.floor((w - whole) * 1000 + 1e-6))).padStart(3, "0")}` : "";
    return `${p2(d.getHours())}:${p2(d.getMinutes())}:${p2(d.getSeconds())}${frac}`;
  }
  const whole = Math.floor(Math.max(0, t)), frac = ms ? `.${String(Math.min(999, Math.floor((t - whole) * 1000 + 1e-6))).padStart(3, "0")}` : "";
  return `+${Math.floor(whole / 3600)}:${p2(Math.floor((whole % 3600) / 60))}:${p2(whole % 60)}${frac}`;
}

// Korean name of a command: app name + command name. Only the original name if unknown
function commandName(command) {
  const app = telemetryPlain(command), cmd = commandPlain(command);
  return [app && app.name, cmd && cmd.replace(/\(.*\)/, "").trim()].filter(Boolean).join(": ");
}

const shortHash = (h) => (typeof h === "string" && h.length > 10 ? `${h.slice(0, 4)}…${h.slice(-4)}` : h);
const DT_POINT = { approval: "Approved baseline", build: "Build server", ait: "AIT test input", ops: "Release acceptance" };
const DT_NOTE = "The business servers are placeholders, so the hashes recorded in the DB are compared instead of the files";
const DT_NOTE_KO = "업무 서버가 자리표시자라 파일 대신 DB에 기록된 해시값을 대조한다";   // the same note the server sends (ivv/ledger.py NOTE): not written twice
const UNREAD = "Not read";

// check points (paper Fig. 2): risk · comparison · evidence per point. The table is the values 'comparison' actually read; 'evidence' is the record used by 2. impact verdict
// the seat screen of the Shell tab (seat.js) uses the same sentences and tables
export const CHECKPOINT = {
  dt: {
    title: "A · Release mismatch (DT&E)",
    risk: "The handed-over build differs from the build that passed the tests",
    check: "Compare the build identifier and hash with the approved baseline",
    evidence: "Compare the on-board processing records and satellite reports of that build with the baseline test",
  },
  ot: {
    title: "B · Operational configuration mismatch (OT&E)",
    risk: "The settings applied before the pass differ from the approved mission profile",
    check: "Compare the approved mission profile with the settings read from the equipment before the pass",
    evidence: "Compare the ground send and receive times within the pass and the state reported by the satellite with the baseline test",
  },
};

// check point card: title and mismatch verdict badge, below them risk · comparison (table of values read) · evidence
function checkpointCard(key, box, ...body) {
  const cp = CHECKPOINT[key];
  return el("div", { class: "m-box", id: `m-box-${key}` }, el("h5", {}, cp.title, badge(box.label)),
    el("dl", { class: "m-rce" },
      el("dt", {}, "Risk"), el("dd", {}, cp.risk),
      el("dt", {}, "Comparison"), el("dd", {}, cp.check, ...body),
      el("dt", {}, "Evidence"), el("dd", {}, cp.evidence)));
}

function hashCell(h) {
  if (h == null) return el("td", { class: "m-none" }, UNREAD);
  return el("td", { class: "m-hash", title: String(h) }, shortHash(String(h)));
}

// rows of the release mismatch (A) table: {point, what, ref, seen, role}. The approved baseline row (role baseline) is the reference, so it has no observed cell.
// a value not read (seen null) is not filled in with the reference hash
// with keep, only rows of that point are drawn (the seat screen shows only the values that seat holds). "" if there are no rows
export function dtTable(box, keep = null) {
  const body = (box.rows || []).filter((r) => !keep || keep.includes(r.point)).map((r) => {
    const head = [el("td", {}, DT_POINT[r.point] || r.point || ""), el("td", {}, r.what || ""), hashCell(r.ref)];
    if (r.role === "baseline") return el("tr", {}, ...head, el("td", { class: "m-quiet" }, "–"), el("td", { class: "m-quiet" }, r.ref == null ? "" : "Baseline"));
    let cmp = UNREAD;
    if (r.seen != null) cmp = r.ref == null ? "No baseline" : r.ref === r.seen ? "Same" : "Different";
    return el("tr", {}, ...head, hashCell(r.seen),
      el("td", { class: cmp === "Different" || cmp === UNREAD ? "m-none" : cmp === "Same" ? "" : "m-quiet" }, cmp));
  });
  return body.length ? el("div", { class: "m-scroll" }, el("table", { class: "m-t" },
    el("tr", {}, ...["Point", "Item", "Baseline hash", "Observed hash", "Comparison"].map((h) => el("th", {}, h))), ...body)) : "";
}

function dtBox(box) {
  return checkpointCard("dt", box,
    dtTable(box),
    el("p", { class: "m-note" }, DT_NOTE),
    box.note && box.note !== DT_NOTE && box.note !== DT_NOTE_KO ? el("p", { class: "m-note", id: "m-box-dt-note" }, box.note) : "");
}

const unixClock = (u) => {
  if (typeof u !== "number" || !Number.isFinite(u)) return null;
  const d = new Date(u * 1000);
  return `${p2(d.getHours())}:${p2(d.getMinutes())}:${p2(d.getSeconds())}`;
};

// rows of the configuration mismatch (B) table: {item, name, ref, seen, tol, unit, read_at, source}. If the approved profile is not in the DB, ref is empty and nothing is compared
export function otTable(box) {
  const body = (box.rows || []).map((r) => {
    const u = r.unit || "", val = (v) => `${typeof v === "number" ? v : String(v)}${u}`;
    const differs = r.seen != null && r.ref != null && (typeof r.ref === "number" && typeof r.seen === "number" && r.tol != null
      ? Math.abs(r.seen - r.ref) > r.tol : r.ref !== r.seen);
    const at = unixClock(r.read_at);
    const how = [at ? `Read at ${at}` : "", r.source ? `Source ${r.source}` : ""].filter(Boolean).join(", ");
    const refCell = r.ref == null ? el("td", { class: "m-quiet" }, box.profile_unread ? "Not read yet" : "Not in DB") : el("td", {}, r.ref_text || val(r.ref));
    return el("tr", {}, el("td", {}, r.name || r.item || ""), refCell,
      el("td", { class: r.seen == null || differs ? "m-none" : "", ...(how ? { title: how } : {}) }, r.seen == null ? UNREAD : (r.seen_text || val(r.seen))));
  });
  return body.length ? el("table", { class: "m-t" }, el("tr", {}, el("th", {}, "Item"), el("th", {}, "Approved profile"), el("th", {}, "Read before pass")), ...body) : "";
}

function otBox(box) {
  return checkpointCard("ot", box, otTable(box), box.note ? el("p", { class: "m-note" }, box.note) : "");
}

function conditionText(c) {
  if (!c) return "None (baseline test). The approved settings are used as they are";
  const plain = { pointing_bias_deg: "Antenna pointing azimuth error" }[c.item] || c.item;
  const v = typeof c.value === "number" ? `${c.value > 0 ? "+" : ""}${c.value.toFixed(1)}${c.item.endsWith("_deg") ? "°" : ""}` : String(c.value);
  return `${c.kind === "ot" ? "Operational configuration" : c.kind}: ${plain} ${v}. Other inputs are the same as in the baseline test`;
}

function unitList(s) {
  const a = s.unit.approved || {}, pass = s.unit.pass, cr = s.unit.criteria || {};
  const n = (s.chains || []).length;
  let window = "Not set";
  if (pass) {
    const t0 = fmtSimTime(pass.aos_sim, s.clock0, false), t1 = fmtSimTime(pass.los_sim, s.clock0, false);
    window = [t0 && t1 ? `${t0}–${t1}` : null, pass.max_el != null ? `maximum elevation ${Number(pass.max_el).toFixed(1)}°` : null,
      n ? `${n} command${n === 1 ? "" : "s"}` : null].filter(Boolean).join(", ") || "Not set";
  }
  const tm = telemetryPlain(cr.tm_packet || "");
  const clock = cr.nos3_clock_tol_s != null ? `, NOS3 clock within ${cr.nos3_clock_tol_s} s of the wall clock` : "";
  const crit = `Satellite report within ${cr.deadline_s} s after the command is sent, state check by ${tm ? `${tm.name} ${tm.kind}` : cr.tm_packet} every ${cr.tm_period_s} s${clock}`;
  return el("dl", { class: "m-unit" },
    el("dt", {}, "Approved baseline"), el("dd", {}, `Release ${a.release} (approval ${a.approval}), operational configuration ${a.configuration}, mission profile ${a.profile}`),
    el("dt", {}, "Changed condition"), el("dd", {}, conditionText(s.unit.condition)),
    el("dt", {}, "Pass"), el("dd", {}, window),
    el("dt", {}, "Verdict criteria"), el("dd", {}, crit));
}

const SRC = { g: "Ground", s: "Satellite", m: "Simulator" };
const src = (k) => el("span", { class: `src ${k}` }, SRC[k]);

function emptyCell(why) {
  return el("td", { class: "m-none" }, why);
}

function timeCell(t, field, c, s) {
  const hidden = (c.hidden || []).includes(field);
  if (hidden) return el("td", { class: "m-hid" }, "Not observable in contact");
  const analystOnly = s.view === "analyst" && (field === "sat_rx" || field === "proc");
  const cls = analystOnly ? "m-new" : "";
  const text = fmtSimTime(t, s.clock0);
  if (text) return el("td", { class: cls, ...(s.clock0 == null ? { title: NO_CLOCK } : {}) }, text);
  if (field === "proc" && !c.has_event) return el("td", { class: `m-quiet ${cls}`, title: NO_EVENT });   // commands without an assigned response event have an empty cell
  if (field === "proc" && c.proc_withheld) {   // the processing cell could not be used and was left empty: text and tooltip per reason (old bundles without a reason use the nearest command)
    const [word, why] = PROC_CAUSE[c.proc_cause] || PROC_CAUSE.near;
    return el("td", { class: `m-quiet ${cls}`, title: why }, word);
  }
  return el("td", { class: `m-none ${cls}` }, "None");
}

let focusCmd = null;   // command number chosen with "view this command" in the Shell tab
export function setJudgeFocus(index) {
  focusCmd = index;
}

function chainTable(s) {
  const heads = [["Ground send", "g"], ["Satellite receive", "m"], ["On-board processing", "m"], ["Satellite report", "s"], ["Ground receive", "g"]];
  const rows = s.chains.map((c) => {
    const name = commandName(c.command), tail = commandToken(c.command);
    const rep = c.report;
    const repCell = rep ? el("td", { class: rep.kind === "ok" ? "" : "m-none" }, rep.text || "") : emptyCell("None");
    const rxCell = rep ? timeCell(rep.t, "report_rx", c, s) : emptyCell("None");
    return el("tr", { class: c.index === focusCmd ? "focus" : "" },
      el("td", {}, el("b", { class: "m-cmd", ...(commandPlain(c.command) ? { title: commandPlain(c.command) } : {}) }, `#${c.index} ${name || tail}`), el("small", { class: "m-tail" }, c.command)),
      timeCell(c.sent, "sent", c, s), timeCell(c.sat_rx, "sat_rx", c, s), timeCell(c.proc, "proc", c, s), repCell, rxCell);
  });
  return el("div", { class: "m-scroll" }, el("table", { class: "m-t m-chains", id: "m-chains" },
    el("tr", {}, el("th", {}, "Command"), ...heads.map(([h, k]) => el("th", {}, h, src(k)))), ...rows));
}

function secs(x, d = 1) {
  return `${Number(x).toFixed(d)} s`;
}

// evidence row: round-trip time and processing delay, received reports, missing and intervals. Baseline test values in parentheses
function evidenceLines(s) {
  const lines = [];
  const metrics = (s.verdicts.commands || []).map((v, i) => [v.metric, s.chains[i]]).filter(([m]) => m);
  const lat = metrics.filter(([m]) => m.kind === "latency"), rtt = metrics.filter(([m]) => m.kind === "rtt");
  const ms = (x) => `${Math.round(x * 1000)} ms`;
  if (lat.length) {
    lines.push(`Command processing delay (on-board processing − ground send): ${lat.map(([m, c]) => `#${c.index} ${ms(m.cmp)} (baseline ${ms(m.base)})`).join(", ")}.`);
  }
  if (rtt.length) {
    lines.push(`Ground-observed round-trip time (send → report received): ${rtt.map(([m, c]) => `#${c.index} ${secs(m.cmp)} (baseline ${secs(m.base)})`).join(", ")}`
      + (s.view === "operator" ? " (the on-board processing time is not known during the pass, so the round-trip time is reported separately)." : "."));
  }
  // ground station RF: for a command without a satellite report, the RF send time is the last fact known on the ground
  const rf = s.chains.filter((c) => c.rf != null && !c.report && !(c.hidden || []).includes("rf"));
  rf.forEach((c) => lines.push(`The ground station RF sent frame #${c.index} at ${fmtSimTime(c.rf, s.clock0)}.`));
  const tm = s.tm;
  if (tm) {
    const st = s.verdicts.state && s.verdicts.state.metric;
    const inner = [];
    if (tm.missing_total) inner.push(`${tm.missing_head} not received because telemetry output started late, ${tm.missing_other} missing in the middle or end of the pass`);
    if (st && st.kind === "missing") inner.push(`baseline test ${st.base}`);
    const parts = [`${tm.received} reports received`, `${tm.missing_total} missing in total${inner.length ? ` (${inner.join("; ")})` : ""}`];
    if (tm.interval_median != null) parts.push(`reception interval without the missing reports: median ${secs(tm.interval_median, 2)}, 95th percentile ${secs(tm.interval_p95, 2)}`);
    const soFar = tm.upto != null && tm.w1 != null && tm.upto < tm.w1 ? ", so far" : "";   // during a pass: the elapsed part of the pass
    lines.push(`State check reports (every ${tm.period_s} s${soFar}): ${parts.join(", ")}.`);
  }
  return lines;
}

// verdict rows of the mission tasks (attitude control · data delivery). A baseline test shows whether the operational requirement is met, a comparison test the impact verdict
function missionItems(s) {
  return ((s.verdicts && s.verdicts.mission) || []).map((v) => el("li", { "data-task": v.key }, badge(v.label),
    el("span", {}, el("b", {}, `${tr(v.task)}. `),
      v.label === "기다리는 중" && !v.text ? "The verdict is made from the records after the pass ends." : sentence(v.text),
      v.changed_from ? el("span", { class: "m-changed" }, `changed from ${tr(v.changed_from)}`) : "")));
}

function verdictBox(s) {
  const items = [];
  (s.verdicts.commands || []).forEach((v, i) => {
    const c = s.chains[i];
    if (!c) return;
    const text = v.label === "기다리는 중" && !v.text ? "Before the verdict deadline. Waiting for the satellite report." : sentence(v.text);
    items.push(el("li", {}, badge(v.label), el("span", {}, el("b", {}, `Command #${c.index} processing. `), text,
      v.changed_from ? el("span", { class: "m-changed" }, `changed from ${tr(v.changed_from)}`) : "")));
  });
  const st = s.verdicts.state;
  const stText = st && st.label === "기다리는 중" && !st.text ? "The verdict is made after all reports of the pass are received." : st && sentence(st.text);
  if (st) items.push(el("li", {}, badge(st.label), el("span", {}, el("b", {}, "State check. "), stText,
    st.changed_from ? el("span", { class: "m-changed" }, `changed from ${tr(st.changed_from)}`) : "")));
  items.push(...missionItems(s));
  if (!items.length) return "";
  return el("div", { class: "m-judge", id: "m-judge" }, el("h5", {}, "Verdict"), el("ul", {}, ...items));
}

function baselineBox(s) {
  const usable = s.baseline_usable || [];
  // the reason uses a different criterion per view (ivv/judge.py baseline_usable): the operator uses processing confirmation reports, the post-analysis view satellite receive anomalies
  const why = s.view === "analyst"
    ? (ok) => (ok ? "There is a record of the command reaching the satellite." : "There is no record of the command reaching the satellite.")
    : (ok) => (ok ? "The processing confirmation report was received." : "The processing confirmation report was not received.");
  const items = s.chains.map((c, i) => el("li", {}, el("span", { class: `m-v ${usable[i] ? "ok" : "off"}` }, usable[i] ? "Baseline usable" : "Baseline not usable"),
    el("span", {}, el("b", {}, `Command #${c.index}. `), why(usable[i]))));
  items.push(...missionItems(s));
  return items.length ? el("div", { class: "m-judge", id: "m-judge" }, el("h5", {}, "Baseline usability"), el("ul", {}, ...items)) : "";
}

function evidenceFold(ev) {
  const pcaps = (ev.pcaps || []).map((p) => el("li", {}, `${p.file}`, p.t0 != null ? el("small", { class: "m-tail" }, ` simulation ${p.t0}–${p.t1} s`) : ""));
  const files = (ev.files || []).map((f) => el("li", {}, f));
  const notes = (ev.notes || []).map((n) => el("li", {}, sentence(n)));   // records the runner left in the evidence bundle (records it could not read, etc.)
  const d = el("details", { class: "m-fold", id: "m-evidence" }, el("summary", {}, "Raw evidence for this verdict"),
    notes.length ? el("p", { class: "m-note" }, "Test runner notes") : "", notes.length ? el("ul", { class: "m-list", id: "m-notes" }, ...notes) : "",
    pcaps.length ? el("p", { class: "m-note" }, "Packet captures (referenced by file and time range only)") : "", pcaps.length ? el("ul", { class: "m-list" }, ...pcaps) : "",
    el("p", { class: "m-note" }, "Files in the evidence bundle"), el("ul", { class: "m-list" }, ...files));
  return keepOpen(d, "evidence");
}

function keepOpen(d, key) {
  if (foldOpen[key]) d.open = true;
  d.addEventListener("toggle", () => { foldOpen[key] = d.open; });
  return d;
}

// automatic procedures (turn on telemetry output) and unplanned commands: commands excluded from the verdict are shown folded
function cmdList(list, s) {
  return el("ul", { class: "m-list" }, ...list.map((c) => el("li", {}, `${fmtSimTime(c.t, s.clock0) || "Time unknown"} `,
    commandPlain(c.name) || c.name || "", el("small", { class: "m-tail" }, c.name || ""))));
}

function excludedFolds(s) {
  const out = [], auto = (s.classes && s.classes.auto) || [], un = (s.classes && s.classes.unplanned) || [];
  if (auto.length || s.baseline_auto) {
    const base = s.baseline_auto != null ? ` (baseline ${s.baseline_auto})` : "";
    out.push(keepOpen(el("details", { class: "m-fold", id: "m-auto" }, el("summary", {}, `Automatic procedure: enable telemetry output, ${auto.length} time${auto.length === 1 ? "" : "s"}${base}`),
      auto.length ? cmdList(auto, s) : el("p", { class: "m-note" }, "Not run in this test")), "auto"));
  }
  if (un.length) {
    out.push(keepOpen(el("details", { class: "m-fold", id: "m-unplanned" }, el("summary", {}, `Unplanned commands: ${un.length}`),
      el("p", { class: "m-note" }, "These commands are not in the test definition, so they are excluded from the verdict."), cmdList(un, s)), "unplanned"));
  }
  return out;
}

function head(s, handlers, ui) {
  const bar = [];
  if ((s.tests || []).length) {
    const sel = el("select", { class: "m-select", id: "judge-test", "aria-label": "Select test" },
      ...s.tests.map((t) => el("option", { value: t.id }, `${t.id} ${t.title || ""}${t.has_bundle ? "" : " (no record)"}`)));
    sel.value = s.test || s.tests[0].id;
    sel.onchange = () => handlers.onTest(sel.value);
    const busy = s.active || ui.runPending;
    const btn = el("button", { class: "primary", id: "judge-run", ...(busy ? { disabled: "" } : {}) }, busy ? "Running" : "Start test");
    btn.onclick = () => handlers.onRun();
    bar.push(el("div", { class: "m-bar" }, sel, btn, ui.runError ? el("span", { class: "m-err", id: "judge-run-err", role: "alert" }, ui.runError) : ""));
    const last = lastRun(s);
    if (last) bar.push(last);
  }
  return bar;
}

// one line the runner left when it finished (runtime/ivv/last.json). Not shown while a test runs. Stays visible after the 30 s lock is released
function lastRun(s) {
  const L = s.last;
  if (s.active || !L || !L.test) return null;
  const at = unixClock(L.finished_unix);
  return el("p", { class: "m-note", id: "judge-last", "data-outcome": L.outcome || "", ...(at ? { title: `Finished at ${at}` } : {}) },
    `Last test ${L.test}: ${sentence(L.message || "")}`);
}

function buildJudge(s, handlers, ui) {
  const root = [];
  if (!s || s.available === false) {   // if nothing was received, only this line is shown (otherwise the line below)
    root.push(el("p", { class: "m-note", id: "judge-stale" }, "Verdict information was not received."));
    return root;
  }
  if (ui.stale) root.push(el("p", { class: "m-note", id: "judge-stale" }, `Verdict state was not received (last update ${ui.stale})`));
  const bar = head(s, handlers, ui);
  const showBody = s.source === "live" || s.source === "bundle";
  // comparison (1. mismatch verdict) is shown even without a test record: the values are read from the business DB and equipment, so it does not wait for a pass
  const showCheck = showBody || (s.source === "none" && !!s.unit && !!s.mismatch);
  const baselineText = s.baseline ? `Same command schedule as baseline test ${s.baseline.id}` : "";
  const seg = el("div", { class: "m-seg", role: "group", "aria-label": "Select view" },
    ...VIEWS.map(([k, label]) => el("button", { class: `m-segbtn${s.view === k ? " on" : ""}`, "aria-pressed": String(s.view === k),
      onclick: () => handlers.onView(k) }, label)));
  root.push(el("div", { class: "m-head" }, el("h3", {}, s.test ? `Test ${s.test}` : "Verdict",
    s.baseline ? el("small", { ...(s.baseline.run ? { title: `Run of the baseline evidence bundle: ${s.baseline.run}` } : {}) }, baselineText) : "",
    ""),
  showCheck ? seg : ""));
  if (showBody && s.view !== "developer" && ((s.classes && s.classes.unplanned) || []).length) {
    root.push(el("p", { class: "m-note m-diffsched", id: "judge-sched" }, "The command schedule differs from the baseline test"));
  }
  root.push(...bar);
  if (s.error) root.push(el("p", { class: "m-note m-err" }, s.error));
  if (s.message) root.push(el("p", { class: "m-note", id: "judge-msg" }, s.message));
  if (s.source === "live") root.push(el("p", { class: "m-note" }, "Live record of the current pass."));
  if (!showCheck) return root;

  root.push(unitList(s));
  const dev = s.view === "developer";
  root.push(el("div", { class: "m-sec" }, el("h4", {}, "1. Mismatch verdict", el("small", {}, "Compares the approved baseline with the actual values at two points")),
    el("div", { class: "m-two" }, dtBox(s.mismatch.dt),
      dev ? el("div", { class: "m-box" }, el("h5", {}, CHECKPOINT.ot.title),
        el("p", { class: "m-note" }, "The operational configuration is shown in the 'Operator · in contact' and 'Post-pass analyst' views.")) : otBox(s.mismatch.ot))));
  if (!showBody) return root;   // with no judged test there is no pass record for the impact verdict (the line above says so)
  if (dev) {
    root.push(el("div", { class: "m-sec" }, el("h4", {}, "2. Impact verdict", el("small", {}, "Judged separately from the mismatch verdict")),
      el("p", { class: "m-note" }, "Command and satellite report records are shown in the 'Operator · in contact' and 'Post-pass analyst' views.")));
  } else {
    const lines = evidenceLines(s);
    root.push(el("div", { class: "m-sec" }, el("h4", {}, "2. Impact verdict", el("small", {}, "Judged separately from the mismatch verdict")),
      s.chains.length ? chainTable(s) : el("p", { class: "m-note" }, "No commands were sent."),
      lines.length ? el("p", { class: "m-tm" }, ...lines.flatMap((l, i) => (i ? [el("br"), l] : [l]))) : "",
      missionBlock(s)));
    root.push(...excludedFolds(s));
    root.push(s.baseline ? verdictBox(s) : baselineBox(s));
    if (s.view === "analyst" && s.evidence) root.push(evidenceFold(s.evidence));
  }
  return root;
}

// draws into #judge-body. Not redrawn if what was received is the same as last time (so the open test list and folded sections do not close)
let lastDrawn = "";

export function renderJudge(state, handlers, ui = {}) {
  const sig = JSON.stringify([state, ui, focusCmd]);
  if (sig === lastDrawn) return;
  lastDrawn = sig;
  $("#judge-body").replaceChildren(...buildJudge(state, handlers, ui));
}
