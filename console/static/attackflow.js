// 시나리오 탭의 공격 흐름: Attack Flow Builder 파일(.afb)로 만든 시나리오별 흐름을 논문 그림의 형식으로 그린다.
// 흐름은 시나리오마다 하나다(시나리오 1 자세 제어, 시나리오 2 데이터 전달). 여럿이면 시나리오 묶음 맨 위의 선택 줄(#scn-bar)에서 고른다.
// 고른 시나리오는 이 칸(공격 흐름)과 아래 임무 영향 평가 칸(app.js, onPick)에 함께 적용한다.
// 차트: 전술마다 가로 칸을 두고, 가운데 열에 행위와 조건을 흐름의 차례대로, 오른쪽 열에 그 조건을 점검하는 상자를 놓는다.
//   DT&E의 대조 지점 A는 현재 불일치 판정을, OT&E의 임무 영향 평가는 측정 기록의 판정 표지를 붙인다. 흐름의 끝 조건이 결과 상태다.
//   자산 상자는 싣지 않는다(논문 그림과 같다). 상자의 글은 모두 서버가 빌더 파일에서 읽은 것이다(/api/attack-flow).
// 공격 절차는 파일에도 화면에도 없다.
import { el, api, withToken, loadPref, savePref } from "./dom.js";
import { tr } from "./i18n.js";

const BUILDER = "https://center-for-threat-informed-defense.github.io/attack-flow/ui/";
// 대조 지점 상자(번호 A·B)가 가리키는 불일치 판정: /api/ivv의 mismatch 열쇠
const CHECK_KEY = { A: "dt", B: "ot" };
const CHECK_TONE = { "일치": "ok", "불일치": "diff" };
const MAIN = new Set(["action", "condition", "operator"]);   // 가운데 열에 놓는 상자

let FLOWS = null;       // 받은 흐름 목록(한 번 받는다)
let picked = loadPref("dt_scn") || "";   // 고른 흐름(시나리오)의 id. 브라우저에 기억한다
let CTX = { openWiki: () => {}, openCheck: () => {}, mismatch: () => null, onPick: () => {}, verdict: () => "" };

// ctx: { openWiki(page), openCheck(key), mismatch() → /api/ivv의 mismatch | null, onPick(흐름의 id): 표시한 흐름이 정해질 때,
//        verdict(흐름의 id) → 임무 영향 평가 상자에 붙일 판정 표지(측정 기록의 것) | "" }
export function setFlowCtx(ctx) {
  CTX = { ...CTX, ...ctx };
}

const fileUrl = (name) => withToken(`/api/attack-flow/${encodeURIComponent(name)}`);
const byPos = (a, b) => a.y - b.y || a.x - b.x;

// ------------------------------------------------------------------ 흐름 차트
// 가운데 열의 차례: 연결을 따라 첫 상자부터 끝까지 간다. 따라가지 못한 상자는 세로 좌표의 차례로 뒤에 붙인다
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

// 전술 칸: 행위는 그 전술의 칸에, 조건은 앞 행위의 칸에 든다. 전술이 바뀔 때마다 새 칸이다
function laneSplit(order) {
  const lanes = [];
  for (const n of order) {
    let lane = lanes[lanes.length - 1];
    if (n.kind === "action") {
      const key = n.tactic_id || n.tactic || "";
      if (lane && lane.key === null) Object.assign(lane, { key, id: n.tactic_id || "", name: n.tactic || "" });   // 조건으로 시작한 흐름의 첫 칸
      else if (!lane || lane.key !== key) lanes.push(lane = { key, id: n.tactic_id || "", name: n.tactic || "", nodes: [] });
    } else if (!lane) {
      lanes.push(lane = { key: null, id: "", name: "", nodes: [] });
    }
    lane.nodes.push(n);
  }
  return lanes;
}

// 점검 상자(빌더의 detection)가 가리키는 가운데 열의 상자: 점검 → 조건으로 이은 선(거꾸로 이었어도 받는다)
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

// 끝 괄호를 둘째 줄로 내린다: "자세오차가 … 유지된다(30° 편향에서 …)" → ["자세오차가 … 유지된다", "30° 편향에서 …"]
function splitTail(text) {
  const m = String(text).match(/^(.+?)\s*\(([^()]+)\)\s*$/);
  return m ? [m[1], m[2]] : [String(text), ""];
}

// 가운데 열의 상자. 행위는 이름과 SPARTA 기법 번호이고, 위키 문서가 있으면 누르면 그 문서를 연다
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

// 오른쪽 열의 점검 상자: 시험평가 단계(이름 끝 괄호)와 이름, 설명. 번호가 A·B인 상자 = 대조 지점: 현재 불일치 판정을 표지와 낱말로 붙이고,
// 누르면 대조 지점 카드로 간다. 그 밖의 상자 = OT&E의 임무 영향 평가: 측정 기록의 판정 표지를 붙인다
function checkBox(n, flowId) {
  const stage = (n.name.match(/\(([^()]+)\)\s*$/) || [])[1] || "";
  const bare = n.name.replace(/^(?:대조 지점 [A-Z] · |Check point [A-Z]: )/, "").replace(/\s*\([^()]+\)\s*$/, "");
  // 앞의 시험평가 단계와 한 줄로 읽는다: "DT&E release mismatch", "OT&E mission impact assessment"(약어로 시작하면 그대로 둔다)
  const label = stage && /^[A-Z][a-z]/.test(bare) ? bare.charAt(0).toLowerCase() + bare.slice(1) : bare;
  const name = el("span", {}, stage ? el("b", {}, stage) : "", stage ? " " : "", label);
  const text = n.text ? el("small", {}, n.text) : "";
  const key = CHECK_KEY[n.ident];
  if (key) {
    const word = ((CTX.mismatch() || {})[key] || {}).label || "확인 안 됨", tone = CHECK_TONE[word] || "off";
    return el("button", { class: "fc-check", type: "button", title: "Go to check point card", onclick: () => CTX.openCheck(key) },
      el("span", { class: `vm-pin still ${tone}`, "data-check": key, title: `Check point ${n.ident}` }, el("i", {}, n.ident)),
      el("span", { class: "fc-check-head" }, name, el("span", { class: `m-v ${tone}`, "data-check-word": key }, tr(word))), text);
  }
  return el("div", { class: "fc-check" }, el("span", { class: "fc-check-head" }, name, CTX.verdict(flowId) || ""), text);
}

// 차트 한 장: 칸마다 띠(전술 칸 전체 폭) → 전술 이름 → 가운데 상자 → 점검 상자. 칸과 상자의 행 번호를 직접 적는다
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

// ------------------------------------------------------------------ 탭 안의 칸
function fileLinks(flow) {
  const f = flow.files || {};
  const link = (name, text, tip) => el("a", { class: "af-file", href: fileUrl(name), title: tip, download: name }, text);
  return el("div", { class: "af-files" },
    f.afb ? link(f.afb, "Builder file (.afb)", "Open with File › Open File in Attack Flow Builder") : "",
    f.stix ? link(f.stix, "STIX bundle (.json)", "Attack Flow STIX 2.1 bundle exported with Export STIX File in the builder") : "",
    el("a", { class: "af-file ext", href: BUILDER, target: "_blank", rel: "noopener noreferrer", title: "Attack Flow Builder by MITRE CTID (external site)" }, "Open Attack Flow Builder"));
}

// 시나리오 선택 줄(#scn-bar): 시나리오 묶음의 맨 위에 붙어 있다. 고르면 공격 흐름과 임무 영향 평가가 그 시나리오의 것으로 바뀐다.
// 흐름이 하나뿐이거나 선택 줄이 없는 화면이면 false(칸의 머리가 옛 방식으로 단추나 이름을 싣는다)
function bar(flow) {
  const box = document.getElementById("scn-bar");
  if (!box) return false;
  if (FLOWS.length < 2) { box.hidden = true; box.replaceChildren(); return false; }
  box.replaceChildren(el("div", { class: "m-seg", role: "group", "aria-label": "Select scenario" }, ...FLOWS.map((x) => el("button", { type: "button",
    class: x.id === flow.id ? "on" : "", "aria-pressed": String(x.id === flow.id), onclick: () => pick(x.id) }, x.name))));
  box.hidden = false;
  return true;
}

// 시나리오를 바꾼다. 임무 영향 평가 칸을 읽던 중이면 그 칸의 머리가 제자리에 있게 스크롤을 맞춘다(차트의 높이가 시나리오마다 다르다)
function pick(id) {
  const tab = document.getElementById("tab-judge"), below = document.getElementById("attack-impact");
  const before = tab && below && !below.hidden ? below.getBoundingClientRect().top : null;
  const reading = before !== null && before < tab.getBoundingClientRect().bottom - 80;
  picked = id;
  savePref("dt_scn", id);
  draw();
  if (reading) tab.scrollTop += below.getBoundingClientRect().top - before;
}

// 선택 줄이 있으면 칸의 제목만 적는다. 없으면 흐름이 여럿일 때 제목 옆에 시나리오 단추를 두고, 하나면 그 흐름의 이름을 제목으로 쓴다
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

// 대조 지점의 표지와 낱말을 현재 불일치 판정에 맞춘다
export function markFlowChecks() {
  const sec = document.getElementById("scn-flow");
  if (!sec || sec.hidden) return;
  const mm = CTX.mismatch();
  for (const pin of sec.querySelectorAll(".vm-pin[data-check]")) {
    const label = ((mm || {})[pin.dataset.check] || {}).label || "확인 안 됨";
    pin.className = `vm-pin still ${CHECK_TONE[label] || "off"}`;
  }
  for (const word of sec.querySelectorAll("[data-check-word]")) {
    const label = ((mm || {})[word.dataset.checkWord] || {}).label || "확인 안 됨";
    word.className = `m-v ${CHECK_TONE[label] || "off"}`;
    word.textContent = tr(label);
  }
}

// 흐름은 한 번만 받는다. 받지 못하면 30초 뒤부터 다시 받는다(이 경로가 없는 옛 서버에 되풀이해 묻지 않는다)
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

// 시나리오 탭을 열 때 부른다
export async function showAttackFlow() {
  const first = !FLOWS;
  if (!(await load())) return;
  if (first || !document.querySelector("#scn-flow .af-head")) draw();
  else markFlowChecks();
}

// ------------------------------------------------------------------ 다른 화면이 쓰는 것(셸 탭의 공격자 자리)
// 받은 흐름(아직 받지 않았으면 빈 목록), 고른 흐름의 id(없으면 첫 흐름), 고르기(시나리오 탭의 선택과 같다), 차트와 범례
export const flowList = () => FLOWS || [];
export function pickedFlow() {
  const list = flowList();
  return (list.find((f) => f.id === picked) || list[0] || {}).id || "";
}
export function pickFlow(id) {
  picked = id;
  savePref("dt_scn", id);
  if (document.querySelector("#scn-flow .af-head")) draw();   // 시나리오 탭이 그려져 있으면 같은 시나리오로 맞춘다
  else CTX.onPick(id);
}
export function flowChart(flowId) {
  const flow = flowList().find((f) => f.id === flowId);
  return flow && !flow.error ? el("div", { class: "fc-wrap" }, chart(flow), legend()) : null;
}

// 흐름들의 행위가 가리키는 위키 문서 이름들(모든 시나리오의 합). 아직 받지 않았으면 빈 집합
export function flowPagesNow() {
  return new Set((FLOWS || []).flatMap((flow) => flow.nodes.map((n) => n.page).filter(Boolean)));
}

export async function flowPages() {
  await load();
  return flowPagesNow();
}
