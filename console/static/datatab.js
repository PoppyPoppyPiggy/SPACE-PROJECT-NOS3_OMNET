// [데이터] 탭: 세 기관의 업무 DB를 V모델(논문 그림 2)의 단계에 맞춰 읽는다. 맨 위가 V모델과 단계별 기록(대조 지점 A·B의 값)이고,
// 그 아래가 업무 한 건이 DT&E 클러스터(개발) → OT&E 클러스터(시험) → 임무 운용(운용)으로 넘어가며 남긴 기록(공정 흐름),
// DB 구조, DB별 내용이다. 화면은 읽기만 한다
import { el, svg, api, fmtCount } from "./dom.js";
import { dbValue, systemOf, stepFlows, dbLinks, flowWhy, stages } from "./explain.js";
import { BADGE, CHECKPOINT } from "./judge.js";
import { SCENARIOS } from "./scenarios.js";
import { vmodel, boxName, POINT_BOX, STAGE_BOX } from "./vmodel.js";
import { tr } from "./i18n.js";

const S = { dbs: null, trace: null, erd: null, ivv: null, box: null, openWf: null, node: null, table: null, rows: null, busy: false, msg: "", expand: new Set() };
let NODES = {};
let CTX = { flowById: () => null, showPath: () => {}, clearPath: () => {}, openCheck: () => {}, openScenario: () => {} };
const LANE_ORDER = ["test-db", "dev-db", "ops-db"];   // 개발 DB가 가운데: DB 사이 참조가 모두 이웃 칸끼리 이어진다

// ctx: {flowById(id) → {src, dst, port, expect}, showPath(src, dst), clearPath(), openCheck(key) 시나리오 탭의 대조 지점 카드, openScenario()}
export function setDataCtx(ctx) {
  CTX = { ...CTX, ...ctx };
}
// DB의 site 값(사이트 이름) → 사이트 ID(색 클래스 dj·gn·jn). 모델의 구역 메타(zone_info)에서 만든다.
// 모델에 없는 이름은 색 없이 글자만 그린다(예시 데이터를 다시 넣기 전의 DB에는 이전 값이 남아 있다)
let SITE_ID = null;
const siteClass = (name) => (SITE_ID && (SITE_ID.get(name) || SITE_ID.get(tr(name)))) || "";   // 한국어 예시 데이터로 채운 옛 DB는 한국어 사이트 이름을 담는다

async function loadSites() {
  if (SITE_ID) return;
  try {
    const info = (await api("/api/model")).zone_info || {};
    SITE_ID = new Map(Object.values(info).filter((z) => z.site && z.site_name).map((z) => [z.site_name, z.site]));
  } catch (e) {
    SITE_ID = null;   // 다음에 다시 읽는다. 색이 없어도 기록은 그린다
  }
}

export function setDataNodes(nodes) {
  NODES = nodes;
}

// ---------------------------------------------------------------- 값 모양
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

// ---------------------------------------------------------------- V모델과 단계별 기록
// 업무 단계(DB에 기록된 이름) → V모델의 상자. 통합·평가 쪽을 시간 순서로 올라간다:
// 빌드·구성(패키지 등록) → 통합시험(시험 입고) → 체계 검증(지상 시험, 배포 기준 확정, 운용 인수) → 임무 타당성 확인(운용 형상)
const STEP_BOX = {
  "패키지 등록": "build",
  "시험 요청 송신": "itest", "시험 요청 수신": "itest", "입력 파일 검증": "itest",
  "시험 시작": "sysv", "시험 판정": "sysv", "결과 통지": "sysv", "시험 결과 수신": "sysv", "승인": "sysv", "반려": "sysv", "릴리스": "sysv",
  "운용기관에 인계": "sysv", "배포본 수신": "sysv", "배포본 검증": "sysv", "인수 완료": "sysv", "인수 확인 수신": "sysv",
  "운용 형상 등록": "mval",
};
const POINT_NAME = { approval: "Approved baseline", build: "Build server", ait: "AIT test input", ops: "Release acceptance" };
const HELD = new Set(["mission", "build", "itest", "sysv", "mval"]);   // 이 테스트베드에 기록이 있는 상자
const stageShort = (name) => String(name || "").replace(/\(.*\)$/, "").trim();
const shortHash = (h) => (typeof h === "string" && h.length > 12 ? `${h.slice(0, 4)}…${h.slice(-4)}` : String(h));

// 상자 → 그 상자에 해당하는 테스트베드 단계의 이름들
function stagesOf(box) {
  return stages().filter((st) => STAGE_BOX[st.key] === box).map((st) => stageShort(st.name));
}

// 업무(workflow)마다 도달한 V모델 상자: 상자 → 그 상자에 기록된 업무 단계들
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

// V모델 상자 아래에 적는 한 줄: 테스트베드의 단계 이름과 그 단계까지 기록된 업무 수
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

// 대조 지점 A: 인계 지점마다 기록된 해시값을 왼쪽에서 오른쪽으로 잇는다(승인본 → 빌드 서버 → AIT 시험 입력 → 운용 인수)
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

// 대조 지점 B: 승인 임무 프로파일과 교신 전에 장비에서 읽은 설정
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

// 임무 목적(운용 요구) ↔ 임무 타당성 확인: 운용 요구조건과 시나리오 1 · 2의 측정 기록
function requirementBlock() {
  const fmt = (x, v) => `${v.toFixed(1)}${x.unit === "%" ? " %" : x.unit}`;
  const runs = (x, name) => ((x.conditions.find((c) => c.name === name) || {}).runs || []).map((v) => fmt(x, v)).join(" · ");
  const rows = SCENARIOS.map((x) => el("tr", {}, el("td", {}, el("b", {}, x.metric), el("small", {}, x.dimension)),
    el("td", { ...(x.basisNote ? { title: x.basisNote } : {}) }, x.basis),
    el("td", {}, runs(x, "정상")), el("td", { class: "bad" }, runs(x, "공격"))));
  return el("div", { class: "vblock" }, el("h4", {}, "Operational requirements and measured records", el("button", { class: "link m-link", type: "button", onclick: () => CTX.openScenario() }, "View in the Scenarios tab")),
    el("p", { class: "vs-note" }, "Mission validation compares the operational requirements of the mission objective with measured values. The measured values are the record of NOS3 tests run apart from the network twin."),
    el("table", { class: "vs-t" }, el("thead", {}, el("tr", {}, ...["Indicator", "Operational requirement", "Normal condition", "Attack condition"].map((h) => el("th", {}, h)))), el("tbody", {}, ...rows)));
}

// 업무별 진행: 업무마다 V모델의 통합·평가 단계 가운데 어디까지 기록됐는지. 반려된 업무는 그 단계에 표시한다
function progressBlock() {
  const flows = (S.trace && S.trace.workflows) || [];
  if (!flows.length) return "";
  const cols = ["build", "itest", "sysv", "mval"];
  const rows = flows.map((w) => {
    const at = reached(w), first = w.events[0];
    return el("tr", { onclick: () => openWorkflow(w.workflow_id) }, el("th", { scope: "row" }, el("code", {}, w.workflow_id), el("small", {}, first ? first.detail : "")),
      ...cols.map((box) => {
        const steps = at.get(box) || [], stop = steps.find((e) => e.step === "반려");
        if (!steps.length) return el("td", { class: "pg none" }, "–");
        return el("td", { class: `pg ${stop ? "stop" : "done"}`, title: steps.map((e) => `${fmtTime(e.at)} ${tr(e.step)}`).join("\n") },
          el("i", { "aria-hidden": "true" }), stop ? "Rejected" : `${steps.length} step${steps.length === 1 ? "" : "s"}`);
      }));
  });
  return el("div", { class: "vblock" }, el("h4", {}, "Progress by workflow"),
    el("div", { class: "m-scroll" }, el("table", { class: "vs-t pg-t" }, el("thead", {}, el("tr", {}, el("th", {}, "Workflow"), ...cols.map((box) => el("th", {}, boxName(box))))),
      el("tbody", {}, ...rows))));
}

// 업무별 진행의 행을 누르면 공정 흐름에서 그 업무를 펴고 그 자리로 간다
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
  const label = (key) => (mm[key] || {}).label || "확인 안 됨";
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

// ---------------------------------------------------------------- 공정 흐름(업무 추적)
// 업무 한 건이 지나간 단계를 위에서 아래로 잇는다. 단계 = 원 하나, 원의 색 = 수행 기관. 단계마다 DB에 기록된 내용과
// 그 단계가 망에서 만드는 패킷 흐름(출발 → 도착, 프로토콜·포트, 그 연결이 하는 일)을 적는다.
// 대조 지점 A(배포본 불일치)의 해시값을 대조하는 단계에는 표지를 붙인다(시나리오 탭의 표와 같은 지점이다)
const CHECK_AT = {
  "입력 파일 검증": "Point where the hash of the AIT test input is compared with the approved baseline",
  "릴리스": "Point where the approved baseline is fixed",
  "배포본 검증": "Point where the release manifest hash is compared at release acceptance",
};
const ORG = { dj: "Development organisation", gn: "Manufacturing and test organisation", jn: "Operations organisation" };   // 사이트 ID → 기관(띠 머리글)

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
    if (e.site !== last) {   // 수행 기관이 바뀌는 곳에 띠 머리글: 인계가 일어나는 자리다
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

// ---------------------------------------------------------------- ERD(DB 구조와 DB 간 참조)
// 테이블은 상자, 같은 DB 안의 외래키는 실선, DB 사이 참조(번호·해시값)는 점선이다. 점선에는 그 값을 실어 나르는 정책 흐름을 적는다.
// 상자에는 기본키·외래키·DB 사이 참조에 쓰는 열만 보이고, 누르면 모든 열을 편다
function erdView() {
  if (!S.erd) return el("p", { class: "muted" }, "Reading the DB structure…");
  const dbs = LANE_ORDER.map((n) => S.erd.dbs.find((d) => d.node === n)).filter(Boolean);
  if (!dbs.some((d) => d.tables.length)) return el("p", { class: "muted" }, "No tables. Add them with [Insert sample data] below.");
  const linked = new Set();   // "db.table.column" 가운데 DB 사이 참조에 쓰이는 것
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
  dbs.forEach((d) => d.fks.forEach((f, i) => {   // 같은 DB: 상자 왼쪽 바깥으로 돌아 잇는다
    const a = at(`${d.node}.${f.from}.${f.cols[0]}`), b = at(`${d.node}.${f.to}.${f.ref[0]}`);
    if (!a || !b) return;
    const off = 8 + (i % 4) * 4;
    kids.push(svg("path", { class: "erd-fk", d: `M${a.l},${a.y} C${a.l - off * 2},${a.y} ${b.l - off * 2},${b.y} ${b.l},${b.y}` }));
  }));
  dbLinks().forEach((l, k) => {   // DB 사이: 이웃 칸의 마주 보는 쪽끼리
    const a = at(l.from), b = at(l.to);
    if (!a || !b) return;
    const [p, q] = a.l < b.l ? [a, b] : [b, a];
    const x1 = p.r, x2 = q.l, mx = (x1 + x2) / 2;
    const path = svg("path", { class: "erd-xr", d: `M${x1},${p.y} C${mx},${p.y} ${mx},${q.y} ${x2},${q.y}` });
    const f = CTX.flowById(l.flow);
    const tag = svg("g", { class: "erd-xr-tag", transform: `translate(${mx},${(p.y + q.y) / 2})` });
    const num = String(k + 1);
    const w = num.length * 7 + 10;   // 선 위에는 범례와 같은 번호만. 무엇을 잇는지는 아래 범례와 말풍선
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

// ---------------------------------------------------------------- DB 카드·테이블·행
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
        "Running it again gives the same result. It writes to the DBs directly, so no packets appear in the network twin.")),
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

// ---------------------------------------------------------------- 불러오기
export async function loadData() {
  try {
    const [dbs, trace, erd, ivv] = await Promise.all([api("/api/db"), api("/api/db/trace"), api("/api/db/erd"),
      api("/api/ivv?view=operator").catch(() => null), loadSites()]);   // 대조 지점의 값은 못 받아도 나머지를 그린다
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

// 다른 탭(노드 상세)에서 바로 이 DB를 연다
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
