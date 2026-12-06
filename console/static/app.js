// 디지털 트윈 통제 콘솔 프런트엔드. 서버: console/server.py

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

// 링크를 물들이고 점을 움직일 때 쓰는 프로토콜 색. 값은 app.css의 --p-* 토큰이고, 테마가 바뀌면 다시 읽는다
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

const MAX_PACKETS = 4000;   // 브라우저가 기억하는 패킷 수
const PACKET_TRIM = 500;    // 넘치면 오래된 것부터 이만큼 버린다
const MAX_ROWS = 500;       // 패킷 표에 그리는 행 수

let MODEL = null;      // /api/model
const NODES = {};      // 노드 ID → 노드
let packets = [];
let paused = false;
let selectedPkt = null;
const flowResults = {};   // 흐름 ID → 마지막 결과
// 화면에는 SoT의 한국어 이름(label)을 쓰고, ID는 툴팁·셸 프롬프트에 남긴다
const L = (id) => (id && NODES[id] && NODES[id].label) || id || "?";
// 패킷이 속한 정책 흐름(되돌아가는 쪽 표시 ↩는 떼고 찾는다). 코드는 보이는 글이 아니라 title에만 쓴다
const flowOfPacket = (p) => (p.flow ? MODEL.flows.find((f) => f.id === p.flow.replace("↩", "")) || null : null);
const flowKindWord = (f) => (f.expect === "deny" ? "path to block" : "normal operations connection");
const ZONE = (z) => (MODEL && MODEL.zones && MODEL.zones[z]) || z || "";
const SITE = (k) => (MODEL.pcaps[k] || L(k));
const isEndHost = (n) => n.role === "host" || n.role === "server";

// ------------------------------------------------------------------ 사건(관제 알람 목록)
const EVENTS = [];
const EV_MAX = 60, EV_SHOW = 8;
let evTotal = 0;
const dropBurst = new Map();   // 방화벽 → {n, last, text, item}: 5초 안의 차단은 한 줄로 묶는다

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
  // "방금 무슨 일" 머리글: 가장 최근 사건 한 줄(숫자 띠는 접혀 있어도 이건 보인다)
  const now = EVENTS[0], nowText = $("#now-text");
  if (now && nowText) {
    nowText.textContent = now.text;
    $("#status-now").dataset.level = now.level || "";
  }
}

// 관제 현황 접기/펼치기. 줄 셋 단추(햄버거)와 사건 줄이 함께 접고 편다. 기본은 펼침이고 선택은 localStorage에 기억한다.
// 접으면 사건 줄 오른쪽에 타일마다 상태 등과 낱말만 남긴다(요약 칸은 setTile이 타일과 함께 갱신한다)
function setupStatusStrip() {
  const btn = $("#status-now"), menu = $("#board-menu"), kpis = $("#kpis"), mini = $("#board-mini");
  if (!btn || !kpis) return;
  if (mini) {
    mini.replaceChildren(...[...kpis.querySelectorAll(".pv")].map((tile) => el("span", {
      class: `mini-chip${tile.classList.contains("hidden") ? " hidden" : ""}`, "data-for": tile.id, "data-state": tile.dataset.state || "off" },
    el("i", { "aria-hidden": "true" }), tile.querySelector(".pv-label").textContent, el("b", {}, tile.querySelector(".pv-val").textContent))));
  }
  let open = true;
  try { open = localStorage.getItem("postureOpen") !== "0"; } catch (_) { /* 사생활 창 등: 펼친 상태로 둔다 */ }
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
    try { localStorage.setItem("postureOpen", open ? "1" : "0"); } catch (_) { /* 저장 못 해도 화면은 돈다 */ }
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

// ------------------------------------------------------------------ 네트워크 그래프
let GRAPH = null;   // graph.js가 그린 그래프(/api/model을 받은 뒤 만든다)

function openShellTab(node) {
  openShell(node);
  tab("shells");
}

function showNodePackets(node) {
  $("#f-node").value = node;
  renderPackets();
  tab("packets");
}

// ------------------------------------------------------------------ 패킷
// 종류 거르개: 프로토콜을 화면에서 고르는 묶음으로 바꾼다. 개수는 브라우저가 기억하는 패킷 안에서 센다
// 유휴 프레임: 실린 텔레메트리가 없는 TM 프레임. 지상국이 받는 프레임의 대부분이고 교신이 없어도 위성 쪽에 계속 찍혀
// 목록을 덮으므로 기본으로 숨긴다(켜면 보인다)
const KINDS = [
  ["http", "HTTP"], ["pg", "PostgreSQL"], ["ot", "OT equipment"], ["nos3", "NOS3"], ["idle", "NOS3 idle frames"],
  ["drop", "Firewall drops"], ["tcp", "Other TCP"], ["ip", "Other UDP/IP"], ["icmp", "ICMP"], ["arp", "ARP"],
];
const DEFAULT_KINDS = KINDS.map(([k]) => k).filter((k) => k !== "arp" && k !== "idle");
const kindOn = new Set(DEFAULT_KINDS);
let pausedNew = 0;   // 일시정지한 뒤 들어온 패킷 수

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

// 차단된 패킷만 본다. text를 주면 그 방화벽 이름으로 더 거른다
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

// 초마다 들어온 패킷 수(최근 60초). 머리의 작은 그래프로 망이 살아 있는지 본다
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

let pktFlow = null;   // NOS3 구간에서 넘어온 걸러내기 {flow, site, title}. 검색 칸과 따로 둔다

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

// 두 줄 행: 위는 출발 → 도착과 흐름 ID, 아래는 내용. 좁은 패널에서도 내용이 잘리지 않는다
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

// 들어온 패킷은 모아 두었다가 PKT_FLUSH_MS마다 한 번에 그린다. 교신 중에는 우주 링크 프레임만 초당 수백 개라,
// 패킷마다 표 행과 그래프 움직임을 만들면 화면이 멈췄다(2026-11-25)
const PKT_FLUSH_MS = 200;
const GRAPH_PER_FLUSH = 40;   // 한 번에 그래프에 움직임을 그리는 패킷 수(차단 패킷은 모두). 나머지는 표와 집계에만
const byId = new Map();       // 패킷 ID → 패킷("seen"을 바로 찾는다)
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

// ------------------------------------------------------------------ 흐름
// 분류: 위성의 생애 단계(explain.yaml stages·flows: 개발 → 시험 입고 → 지상 시험 → 배포 → 운용 → 우주 링크).
// 단계마다 정상 운용 연결(허용)과 막아야 할 경로(차단)를 함께 보인다. 설명이 없는 흐름은 scope로 대강 묶는다.
// 흐름 번호(F·O·S·C·N…)는 화면 글자로 내지 않고 툴팁에만 둔다
let flowCat = "";    // 비우면 전체
const flowBusy = new Set();   // 결과를 기다리는 흐름
const shownVerdict = {};      // 흐름 ID → 마지막으로 그린 결과 글자(바뀐 칸을 잠깐 강조한다)
const flowFlash = new Map();  // 흐름 ID → {at, breach}: 결과 글자가 바뀐 때. 다시 그려도 강조가 끊기지 않고 남은 만큼 이어 간다
const FLASH_MS = 1600;        // 강조를 이어 가는 시간. app.css의 .changed(0.9 s)·.breach(1.4 s)보다 조금 길다
let flowQuiet = true;         // 첫 상태 응답 전: 이미 있던 결과가 들어올 때는 '바뀜'으로 강조하지 않는다
let rerunning = false;        // [실패만 다시 보내기]가 도는 중
let runningAll = false;       // [모두 보내 보기]가 도는 중. 둘 중 하나가 도는 동안 다른 하나는 잠근다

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

// tone은 그래프에 경로를 그릴 때의 색이다
function flowVerdict(f, r) {
  if (!r) return { text: "No result", cls: "", tone: "idle" };
  if (r.status === "SKIP") return { text: "Skipped", cls: "SKIP", tone: "idle" };
  const pass = r.status === "PASS";
  const text = f.expect === "deny" ? (pass ? "Blocked" : "Block failed") : (pass ? "Connected" : "Connection failed");
  return { text, cls: pass ? "PASS" : "FAIL", tone: pass ? "ok" : "bad" };
}

// 단계 순서(같은 단계 안에서는 정책 파일 순서)로 늘어놓은 흐름. 요약 문장의 '첫 곳'도 이 순서로 고른다
function flowOrder() {
  const order = flowCats().map(([k]) => k);
  const at = (f) => { const i = order.indexOf(flowCatOf(f)); return i < 0 ? order.length : i; };
  return [...MODEL.flows].sort((a, b) => at(a) - at(b));
}

// 그래프의 '차단 실패·연결 실패' 표시. 보내 본 뒤에만 생긴다
function renderVerdict() {
  if (!GRAPH) return;
  const failed = MODEL.flows.filter((f) => flowStatus(f) === "FAIL");
  GRAPH.setFailed(new Set(failed.flatMap((f) => [f.src, f.dst])));
}

// 망 정책 표(시나리오 탭 맨 아래 접힌 칸)를 폈는가. 접혀 있으면 노드의 '정상일 때·이상하면', 노드별 정책 연결을 숨긴다.
// 무엇이 막히는지는 사용자가 셸에서 직접 해 보고 알아낸다. 고른 것은 기억한다
let POLICY_OPEN = false;

function onPolicyToggle(remember) {
  POLICY_OPEN = $("#policy-fold").open;
  if (remember) savePref("dt_policy", POLICY_OPEN ? "1" : "0");
  refreshNodeDetail();
}

// 정책 표 머리의 한두 문장: [톤, 문장]들. 시나리오 탭의 판정 말과 겹치지 않게 결과 낱말(차단·차단 실패·연결 실패)로만 말한다.
// 차단·차단 실패는 보내서 결과가 난 것(PASS·FAIL)만 센다. 건너뜀은 결과를 내지 않은 것이라 '아직 확인하지 못한 경로'에 든다
function flowSummaryLines() {
  const flows = flowOrder();
  const deny = flows.filter((f) => f.expect === "deny"), allow = flows.filter((f) => f.expect !== "deny");
  const has = (f, ...st) => st.includes(flowStatus(f));
  const where = (list) => `${flowRoute(list[0])}${list.length > 1 ? ` and ${list.length - 1} more` : ""}`;
  const lines = [];
  const breached = deny.filter((f) => has(f, "FAIL"));
  // 첫 줄은 경로가 뜻하는 것: 차단에 실패했을 때 어느 대조 지점·판정으로 이어지는가(explain.yaml의 touches)
  const touch = (k) => deny.filter((f) => (flowWhy(f.id) || {}).touches === k).length;
  lines.push(["idle", `Of the ${deny.length} paths to block, ${touch("dt")} become comparison targets for release mismatch (A) if blocking fails. `
    + `${touch("impact")} are checked in the impact verdict as unplanned commands, and ${touch("none")} only through block records.`]);
  if (!deny.some((f) => has(f, "PASS", "FAIL"))) {
    lines.push(["idle", observedDropsText()]);   // 시험한 경로가 없으면 이번 실행에서 방화벽이 실제로 기록한 것을 말한다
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
  if (box.dataset.key !== key) {   // 같은 말이면 그대로 둔다(aria-live가 같은 문장을 다시 읽지 않게)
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

// 막아야 할 경로가 차단에 실패했을 때 시나리오 탭에서 확인하는 곳(explain.yaml의 flows.<id>.touches)
const TOUCH = {
  dt: ["Check point A", "If blocking fails, the hash is compared at release mismatch (A) of the mismatch verdict"],
  impact: ["Impact verdict", "If blocking fails, the impact verdict checks whether unplanned commands were sent"],
  none: ["Nothing to compare", "This path does not change the release or the operational configuration. It is checked only through block records"],
};
function touchTag(key) {
  const t = TOUCH[key];
  return t ? el("span", { class: `touch ${key}`, title: t[1] }, t[0]) : "";
}

// 막아야 할 경로가 막는 SPARTA 기법 꼬리표(망 정책 표의 카드가 쓴다)
function spartaTags(flowId) {
  const techs = spartaOfFlow(flowId);
  return techs.length ? [el("span", { class: "sparta-tags", title: `Corresponding attack techniques (${spartaSource()})` },
    el("span", { class: "sp-label" }, "SPARTA"), ...techs.map((t) => spartaChip(t.id)))] : [];
}

// 결과 글자가 바뀌었으면 그때를 남기고, 아직 강조 중이면 {age(ms), breach}를 돌려준다. 첫 상태 응답 전에는 강조하지 않는다.
// '결과 전'으로 돌아간 것(새 실행이 결과를 비움)은 강조하지 않는다: 47개가 한꺼번에 깜빡이면 소음이다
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

// 한 번만 도는 강조를 다시 그린 칸에서도 이어 간다: 지난 시간만큼 앞당겨 시작한다
function flashed(node, cls, fl) {
  if (!fl) return node;
  node.classList.add(cls);
  node.style.animationDelay = `-${Math.round(fl.age)}ms`;
  return node;
}

// 결과 낱말 칩. 색만으로 말하지 않게 늘 낱말을 쓴다(차단·연결됨 / 차단 실패·연결 실패 / 결과 전·건너뜀). title = 줄로 내지 않은 근거
const flowChip = (v, fl, title = "") => flashed(el("span", { class: `pf-chip ${v.cls || "IDLE"}`, ...(title ? { title } : {}) }, v.text), "changed", fl);

// [보내 보기]: 단추마다 어느 연결인지 읽히게 이름을 붙인다(보이는 글자를 이름 앞에 둔다)
function sendButton(f) {
  const busy = flowBusy.has(f.id);
  return el("button", { class: "pf-send", "data-send": f.id, "aria-label": `${busy ? "Sending" : "Send"}: ${flowRoute(f)}`,
    onclick: () => runFlow(f.id), ...(busy ? { disabled: "" } : {}) },
  busy ? "Sending…" : "Send");
}

// 근거: 보낸 시각과 걸린 시간, 그리고 결과마다 쉬운 말 한마디. 명령 출력 원문(노드 ID·흐름 번호가 섞인다)은
// 화면 글자로 내지 않고 title에만 둔다. 건너뜀은 보내지 않은 것이라 '보냄'과 걸린 시간을 쓰지 않는다.
// NOS3 흐름(scope nos3)은 보내지 않고 관측점 pcap에 실제 NOS3 트래픽이 찍혔는지로 판정한다(live_ot/tools/flows.py):
// '보냄'·걸린 시간 없이 관측점 기록에 보이는지만 말한다(NOS3 흐름은 모두 정상 운용 연결이다)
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

// 정상 운용 연결 한 줄: 출발 → 도착(포트), 이유, 결과 칩, [보내 보기]. 근거 줄은 연결 실패·건너뜀일 때만 붙이고,
// 연결됨이면 근거를 칩의 title에 둔다(줄마다 근거가 붙으면 조용한 줄이 길어진다)
function allowRow(f, { r, v, fl }) {
  const why = flowWhy(f.id), passed = !!r && r.status === "PASS";
  return el("div", { class: `pf-row ${v.cls || "IDLE"}`, title: flowTitle(f), ...(flowBusy.has(f.id) ? { "aria-busy": "true" } : {}),
    onmouseenter: () => hoverPath(f), onmouseleave: leavePath },
  el("div", { class: "pf-route" }, flowRoute(f), " ", el("span", { class: "pf-port mono" }, flowPort(f))),
  why ? el("small", { class: "pf-why" }, why.why) : "",
  flowChip(v, fl, passed ? evidenceText(f, r, v) : ""), sendButton(f), passed ? "" : evidenceLine("div", f, r, v));
}

// 영향 문구 끝의 괄호(보이는 정도에 대한 메모)는 머리글보다 작게 붙인다
function impactLine(text) {
  const [head, note] = splitNote(text);
  return el("p", { class: "pc-impact" }, head, ...(note ? [el("span", { class: "pc-note" }, note)] : []));
}

// 막아야 할 경로 카드: 차단 실패 시 영향(머리) → 이유(원칙·SPARTA) → 경로 → 결과 칩과 근거 한 줄, [보내 보기].
// 흐름 설명(why)은 경로 줄의 title에만 둔다: 경로·원칙과 같은 사실을 문장으로 한 번 더 적지 않는다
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

// 다시 그린 뒤 초점을 돌려줄 [보내 보기] {id, ring}. 보내는 동안은 꺼져 있어 초점을 못 받으니 결과가 온 뒤 돌려준다.
// ring = 키보드로 왔을 때만 초점 테두리를 보인다(마우스로 누른 뒤에는 테두리 없이 초점만)
let flowFocus = null;

function renderFlows() {
  renderFlowSummary();
  const box = $("#flow-list"), active = document.activeElement;
  if (active && box.contains(active) && active.dataset.send) flowFocus = { id: active.dataset.send, ring: active.matches(":focus-visible") };
  else if (active && active !== document.body) flowFocus = null;   // 초점을 다른 곳으로 옮겼다
  // 결과·강조는 거르기와 상관없이 모든 흐름에서 센다(가려 둔 동안 바뀐 것이 나중에 한꺼번에 깜빡이지 않게)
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
    sections.push(el("section", { class: "pf-stage" },   // 제목 순서: 단계(h4) → 정상 운용 연결·막아야 할 경로(h5)
      el("header", { class: "pf-stage-head" }, el("h4", {}, st ? st.name : key), st && st.plain ? el("p", {}, st.plain) : ""),
      allow.length ? el("div", { class: "pf-group" }, el("h5", {}, "Normal operations connections"), ...allow.map((f) => allowRow(f, state.get(f.id)))) : "",
      deny.length ? el("div", { class: "pf-group deny" }, el("h5", {}, "Paths to block"), ...deny.map((f) => denyCard(f, state.get(f.id)))) : ""));
  }
  box.replaceChildren(...(sections.length ? sections : [el("p", { class: "muted pad" }, "This stage has no policy flows.")]));
  box.onmouseleave = leavePath;   // 줄을 다시 그리면 옛 줄의 mouseleave가 오지 않는다: 목록을 벗어날 때 마우스 경로를 지운다
  const again = flowFocus && box.querySelector(`[data-send="${flowFocus.id}"]`);
  if (again && !again.disabled) {
    again.focus({ preventScroll: true, focusVisible: flowFocus.ring });
    flowFocus = null;
  }
}

// 시나리오 탭 '임무 영향 평가(측정 기록)' 칸: 비행 소프트웨어 시나리오에서 측정한 임무 성능의 변화(console/static/scenarios.js).
// 시나리오 묶음에서 고른 시나리오의 것만 표시한다(시나리오 1 · 2를 나눈다). 흐름을 받지 못했으면 전부 표시한다.
// 한 항목 = 그 시나리오의 영향성 지표의 원형 계기(console/static/impact.js) + 상태 말 + 읽은 값 + 한 문장. 이 실행의 관측이 아니라 기록이다.
let IMPACT_FLOW = "";   // 시나리오 묶음에서 고른 흐름(시나리오)의 id
function markImpactFlow(id) {
  if (!id || id === IMPACT_FLOW) return;
  IMPACT_FLOW = id;
  renderAttackImpact();
}

// 사용자가 올린 결과 워크북(/api/impact). 있으면 저장된 기록 대신 그 측정값과 세기별 값, 요구사항 점검을 표시한다.
let IMPACT_IMPORT = null;
// 가져온 결과가 있으면 그 측정값을 시나리오에 얹는다(지표·읽은 값·세기별 표). 없으면 저장된 기록(scenarios.js).
function impactScenarios() {
  if (!IMPACT_IMPORT || !IMPACT_IMPORT.by_page) return SCENARIOS;
  return SCENARIOS.map((s) => {
    const m = IMPACT_IMPORT.by_page[s.page];
    return m ? { ...s, conditions: m.conditions, impact: m.impact || s.impact, rows: m.rows } : s;
  });
}

// 세기별 측정값 표(가져온 결과에만 있다). 첫 행이 열 이름, 첫 칸이 조건이다.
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
  const shown = mine.length ? mine : all;   // 고른 시나리오의 것만. 고른 것이 없으면(흐름을 받지 못했으면) 전부
  // 시나리오를 나눠 표시할 때는 시나리오 이름이 선택 줄에, 판정 표지가 공격 흐름 차트의 OT&E 점검 상자에 있으므로 항목의 머리(이름과 표지)는 적지 않는다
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
    idx.onclick = (e) => { e.preventDefault(); showWiki(SCENARIO_INDEX); };   // 콘솔 안 위키 탭에서 연다
  }
  sec.hidden = false;
}

// 가져온 결과의 출처(파일 이름·시각)와 '저장된 기록으로' 단추. 가져온 결과가 없으면 저장된 기록을 쓴다고 알린다.
function renderImpactSource() {
  const src = $("#ai-src"), revert = $("#ai-revert");
  if (src) {
    src.textContent = IMPACT_IMPORT
      ? `Imported results: ${IMPACT_IMPORT.filename || "workbook"}${IMPACT_IMPORT.generated ? ` · ${IMPACT_IMPORT.generated.replace("T", " ")}` : ""}`
      : "Showing the stored record. Importing a results workbook replaces it with the measured values.";
  }
  if (revert) revert.hidden = !IMPACT_IMPORT;
}

// 요구사항 점검(가져온 결과에만): 표시 중인 시나리오의 항목마다 충족 여부와 한 문장. 저장된 기록을 볼 때는 숨긴다.
function renderImpactChecks(shown) {
  const box = $("#ai-checks");
  if (!box) return;
  const every = (IMPACT_IMPORT && IMPACT_IMPORT.checks) || [];
  const pages = new Set(shown.map((s) => s.page));
  // 항목에 시나리오 문서(page)가 적혀 있으면 표시 중인 시나리오의 것만 고른다(옛 형식의 결과는 전부 표시한다)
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

// 결과 워크북 가져오기(파일 고르기 → 서버가 읽어 측정값·점검으로). 실행이 아니라 읽기다.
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
      try { await fetch("/api/impact/clear", { method: "POST", headers: { "X-DT-Token": TOKEN } }); } catch { /* 저장된 기록으로 되돌린다 */ }
      IMPACT_IMPORT = null;
      renderAttackImpact();
    };
  }
}

// 화면을 열 때 서버에 가져온 결과가 남아 있으면 이어서 표시한다.
async function loadImpactImport() {
  try {
    const r = await api("/api/impact");
    IMPACT_IMPORT = (r && r.import) || null;
  } catch { IMPACT_IMPORT = null; }
  renderAttackImpact();
}

// ------------------------------------------------------------------ 시나리오 탭
// /api/ivv를 받아 시나리오 탭에 그린다. 탭이 보이면 2초마다, 안 보이면 시험이 도는 중일 때 5초마다, 아니면 30초마다(타이머는 하나).
// 알림은 탭이 안 보여도 받을 때마다 비교한다: 판정 말이 지난번과 달라지면 '방금'에 한 줄 띄운다
const JUDGE = { test: "", view: "operator", runPending: false, runError: "", busy: false, seen: new Map(), runTimer: 0, loop: 0, okAt: "" };
const judgeTabOpen = () => $("#tab-judge").classList.contains("active");

function judgeNotify(s) {
  const scope = `${s.test}|${s.view}`;
  const now = new Date(), hhmm = `${pad2(now.getHours())}:${pad2(now.getMinutes())}`;
  const line = (label, text) => `${hhmm} ${label}: ${text}`;
  // 기준 시험은 대조할 기준이 없어 판정이 항상 판정 유보다: 판정 대신 명령마다 기준 사용 가능 여부만 알린다(주의 아님)
  const usable = Array.isArray(s.baseline_usable) ? s.baseline_usable : null;
  const items = (s.verdicts.commands || []).map((v, i) => {
    const n = (s.chains[i] || {}).index;
    const shown = usable && v.label !== "기다리는 중"
      ? { label: usable[i] ? "Baseline usable" : "Baseline not usable", text: "" } : v;
    return [`${s.test}-${n}`, shown, `Command #${n}`];
  });
  if (s.verdicts.state && !usable) items.push([`${s.test}-state`, s.verdicts.state, "State check"]);
  const plain = new Set(usable ? items.map(([key]) => key) : []);   // 기준 사용 가능 여부 줄은 주의가 아니다
  // 임무 과업(자세 제어 · 데이터 전달)의 판정은 기준 시험에서도 알린다: 운용 요구조건의 충족 여부다
  for (const v of s.verdicts.mission || []) items.push([`${s.test}-mission-${v.key}`, v, v.task]);
  const first = !JUDGE.seen.has(scope);
  const seen = JUDGE.seen.get(scope) || new Map();
  for (const [key, v, name] of items) {
    const sig = `${v.label}|${v.text}`;
    if (!first && seen.get(key) !== sig && v.label !== "기다리는 중") {
      const level = plain.has(key) ? "info" : v.label === "영향 확인" || v.label === "요구조건 미충족" ? "bad" : v.label === "판정 유보" ? "warn" : "info";
      pushEvent(level, line(tr(name), `${tr(v.label)}. ${sentence(v.text || "")}`).trim(), `judge-${key}`);
    }
    seen.set(key, sig);
  }
  JUDGE.seen.set(scope, seen);   // 처음 보는 판정은 알리지 않는다(탭을 열 때마다 묵은 판정이 쏟아지지 않게)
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
      if (asked !== `${JUDGE.test}|${JUDGE.view}`) continue;   // 그사이 시험·관점을 바꿨다: 바로 다시 받는다
      if (s.error && !s.tests) {
        if (JUDGE.test) {   // 없어진 시험을 골라 둔 채였다
          JUDGE.test = "";
          continue;
        }
        JUDGE.stale = JUDGE.okAt;
        drawJudge({ available: true, tests: [], error: s.error, source: "none", view: JUDGE.view });
        return;
      }
      JUDGE.stale = "";
      JUDGE.okAt = new Date().toTimeString().slice(0, 8);
      if (s.active) {   // 시험이 도는 것이 보이면 단추는 이제 응답이 막는다
        JUDGE.runPending = false;
        clearTimeout(JUDGE.runTimer);
      }
      JUDGE_LAST = s;
      renderCheckTile();
      markFlowChecks();   // 시나리오 흐름의 대조 지점 표지
      refreshWikiObs();   // 관측 칸의 대조 지점 표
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
  const wikiOpen = $("#tab-wiki").classList.contains("active");   // 관측 칸이 대조 지점의 값을 쓴다
  const wait = judgeTabOpen() ? 2000 : (JUDGE_LAST && JUDGE_LAST.active) || wikiOpen ? 5000 : 30000;
  clearTimeout(JUDGE.loop);   // 타이머는 늘 하나만 남긴다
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
      JUDGE.runTimer = setTimeout(() => { JUDGE.runPending = false; drawJudge(JUDGE_LAST); }, 30000);   // 실행기가 곧바로 죽어도 단추가 영영 잠기지 않게
    }
  } catch (_) {
    JUDGE.runPending = false;
    JUDGE.runError = "Could not start the test";
  }
  drawJudge(JUDGE_LAST);
  if (!JUDGE.runError) pollJudge();
}

// 흐름 결과가 바뀌었을 때 한 번에 다시 그린다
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

// 그래프 경로: [보내 보기] 하나를 누르면 보내는 동안 그 경로를 보이고, 결과가 오면 결과 색으로 잠깐(PATH_HOLD_MS) 둔 뒤 지운다.
// 무엇을 그리나: 마우스를 올린 줄(그 줄이 고정한 경로면 고정한 색) > 가장 최근에 고정한 경로 > 없음.
// 여러 개를 함께 보내면 경로마다 제 타이머가 있어 제 경로만 지운다. [모두 보내 보기]는 경로를 그리지 않는다(한꺼번에 47개는 소음이다)
const PATH_HOLD_MS = 2000;
const pathPins = new Map();   // 흐름 ID → {f, tone, timer}. Map은 넣은 순서를 지키므로 마지막이 가장 최근이다
let pathHover = null;         // 마우스가 올라가 있는 줄의 흐름
let pathScenario = null;      // 위키 탭에 열린 운용 경로 시나리오의 경로 {src, dst}(다른 경로가 없을 때 표시한다)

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
  pathPins.delete(f.id);   // 지웠다 다시 넣어 가장 최근이 되게 한다
  const pin = { f, tone, timer: 0 };
  if (holdMs) {
    pin.timer = setTimeout(() => {
      if (pathPins.get(f.id) !== pin) return;   // 그사이 같은 흐름을 다시 보냈다: 새 고정이 맡는다
      pathPins.delete(f.id);
      drawPath();   // 제 경로만 빠진다. 마우스를 올린 줄이나 다른 고정 경로가 있으면 그것을 다시 그린다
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
  if (f) pinPath(f, "idle");   // 보내는 동안 그 경로를 보인다
  let r = null;
  try {
    r = await api(`/api/flow/${id}`, { method: "POST" });
  } catch (_) {
    r = null;   // 서버 응답 없음
  } finally {
    flowBusy.delete(id);
  }
  const ok = !!(r && r.status);
  if (ok) flowResults[id] = r;   // 오류 응답({error})이나 응답이 없는 것은 결과로 두지 않고 사건 한 줄만 남긴다
  else if (f) pushEvent("warn", `Send failed: ${flowRoute(f)}`);
  flowsChanged();
  refreshNodeDetail();
  if (f) pinPath(f, ok ? flowVerdict(f, r).tone : "idle", PATH_HOLD_MS);   // 결과 색으로 잠깐 두고 지운다
}

async function runAllFlows() {
  const btn = $("#btn-all");
  runningAll = true;
  btn.disabled = true;
  btn.textContent = "Sending…";
  MODEL.flows.forEach((f) => flowBusy.add(f.id));
  renderFlows();   // 단추를 모두 '보내는 중…'으로, [실패만 다시 보내기]는 잠근다
  let ok = false;
  try {
    const r = await api("/api/flows/all", { method: "POST" });
    if (r && Array.isArray(r.results)) {
      r.results.forEach((x) => (flowResults[x.id] = x));
      ok = true;
    }
  } catch (_) {
    /* 서버 응답 없음: 아래에서 사건 한 줄만 남긴다 */
  } finally {
    flowBusy.clear();
    runningAll = false;
    btn.textContent = "Send all";
  }
  if (!ok) pushEvent("warn", "Send all failed");
  flowsChanged();   // 결과는 경로 없이 칩의 강조(.changed)로만 내려앉는다
}

async function rerunFailed() {
  const btn = $("#btn-rerun-failed");
  const failed = MODEL.flows.filter((f) => flowStatus(f) === "FAIL").map((f) => f.id);
  rerunning = true;
  btn.disabled = true;
  $("#btn-all").disabled = true;   // 다시 보내는 동안 [모두 보내 보기]는 잠근다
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

// 방화벽별 이번 실행의 차단 수. 누르면 그 방화벽의 차단 패킷을 표시한다
let dropsKey = "";
let DROPS = {};   // 노드 ID → 이번 실행의 차단 수(/api/status)

// 구역 경계의 방화벽이 차단한 것과, 지상국 안테나·RF가 교신 구간 밖이라 전달하지 않은 것은 뜻이 다르다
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
  if (MODEL) renderFlowSummary();   // 요약 문장이 차단 기록을 말한다
  const box = $("#fw-drops");
  box.classList.toggle("hidden", !drops.length);
  box.replaceChildren(el("span", { class: "muted" }, "Blocks by firewall"), ...drops.map(([k, n]) => el("button", {
    class: "kind", title: isFirewall(k) ? "Show packets blocked by this firewall" : "Show packets not forwarded because they were outside the pass", onclick: () => showDrops(L(k)),
  }, isFirewall(k) ? L(k) : `${L(k)} (not forwarded outside the pass)`, el("span", { class: `n${isFirewall(k) ? " fail" : ""}` }, fmtCount(n)))));
}

const LOOP_INTERVAL_S = 1.5;   // 업무 트래픽을 되풀이해 보내는 간격(초)

async function toggleLoop() {
  const running = $("#btn-loop").textContent.includes("Stop");
  const interval = LOOP_INTERVAL_S;
  await api(`/api/loop/${running ? "stop" : "start"}`, { method: "POST", body: JSON.stringify({ interval }) });
  poll();
}

// ------------------------------------------------------------------ 셸
const shells = {};   // 노드 ID → { term, ws, box, btn, fit }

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
    } catch (_) { /* 크기를 잴 수 없으면 그대로 둔다 */ }
    send({ type: "resize", cols: term.cols, rows: term.rows });
  };
  ws.onopen = resize;
  ws.addEventListener("open", () => { if (SEAT_NODE === node) showSeat(node); });   // 열리면 자리 카드 단추가 풀린다
  ws.addEventListener("close", () => { if (SEAT_NODE === node) showSeat(node); });
  new ResizeObserver(resize).observe(box);
  const closeBtn = el("span", { class: "x", onclick: (e) => { e.stopPropagation(); closeShell(node); } }, "×");
  const btn = el("button", { onclick: () => activateShell(node), title: node }, L(node), closeBtn);
  $("#shell-tabs").append(btn);
  shells[node] = { term, ws, box, btn, fit };
  activateShell(node);
}

// 노드 명령(/api/node/…/commands): 그 컨테이너가 시작하는 정책 흐름, 장비 손 명령, 망 점검 명령.
// 컨테이너에 있는 도구만, 실제 주소로 온다. 복사해서 셸에 붙여 넣는다(<IP> 같은 자리는 사람이 고친다)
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

// 명령 한 줄: [복사] · 명령 글자(누르면 셸이 있으면 넣는다) · 설명. onType을 주면 글자를 눌러 셸에 넣을 수 있다
function commandRow(c, onType) {
  const code = el("code", { class: "cmd-text", title: onType ? "Type into shell" : c.cmd }, c.cmd);
  if (onType) {
    code.classList.add("typeable");
    code.onclick = () => onType(c.cmd);
  }
  // 설명에서 정책 흐름 번호는 서버가 빼 flows에 두었다. 번호는 마우스를 올리면 보이고, "→ 도착"은 노드 이름으로 보인다
  const arrow = /^→ (\S+)$/.exec(c.why || "");
  const attrs = { class: "cmd-why" };
  if ((c.flows || []).length) attrs.title = `Policy flow ${c.flows.join(", ")}`;
  const why = el("span", attrs, arrow ? `→ ${L(arrow[1])}` : c.why);
  return el("div", { class: `cmd-row ${c.kind}` }, copyButton(c.cmd), code, why);
}

// 명령을 종류별로 묶어 그린다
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

// 셸 위의 빠른 명령 줄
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
  // 터미널이 화면에 보이게 된 뒤에 크기를 맞춘다
  setTimeout(() => {
    try {
      shells[node].fit.fit();
      shells[node].term.focus();
    } catch (_) { /* 그사이 닫힌 셸이면 할 일이 없다 */ }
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

// ------------------------------------------------------------------ 발신 연결
// 노드의 발신 연결과 그 결과(/api/node의 conns). 관측점에서 본 패킷과 방화벽 차단 기록만으로 정한다.
// 셸 아래와 노드 상세에 같은 목록이 나온다
let ACTIVE_SHELL = null;   // 지금 보고 있는 셸의 노드 ID

// 결과 → 색조. 서버가 준 다섯 칸(c.fields, console/result.py)을 그대로 쓴다. 통과 초록·차단 빨강·확인 안 됨 회색.
const OUTCOME_TONE = { "통과": "go", "차단": "stop" };

function ago(sec) {
  if (sec < 5) return "just now";
  if (sec < 60) return `${Math.round(sec)} s ago`;
  return `${Math.round(sec / 60)} min ago`;
}

// 한 연결 = 결과 카드 하나. 큰 글씨 결과(통과/차단/확인 안 됨)와 위치·흐름·근거·의미.
// 숫자(보낸·받은 패킷)는 아래에 접어 둔다 — 숫자가 아니라 "무슨 일이 일어났나"를 먼저 읽게 한다.
function connCard(c) {
  const f = c.fields || {};
  const tone = OUTCOME_TONE[f.outcome] || "";
  const pathTone = tone === "stop" ? "bad" : tone === "go" ? "ok" : "idle";
  // 서버가 "F0a · 출발 → 도착 · 프로토콜"로 주는 글에서 앞의 코드는 title로 옮긴다
  const flowM = /^([FNOSC]\d{1,2}[a-e]?) · (.*)$/.exec(f.flow || "");
  const flowText = flowM ? flowM[2] : f.flow && !f.flow.includes("→") ? `→ ${f.flow}` : f.flow;
  const lines = [];
  if (f.where) lines.push(el("div", { class: "conn-where" }, "Location: ", el("b", {}, f.where)));
  if (flowText) lines.push(el("div", { class: "conn-flow", ...(flowM ? { title: `Policy flow ${flowM[1]}` } : {}) }, "Flow: ", flowText));
  if (f.evidence) {
    lines.push(f.outcome === "차단"
      // 차단 근거는 눌러 원문(차단 기록·패킷)으로 간다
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

// 1.5초마다 부른다. 셸이 열린 자리는 매번, 셸을 열지 않은 자리는 네 번에 한 번(6초) 새로 받는다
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
  } catch (_) { /* 다음 차례에 다시 받는다 */ }
}

// ------------------------------------------------------------------ 셸 탭의 자리 화면
// 모든 컨테이너가 자리다. 셸 위: 자리 카드(이름·상태·하는 일, 단계 띠, 할 일). 셸 아래: 방금 한 일의 결과, 대조 지점에서
// 이 자리가 보유한 값, 이 자리의 시나리오, 이 자리의 송수신. 운용자·공격자 자리의 내용은 서버가 준다(/api/node/{node}/seat)
let SEAT_NODE = null;   // 지금 자리 카드가 보이는 노드
let seatKey = "";       // 마지막으로 그린 내용. 같으면 다시 그리지 않는다(단추 위에 마우스가 있어도 깜박이지 않게)
let lastKey = "";
let moreKey = "";
let SEAT_TRAFFIC = null;   // 이 자리의 /api/node 응답(통신 상대)
let WIKI_PAGES = null;     // 위키 문서 목록(시나리오 제목·전술·대조 지점). 한 번 받는다
const SEAT_DB = { at: 0, dbs: [] };   // DB 자리가 쓰는 /api/db 응답(표와 기록 수). 30초 동안 다시 받지 않는다

async function seatDb(node) {
  if (!node.endsWith("-db")) return null;
  if (Date.now() - SEAT_DB.at > 30000) {
    SEAT_DB.dbs = (await api("/api/db")).dbs || [];
    SEAT_DB.at = Date.now();
  }
  return SEAT_DB.dbs.find((d) => d.node === node) || null;
}
let feedTimer = 0;

// 교신 전·중·뒤: 0 전, 1 중, 2 뒤(보냈는데 위성 보고를 기다리는 동안)
function seatStep(ivv) {
  const dt = SPACE ? (performance.now() - spaceAt) / 1000 : 0;
  if (SPACE && SPACE.passes.some((p) => p.aos <= dt && dt < p.los)) return 1;
  const chains = ivv && ivv.active ? ivv.chains || [] : [];
  return chains.some((c) => c.sent != null && !c.report) ? 2 : 0;
}

function openJudgeRow(cmdIndex) {
  setJudgeFocus(cmdIndex);   // 판정 표가 다시 그려져도 그 명령 줄이 .focus를 지닌다
  tab("judge");
  setTimeout(() => {
    const row = document.querySelector("#m-chains tr.focus");
    if (row) row.scrollIntoView({ block: "nearest" });
  }, 400);
}

// 자리 하나를 고른다(셸은 열지 않는다). 그 자리의 셸이 열려 있으면 그 셸을 보이고, 아니면 다른 자리의 셸은 가린다
// (셸 탭 줄의 단추로 돌아간다). 화면의 셸은 늘 자리 카드와 같은 자리의 것이다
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

// ------------------------------------------------------------------ 침해 가정
// 공격자가 이미 확보했다고 가정하는 영역(scenarios.js의 COMPROMISES). 하나를 선택하면 가정 카드를 자리 카드 위에 표시하고,
// 그래프의 그 영역에 표시하며, 지금 자리가 그 영역 밖이면 가정의 기본 자리로 옮긴다. 같은 단추를 다시 누르면 끈다
let ASSUME = "";        // 선택한 가정의 열쇠("" = 없음)
let assumeKey = "";     // 가정 카드를 마지막으로 그린 내용

const assumed = () => COMPROMISES.find((a) => a.key === ASSUME) || null;
const siteOf = (id) => ((MODEL.zone_info || {})[(NODES[id] || {}).zone] || {}).site || "";
// 그 가정의 영역에 속한 노드인가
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
  if (a && !inAssumed(a, SEAT_NODE)) selectSeat(a.seat);   // 자리가 바뀌면 자리 갱신이 가정 카드도 그린다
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

// 다른 탭(위키의 수행 위치 줄)에서 셸 탭의 자리로 간다
function openSeat(node) {
  selectSeat(node);
  tab("shells");
}

// 컨테이너 상태 낱말(노드 탭의 상태 칸과 같은 말): 실행 중 · 망 연결 없음 · 꺼짐 · 컨테이너 없음
function containerState(node) {
  const st = LAST_STATUS;
  if (!st || !st.containers) return null;
  const raw = st.containers[node] || "없음";
  if (!raw.startsWith("Up")) return { word: raw === "없음" ? "No container" : "Off", cls: "bad", raw: tr(raw) };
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
  } catch (_) { /* 연결 결과는 다음 차례에 받는다 */ }
  drawSeatFeed();
  return updateSeat(node, conns);
}

// [설정 읽기]: 셸 명령이 아니라 콘솔이 비행역학의 지향 방위 오차를 읽어 남긴다(셸이 닫혀 있어도 된다).
// 결과 문장을 잠깐 표시하고, 판정 상태를 새로 받아 시나리오 탭 OT&E 상자에 반영한다
const SEAT_READ = { busy: false, note: "", failed: false, timer: 0 };   // failed: 읽기 요청 자체가 실패했다(위키 관측 칸이 그때만 문장을 보인다)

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

// 이 자리가 출발지나 도착지인 최근 패킷(ARP와 유휴 프레임은 뺀다). 브라우저가 기억하는 패킷에서 뒤에서부터 찾는다
function seatPackets(node, n = 60) {
  const out = [];
  for (let i = packets.length - 1; i >= 0 && out.length < n; i--) {
    const p = packets[i];
    if ((p.src === node || p.dst === node) && p.proto !== "arp" && !p.idle) out.unshift(p);
  }
  return out;
}

// 이 자리의 송수신. 패킷이 몰려와도 초당 두 번까지만 다시 그린다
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

// 셸 아래 칸(대조 지점, DB, 시나리오)을 그린다. 공격자 자리에서 시나리오를 고르면 같은 내용으로 다시 그린다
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
    // 대조 지점 A·B의 판정과 값, 운용자 자리의 명령 진행. 시나리오 탭에서 고른 시험이 있으면 같은 시험을 읽는다
    ivv = node ? await api(`/api/ivv?view=operator${JUDGE.test ? `&test=${encodeURIComponent(JUDGE.test)}` : ""}`) : null;
    if (!WIKI_PAGES) {
      const pages = await wikiPages();
      if (pages.length) WIKI_PAGES = pages;   // 받지 못했으면 다음 차례에 다시 받는다
    }
    await flowPages();   // 시나리오별 공격 흐름에 든 위키 문서(공격자 자리의 색인이 표시한다). 한 번만 받는다
  } catch (_) { /* 받지 못하면 있던 그대로 둔다 */ return; }
  if (node !== SEAT_NODE) return;
  // 관제 현황의 대조 지점 타일이 이 응답보다 묵었으면 타일도 새로 받는다(같은 화면에서 판정이 서로 다르게 보이지 않게)
  const seen = ivv && ivv.mismatch, shown = JUDGE_LAST && JUDGE_LAST.mismatch;
  if (JUDGE.view === "operator" && seen && shown && (seen.dt.label !== shown.dt.label || seen.ot.label !== shown.ot.label)) pollJudge();
  for (const box of [card, more]) box.classList.toggle("hidden", !n);
  if (!n) {
    for (const box of [last, $("#seat-feed")]) box.classList.add("hidden");
    seatKey = lastKey = moreKey = "";
    return;
  }
  drawAssume();   // 가정 카드: 지금 자리와 대조 지점의 판정을 따라간다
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
    // 공격자 자리의 시나리오 1 · 2: 흐름 차트(attackflow.js)와 측정 기록(가져온 결과가 있으면 그 값). 시나리오 선택은 시나리오 탭과 같다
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

// ------------------------------------------------------------------ 상태·Wireshark
function renderNodes(status) {
  const rows = [];
  let lastSite = null;
  for (const n of MODEL.nodes.filter((x) => x.realization === "docker")) {
    // 클러스터(사이트)가 바뀌면 묶음 줄을 넣고, 구역 칸에는 클러스터 이름을 뺀 수준 이름만 쓴다
    const site = (MODEL.zone_info && MODEL.zone_info[n.zone] && MODEL.zone_info[n.zone].site_name) || "";
    if (site !== lastSite) {
      rows.push(el("tr", { class: "grp" }, el("td", { colspan: 7 }, site || "Other")));
      lastSite = site;
    }
    const zoneFull = ZONE(n.zone);
    const zone = site && zoneFull.startsWith(`${site} · `) ? zoneFull.slice(site.length + 3) : zoneFull;
    const st = status ? status.containers[n.id] || "없음" : "";
    const up = st.startsWith("Up");
    const wired = status ? status.wired[n.id] : false;
    const traffic = (status && status.traffic && status.traffic[n.id]) || [0, 0];
    let state = "Checking";
    let cls = "";
    if (status) {
      state = up ? "Running" : st === "없음" ? "No container" : "Off";   // docker 원래 상태 글은 마우스를 올리면 보인다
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

// ------------------------------------------------------------------ 노드 상세(컨테이너별 트래픽)
// 콘솔이 관측점 pcap에서 본 패킷을 노드별로 센 것(/api/node). 같은 패킷은 한 번만 센다
let NODE_DETAIL = null;   // 열려 있는 노드 ID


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
        // 설계 문서의 기능 설명(영어·약어가 섞임)은 글로 내지 않고 마우스를 올리면 보이게 둔다
        el("div", { class: "muted", title: (n && n.function) || "" }, el("span", { class: "mono" }, d.node),
          `, ${[n && ZONE(n.zone), docker ? "real container" : "INET simulation"].filter(Boolean).join(", ")}`)),
      el("div", { class: "btns" },
        ...(docker ? [el("button", { onclick: () => openShellTab(d.node) }, "Open shell")] : []),
        ...(n && isEndHost(n) ? [el("button", { onclick: () => showNodePackets(d.node) }, "Node packets")] : []),
        ...(d.node.endsWith("-db") && docker ? [el("button", { onclick: () => { openDb(d.node); tab("data"); } }, "View DB content")] : []),
        el("button", { onclick: closeNodeDetail, "aria-label": "Close node details" }, "Close"))),
    ...[systemCard(n, zoneLevel, POLICY_OPEN)].filter(Boolean),
    ...(facts.length ? [el("dl", { class: "node-facts" }, ...facts.flatMap(([k, v]) => [el("dt", {}, k), el("dd", {}, v)]))] : []),
    ...(docker ? nodeCommandSection(d.node) : []),   // 해 볼 일: 요약·표보다 먼저 둔다(행동 먼저)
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

// 노드 상세의 NOS3 구간: 이 노드가 보내거나 받는 NOS3 연계 구간의 수치(NOS3 탭과 같은 값)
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

// 노드 상세의 명령 구역: 복사해서 셸에 붙여 넣을 수 있는 명령(흐름·네트워크·장비). 셸 없이도 살펴본다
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

// 관제 현황 타일. state: ok(정상) · seen(관측됨) · warn · bad · off(색), value: 상태 낱말, sub: 한 문장
// 타일 하나: 상태 색, 상태 낱말, 한 문장. value가 배열이면 낱말 칸에 그 요소들을 넣는다(대조 지점의 A·B 표지).
// 접었을 때의 요약 칸(#board-mini)도 같은 상태와 낱말로 맞춘다
function setTile(sel, state, value, sub = "", words = "") {
  const box = $(sel);
  if (!box) return;
  box.dataset.state = state || "off";
  const val = box.querySelector(".pv-val"), text = Array.isArray(value) ? words : value;
  if (Array.isArray(value)) {
    if (val.dataset.sig !== words) { val.dataset.sig = words; val.replaceChildren(...value); }
  } else setText(val, value);   // 상태 낱말이 바뀔 때만 강조한다
  const line = box.querySelector(".pv-sub");
  if (line.textContent !== sub) line.textContent = sub;   // 문장의 수치는 계속 바뀌므로 강조하지 않는다
  const chip = document.querySelector(`.mini-chip[data-for="${box.id}"]`);
  if (chip) {
    chip.dataset.state = state || "off";
    chip.classList.toggle("hidden", box.classList.contains("hidden"));
    const b = chip.querySelector("b");
    if (b.textContent !== text) b.textContent = text;
  }
}

let LAST_STATUS = null;    // 마지막 /api/status
let TAP_SIZE = {};         // 관측점 → 지난번 pcap 크기
let TAP_ACTIVE = new Set(); // 지난 상태 물음 사이에 패킷을 기록한 관측점
let WS_DOWN = false;       // 콘솔 서버와의 패킷 수신 연결이 끊겼는가
let LAST_DROP = null;      // 화면이 본 가장 최근 차단 {at, fw, what}

// M&S 망: 실제 컨테이너의 패킷이 모델링한 망을 지나는가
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

// 경계 통제: 방화벽이 차단한 것. 차단은 통제가 동작한 것이고(관측됨), 차단 실패만 위험이다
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

// 대조 지점: 불일치 판정 두 가지(A 배포본, B 운용 설정)
function renderCheckTile() {
  const m = JUDGE_LAST && JUDGE_LAST.mismatch;
  if (!m) return setTile("#pv-check", "off", tr("확인 안 됨"), "No comparison result received yet");
  const a = (m.dt || {}).label || "확인 안 됨", b = (m.ot || {}).label || "확인 안 됨";
  const state = a === "불일치" || b === "불일치" ? "bad" : a === "일치" && b === "일치" ? "ok" : a === "일치" || b === "일치" ? "seen" : "off";
  const ap = (JUDGE_LAST.unit || {}).approved || {};
  // 낱말 칸: A·B마다 표지(V모델의 표지와 같은 모양, 색 = 그 판정)와 판정 낱말
  const tone = { "일치": "ok", "불일치": "diff" };
  const pair = (letter, word) => el("span", { class: "pv-pair" }, el("span", { class: `vm-pin still ${tone[word] || "off"}` }, el("i", {}, letter)), tr(word));
  setTile("#pv-check", state, [pair("A", a), pair("B", b)], ap.release ? `Approved baseline ${ap.release} · mission profile ${ap.profile}` : "", `A ${tr(a)} · B ${tr(b)}`);
}

function renderLoopTile(loop) {
  if (loop.running) setTile("#pv-loop", loop.fail > loop.ok ? "warn" : "ok", "Sending", `Succeeded ${fmtCount(loop.ok)} · failed ${fmtCount(loop.fail)}`);
  else setTile("#pv-loop", "off", "Off", "Normal operations connections are not being sent repeatedly");
}

// ------------------------------------------------------------------ 시뮬레이션 시계
// 프로세스가 살아 있는지만으로는 모른다: 시간 한도에 도달했거나(Qtenv 확인 창) ▶▶를 누르지 않았으면 망이 멈춰 있다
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

let simStartUntil = 0;   // 켜기를 누른 뒤 두 버튼을 잠가 두는 한계 시각(ms). 상태에 s.sim이 보이면 풀린다
let simAttemptMsg = "";   // 켜기를 눌렀다가 거부·실패한 이유. 다음 시도나 상태 변화에 지운다
let simNoticeKey = null;

// 켤 수 없는 이유를 버튼 옆에 표시하고, 그동안 두 켜기 버튼을 잠근다
function renderSimNotice(s) {
  const key = `${s.sim || ""}|${s.sim_block || ""}`;
  if (simNoticeKey !== null && simNoticeKey !== key) simAttemptMsg = "";
  simNoticeKey = key;
  const blocked = !s.sim && s.sim_block ? s.sim_block : "";
  if (s.sim) simStartUntil = 0;
  const starting = !s.sim && Date.now() < simStartUntil;   // 두 번 눌러 두 개가 뜨지 않게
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

let SIM_KEY = "running";   // 시뮬레이션 상태(running·stalled·ended·off). 우주 구간 띠가 안내 문장을 고른다
let SIM_T = 0;             // 마지막으로 받은 시뮬레이션 시각(초). 위키 관측 칸이 마지막 프레임 뒤 지난 시간을 잰다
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
  warn.textContent = st.key === "running" ? "" : `${st.text}: connections cannot pass the network twin, so send results now are not valid. ${st.hint}`;
  warn.classList.toggle("hidden", st.key === "running");
  return st;
}

function renderChips(s) {
  // 관측점마다 pcap이 지난 물음 뒤에 자랐으면 그 관측점은 패킷을 기록하는 중이다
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

let flowKey = "";   // 서버가 준 결과가 바뀌었는지 본다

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
      for (const id of Object.keys(flowResults)) delete flowResults[id];   // 실행이 바뀌면 서버가 집계를 비운다
      Object.assign(flowResults, s.flow_results);
      flowsChanged();
    }
    flowQuiet = false;   // 첫 응답으로 이미 있던 결과를 받았다. 이제부터 바뀐 결과 칩은 강조한다
  } catch (e) {
    $("#simclock").className = "simclock bad";
    $("#sim-state").textContent = "No response from the console server";
    $("#sim-hint").textContent = "Check that console/run.sh is running";
  }
}

function tab(name) {
  if (name === "flows") name = "judge";   // 정책 탭이던 때의 이름
  document.querySelectorAll(".tabs button").forEach((b) => b.classList.toggle("active", b.dataset.tab === name));
  document.querySelectorAll(".tab").forEach((t) => t.classList.toggle("active", t.id === `tab-${name}`));
  if (name === "judge") {
    showAttackFlow();
    renderFlows();
    clearTimeout(JUDGE.loop);   // 숨어 있는 동안의 느린 타이머를 버리고 2초 주기로 바로 이어 간다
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
    clearTimeout(JUDGE.loop);   // 관측 칸이 대조 지점의 값을 쓴다: 느린 타이머를 버리고 5초 주기로 이어 간다
    judgeLoop();
  } else leaveWiki();
  if (name === "shells") {
    const open = Object.entries(shells).find(([, s]) => s.box.classList.contains("active"));
    if (open) activateShell(open[0]);   // 셸이 열려 있으면 이쪽이 자리 카드도 한 번 받는다
    else showSeat($("#shell-node").value);
  } else if (GRAPH) GRAPH.select(NODE_DETAIL);   // 셸 탭이 그래프에 표시한 자리를 지운다
}

// 시나리오 탭을 열고 대조 지점 카드(dt = A, ot = B)로 간다. 카드는 /api/ivv를 받은 뒤에 그려지므로 잠깐 기다렸다가 찾는다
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

// 위키 탭을 열고 문서 하나(와 그 안의 자리)를 보인다
function showWiki(page, anchor) {
  tab("wiki");
  openWiki(page, anchor);
}

// ------------------------------------------------------------------ 우주 구간(앙각 띠)
// 서버(/api/space)는 컨테이너 FDS와 같은 궤도 식으로 계산한 앙각 표본과 교신 구간을 준다. 시각은 받은 순간 기준 상대 초다.
// 5초마다 받고, 그사이에는 받은 뒤 흐른 시간만큼 "지금" 선과 남은 시간을 옮긴다
let SPACE = null;    // 마지막으로 받은 /api/space(시나리오가 없으면 null)
let spaceAt = 0;     // 받은 순간의 performance.now()
let spaceWall = 0;   // 받은 순간의 벽시계(Date.now())

const NOS3_OFFSET_OK_S = 0.1; // NOS3 시각 차가 이보다 작으면 정상


function fmtDur(sec) {
  const s = Math.max(0, Math.round(sec)), h = Math.floor(s / 3600), m = Math.floor((s % 3600) / 60);
  return h ? `${h}:${pad2(m)}:${pad2(s % 60)}` : `${m}:${pad2(s % 60)}`;
}

function elevationAt(t) {   // 표본 사이는 직선으로 잇는다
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
  refreshWikiObs();   // 위키 탭 관측 칸의 교신·안테나 지향
}

function drawSat() {
  if (!$("#tab-sat").classList.contains("active")) return;
  const dt = SPACE ? (performance.now() - spaceAt) / 1000 : 0;
  renderSat({ health: $("#sat-health"), now: $("#sat-now"), sky: $("#sat-sky"), map: $("#sat-map"), status: $("#sat-status"),
    trends: $("#sat-trends") },
  { sp: SPACE, dt, nowMs: spaceWall + dt * 1000, clock, dayClock, status: NOS3 && NOS3.status, trends: TRENDS,
    simOn: SIM_KEY === "running" });
}

// 위성 탭의 텔레메트리 추이·GPS 궤적(/api/nos3/trends). 탭이 보일 때만 받는다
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

// 다음 교신으로(실험 관리 조작): 궤도 시각만 옮긴다. NOS3는 follow가 약 40초 동안 다시 맞춘다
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
  // 다음 교신으로: 교신이 없고, 다음 교신이 2분보다 멀고, 시뮬레이션이 실행 중이고, 실행 중인 모델이 궤도 시각 변경을 지원할 때만.
  // 판정 시험 실행 중에는 숨긴다(기준 시험과 같은 교신 형상이 깨진다. 서버도 409로 거부한다)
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

// 상대 초 → "11/19 02:14"(오늘이면 "02:14")
function dayClock(t) {
  const d = new Date(spaceWall + t * 1000), today = new Date();
  const hm = `${pad2(d.getHours())}:${pad2(d.getMinutes())}`;
  return d.toDateString() === today.toDateString() ? hm : `${d.getMonth() + 1}/${d.getDate()} ${hm}`;
}

function fmtLong(sec) {   // "8시간 42분", "42분"
  const m = Math.round(sec / 60), h = Math.floor(m / 60);
  return h ? `${h} h ${m % 60} min` : `${m} min`;
}

function clock(t) {   // 상대 초 → 이 브라우저의 벽시계 시각
  const d = new Date(spaceWall + t * 1000);
  return `${pad2(d.getHours())}:${pad2(d.getMinutes())}:${pad2(d.getSeconds())}`;
}

// ---- 교신 띠와 하늘 지도(시안 2026-11-29-console-ivv.html의 strip·polar를 옮긴 것). 시각은 받은 순간 기준 상대 초
const STRIP_H = 162, STRIP_NEAR_BEFORE_S = 1800, STRIP_NEAR_AFTER_S = 9000;
let STRIP_COLORS = null, STRIP_COLORS_THEME = null;

function stripColors() {   // 테마가 바뀌면 다시 읽는다
  const theme = document.documentElement.dataset.theme || "dark";
  if (STRIP_COLORS && STRIP_COLORS_THEME === theme) return STRIP_COLORS;
  const cs = getComputedStyle(document.documentElement), v = (n) => cs.getPropertyValue(n).trim();
  STRIP_COLORS_THEME = theme;
  STRIP_COLORS = { sky: v("--sky"), ground: v("--ground"), star: v("--star"), line: v("--steel"), faint: v("--faint"),
    rule: v("--rule"), ink: v("--ink"), cyan: v("--standby") };
  return STRIP_COLORS;
}

function spanText(s) {   // "2시간 5분"
  const h = Math.floor(s / 3600), m = Math.round(s / 60) % 60;
  return `${h ? `${h} h ` : ""}${m} min`;
}

function stripStars(w, h, C) {   // 고정 씨앗이라 그릴 때마다 같다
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

function stripRuns(pts, thr) {   // 앙각이 thr 이상인 구간들(경계는 직선으로 보간)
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

// 띠 그리기: 가까운 창(지금 −30분 ~ +2시간 30분) 하나. 다음 교신이 그 밖이면 끊고 "N시간 M분 생략" 뒤에 그 교신 앞뒤 15분을 붙인다
function drawStrip(dt) {
  const box = $("#pass-track"), C = stripColors();
  const W = Math.max(240, Math.round(box.clientWidth)), H = STRIP_H, top = 22, yH = 110, yG = 138, yAx = 156;
  const mask = SPACE.mask;
  const Y = (e) => (e >= 0 ? yH - (yH - top) * Math.sqrt(Math.min(90, e) / 90) : yH + (yG - yH) * Math.min(1, -e / 90));
  const target = SPACE.next || SPACE.next_far;
  const ft = SPACE.far_track && SPACE.far_track.length ? SPACE.far_track : null;
  const a0 = dt - STRIP_NEAR_BEFORE_S;
  let a1 = dt + STRIP_NEAR_AFTER_S;
  // 먼 교신이 가까운 창 끝에 걸치거나 겹치면 끊지 않고 한 창으로 잇는다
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
    g += `<text x="${hx}" y="${yAx}" text-anchor="middle" font-size="10.5" fill="${C.faint}">${spanText(b0 - a1)} omitted</text>`;   // 먼 쪽 칸은 교신 15분 전부터다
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
  for (let t = Math.ceil((wallS + a0) / 3600) * 3600 - wallS; t <= a1; t += 3600) {   // 벽시계 정시 눈금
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

// 하늘 지도: 지금 교신, 없으면 다음 교신에서 위성이 지나는 경로를 지상국 하늘 그림으로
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

// 왼쪽 글: 위성 궤적(AOS·최고 앙각·LOS의 방위)과 현재 앙각. 남은 시간은 상단 줄의 교신 시계가 표시한다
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
  // 한 줄 안내: 아래 조건 중 하나라도 맞을 때만 보인다
  // 궤도 시계는 첫 ▶▶ 때 한 번 정해지고(DtOrbitMobility) 그 뒤로는 벽시계를 따른다. 멈춤을 풀어도 다시 맞추지 않는다
  const notes = [];
  if (SIM_KEY === "stalled") notes.push("Orbit time keeps following real time even when the simulation stalls");
  else if (SIM_KEY !== "running") notes.push("In a new run, contact starts about 90 s after ▶▶ is first pressed");
  // follow는 최고 앙각이 차폐각 + 3°를 넘어야 NOS3 텔레메트리를 켠다. 그보다 낮은 교신은 우주 링크만 잠깐 연결된다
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

// 위성 연동(NOS3) 타일: 동기 여부가 낱말, 시각 차·42 궤도·따라가기가 그 아래 한 줄.
// 지상국 안테나·RF가 교신 구간 밖이라 전달하지 않은 패킷 수도 여기에 적는다(방화벽 차단과 뜻이 다르다)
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

// 용어집: 화면에 나오는 말을 쉬운 말로(explain.yaml의 glossary)
function toggleGlossary(open) {
  const box = $("#glossary");
  const show = open === undefined ? box.classList.contains("hidden") : open;
  box.classList.toggle("hidden", !show);
  if (show) {
    $("#gl-list").replaceChildren(...glossaryList($("#gl-search").value));
    $("#gl-search").focus();
  }
}

// 밝은 화면·어두운 화면. 기본은 어두운 화면(관제실)이고 고른 것은 기억한다
function setTheme(theme, remember) {
  document.documentElement.dataset.theme = theme;
  $("#btn-theme").textContent = theme === "dark" ? "Light" : "Dark";
  protoColors = {};
  if (remember) savePref("dt_theme", theme);
}

// ------------------------------------------------------------------ 시작


// 넓은 창에서는 그래프를 함께 보고, 좁은 창(Qtenv 옆 패널)에서는 끈다. 고른 것은 기억한다. ?view=full·panel로도 정한다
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
  // 자리 고르기: 클러스터별로 묶는다(노드 탭의 묶음과 같다). 컨테이너 이름은 마우스를 올리면 보인다
  const groups = new Map();
  for (const n of MODEL.nodes.filter((x) => x.realization === "docker")) {
    const site = (MODEL.zone_info && MODEL.zone_info[n.zone] && MODEL.zone_info[n.zone].site_name) || "Other";
    if (!groups.has(site)) groups.set(site, el("optgroup", { label: site }));
    groups.get(site).append(el("option", { value: n.id, title: n.id }, L(n.id)));
  }
  $("#shell-node").append(...groups.values());
  const first = Object.keys((MODEL.explain && MODEL.explain.seats) || {}).find((id) => NODES[id]);   // 운용자 자리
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

// 단축키: 1–8 탭, g 그래프, / 패킷 검색, 스페이스 일시정지, Esc 상세 닫기. 입력 칸·셸 안에서는 쓰지 않는다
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
    e.preventDefault();   // 열리며 검색칸에 ? 글자가 들어가지 않게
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
  simStartUntil = Date.now() + 15000;   // 응답을 기다리는 동안과 200 뒤 15초까지(그 전에 s.sim이 보이면 풀린다)
  for (const b of [$("#btn-qtenv"), $("#btn-sim-start")]) b.disabled = true;
  $("#sim-notice").textContent = "Starting…";
  $("#sim-notice").hidden = false;
  const r = await api("/api/sim/start", { method: "POST", body: JSON.stringify({ ui }) });
  simAttemptMsg = r.error || "";
  if (r.error) simStartUntil = 0;   // 거부·실패면 이유를 표시하고 다시 누를 수 있게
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
      case "seen": {   // 이미 목록에 있는 패킷을 다른 관측점에서도 봤다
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

// ------------------------------------------------------------------ NOS3 연계
// 구간(console.yaml nos3:)마다 관측점에서 센 수. 왼쪽 레일 굵기 = 첫 구간 대비 도달 비율이라 손실 위치가 굵기로 드러난다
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
  sync: "Measures the clock and orbit difference between the NOS3 satellite and the digital twin",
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

// 새로 본 명령을 사건으로. 처음 받은 목록(지난 기록)은 알리지 않는다
const cmdSeen = new Map();   // "시각 이름" → 도달 여부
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

// NOS3 탭이 그래프·패킷 탭과 오가는 데 쓰는 것
const NOS3_CTX = {
  nodes: NODES,
  label: (id) => L(id),
  siteLabel: (site) => MODEL.pcaps[site] || site,
  packetsOf: (flow, site) => packets.filter((p) => (p.flow || "").replace("↩", "") === flow && p.sites.includes(site)),
  showPath: (a, b) => GRAPH && a && b && GRAPH.showPath(a, b, "idle"),
  clearPath: () => GRAPH && GRAPH.clearPath(),
  selectNode: (id) => GRAPH && GRAPH.select(id),
  openPacket: (id) => { tab("packets"); showPacket(id); },
  // 검색 칸은 건드리지 않고, 정책 흐름·관측점을 따로 두는 걸러내기로 건다(칩으로 보이고 [지우기]로 푼다)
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
  refreshWikiObs();   // 위키 탭 관측 칸의 명령·프레임 송수신
  if (!NOS3) return;
  setupNos3Actions(NOS3.actions);
  noteCommands(NOS3.commands || []);
  drawSat();   // 위성 텔레메트리가 바뀌었을 수 있다
  if (!$("#tab-nos3").classList.contains("active")) {   // 보이지 않으면 그리지 않고 속도 추이만 쌓는다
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
  $("#title").textContent = MODEL.title || "SSSpace";
  document.title = $("#title").textContent;
  MODEL.nodes.forEach((n) => (NODES[n.id] = n));
  setExplain(MODEL.explain);
  setDataNodes(NODES);
  setFlowCtx({
    openWiki: (page) => showWiki(page),
    openCheck: openCheck,
    mismatch: () => (JUDGE_LAST && JUDGE_LAST.mismatch) || null,
    onPick: markImpactFlow,
    // 공격 흐름 차트의 OT&E 점검 상자(임무 영향 평가)에 붙이는 판정 표지: 그 시나리오의 측정 기록의 것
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
  } catch (e) {   // 그래프가 안 그려져도 나머지 콘솔은 쓴다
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
