// 쉬운 설명(sot/ot_target/explain.yaml → /api/model의 explain). Qtenv 툴팁과 같은 원천을 읽는다
import { el } from "./dom.js";
import { tr } from "./i18n.js";
import { NOS3_APPS } from "./nos3_apps.js";                         // 콘솔 전용 사전(explain.yaml 밖). 서버 explain엔
import { VIEWS, NOS3_COMMANDS, DB_VALUES } from "./plain_text.js";  // 이 키들이 없어 아래 EX 기본값이 남는다(setExplain은 top-level 병합)

let EX = { levels: {}, roles: {}, systems: {}, glossary: [], nos3_steps: {}, nos3_commands: NOS3_COMMANDS, nos3_apps: NOS3_APPS, db_values: DB_VALUES,
  views: VIEWS, principles: {}, stages: [], flows: {}, db_links: [], workflow_steps: {},
  sparta: { tactics: {}, techniques: {}, flows: {}, attacks: [] } };

export function setExplain(e) {
  EX = { ...EX, ...(e || {}) };
}

// 노드 풀이: 노드별이 있으면 그것, 없으면 역할별 기본
export function systemOf(node) {
  if (!node) return null;
  return EX.systems[node.id] || EX.roles[node.role] || null;
}

// Purdue 수준 풀이. level은 숫자(3.5 등)
export function levelOf(level) {
  if (level === undefined || level === null) return null;
  return EX.levels[String(Number(level))] || null;
}

export function stepOf(flow, site) {
  return EX.nos3_steps[`${flow}@${site}`] || null;
}

// 명령 이름: "대상 명령 with 인자 …"에서 인자 앞의 토큰, 인자가 없으면 끝 토큰(console/nos3_link.py command_token과 같다)
export function commandToken(line) {
  return String(line || "").split(" with ")[0].split(" ").pop();
}

// NOS3 명령 한국어 이름: "TO TO_ENABLE_OUTPUT" → "텔레메트리 송신 켜기". 가장 긴 끝부분이 맞는 것을 쓴다
export function commandPlain(name) {
  const tail = commandToken(name);
  let best = "";
  for (const key of Object.keys(EX.nos3_commands)) {
    if ((tail === key || tail.endsWith(`_${key}`)) && key.length > best.length) best = key;
  }
  return best ? EX.nos3_commands[best] : null;
}

// NOS3 텔레메트리 → {name, group, kind}. 패킷 이름("CFS CFE_ES_HKPACKET")의 앞부분으로 장치를 찾는다
export function telemetryPlain(name) {
  const [target = "", packet = ""] = String(name || "").split(" ");
  const keys = Object.keys(EX.nos3_apps).sort((a, b) => b.length - a.length);
  const key = keys.find((k) => packet.startsWith(k)) || keys.find((k) => target === k || target.startsWith(k));
  const app = key ? EX.nos3_apps[key] : null;
  const kind = /DATA/.test(packet) ? "data" : /HK/.test(packet) ? "HK" : "";
  return app ? { name: app.name, group: app.group, kind } : null;
}

// DB 값 쉬운 말: "STAGED" → "운용 대기". 모르는 값은 그대로
export function dbValue(v) {
  return typeof v === "string" && EX.db_values[v] ? EX.db_values[v] : null;
}

export function glossary() {
  return EX.glossary || [];
}

// 용어에 점선 밑줄과 풀이 말풍선. 용어집에 없으면 글자만.
// word = 용어집(explain.yaml)의 한국어 용어, label = 화면 글, en = 용어집이 영문일 때 찾을 용어(대소문자 무시)
export function term(word, label = word, en = label) {
  const parts = (x) => [String(x.term), ...String(x.term).split(" / ")];
  const key = String(en).toLowerCase();
  const list = EX.glossary || [];
  const g = list.find((x) => parts(x).includes(word)) || list.find((x) => parts(x).some((p) => p.toLowerCase() === key));
  return g ? el("abbr", { class: "term", title: g.plain, tabindex: "0" }, label) : document.createTextNode(label);
}

// "이 시스템은" 카드: 무엇 · 기능 · Purdue 수준. withExpect면 정책이 기대하는 모습(정상 상태 · 이상 시 확인)도 넣는다.
// 기대하는 모습은 차단 대상을 미리 알려 주므로 망 정책 표를 폈을 때만 표시한다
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

// 용어집 서랍
export function glossaryList(filter = "") {
  const q = filter.trim();
  const ql = q.toLowerCase();
  const items = glossary().filter((g) => !q || String(g.term).toLowerCase().includes(ql) || String(g.plain).toLowerCase().includes(ql));
  if (!items.length) return [el("p", { class: "muted" }, "No matching term.")];
  return items.map((g) => el("div", { class: "gl-item" }, el("dt", {}, g.term), el("dd", {}, g.plain)));
}

// 시점 배지: 이 값을 현실에서 누가 알 수 있나(ground 지상국 · sim 시뮬레이터만 · sat 위성 보고)
export function viewBadge(key) {
  const v = EX.views[key];
  if (!v) return document.createTextNode("");
  return el("span", { class: `view-badge v-${key}`, title: v.plain }, v.name);
}

// 정책 흐름의 공급망 근거: {stage, why, p(차단 원칙 번호)}
export function flowWhy(id) {
  return EX.flows[id] || null;
}

export function principle(p) {
  return EX.principles[String(p)] || null;
}

export function stages() {
  return EX.stages || [];
}

// 업무 단계 이름 → 그 단계가 쓰는 정책 흐름 ID들
export function stepFlows(step) {
  return EX.workflow_steps[step] || [];
}

export function dbLinks() {
  return EX.db_links || [];
}

// 인수 점검 항목(대조 지점 A의 대조 위치): [{point, stage, flow, left, right, plain}]
export function acceptance() {
  return EX.acceptance || [];
}

// SPARTA(우주 공격 전술·기법 목록) 대응. 기법 번호 → {id, en, ko, tactic}
export function spartaTech(id) {
  const sp = EX.sparta || {};
  const t = (sp.techniques || {})[id];
  if (!t) return null;
  return { id, en: t.en, ko: t.ko, tactic: tr((sp.tactics || {})[id.split("-")[0]] || "") };
}

// 차단 흐름이 막는 SPARTA 기법들
export function spartaOfFlow(flowId) {
  return (((EX.sparta || {}).flows || {})[flowId] || []).map(spartaTech).filter(Boolean);
}

export function spartaSource() {
  return (EX.sparta || {}).source || "SPARTA";
}

// 기법 꼬리표: 전술 · 번호. 누르면 SPARTA 기법 쪽을 새 탭으로 연다
export function spartaChip(id, withName = false) {
  const t = spartaTech(id);
  if (!t) return document.createTextNode("");
  // 하위 기법(IA-0001.02)의 SPARTA 주소는 점 대신 빗금이다(/technique/IA-0001/02/). 점 꼴은 오류 쪽을 연다(2026-11-25 확인)
  const url = String((EX.sparta || {}).url || "").replace("{id}", id.replace(".", "/"));
  return el("a", { class: "sparta-chip", href: url, target: "_blank", rel: "noopener noreferrer",
    title: `SPARTA ${id} · ${t.tactic}\n${t.en}` },
  el("span", { class: "sp-tac" }, t.tactic), el("b", {}, id), withName ? el("span", { class: "sp-name" }, t.en) : "");
}
