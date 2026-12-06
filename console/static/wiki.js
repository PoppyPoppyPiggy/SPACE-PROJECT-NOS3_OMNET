// 위키 탭: docs/wiki의 Markdown 문서를 콘솔 안에서 읽는다(/api/wiki).
// 문서 글은 데이터로만 다룬다: innerHTML을 쓰지 않고 el()과 글자 노드로만 짓는다.
import { el, api, withToken, copyButton, loadPref, savePref, fmtCount, $ } from "./dom.js";
import { viewBadge } from "./explain.js";
import { impactMeter } from "./impact.js";
import { tr } from "./i18n.js";

const PREF = "wiki.page";
const PREF_WIDE = "wiki.wide";   // 넓게 읽기(기본) 또는 그래프 옆 패널
const DEFAULT_PAGE = "Home";   // 시작하기: 읽는 순서가 여기서 시작한다
const INDEX_PAGE = "Attack-Scenarios";   // 전술 색인
const IMPACT_PAGE = "Impact-By-Scenario";   // 시나리오별 영향: 시나리오 제목 아래에 관측 칸을 둔다
const W = { pages: null, nav: [], loading: null, cache: new Map(), current: "", history: [], seq: 0, wired: false };

// 관측 칸이 쓰는 콘솔 상태(app.js가 넣는다). 위키 문서의 시나리오를 이 실행의 교신 구간·NOS3 구간 집계·대조 지점 B와 잇는다
let CTX = null;
export function setWikiCtx(ctx) {
  CTX = ctx;
}

// ------------------------------------------------------------------ Markdown → DOM
const RE_FENCE = /^\s*```\s*([\w+-]*)\s*$/;
const RE_HEAD = /^(#{1,6})\s+(.*?)\s*#*\s*$/;
const RE_HR = /^\s*(?:-{3,}|\*{3,}|_{3,})\s*$/;
const RE_QUOTE = /^\s*>/;
const RE_ITEM = /^(\s*)([-*+]|\d+[.)])\s+(.*)$/;
const RE_ANCHOR_LINE = /^\s*<a\s+(?:id|name)="([^"]+)"\s*>\s*<\/a>\s*$/;
const RE_TABLE_SEP = /^\s*\|?\s*:?-+:?\s*(\|\s*:?-+:?\s*)*\|?\s*$/;

const indentOf = (line) => line.match(/^\s*/)[0].replace(/\t/g, "    ").length;
const isTableStart = (lines, i) => lines[i].includes("|") && i + 1 < lines.length
  && lines[i + 1].includes("-") && RE_TABLE_SEP.test(lines[i + 1]);

function startsBlock(lines, i) {
  const l = lines[i];
  return RE_FENCE.test(l) || RE_HEAD.test(l) || RE_HR.test(l) || RE_QUOTE.test(l) || RE_ITEM.test(l)
    || RE_ANCHOR_LINE.test(l) || isTableStart(lines, i);
}

export function slugify(text) {
  return text.toLowerCase().replace(/[^\p{L}\p{N} _-]/gu, "").replace(/ /g, "-");
}

function headingId(text, ctx) {
  const base = slugify(text);
  const n = ctx.slugs.get(base);
  ctx.slugs.set(base, n === undefined ? 0 : n + 1);
  return `wiki-${n === undefined ? base : `${base}-${n + 1}`}`;
}

export function renderMarkdown(md, ctx = {}) {
  const c = { pages: new Set(), go: () => {}, scrollTo: () => {}, ...ctx, slugs: new Map() };
  return blocks(md.replace(/\r\n?/g, "\n").split("\n"), c);
}

function blocks(lines, ctx) {
  const out = [];
  let i = 0;
  while (i < lines.length) {
    const line = lines[i];
    if (!line.trim()) { i++; continue; }
    let m;
    if ((m = RE_FENCE.exec(line))) {
      const body = [];
      i++;
      while (i < lines.length && !/^\s*```\s*$/.test(lines[i])) body.push(lines[i++]);
      i++;   // 닫는 울타리
      const text = body.join("\n");
      out.push(el("div", { class: "wiki-code" },
        copyButton(text),
        el("pre", {}, el("code", m[1] ? { class: `lang-${m[1]}` } : {}, text))));
      continue;
    }
    if ((m = RE_ANCHOR_LINE.exec(line))) {
      out.push(el("a", { class: "wiki-anchor", id: `wiki-${m[1]}` }));
      i++;
      continue;
    }
    if ((m = RE_HEAD.exec(line))) {
      const level = Math.min(m[1].length, 4);
      const h = el(`h${level}`, { class: "wiki-h" }, ...inline(m[2], ctx));
      h.id = headingId(h.textContent, ctx);
      out.push(h);
      i++;
      continue;
    }
    if (RE_HR.test(line)) {
      out.push(el("hr", { class: "wiki-hr" }));
      i++;
      continue;
    }
    if (RE_QUOTE.test(line)) {
      const body = [];
      while (i < lines.length && RE_QUOTE.test(lines[i])) body.push(lines[i++].replace(/^\s*> ?/, ""));
      out.push(el("blockquote", { class: "wiki-quote" }, ...blocks(body, ctx)));
      continue;
    }
    if (isTableStart(lines, i)) {
      i = table(lines, i, ctx, out);
      continue;
    }
    if (RE_ITEM.test(line)) {
      i = list(lines, i, ctx, out);
      continue;
    }
    const para = [line.trim()];
    i++;
    while (i < lines.length && lines[i].trim() && !startsBlock(lines, i)) para.push(lines[i++].trim());
    out.push(el("p", {}, ...inline(para.join(" "), ctx)));
  }
  return out;
}

function list(lines, i, ctx, out) {
  const first = RE_ITEM.exec(lines[i]);
  const base = indentOf(lines[i]);
  const ordered = /\d/.test(first[2]);
  const box = ordered ? el("ol", { class: "wiki-list", start: String(parseInt(first[2], 10)) }) : el("ul", { class: "wiki-list" });
  while (i < lines.length) {
    const m = RE_ITEM.exec(lines[i]);
    if (!m || indentOf(lines[i]) !== base || /\d/.test(m[2]) !== ordered) break;
    const contentIndent = base + m[2].length + 1;
    const body = [m[3]];
    i++;
    while (i < lines.length) {
      const l = lines[i];
      if (!l.trim()) {   // 빈 줄 뒤가 들여 쓴 줄이면 같은 항목, 아니면 항목 끝
        if (i + 1 < lines.length && lines[i + 1].trim() && indentOf(lines[i + 1]) > base) { body.push(""); i++; continue; }
        break;
      }
      const ind = indentOf(l);
      if (ind > base) { body.push(l.replace(new RegExp(`^ {0,${contentIndent}}`), "")); i++; continue; }
      if (startsBlock(lines, i) || !body[body.length - 1].trim()) break;
      body.push(l.trim());   // 게으른 이어 쓰기
      i++;
    }
    const kids = blocks(body, ctx);
    const li = el("li");
    if (kids[0] && kids[0].tagName === "P") li.append(...kids.shift().childNodes);   // 촘촘한 목록: 문단 겉옷을 벗긴다
    li.append(...kids);
    box.append(li);
    // 같은 목록의 다음 항목 앞 빈 줄은 건너뛴다
    let j = i;
    while (j < lines.length && !lines[j].trim()) j++;
    if (j > i && j < lines.length && RE_ITEM.test(lines[j]) && indentOf(lines[j]) === base) i = j;
  }
  out.push(box);
  return i;
}

function splitRow(line) {
  let s = line.trim();
  if (s.startsWith("|")) s = s.slice(1);
  if (s.endsWith("|") && !s.endsWith("\\|")) s = s.slice(0, -1);
  const cells = [];
  let cur = "";
  for (let k = 0; k < s.length; k++) {
    if (s[k] === "\\" && s[k + 1] === "|") { cur += "|"; k++; continue; }
    if (s[k] === "|") { cells.push(cur.trim()); cur = ""; continue; }
    cur += s[k];
  }
  cells.push(cur.trim());
  return cells;
}

function table(lines, i, ctx, out) {
  const head = splitRow(lines[i]);
  const align = splitRow(lines[i + 1]).map((c) => (c.endsWith(":") ? (c.startsWith(":") ? "center" : "right") : ""));
  const cell = (tag, text, k) => el(tag, align[k] ? { style: `text-align:${align[k]}` } : {}, ...inline(text, ctx));
  const rows = [];
  i += 2;
  while (i < lines.length && lines[i].trim() && lines[i].includes("|")) {
    const cells = splitRow(lines[i++]);
    rows.push(el("tr", {}, ...head.map((_, k) => cell("td", cells[k] || "", k))));
  }
  out.push(el("div", { class: "wiki-table" },
    el("table", {}, el("thead", {}, el("tr", {}, ...head.map((h, k) => cell("th", h, k)))), el("tbody", {}, ...rows))));
  return i;
}

// 닫는 표시를 찾는다(코드 조각 안의 것은 건너뛴다)
function findClose(s, from, delim) {
  for (let k = from; k < s.length; k++) {
    if (s[k] === "\\") { k++; continue; }
    if (s[k] === "`") {
      const run = s.slice(k).match(/^`+/)[0];
      const end = s.indexOf(run, k + run.length);
      if (end > 0) { k = end + run.length - 1; continue; }
    }
    if (s.startsWith(delim, k) && s[k - 1] !== " " && !(delim === "*" && (s[k + 1] === "*" || s[k - 1] === "*"))) return k;
  }
  return -1;
}

const RE_LINK = /^\[((?:[^[\]]|\[[^\]]*\])*)\]\(\s*([^)\s]+)(?:\s+"[^"]*")?\s*\)/;
const RE_AUTOLINK = /^<(https?:\/\/[^\s<>]+)>/;
const RE_FLOW_FILE = /^attack-flow\/([A-Za-z0-9._-]+\.(?:afb|png|json))$/;   // 흐름 폴더의 파일(서버의 /api/attack-flow/{name})
const RE_BR = /^<br\s*\/?>/i;
const RE_ANCHOR = /^<a\s+(?:id|name)="([^"]+)"\s*>\s*<\/a>/;

function inline(s, ctx) {
  const out = [];
  let text = "";
  const flush = () => { if (text) { out.push(document.createTextNode(text)); text = ""; } };
  let k = 0;
  while (k < s.length) {
    const ch = s[k], rest = s.slice(k);
    let m;
    if (ch === "\\" && k + 1 < s.length && /[!-/:-@[-`{-~]/.test(s[k + 1])) { text += s[k + 1]; k += 2; continue; }
    if (ch === "`") {
      const run = rest.match(/^`+/)[0];
      const end = s.indexOf(run, k + run.length);
      if (end > 0) {
        flush();
        out.push(el("code", {}, s.slice(k + run.length, end).replace(/^ (.*) $/, "$1")));
        k = end + run.length;
        continue;
      }
      text += run;
      k += run.length;
      continue;
    }
    if (ch === "<") {
      if ((m = RE_BR.exec(rest))) { flush(); out.push(el("br")); k += m[0].length; continue; }
      if ((m = RE_ANCHOR.exec(rest))) { flush(); out.push(el("a", { class: "wiki-anchor", id: `wiki-${m[1]}` })); k += m[0].length; continue; }
      if ((m = RE_AUTOLINK.exec(rest))) { flush(); out.push(link(m[1], [document.createTextNode(m[1])], ctx)); k += m[0].length; continue; }
    }
    if (ch === "!" && s[k + 1] === "[" && (m = RE_LINK.exec(rest.slice(1)))) {   // 그림: 흐름 폴더의 그림만 싣고, 그 밖에는 대체 글을 쓴다
      flush();
      const file = RE_FLOW_FILE.exec(m[2]);
      out.push(file && file[1].endsWith(".png")
        ? el("img", { class: "wiki-img", src: withToken(`/api/attack-flow/${file[1]}`), alt: m[1], loading: "lazy" })
        : el("span", { class: "wiki-ref", title: `Repository file: ${repoPath(m[2])}` }, m[1]));
      k += 1 + m[0].length;
      continue;
    }
    if (ch === "[" && (m = RE_LINK.exec(rest))) {
      flush();
      out.push(link(m[2], inline(m[1], ctx), ctx));
      k += m[0].length;
      continue;
    }
    if (ch === "*" && s[k + 1] === "*" && s[k + 2] && s[k + 2] !== " ") {
      const end = findClose(s, k + 3, "**");
      if (end > 0) {
        flush();
        out.push(el("strong", {}, ...inline(s.slice(k + 2, end), ctx)));
        k = end + 2;
        continue;
      }
    }
    if (ch === "*" && s[k + 1] && s[k + 1] !== " " && s[k + 1] !== "*") {
      const end = findClose(s, k + 2, "*");
      if (end > 0) {
        flush();
        out.push(el("em", {}, ...inline(s.slice(k + 1, end), ctx)));
        k = end + 1;
        continue;
      }
    }
    text += ch;
    k++;
  }
  flush();
  return out;
}

// docs/wiki 기준 상대 경로를 저장소 경로로 푼다
function repoPath(href) {
  const parts = ["docs", "wiki"];
  for (const p of href.split("#")[0].split("/")) {
    if (p === "..") parts.pop();
    else if (p && p !== ".") parts.push(p);
  }
  return parts.join("/");
}

function link(href, kids, ctx) {
  let m;
  if (/^https?:\/\//i.test(href)) return el("a", { href, target: "_blank", rel: "noopener noreferrer" }, ...kids);
  if (href.startsWith("#")) {
    const a = el("a", { href }, ...kids);
    a.onclick = (e) => { e.preventDefault(); ctx.scrollTo(href.slice(1)); };
    return a;
  }
  if ((m = /^([A-Za-z0-9._-]+)\.md(?:#(.*))?$/.exec(href)) && ctx.pages.has(m[1])) {
    const a = el("a", { href: `#${m[1]}`, "data-wiki-page": m[1] }, ...kids);
    a.onclick = (e) => { e.preventDefault(); ctx.go(m[1], m[2] || ""); };
    return a;
  }
  if ((m = RE_FLOW_FILE.exec(href))) {   // 빌더 파일·STIX 묶음은 내려받고, 그림은 새 창에 연다
    return el("a", { href: withToken(`/api/attack-flow/${m[1]}`), ...(m[1].endsWith(".png") ? { target: "_blank", rel: "noopener noreferrer" } : { download: m[1] }) }, ...kids);
  }
  return el("span", { class: "wiki-ref", title: `Repository file: ${repoPath(href)}` }, ...kids);
}

// ------------------------------------------------------------------ 관측 칸
// 운용 경로 시나리오 문서가 가리키는 값을 이 실행에서 관측한 대로 놓는다: 항목 · 상태 · 문장 · 값의 출처.
// 문서의 풀이는 그대로 두고, 그 위에 지금 값을 놓는다. 콘솔은 명령을 송신하지 않는다([설정 읽기]는 장비 설정을 읽기만 한다)
const FRESH_S = 5;            // 마지막 프레임이 이보다 최근이면(시뮬레이션 초) 송수신 중으로 본다
const ANTENNA_FRESH_S = 10;   // ACU 응답이 이보다 오래되면 지향 상태를 말하지 않는다(위성 탭 하늘 지도와 같은 기준)
const p2 = (n) => String(n).padStart(2, "0");

function ago(sec) {   // 지난 시간(시뮬레이션 초) → "12 s", "3 min", "1.5 h"
  const s = Math.max(0, sec);
  if (s < 120) return `${Math.round(s)} s`;
  if (s < 7200) return `${Math.round(s / 60)} min`;
  return `${(s / 3600).toFixed(1)} h`;
}

function wallClock(unix) {
  if (typeof unix !== "number" || !Number.isFinite(unix)) return "";
  const d = new Date(unix * 1000);
  return `${p2(d.getHours())}:${p2(d.getMinutes())}:${p2(d.getSeconds())}`;
}

const bare = (s) => s.replace(/\.$/, "");   // 서버 문장의 끝 마침표를 떼어 이어 쓴다

// 원천이 없으면 항목마다 같은 말을 되풀이하지 않고 한 줄만 둔다(같은 객체는 한 번만 그린다)
const NO_SPACE = { label: "Space segment", chip: "Not checked", tone: "SKIP", text: "This run has no space segment.", views: [] };
const NO_LINK = { label: "NOS3 link", chip: "Not checked", tone: "SKIP", text: "This run has no observations of the NOS3 link stages.", views: [] };

const passNow = (c) => (c.sp ? c.sp.passes.find((p) => p.aos <= c.dt && c.dt < p.los) || null : null);

// 구간의 마지막 프레임 뒤 지난 시뮬레이션 초. 구간 집계의 시각은 NOS3 패킷이 올 때만 가므로 콘솔의 시뮬레이션 시각으로 다시 잰다
function hopAge(c, hop) {
  if (!hop || hop.age === null || hop.age === undefined) return null;
  return Math.max(hop.age, c.simT - (c.n.now - hop.age));
}

const OBS = {
  pass(c) {
    const row = { label: "Contact", views: ["ground"] };
    if (!c.sp) return NO_SPACE;
    const cur = passNow(c), next = c.sp.passes.find((p) => p.aos > c.dt);
    if (cur) return { ...row, chip: "In contact", tone: "PASS", text: `Ends at ${CTX.clock(cur.los)}. The maximum elevation is ${cur.max_el}°.` };
    const idle = (text) => ({ ...row, chip: "Outside pass", tone: "IDLE", text });
    if (next) return idle(`The next pass starts at ${CTX.clock(next.aos)}.`);
    if (c.sp.next_far) return idle(`The next pass starts at ${CTX.dayClock(c.sp.next_far.aos)}.`);
    return idle("No pass within 36 hours.");
  },

  antenna(c) {
    const row = { label: "Antenna pointing", views: ["ground"] };
    if (!c.sp) return NO_SPACE;
    const unknown = (text) => ({ ...row, chip: "Not checked", tone: "SKIP", text });
    const a = c.sp.antenna, beam = c.sp.beam_half_deg;
    if (!c.simOn) return unknown("Antenna pointing is observed only while the simulation runs.");
    if (!a || a.age > ANTENNA_FRESH_S) return unknown("No recent response from the antenna control unit (ACU) was observed.");
    if (a.state === "STOW") return { ...row, chip: "Standby", tone: "IDLE", text: "The antenna is waiting for the next pass." };
    if (a.err === null) return unknown("The pointing error could not be checked (no simulator response).");
    return a.err > beam
      ? { ...row, chip: "Out of beam", tone: "FAIL", text: `The pointing error ${a.err.toFixed(1)}° is above the ${beam}° beam half-width. The satellite is outside the beam, so there is no contact.` }
      : { ...row, chip: "In beam", tone: "PASS", text: `The pointing error ${a.err.toFixed(1)}° is within the beam.` };
  },

  settings(c) {
    const row = { label: "Operational configuration (B)", views: ["ground"] };
    const j = c.j, box = j && j.mismatch && j.mismatch.ot;
    const busy = CTX.reading();
    const action = j && j.can_read_settings === true
      ? el("button", { class: "pf-send wo-read", ...(busy ? { disabled: "" } : {}), onclick: () => { CTX.readSettings(); refreshWikiObs(); } },
        busy ? "Reading…" : "Read settings") : null;
    const note = CTX.readNote();
    const done = (r) => ({ ...row, ...r, action, note });
    if (!box) return done({ chip: "Not checked", tone: "SKIP", text: "The verdict state was not received." });
    const r = (box.rows || [])[0] || null;
    const at = r && wallClock(r.read_at) ? ` Read at ${wallClock(r.read_at)}.` : "";
    const name = (r && r.name) || "Setting";
    if (r && box.label === "일치") return done({ chip: "Match", tone: "PASS", text: `${name}: the value read matches the approved mission profile.${at}` });
    if (r && box.label === "불일치") {
      return done({ chip: "Mismatch", tone: "FAIL", text: `${name}: the value read (${r.seen_text || r.seen}) differs from the approved baseline (${r.ref_text || r.ref}).${at}` });
    }
    const seen = r && r.seen !== null && r.seen !== undefined ? ` Value read: '${r.seen_text || r.seen}'.` : "";
    return done({ chip: "Not checked", tone: "SKIP", text: `${bare(box.note || "The pre-pass configuration has not been read yet")}.${seen}${at}` });
  },

  command(c) {
    const row = { label: "In-band command", views: ["ground", "sim"] };
    if (!c.n) return NO_LINK;
    const cmd = (c.n.commands || []).find((x) => x.via === "operator");
    if (!cmd) return { ...row, chip: "No record", tone: "IDLE", text: "No in-band command has been sent in this run yet." };
    const what = `The command sent ${ago(c.simT - cmd.t)} ago (${cmd.name})`;
    return cmd.delivered
      ? { ...row, chip: "Delivered", tone: "PASS", text: `${what} was delivered to the satellite. The delay to the satellite was ${cmd.latency_ms} ms.` }
      : { ...row, chip: "Not delivered", tone: "FAIL", text: `${what} was not delivered to the satellite.` };
  },

  sat_tx(c) {
    const row = { label: "Satellite transmission", views: ["sim"] };
    if (!c.n) return NO_LINK;
    const age = hopAge(c, c.n.down[0]);
    if (age === null) return { ...row, chip: "Not sending", tone: "IDLE", text: "The satellite has not sent any TM frame in this run yet." };
    return age <= FRESH_S
      ? { ...row, chip: "Sending", tone: "PASS", text: "The satellite is sending TM frames." }
      : { ...row, chip: "Not sending", tone: "IDLE", text: `The satellite last sent a TM frame ${ago(age)} ago.` };
  },

  downlink(c) {
    const row = { label: "Ground station reception", views: ["ground"] };
    if (!c.n) return NO_LINK;
    const age = hopAge(c, c.n.down[c.n.down.length - 2]);
    const live = !!passNow(c);   // 교신 중의 미수신만 강조한다. 교신 구간 밖에서는 수신이 없는 것이 정상이다
    const none = (text) => ({ ...row, chip: "Not receiving", tone: live ? "FAIL" : "IDLE", text: live ? `In contact, but ${text[0].toLowerCase()}${text.slice(1)}` : text });
    if (age === null) return none("The ground station has not received any TM frame in this run yet.");
    return age <= FRESH_S
      ? { ...row, chip: "Receiving", tone: "PASS", text: "The ground station is receiving TM frames." }
      : none(`The ground station last received a TM frame ${ago(age)} ago.`);
  },

  unplanned(c) {
    const row = { label: "Command schedule comparison", views: ["ground"] };
    const j = c.j;
    if (!j || !j.test || (j.source !== "live" && j.source !== "bundle")) {
      return { ...row, chip: "Not compared", tone: "SKIP", text: "This run has no judgment test record, so commands were not compared with the command schedule." };
    }
    const un = (j.classes && j.classes.unplanned) || [];
    if (!un.length) return { ...row, chip: "None", tone: "IDLE", text: `No command outside the command schedule was identified in the pass of judgment test ${j.test}.` };
    const names = [...new Set(un.map((x) => x.name).filter(Boolean))].slice(0, 3).join(", ");
    return { ...row, chip: "Identified", tone: "FAIL", text: `Commands outside the command schedule of judgment test ${j.test} identified: ${un.length}${names ? ` (${names})` : ""}. They are excluded from the verdict.` };
  },

  capture(c) {
    const row = { label: "Observation point capture", views: ["ground"] };
    if (!c.n) return NO_LINK;
    const up = c.n.up, down = c.n.down;
    const op = up[0], tc = up.length > 2 ? up[up.length - 2] : null, tm = down.length > 1 ? down[down.length - 2] : null;
    const parts = [];
    if (op && op.count) parts.push(`${fmtCount(op.count)} operator commands at ${CTX.siteLabel(op.site)}`);
    const frames = [tc && tc.count ? `${fmtCount(tc.count)} TC frames` : "", tm && tm.count ? `${fmtCount(tm.count)} TM frames` : ""].filter(Boolean);
    if (frames.length) parts.push(`${frames.join(" and ")} at ${CTX.siteLabel((tc && tc.count ? tc : tm).site)}`);
    if (!parts.length) return { ...row, chip: "No record", tone: "IDLE", text: "The observation points have not captured any commands or frames in this run yet." };
    return { ...row, chip: "Captured", tone: "", text: `Captured ${parts.join(", ")}.` };
  },
};

function obsRow(r) {
  return el("li", { class: "wo-row" },
    el("span", { class: "wo-label" }, r.label),
    el("span", { class: `pf-chip ${r.tone}`.trim() }, r.chip),
    el("p", { class: "wo-text" }, r.text, r.note ? el("span", { class: "wo-warn" }, ` ${r.note}`) : ""),
    el("span", { class: "wo-meta" }, ...r.views.map(viewBadge), r.action || ""));
}

function opsCard(ops) {
  const sp = CTX.space();
  const c = { sp: sp.sp, dt: sp.dt, n: CTX.nos3(), j: CTX.judge(), simOn: CTX.simOn(), simT: CTX.simT() };
  if (c.n) c.simT = Math.max(c.simT, c.n.now || 0);
  const rows = ops.rows.map((k) => (OBS[k] ? OBS[k](c) : null)).filter((r, i, all) => r && all.indexOf(r) === i);
  return el("section", { class: "wiki-obs", "aria-label": "Observations in this run" },
    el("h3", {}, "Observations in this run", c.simOn ? "" : el("small", {}, "The simulation is not running. These are the last observed values")),
    el("ul", { class: "wo-rows" }, ...rows.map(obsRow)));
}

function obsCard(name) {
  if (!CTX) return null;
  const ops = CTX.ops(name);
  if (ops) return opsCard(ops);
  const m = CTX.measured(name);   // 비행 소프트웨어 시나리오: 망 트윈의 관측이 없고 측정값만 있다
  if (m) {
    return el("section", { class: "wiki-obs", "aria-label": "Measured results" },
      el("h3", {}, "Measured results", el("small", {}, m.dimension || "")),
      el("p", { class: "wo-impact" }, m.impact),
      m.conditions ? impactMeter(m) : "",
      el("p", { class: "wo-note" }, "This scenario is the record of a partial integration test run apart from the network twin. This run has no observation record"));
  }
  return null;
}

let pathShown = false;   // 그래프에 이 문서의 경로를 고정했는가

// 관측 칸을 둘 자리: 시나리오별 영향 문서에서 시나리오 문서를 가리키는 제목
function obsSlots() {
  if (W.current !== IMPACT_PAGE) return [];
  return [...body().querySelectorAll(".wiki-doc > h3.wiki-h")]
    .map((h) => ({ h, a: h.querySelector("a[data-wiki-page]") }))
    .filter((s) => s.a).map((s) => ({ h: s.h, name: s.a.dataset.wikiPage }));
}

function drawObs() {
  for (const { h, name } of obsSlots()) {
    const next = h.nextElementSibling;
    const old = next && next.classList.contains("wiki-obs") ? next : null;
    const card = obsCard(name);
    if (card) card.dataset.obs = name;
    if (old && card && old.isEqualNode(card)) continue;   // 값이 그대로면 두어 선택한 글자와 초점을 지킨다
    if (old && card) old.replaceWith(card);
    else if (old) old.remove();
    else if (card) h.after(card);
  }
}

// app.js가 교신 구간·NOS3 구간 집계·판정 값이 바뀔 때 부른다. 시나리오별 영향 문서가 열려 있을 때만 다시 그린다
export function refreshWikiObs() {
  if (W.current !== IMPACT_PAGE) return;
  const at = document.activeElement && document.activeElement.closest(".wiki-obs");
  const name = at ? at.dataset.obs : "";
  drawObs();
  if (name) {   // 다시 그려도 [설정 읽기]의 초점을 잃지 않는다
    const b = body().querySelector(`.wiki-obs[data-obs="${name}"] .wo-read:not([disabled])`);
    if (b) b.focus({ preventScroll: true });
  }
}

// 시나리오 탭 등에서 한 시나리오의 영향 평가 자리로 바로 간다
export async function openImpact(name) {
  try { await loadPages(); } catch (_) { /* 목록을 못 받으면 openWiki가 알린다 */ }
  const p = (W.pages || []).find((x) => x.name === name);
  return openWiki(IMPACT_PAGE, p ? slugify(p.title) : "");
}

// 운용 경로 시나리오 문서를 열면 그 시나리오의 경로를 그래프에 표시하고, 다른 문서로 가면 지운다
function pinScenarioPath(name) {
  if (!CTX) return;
  if (pathShown) CTX.unpin();
  const ops = CTX.ops(name);
  pathShown = !!(ops && ops.path);
  if (pathShown) CTX.pin(ops.path[0], ops.path[1]);
}

export function leaveWiki() {
  document.body.classList.remove("reading");
  if (CTX && pathShown) CTX.unpin();
  pathShown = false;
}

// ------------------------------------------------------------------ 탭
const body = () => $("#wiki-body");
const note = (text) => body().replaceChildren(el("p", { class: "wiki-note muted" }, text));

function loadPages() {
  if (W.pages) return Promise.resolve(W.pages);
  if (!W.loading) {
    W.loading = api("/api/wiki")
      .then((r) => {
        if (!Array.isArray(r.pages)) throw new Error("bad");
        W.pages = r.pages.map((p) => ({ ...p, group: tr(p.group) }));   // 묶음 이름(서버 안내·기타, 시나리오 문서 경로 줄의 전술)을 영문으로
        W.nav = Array.isArray(r.nav) ? r.nav : [];
        W.tactics = Array.isArray(r.tactics) ? r.tactics.map(tr) : [];
        fillSelect();
        fillNav();
        return W.pages;
      })
      .finally(() => { W.loading = null; });
  }
  return W.loading;
}

// 문서 목록 [{name, title, group, point}]. 받지 못하면 빈 목록이다(셸 탭 자리 화면이 시나리오 제목과 대조 지점을 읽는다)
export const wikiPages = () => loadPages().catch(() => []);
// 색인(공격 시나리오) 표의 전술 이름을 차례대로. 목록을 받기 전에는 빈 배열이다
export const wikiTactics = () => W.tactics || [];

function fillSelect() {
  const groups = new Map();
  for (const p of W.pages) {
    if (!groups.has(p.group)) groups.set(p.group, el("optgroup", { label: p.group }));
    groups.get(p.group).append(el("option", { value: p.name }, p.title));
  }
  $("#wiki-page").replaceChildren(...groups.values());
}

// 문서 목록(왼쪽 칸): 서버가 _Sidebar.md에서 읽은 나무. 없으면 묶음별 목록으로 대신한다
function navTree() {
  if (W.nav.length) return W.nav;
  const groups = new Map();
  for (const p of W.pages) {
    if (!groups.has(p.group)) groups.set(p.group, { title: p.group, name: "", children: [] });
    groups.get(p.group).children.push({ title: p.title, name: p.name, children: [] });
  }
  return [...groups.values()];
}

// 목록의 항목 하나. 묶음 이름(링크 없음), 문서, 문서 안의 절(anchor) 세 가지다.
// 절만 모인 하위 목록(wn-secs)은 그 문서를 읽고 있을 때만 편다(syncBar가 wn-open을 붙인다)
function navNode(n) {
  const kids = n.children || [];
  let label;
  if (!n.name) label = el("span", { class: "wn-group" }, tr(n.title));
  else if (n.anchor) label = el("a", { href: `#${n.name}`, class: "wn-sec", onclick: (e) => { e.preventDefault(); go(n.name, n.anchor); } }, n.title);
  else label = el("a", { href: `#${n.name}`, "data-nav-page": n.name, onclick: (e) => { e.preventDefault(); go(n.name, ""); } }, n.title);
  const secs = kids.length > 0 && kids.every((k) => k.anchor);
  return el("li", {}, label, kids.length ? el("ul", secs ? { class: "wn-secs" } : {}, ...kids.map(navNode)) : "");
}

function fillNav() {
  $("#wiki-nav").replaceChildren(el("ul", { class: "wn-root" }, ...navTree().map(navNode)));
}

// 이 문서의 절(오른쪽 칸): 둘째·셋째 수준 제목. 누르면 그 절로 간다
function fillToc() {
  const heads = [...body().querySelectorAll(".wiki-doc h2.wiki-h, .wiki-doc h3.wiki-h")].filter((h) => !h.closest(".wiki-obs"));
  const box = $("#wiki-toc");
  if (heads.length < 2) { box.replaceChildren(); return; }
  box.replaceChildren(el("p", { class: "wt-title" }, "Sections of this page"),
    el("ul", {}, ...heads.map((h) => el("li", h.tagName === "H3" ? { class: "wt-sub" } : {},
      el("a", { href: `#${h.id}`, onclick: (e) => { e.preventDefault(); scrollToAnchor(h.id.replace(/^wiki-/, "")); } }, h.textContent)))));
}

// 풀이는 접어 둔다. 설명과 자원만으로 먼저 수행해 보고 펴서 대조한다(DVD 위키의 Solution Guide와 같은 방식)
function foldSolution(doc) {
  const h = [...doc.querySelectorAll(":scope > h2.wiki-h")].find((x) => ["풀이", "Walkthrough"].includes(x.textContent.trim()));
  if (!h) return;
  const parts = [];
  for (let n = h.nextElementSibling; n && n.tagName !== "H2" && n.tagName !== "HR"; n = n.nextElementSibling) parts.push(n);
  if (!parts.length) return;
  const steps = parts.filter((n) => n.tagName === "H3").length;
  const box = el("details", { class: "wiki-fold" }, el("summary", {}, steps ? `Walkthrough (${steps} steps)` : "Walkthrough"));
  h.after(box);
  box.append(...parts);
}

// 전술 색인: 이 실행 환경에서 수행하는 운용 경로 시나리오에 표시를 단다(나머지는 비행 소프트웨어 측정 기록)
function markMatrix(table) {
  table.classList.add("wiki-matrix");
  if (!CTX) return;
  let any = false;
  for (const a of table.querySelectorAll("td a[data-wiki-page]")) {
    if (!CTX.ops(a.dataset.wikiPage)) continue;
    a.classList.add("wm-ops");
    a.title = "Operations path scenario carried out in this run environment";
    any = true;
  }
  if (any) {
    table.after(el("p", { class: "wiki-legend" }, el("span", { class: "wm-key" }),
      "Operations path scenario carried out in this run environment. Scenarios without the mark are flight software measured records."));
  }
}

// 넓게 읽기: 위키 탭이 열려 있는 동안 네트워크 그래프를 접는다. 고른 것은 기억한다
const wide = () => loadPref(PREF_WIDE) !== "0";

function applyWide() {
  const on = wide();
  document.body.classList.toggle("reading", on && $("#tab-wiki").classList.contains("active"));
  const b = $("#wiki-wide");
  b.textContent = on ? "With graph" : "Wide view";
  b.title = on ? "Shows the network graph again and puts the page in the side panel. The path of a scenario page is shown in the graph"
    : "Hides the network graph and shows the page at full width";
  b.setAttribute("aria-pressed", String(on));
}

function scrollToAnchor(anchor) {
  const box = body();
  if (!anchor) { box.scrollTop = 0; return; }
  let id = anchor;
  try { id = decodeURIComponent(anchor); } catch (_) { /* 그대로 쓴다 */ }
  const target = document.getElementById(`wiki-${id}`) || document.getElementById(`wiki-${id.toLowerCase()}`);
  if (!target || !box.contains(target)) { box.scrollTop = 0; return; }
  const fold = target.closest("details");
  if (fold) fold.open = true;
  box.scrollTop += target.getBoundingClientRect().top - box.getBoundingClientRect().top - 8;
}

function syncBar() {
  $("#wiki-back").disabled = !W.history.length;
  const sel = $("#wiki-page");
  if (W.pages && W.pages.some((p) => p.name === W.current)) sel.value = W.current;
  for (const a of document.querySelectorAll("#wiki-nav [data-nav-page]")) {
    const here = a.dataset.navPage === W.current;
    a.parentElement.classList.toggle("wn-open", here);   // 이 문서의 절 하위 항목을 편다
    if (here) {
      a.setAttribute("aria-current", "page");
      a.scrollIntoView({ block: "nearest" });
    } else a.removeAttribute("aria-current");
  }
}

// 운용 경로 시나리오의 '자원' 절에 있는 수행 위치 줄에 그 자리(셸 탭)로 가는 단추를 붙인다
function linkSeat(doc, name) {
  const ops = CTX && CTX.ops(name);
  if (!ops || !ops.seat || !CTX.openSeat) return;
  const li = [...doc.querySelectorAll("li")].find((x) => x.textContent.trim().startsWith("수행 위치:"));
  if (li) li.append(" ", el("button", { class: "small wiki-seat", type: "button", onclick: () => CTX.openSeat(ops.seat) }, "Open this seat"));
}

async function show(name, anchor, scroll) {
  const seq = ++W.seq;
  W.current = name;
  syncBar();
  let page = W.cache.get(name);
  if (!page) {
    note("Loading…");
    try {
      const r = await api(`/api/wiki/${encodeURIComponent(name)}`);
      if (typeof r.markdown !== "string") {
        if (seq === W.seq) note(r.error ? "No such page." : "Could not load the page.");
        return;
      }
      page = r;
      W.cache.set(name, page);
    } catch (_) {
      if (seq === W.seq) note("Could not load the page.");
      return;
    }
  }
  if (seq !== W.seq) return;   // 기다리는 사이 다른 문서를 골랐다
  savePref(PREF, name);
  const names = new Set(W.pages.map((p) => p.name));
  body().replaceChildren(el("article", { class: "wiki-doc" },
    ...renderMarkdown(page.markdown, { pages: names, go, scrollTo: scrollToAnchor })));
  const doc = body().firstElementChild;
  doc.dataset.page = name;
  // 경로 줄(위키 > 공격 시나리오 > 전술 > 제목)과 전술 색인 표는 모양을 따로 준다
  const crumb = [...doc.children].slice(0, 4).find((c) => c.tagName === "P" && c.firstElementChild
    && c.firstElementChild.dataset.wikiPage === DEFAULT_PAGE && c.textContent.includes(">"));
  if (crumb) crumb.classList.add("wiki-crumb");
  const first = doc.querySelector(":scope > .wiki-table");
  if (name === INDEX_PAGE && first) markMatrix(first);
  linkSeat(doc, name);
  foldSolution(doc);
  fillToc();
  drawObs();
  pinScenarioPath(name);
  if (scroll !== undefined && !anchor) body().scrollTop = scroll;
  else scrollToAnchor(anchor);
}

function go(name, anchor) {
  if (name === W.current && W.cache.has(name)) { scrollToAnchor(anchor); return; }
  if (W.current) W.history.push({ name: W.current, scroll: body().scrollTop });
  show(name, anchor);
}

function back() {
  const prev = W.history.pop();
  if (prev) show(prev.name, "", prev.scroll);
  else syncBar();
}

export function initWiki() {
  if (W.wired) return;
  W.wired = true;
  $("#wiki-back").onclick = back;
  $("#wiki-page").onchange = (e) => go(e.target.value, "");
  $("#wiki-wide").onclick = () => { savePref(PREF_WIDE, wide() ? "0" : "1"); applyWide(); };
}

export async function openWiki(page, anchor) {
  applyWide();
  try {
    await loadPages();
  } catch (_) {
    note("Could not load the page.");
    return;
  }
  if (!W.pages.length) { note("No wiki pages (docs/wiki)."); return; }
  if (!page && W.current) {   // 탭을 다시 열었을 뿐: 읽던 자리를 그대로 둔다
    if (anchor) scrollToAnchor(anchor);
    drawObs();
    pinScenarioPath(W.current);
    return;
  }
  const has = (n) => n && W.pages.some((p) => p.name === n);
  const saved = loadPref(PREF);
  const name = page || (has(saved) ? saved : has(DEFAULT_PAGE) ? DEFAULT_PAGE : W.pages[0].name);
  if (W.current) go(name, anchor || "");
  else show(name, anchor || "");
}
