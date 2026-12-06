// 셸 탭의 자리 화면. 자리(컨테이너)마다 같은 순서로 그린다.
//   자리 카드(셸 위): 이름·상태·하는 일, V모델에서 이 자리의 단계와 대조 지점 A·B, 이 자리의 할 일(운용자 단계, 공격자 경로)
//   자리 근거(셸 아래): 대조 지점에서 이 자리가 보유한 값, DB 기록, 시나리오(위키 문서), 송수신 패킷
//   '방금' 카드(셸 아래): 방금 한 일의 결과
// 글은 서버(/api/node/{node}/seat, /api/ivv, /api/wiki)와 모델(explain.yaml)이 준 것을 그대로 쓴다.
// 단추는 명령을 셸에 넣기만 한다. [설정 읽기]만 콘솔의 읽기를 부른다(handlers.readSettings). 이 파일은 화면만 그리고
// 서버를 부르지 않는다.

import { el, fmtCount, pad2, splitNote } from "./dom.js";
import { commandToken, flowWhy, stages } from "./explain.js";
import { impactMeter } from "./impact.js";
import { BADGE, CHECKPOINT, badge, dtTable, fmtSimTime, otTable, sentence } from "./judge.js";
import { OPS_SCENARIOS, SCENARIOS } from "./scenarios.js";
import { vmodel, POINT_BOX, STAGE_BOX, V_BOXES } from "./vmodel.js";
import { tr } from "./i18n.js";

const NEED_SHELL = "Available after the shell is opened";
const NO_CMD = "No delivery check command";

// 마지막 결과 → 막아야 할 경로의 결과 낱말. 차단 기록이 있는 '차단'만 차단이다
const PATH_WORD = { "통과": ["차단 실패", "bad"], "차단": ["차단", "ok"] };
const pathWord = (outcome) => PATH_WORD[outcome] || ["확인 안 됨", "off"];

export const seatClass = (seat) => (seat && seat.paths && seat.paths.length ? "m-seat atk" : "m-seat");   // seat: 서버의 자리 내용(없으면 null)

function button(label, cmd, open, handlers) {
  return el("button", { class: "small", ...(open ? {} : { disabled: "", title: NEED_SHELL }),
    onclick: () => handlers.type(cmd) }, label);
}

// 위성 보고로 본 명령 상태. 시한이 지났는지는 판정이 정한다(기다리는 중이면 아직 시한 전이다)
function reportWord(c, v) {
  const waiting = !v || v.label === "기다리는 중";
  const kind = c.report && c.report.kind;
  if (kind === "ok") return "Confirmed";
  if (kind === "reject") return "Rejected";
  if (waiting) return "Waiting";
  if (kind === "nochange") return "No processing record";
  return c.sent == null ? "Not sent" : "No response";
}

// 운용 시험 실행 중이면 단계 둘째 줄에 일정 명령마다 송신 시각과 위성 보고로 본 상태를 표시한다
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
    // [설정 읽기]는 셸 명령이 아니라 콘솔이 하는 읽기라 셸이 열려 있지 않아도 쓴다. 읽는 길이 열렸을 때만 보인다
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

// 차단에 실패했을 때 시나리오 탭에서 확인할 항목. 자리 카드 meaning(dt·impact·none)과 같은 짝이다
const LOOK = { dt: "Mismatch verdict", impact: "Impact verdict" };

function pathRow(p, state, handlers) {
  const [word, tone] = p.last ? pathWord(p.last.outcome) : ["No result", "off"];
  const look = LOOK[p.touches];
  const act = p.cmd ? button("Try", p.cmd, state.open, handlers) : el("span", { class: "m-nocmd" }, NO_CMD);
  // 영향 문장 끝의 괄호 메모는 줄에 싣지 않고 title에 둔다
  const [impact, note] = splitNote(p.impact);
  return el("div", { class: "m-path", title: `Policy flow ${p.flow}` }, act,
    el("div", {}, p.name, look ? el("span", { class: "m-look", title: "What to check in the Scenarios tab if blocking fails" }, look) : "",
      el("small", { ...(note ? { title: note } : {}) }, `If blocking fails: ${impact}`)),
    el("span", { class: `m-v ${tone}` }, tr(word)));
}

// ------------------------------------------------------------------ V모델에서 이 자리의 단계
// 단계는 explain.yaml의 stages이고, V모델의 상자와의 대응은 vmodel.js의 STAGE_BOX다
const stageShort = (name) => String(name || "").replace(/\(.*\)$/, "").trim();

// 대조 지점의 값을 보유한 자리. A의 행(point)은 그 값이 기록된 DB이고(ivv/ledger.py의 SPECS와 같다),
// B는 승인 임무 프로파일이 있는 운용 DB와 교신 전에 설정을 읽는 비행역학이다
const DT_ROWS = { "dev-db": ["approval", "build"], "test-db": ["ait"], "ops-db": ["ops"] };
const OT_SEATS = ["ops-db", "jn-fds"];
const LETTER = { dt: "A", ot: "B" };

// 이 자리가 값을 보유한 대조 지점: ["dt"], ["ot"], ["dt", "ot"], []
export function seatPoints(node) {
  return [...(DT_ROWS[node] ? ["dt"] : []), ...(OT_SEATS.includes(node) ? ["ot"] : [])];
}

// 이 자리가 속한 단계: 이 자리에서 출발하거나 도착하는 정상 운용 연결의 단계(explain.yaml flows의 stage)
export function seatStages(node, flows) {
  const out = new Set();
  for (const f of flows || []) {
    if (f.expect !== "allow" || (f.src !== node && f.dst !== node)) continue;
    const why = flowWhy(f.id);
    if (why && why.stage) out.add(why.stage);
  }
  return out;
}

// V모델(이 자리의 단계를 칠한다)과 그 아래 한 줄. 대조 지점 표지는 현재 불일치 판정의 색이고, 이 자리가 값을 보유한 지점은 채운다
function stageBlock(view, state, handlers) {
  const mm = state.mismatch || {};
  const label = (key) => (mm[key] || {}).label || "확인 안 됨";
  const byKey = new Map(stages().map((x) => [x.key, x]));
  const mine = [...view.stages].filter((k) => byKey.has(k) && STAGE_BOX[k]);
  const held = seatPoints(view.node);
  // 칠하는 상자: 이 자리의 단계와, 이 자리가 보유한 대조 지점의 값이 놓이는 상자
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

// 막아야 할 경로 목록은 참고 자료라 접어 둔다(2026-12-04 결정). 차단에 실패한 경로가 있으면 접힌 상태에서도 그 수를 표시한다.
// 편 상태는 자리마다 기억한다(결과가 바뀌어 카드를 다시 그려도 유지한다)
const pathsOpen = {};

function pathFold(node, seat, state, handlers) {
  const paths = seat.paths;
  const failed = paths.filter((p) => p.last && pathWord(p.last.outcome)[0] === "차단 실패").length;
  const fold = el("details", { class: "seat-fold", ...(pathsOpen[node] ? { open: "" } : {}) },
    el("summary", {}, el("span", {}, `Paths to block: ${paths.length} (reference)`),
      failed ? el("span", { class: "m-v bad" }, `Block failed: ${failed}`) : ""),
    seat.paths_note ? el("p", { class: "m-note" }, seat.paths_note) : "",
    el("div", { class: "m-paths" }, ...paths.map((p) => pathRow(p, state, handlers))),
    el("div", {}, wikiLink("Controls and limits page", () => handlers.openWiki("Controls-and-Limits"))));
  fold.ontoggle = () => { pathsOpen[node] = fold.open; };
  return fold;
}

// ------------------------------------------------------------------ 자리 카드(셸 위)
// view: { node, label, where, ip, status: {word, cls, raw} | null, sys: {what, does} | null, stages: Set, seat: 서버의 자리 내용 | null }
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

// ------------------------------------------------------------------ 자리 근거(셸 아래)
const wikiLink = (text, onclick, cls = "") => el("button", { class: `link m-link ${cls}`.trim(), type: "button", onclick }, text);

// 대조 지점 칸: 시나리오 탭의 대조 지점 카드와 같은 문장(위험 · 대조)에, 이 자리가 보유한 값의 행만 표시한다
function pointBlock(key, view, state, handlers, last) {
  const box = (state.mismatch || {})[key];
  if (!box) return null;
  const cp = CHECKPOINT[key];
  const table = key === "dt" ? dtTable(box, DT_ROWS[view.node]) : otTable(box);
  const read = key === "ot" && state.canRead && handlers.readSettings
    ? el("button", { class: "small", type: "button", ...(state.reading ? { disabled: "" } : {}), onclick: () => handlers.readSettings() }, "Read settings") : "";
  // 이 대조 지점이 식별하는 시나리오(시나리오별 영향 문서의 '대조 지점' 행). 이 자리에서 수행하는 시나리오는 아래 칸에 있으므로 뺀다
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
    // 다른 탭으로 가는 링크는 마지막 대조 지점 칸에 한 번만 둔다
    last ? el("div", {}, wikiLink("View all comparisons in the Scenarios tab", () => handlers.openJudge())) : "");
}

// 이 자리에서 수행하는 시나리오(운용 경로): 전술 · 제목(풀이 문서) · 영향
function scenarioRow(p, handlers) {
  return el("li", {},
    el("span", { class: "seat-tac" }, tr(p.group || "")),
    wikiLink(p.title, () => handlers.openWiki(p.name), "seat-scn"),
    wikiLink("Impact assessment", () => handlers.openImpact(p.name)));
}

const FSW_SEAT = "jn-nos3";   // NOS3 위성의 비행 소프트웨어를 망 트윈에 연결하는 자리: 비행 소프트웨어 시나리오(시나리오 1 · 2)의 대상이다
const ATTACKER = "atk-it";    // 공격자 자리: 시나리오 1 · 2(시나리오별 흐름 · 판정 · 측정 기록)와 위키의 공격 시나리오 색인을 싣는다

// 비행 소프트웨어 시나리오(시나리오 탭의 시나리오별 공격 흐름)의 영향성 지표 측정 기록
function flightScenarios(handlers) {
  return [el("h5", {}, "Flight software scenarios", el("span", { class: "seat-src" }, "Measured record")),
    el("p", { class: "m-note" }, "The target is the NOS3 flight software that this seat connects. It is the record of NOS3 tests run apart from the network twin, not an observation of this run."),
    ...SCENARIOS.map((x) => el("div", { class: "seat-chain" },
      el("div", { class: "seat-chain-t" }, wikiLink(x.title, () => handlers.openWiki(x.page)),
        el("span", {}, x.scenario ? `${x.scenario} · ${x.dimension}` : x.dimension)), impactMeter(x))),
    el("div", {}, wikiLink("View the flow in the Scenarios tab", () => handlers.openJudge()))];
}

// 공격자 자리: 이 자리의 침해 가정(DT&E 침해)에서 출발하는 시나리오 1 · 2를 시나리오별로 싣는다.
// 고른 시나리오의 공격 흐름 차트(시나리오 탭과 같은 차트: 전술 칸의 행위·조건, DT&E · OT&E 점검 상자와 판정), 영향성 지표의 측정 기록.
// 시나리오 선택은 시나리오 탭의 선택과 같다. 글은 빌더 파일과 측정 기록의 것이다(이 화면이 새로 짓는 공격 설명은 없다)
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
    el("p", { class: "m-note" }, "The measured record is from NOS3 tests run apart from the network twin, not an observation of this run."),
    el("div", { class: "seat-links" }, wikiLink("View in the Scenarios tab", () => handlers.openJudge()))];
}

// 위키의 공격 시나리오 색인: 전술마다 시나리오 문서. 시나리오 1 · 2의 공격 흐름에 든 문서는 점으로, 대조 지점은 글자로 표시한다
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

// ------------------------------------------------------------------ 침해 가정 카드
// a: scenarios.js의 COMPROMISES 한 항목. state: { seats: [{id, label}], current, pages, flowPages, mismatch, denied }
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
    const label = (mm[key] || {}).label || "확인 안 됨";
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

// 셸 아래: 대조 지점, 시나리오. 보일 것이 없으면 빈 배열
export function renderMore(view, state, handlers) {
  const keys = seatPoints(view.node);
  return [...keys.map((key, i) => pointBlock(key, view, state, handlers, i === keys.length - 1)), dbBlock(state.db, handlers),
    scenarioBlock(view, state, handlers)].filter(Boolean);
}

// DB 자리: 이 DB의 테이블과 행 수(/api/db의 그 DB 카드). 읽지 못했으면 이유를 표시한다.
// 테이블 설명은 첫 구절만 싣고 전체는 툴팁에 둔다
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

const APP_SEP = " · ";   // 패킷 내용 칸에서 전송 계층 요약과 응용 내용을 가르는 글자(console/server.py packet_info)

// ------------------------------------------------------------------ 송수신 패킷
// traffic: /api/node/{node}의 응답(peers, sent, recv). recent: 이 자리가 출발지나 도착지인 최근 패킷(오래된 것부터).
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
  // 응용 내용이 해석된 패킷("포트 … · 내용")과 차단 기록을 보인다. 그런 패킷이 없을 때만 전송 계층 줄을 보인다
  const told = recent.filter((p) => p.info.includes(APP_SEP) || p.proto === "drop" || p.proto === "icmp");
  // 같은 상대와 주고받은 같은 내용의 패킷이 이어지면 한 줄로 묶고 개수를 붙인다(텔레메트리 프레임이 목록을 덮지 않게)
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

// 운용자의 마지막 명령이 일정에 든 것인가: 가장 새 연결의 시작 시각이 판정 시험의 가장 늦은 '지상 송신'과 2초 안이다
// (둘 다 pcap 시뮬레이션 초). 아니면 그 연결 카드를 보인다. 연결이 하나도 없으면 가장 늦게 보낸 사슬, 그것도 없으면 '송신한 명령 없음'.
const SCHEDULED_WITHIN_S = 2;

// 배지: 비교 시험은 영향 판정(시나리오 탭과 같은 색), 기준 시험은 판정 대신 기준 사용 가능 여부(판정 시한 전이면 기다리는 중)
function verdictBadge(ivv, i, v) {
  if (!v) return "";
  const usable = Array.isArray(ivv.baseline_usable) ? ivv.baseline_usable : null;
  if (usable && v.label !== "기다리는 중") {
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
  let latest = -1;   // 가장 늦게 보낸 사슬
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
  // 화면에는 이름을 보이고, 컨테이너 이름은 마우스를 올리면 보인다
  const sent = el("span", { class: "st", title: seat.node }, `${handlers.label || seat.node} sent ${clock(c.age_s)}`);
  let flow;
  if (f.outcome === "차단") flow = chain(sent, stage(f.where ? `${f.where} (block record)` : "Block record (location unknown)"), stage(`Not delivered to ${p.name}`, true));
  else if (f.outcome === "통과") flow = chain(sent, stage(f.where ? `Passed ${f.where}` : "Passed (location unknown)"), stage(`Delivered to ${p.name}`));
  else flow = chain(sent, stage("Not checked", true));
  const meaning = seat.meaning[p.touches] || {};
  const line = meaning[word] ?? meaning[tr(word)];   // 서버 문장의 열쇠는 결과 낱말(차단 · 차단 실패). 영문 열쇠도 받는다
  const why = f.outcome === "확인 안 됨" ? `Evidence: ${tr(f.evidence || "확인 안 됨")}` : line;
  return [
    el("div", { class: "t", title: `Policy flow ${p.flow}` }, el("b", {}, `Just now: ${p.name}`), el("span", { class: `m-v ${tone}` }, tr(word))),
    flow,
    el("div", {}, why || "", f.outcome === "차단"
      ? el("button", { class: "link m-link", onclick: () => handlers.showDrops(c.dst || "") }, " Raw block record") : ""),
  ];
}

// 반환: 카드 안을 채울 노드 배열. 보일 것이 없으면 null(카드를 숨긴다)
// handlers: { openJudge(i), showDrops(dst), connCard(c) }
export function renderLast(seat, conns, ivv, handlers) {
  if (!seat) return null;
  if (seat.paths && seat.paths.length) return attackerLast(seat, conns, handlers);
  return operatorLast(conns, ivv, handlers);
}
