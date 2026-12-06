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

const NEED_SHELL = "셸을 연 뒤 사용할 수 있다";
const NO_CMD = "도달 확인 명령 없음";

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
  if (kind === "ok") return "확인됨";
  if (kind === "reject") return "거부됨";
  if (waiting) return "기다리는 중";
  if (kind === "nochange") return "처리 기록 없음";
  return c.sent == null ? "미송신" : "응답 없음";
}

// 운용 시험 실행 중이면 단계 둘째 줄에 일정 명령마다 송신 시각과 위성 보고로 본 상태를 표시한다
function sentLine(ivv) {
  const chains = ivv && ivv.active ? ivv.chains || [] : [];
  if (!chains.length) return null;
  const verdicts = (ivv.verdicts && ivv.verdicts.commands) || [];
  return el("small", { class: "m-sentline" }, ...chains.map((c, i) => {
    const t = fmtSimTime(c.sent, ivv.clock0, false);
    const status = reportWord(c, verdicts[i]);
    return el("span", { class: `m-sent ${status === "확인됨" ? "done" : ""}` }, `#${c.index} ${t ? `송신 ${t} · ` : ""}${status}`);
  }));
}

function stepItem(step, i, state, handlers) {
  const open = state.open;
  let btns;
  if (step.action === "read_settings") {
    // [설정 읽기]는 셸 명령이 아니라 콘솔이 하는 읽기라 셸이 열려 있지 않아도 쓴다. 읽는 길이 열렸을 때만 보인다
    btns = state.canRead && handlers.readSettings
      ? [el("button", { class: "small", id: "seat-read-settings", ...(state.reading ? { disabled: "" } : {}),
        onclick: () => handlers.readSettings() }, step.label || "설정 읽기")]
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
const LOOK = { dt: "불일치 판정", impact: "영향 판정" };

function pathRow(p, state, handlers) {
  const [word, tone] = p.last ? pathWord(p.last.outcome) : ["결과 전", "off"];
  const look = LOOK[p.touches];
  const act = p.cmd ? button("시도", p.cmd, state.open, handlers) : el("span", { class: "m-nocmd" }, NO_CMD);
  // 영향 문장 끝의 괄호 메모는 줄에 싣지 않고 title에 둔다
  const [impact, note] = splitNote(p.impact);
  return el("div", { class: "m-path", title: `정책 흐름 ${p.flow}` }, act,
    el("div", {}, p.name, look ? el("span", { class: "m-look", title: "차단에 실패하면 시나리오 탭에서 확인할 항목" }, look) : "",
      el("small", { ...(note ? { title: note } : {}) }, `차단 실패 시: ${impact}`)),
    el("span", { class: `m-v ${tone}` }, word));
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
    return names.length ? `${b.name}(${names.join(" · ")})` : b.name;
  });
  const tail = held.length ? ` 대조 지점 ${held.map((k) => LETTER[k]).join(" · ")}의 값을 보유한다.` : "";
  return el("div", { class: "seat-v" },
    vmodel({ compact: true, lit, mine: held, tone: { dt: BADGE[label("dt")] || "off", ot: BADGE[label("ot")] || "off" },
      tip: { dt: `${CHECKPOINT.dt.title}: ${label("dt")}`, ot: `${CHECKPOINT.ot.title}: ${label("ot")}` },
      onPoint: (key) => handlers.openCheck(key), label: "V모델에서 이 자리의 단계" }),
    el("p", { class: "seat-stage" }, here.length ? `단계: ${here.join(", ")}.${tail}` : "정상 운용 연결이 없어 단계에 속하지 않는다."));
}

// 막아야 할 경로 목록은 참고 자료라 접어 둔다(2026-12-04 결정). 차단에 실패한 경로가 있으면 접힌 상태에서도 그 수를 표시한다.
// 편 상태는 자리마다 기억한다(결과가 바뀌어 카드를 다시 그려도 유지한다)
const pathsOpen = {};

function pathFold(node, seat, state, handlers) {
  const paths = seat.paths;
  const failed = paths.filter((p) => p.last && pathWord(p.last.outcome)[0] === "차단 실패").length;
  const fold = el("details", { class: "seat-fold", ...(pathsOpen[node] ? { open: "" } : {}) },
    el("summary", {}, el("span", {}, `막아야 할 경로 ${paths.length}개(참고)`),
      failed ? el("span", { class: "m-v bad" }, `차단 실패 ${failed}`) : ""),
    seat.paths_note ? el("p", { class: "m-note" }, seat.paths_note) : "",
    el("div", { class: "m-paths" }, ...paths.map((p) => pathRow(p, state, handlers))),
    el("div", {}, wikiLink("보안 통제와 한계 문서", () => handlers.openWiki("Controls-and-Limits"))));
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
    ? el("button", { class: "small", type: "button", ...(state.reading ? { disabled: "" } : {}), onclick: () => handlers.readSettings() }, "설정 읽기") : "";
  // 이 대조 지점이 식별하는 시나리오(시나리오별 영향 문서의 '대조 지점' 행). 이 자리에서 수행하는 시나리오는 아래 칸에 있으므로 뺀다
  const letter = LETTER[key];
  const found = (state.pages || []).filter((p) => p.point === letter && (OPS_SCENARIOS[p.name] || {}).seat !== view.node);
  return el("section", { class: "seat-sec seat-point" },
    el("h5", {}, cp.title, badge(box.label)),
    el("dl", { class: "m-rce" },
      el("dt", {}, "위험"), el("dd", {}, cp.risk),
      el("dt", {}, "대조"), el("dd", {}, cp.check, table, !table && box.note ? el("p", { class: "m-note" }, sentence(box.note)) : "",
        read, state.readNote && key === "ot" ? el("small", { class: "m-readnote", role: "status" }, state.readNote) : ""),
      ...(found.length ? [el("dt", { title: "이 대조 지점이 식별하는 시나리오" }, "시나리오"), el("dd", { class: "seat-found" },
        ...found.map((p) => wikiLink(p.title, () => handlers.openImpact(p.name))))] : [])),
    // 다른 탭으로 가는 링크는 마지막 대조 지점 칸에 한 번만 둔다
    last ? el("div", {}, wikiLink("시나리오 탭에서 대조 전체 보기", () => handlers.openJudge())) : "");
}

// 이 자리에서 수행하는 시나리오(운용 경로): 전술 · 제목(풀이 문서) · 영향
function scenarioRow(p, handlers) {
  return el("li", {},
    el("span", { class: "seat-tac" }, p.group || ""),
    wikiLink(p.title, () => handlers.openWiki(p.name), "seat-scn"),
    wikiLink("영향성 평가", () => handlers.openImpact(p.name)));
}

const FSW_SEAT = "jn-nos3";   // NOS3 위성의 비행 소프트웨어를 망 트윈에 연결하는 자리: 비행 소프트웨어 시나리오(시나리오 1 · 2)의 대상이다
const ATTACKER = "atk-it";    // 공격자 자리: 시나리오 1 · 2(시나리오별 흐름 · 판정 · 측정 기록)와 위키의 공격 시나리오 색인을 싣는다

// 비행 소프트웨어 시나리오(시나리오 탭의 시나리오별 공격 흐름)의 영향성 지표 측정 기록
function flightScenarios(handlers) {
  return [el("h5", {}, "비행 소프트웨어 시나리오", el("span", { class: "seat-src" }, "측정 기록")),
    el("p", { class: "m-note" }, "대상은 이 자리가 연결하는 NOS3 비행 소프트웨어다. 망 트윈과 분리한 NOS3 시험의 기록이며 이 실행의 관측이 아니다."),
    ...SCENARIOS.map((x) => el("div", { class: "seat-chain" },
      el("div", { class: "seat-chain-t" }, wikiLink(x.title, () => handlers.openWiki(x.page)),
        el("span", {}, x.scenario ? `${x.scenario} · ${x.dimension}` : x.dimension)), impactMeter(x))),
    el("div", {}, wikiLink("시나리오 탭에서 흐름 보기", () => handlers.openJudge()))];
}

// 공격자 자리: 이 자리의 침해 가정(DT&E 침해)에서 출발하는 시나리오 1 · 2를 시나리오별로 싣는다.
// 고른 시나리오의 공격 흐름 차트(시나리오 탭과 같은 차트: 전술 칸의 행위·조건, DT&E · OT&E 점검 상자와 판정), 영향성 지표의 측정 기록.
// 시나리오 선택은 시나리오 탭의 선택과 같다. 글은 빌더 파일과 측정 기록의 것이다(이 화면이 새로 짓는 공격 설명은 없다)
function attackerScenarios(handlers) {
  const flows = handlers.flows ? handlers.flows() : [];
  if (!flows.length) return [];
  const id = handlers.pickedFlow(), flow = flows.find((f) => f.id === id) || flows[0];
  const rec = handlers.scenarioRecord(flow.id);
  return [el("h5", {}, "시나리오 1 · 2", el("span", { class: "seat-src" }, "공격 흐름 · 측정 기록")),
    el("div", { class: "m-seg seat-scn-pick", role: "group", "aria-label": "시나리오 선택" }, ...flows.map((f) => el("button", { type: "button",
      class: f.id === flow.id ? "on" : "", "aria-pressed": String(f.id === flow.id), onclick: () => handlers.pickScenario(f.id) }, f.name))),
    handlers.flowChart(flow.id) || "",
    rec && rec.conditions ? impactMeter(rec) : "",
    el("p", { class: "m-note" }, "측정 기록은 망 트윈과 분리한 NOS3 시험의 기록이며 이 실행의 관측이 아니다."),
    el("div", { class: "seat-links" }, wikiLink("시나리오 탭에서 보기", () => handlers.openJudge()))];
}

// 위키의 공격 시나리오 색인: 전술마다 시나리오 문서. 시나리오 1 · 2의 공격 흐름에 든 문서는 점으로, 대조 지점은 글자로 표시한다
function tacticIndex(state, handlers) {
  const pages = state.pages || [], inFlow = state.flowPages || new Set();
  const rows = (state.tactics || []).map((t) => [t, pages.filter((p) => p.group === t)]).filter(([, list]) => list.length);
  if (!rows.length) return [];
  return [el("h5", {}, "공격 시나리오", el("span", { class: "seat-src" }, "위키 문서")),
    el("dl", { class: "seat-tactics" }, ...rows.flatMap(([t, list]) => [el("dt", {}, t), el("dd", {}, ...list.map((p) => {
      const seat = (OPS_SCENARIOS[p.name] || {}).seat;
      return el("span", { class: "seat-page" },
        inFlow.has(p.name) ? el("i", { class: "seat-inflow", title: "시나리오 1 · 2의 공격 흐름에 있는 행위" }) : "",
        wikiLink(p.title, () => handlers.openWiki(p.name)),
        p.point ? el("span", { class: "seat-pt", title: `대조 지점 ${p.point}에서 식별한다` }, p.point) : "",
        seat && handlers.openSeat ? el("button", { class: "small quiet seat-go", type: "button", title: "이 시나리오의 수행 위치(셸 탭의 자리)를 연다",
          onclick: () => handlers.openSeat(seat) }, handlers.name ? handlers.name(seat) : "자리") : "");
    }))])),
    el("div", { class: "seat-links" }, wikiLink("시나리오 색인", () => handlers.openWiki("Attack-Scenarios")),
      wikiLink("시나리오별 공격 흐름", () => handlers.openJudge()))];
}

function scenarioBlock(view, state, handlers) {
  const pages = state.pages || [];
  const here = pages.filter((p) => (OPS_SCENARIOS[p.name] || {}).seat === view.node);
  const kids = [
    ...(here.length ? [el("h5", {}, "이 자리에서 수행하는 시나리오"), el("ul", { class: "seat-scens" }, ...here.map((p) => scenarioRow(p, handlers)))] : []),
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
    state.flowPages.has(p.name) ? el("i", { class: "seat-inflow", title: "시나리오 1 · 2의 공격 흐름에 있는 행위" }) : "",
    wikiLink(p.title, () => handlers.openWiki(p.name)),
    seat ? el("button", { class: "small quiet seat-go", type: "button", title: "이 시나리오의 수행 위치(셸 탭의 자리)를 연다",
      onclick: () => handlers.openSeat(seat) }, handlers.name(seat)) : "");
}

export function renderAssume(a, state, handlers) {
  const mm = state.mismatch || {};
  const pages = a.pages.map((name) => (state.pages || []).find((p) => p.name === name)).filter(Boolean);
  const checks = a.points.map((key) => {
    const label = (mm[key] || {}).label || "확인 안 됨";
    return el("button", { class: "af-check", type: "button", onclick: () => handlers.openCheck(key) },
      el("span", { class: `vm-pin still ${BADGE[label] || "off"}` }, el("i", {}, LETTER[key])),
      el("span", {}, CHECKPOINT[key].title.replace(/^[AB] · /, "")), el("span", { class: `m-v ${BADGE[label] || "off"}` }, label));
  });
  return [
    el("header", { class: "assume-head" }, el("span", { class: "seat-role" }, "침해 가정"), el("b", {}, a.name), el("span", { class: "assume-where" }, a.where)),
    el("dl", { class: "m-rce" },
      el("dt", {}, "전제"), el("dd", {}, a.premise),
      el("dt", {}, "목표"), el("dd", {}, a.goal),
      el("dt", {}, "자리"), el("dd", { class: "assume-seats" }, ...state.seats.map((s) => el("button", {
        class: `small${s.id === state.current ? " on" : " quiet"}`, type: "button", "aria-pressed": String(s.id === state.current),
        onclick: () => handlers.openSeat(s.id) }, s.label))),
      el("dt", {}, "시나리오"), el("dd", { class: "seat-found" }, ...(pages.length ? pages.map((p) => pageLink(p, state, handlers))
        : [el("span", { class: "m-quiet" }, "이 가정의 시나리오 문서는 없다.")])),
      el("dt", {}, "식별"), el("dd", { class: "af-checks" }, ...checks,
        a.impact ? el("button", { class: "af-check", type: "button", onclick: () => handlers.openJudge() }, "임무 영향 평가(OT&E)") : "")),
    state.denied ? el("p", { class: "assume-ref" }, `이 영역에서 출발하는 막아야 할 경로 ${state.denied}개는 망 정책이 차단한다(참고).`,
      wikiLink("망 정책 표", () => handlers.openPolicy())) : "",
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
    el("span", { class: "num" }, `${fmtCount(t.rows)}건`)));
  return el("section", { class: "seat-sec seat-db" },
    el("h5", {}, "DB 기록"),
    db.ok === false ? el("p", { class: "m-note" }, sentence(`DB를 읽지 못했다(${db.error || "응답 없음"})`)) : el("ul", { class: "seat-dbs" }, ...rows),
    handlers.openDb ? el("div", {}, wikiLink("데이터 탭에서 보기", () => handlers.openDb())) : "");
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
    el("span", { class: "num muted" }, `송신 ${fmtCount(x.sent)} · 수신 ${fmtCount(x.recv)}`)));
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
      el("span", { class: "feed-dir", title: out ? "송신" : "수신" }, out ? "→" : "←"),
      el("span", { class: "feed-peer", title: out ? p.dst || "" : p.src || "" }, handlers.name(out ? p.dst : p.src)),
      el("span", { class: `badge ${p.proto}` }, handlers.proto(p.proto)),
      el("span", { class: "feed-info", title: p.info }, p.info.includes(APP_SEP) ? p.info.slice(p.info.indexOf(APP_SEP) + APP_SEP.length) : p.info),
      el("span", { class: "feed-t" }, `${n > 1 ? `${fmtCount(n)}개 · ` : ""}${p.t.toFixed(1)} s`));
  });
  const empty = !peerRows.length && !rows.length;
  return [
    el("h5", {}, "송수신 패킷"),
    empty ? el("p", { class: "muted conns-empty" }, "캡처된 패킷이 없다.") : "",
    peerRows.length ? el("ul", { class: "peers" }, ...peerRows) : "",
    rows.length ? el("ol", { class: "feed" }, ...rows) : "",
    !empty ? el("div", {}, wikiLink("패킷 탭에서 보기", () => handlers.showPackets())) : "",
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
    return el("span", { class: `m-v ${usable[i] ? "ok" : "off"}` }, usable[i] ? "기준 사용 가능" : "기준 사용 불가");
  }
  return el("span", { class: `m-v ${BADGE[v.label] || "off"}` }, v.label);
}

function chainCard(ivv, i, handlers) {
  const c = ivv.chains[i], v = ((ivv.verdicts || {}).commands || [])[i];
  const tx = fmtSimTime(c.sent, ivv.clock0), rx = c.report ? fmtSimTime(c.report.t, ivv.clock0) : null;
  const tail = commandToken(c.command);
  const word = reportWord(c, v), ok = c.report && c.report.kind === "ok";
  return [
    el("div", { class: "t" }, el("b", {}, `방금: 명령 #${c.index} ${tail}`), verdictBadge(ivv, i, v)),
    chain(stage(`지상 송신 ${tx || "대기"}`, !tx), stage(ok ? `위성 보고: ${c.report.text || "수신"}` : `위성 보고 ${word}`, !ok),
      stage(`지상 수신 ${rx || "대기"}`, !rx)),
    el("div", {}, el("button", { class: "link m-link", onclick: () => handlers.openJudge(c.index) }, "시나리오 탭에서 이 명령 보기")),
  ];
}

function operatorLast(conns, ivv, handlers) {
  const chains = ivv && ivv.active ? ivv.chains || [] : [];
  let latest = -1;   // 가장 늦게 보낸 사슬
  chains.forEach((c, i) => {
    if (c.sent != null && (latest < 0 || c.sent > chains[latest].sent)) latest = i;
  });
  const newest = (conns || []).reduce((a, b) => (!a || b.last_t > a.last_t ? b : a), null);
  if (!newest) return latest >= 0 ? chainCard(ivv, latest, handlers) : [el("div", { class: "m-can" }, "송신한 명령 없음")];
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
  const sent = el("span", { class: "st", title: seat.node }, `${handlers.label || seat.node} 송신 ${clock(c.age_s)}`);
  let flow;
  if (f.outcome === "차단") flow = chain(sent, stage(f.where ? `${f.where}(차단 기록)` : "차단 기록(위치 미상)"), stage(`${p.name} 미도달`, true));
  else if (f.outcome === "통과") flow = chain(sent, stage(f.where ? `${f.where} 통과` : "통과(위치 미상)"), stage(`${p.name} 도달`));
  else flow = chain(sent, stage("확인 안 됨", true));
  const line = (seat.meaning[p.touches] || {})[word];
  const why = f.outcome === "확인 안 됨" ? `근거: ${f.evidence || "확인 안 됨"}` : line;
  return [
    el("div", { class: "t", title: `정책 흐름 ${p.flow}` }, el("b", {}, `방금: ${p.name}`), el("span", { class: `m-v ${tone}` }, word)),
    flow,
    el("div", {}, why || "", f.outcome === "차단"
      ? el("button", { class: "link m-link", onclick: () => handlers.showDrops(c.dst || "") }, " 차단 기록 원문") : ""),
  ];
}

// 반환: 카드 안을 채울 노드 배열. 보일 것이 없으면 null(카드를 숨긴다)
// handlers: { openJudge(i), showDrops(dst), connCard(c) }
export function renderLast(seat, conns, ivv, handlers) {
  if (!seat) return null;
  if (seat.paths && seat.paths.length) return attackerLast(seat, conns, handlers);
  return operatorLast(conns, ivv, handlers);
}
