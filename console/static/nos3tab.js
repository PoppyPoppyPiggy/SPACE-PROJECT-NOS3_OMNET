// [NOS3] 탭: 운용자 명령이 위성까지 가는 사슬과 위성 텔레메트리가 돌아오는 사슬을 traceroute처럼 표시한다.
// 노드(임무관제(MCS) → COSMOS → CryptoLib → 지상국 RF ⟿ 위성 RF → 위성 무선) 사이 구간마다 관측점에서 센 수·초당·앞 구간 대비·손실을 적고,
// 구간을 누르면 속도 추이·최근 패킷·그래프 경로를 연다. 구간 정의(보내는 곳·받는 곳·시점)는 explain.yaml nos3_steps
import { el, svg, fmtCount } from "./dom.js";
import { stepOf, commandPlain, telemetryPlain, viewBadge } from "./explain.js";

const RATIO_OK = 0.99;
const RATIO_WARN = 0.9;
const HISTORY = 60;            // 구간마다 기억하는 집계(3초마다 → 3분)
const GROUP_ORDER = ["전력", "위치", "자세", "통신", "cFE 핵심 서비스", "데이터 관리", "운용", "탑재체", "기타"];
const history = new Map();     // "흐름@관측점" → [{t, count, rate}]
let open = null;               // 펼친 구간 키
let CTX = null;

export function fmtAge(sec) {
  if (sec === null || sec === undefined) return "–";
  if (sec < 2) return "방금";
  if (sec < 120) return `${Math.round(sec)}초 전`;
  if (sec < 7200) return `${Math.round(sec / 60)}분 전`;
  return `${(sec / 3600).toFixed(1)}시간 전`;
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
    el("button", { class: "chain-dot", title: "그래프에서 이 노드 표시", onclick: () => CTX.selectNode(id) }, String(i)),
    el("div", {}, el("b", {}, n.label), el("span", { class: "mono muted" }, ` ${id}${n.ip ? ` · ${n.ip}` : ""}`)));
}

// 구간 한 줄: 흐름·프로토콜 | 시점·관측점 | 누적 · 초당 · 앞 구간 대비 · 손실 · 마지막
function linkRow(h, prev, step) {
  const k = keyOf(h);
  const loss = prev && prev.count > h.count ? prev.count - h.count : 0;
  const cls = h.count ? ratioClass(h.ratio, step.expected_drop) : "empty";
  const row = el("li", { class: `chain-link ${cls}${open === k ? " open" : ""}` },
    el("button", { class: "link-main", "aria-expanded": String(open === k), onclick: () => toggle(k, h, step) },
      el("span", { class: "link-flow", title: `정책 흐름 ${h.flow}` }, step.title),
      el("span", { class: "link-spec muted" }, step.spec || ""),
      el("span", { class: "link-obs" }, viewBadge(step.view), " ", CTX.siteLabel(h.site)),
      el("span", { class: "link-n" }, fmtCount(h.count)),
      el("span", { class: "link-rate" }, `${h.rate.toFixed(1)}/s`),
      el("span", { class: `link-ratio ${cls}`, title: step.expected_drop ? `정상 감소: ${step.expected_drop}` : "" },
        h.ratio === null || h.ratio === undefined ? "–" : pct(h.ratio)),
      el("span", { class: "link-loss" }, loss ? `−${fmtCount(loss)}` : "0"),
      el("span", { class: "link-age muted" }, fmtAge(h.age))));
  if (open === k) row.append(detail(h, prev, step));
  return row;
}

// 우주 구간: 지상국 RF와 위성 RF 사이. 손실은 두 관측점의 차이(시뮬레이터만 안다)
function spaceRow(sent, got, up) {
  const lost = sent && got && sent.count > got.count ? sent.count - got.count : 0;
  const share = sent && sent.count ? got.count / sent.count : null;
  const r = CTX.range ? CTX.range() : null;
  const where = r ? `, 현재 거리 ${fmtCount(r.km)} km${r.visible ? "(교신 가능)" : "(지평선 아래)"}` : "";
  return el("li", { class: `chain-space${r && r.visible ? " live" : ""}` },
    el("span", {}, `⟿ 우주 링크(S밴드)${where}`),
    el("span", { class: "muted" }, viewBadge("sim"), ` 도달 ${pct(share)}, 손실 ${fmtCount(lost)}`,
      up ? " (위성이 지평선 아래였거나 무선 구간에서 손실)" : " (교신 구간 밖이었거나 무선 구간에서 손실)"));
}

function detail(h, prev, step) {
  const recent = CTX.packetsOf(h.flow, h.site).slice(-8).reverse();
  const box = el("div", { class: "link-detail" },
    el("dl", { class: "ld-facts" },
      ...[["구간", `${CTX.label(step.from)} → ${CTX.label(step.to)}`], ["프로토콜", step.spec || "–"],
        ["관측점", `${CTX.siteLabel(h.site)} (${h.site})`], ["누적", `${fmtCount(h.count)}개`],
        ["초당(최근 10초)", `${h.rate.toFixed(2)}개`], ["이전 구간 대비", pct(h.ratio)],
        ["손실", prev ? `${fmtCount(Math.max(0, prev.count - h.count))}개` : "–"], ["최근 관측", fmtAge(h.age)]]
        .flatMap(([k, v]) => [el("dt", {}, k), el("dd", {}, v)])),
    el("div", { class: "ld-spark" }, el("small", { class: "muted" }, "초당 패킷 수(최근 3분)"), spark(history.get(keyOf(h)))),
    el("div", { class: "ld-pkts" },
      el("small", { class: "muted" }, `이 관측점의 최근 패킷 ${recent.length}개(브라우저 보관분)`),
      recent.length
        ? el("ol", {}, ...recent.map((p) => el("li", {},
          el("button", { class: "linkish", onclick: () => CTX.openPacket(p.id) }, `${p.t.toFixed(3)} s`),
          el("span", { class: "mono small" }, p.info))))
        : el("p", { class: "muted small" }, "보관한 패킷이 없다. 시뮬레이션 실행 중에 쌓인다."),
      el("div", { class: "btns" },
        el("button", { class: "small", onclick: () => CTX.showPath(step.from, step.to) }, "그래프에 경로 표시"),
        el("button", { class: "small", onclick: () => CTX.filterPackets(h.flow, h.site, step.title) }, "이 구간 패킷만 보기"))));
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
    // 앞 구간의 받는 곳과 이 구간의 보내는 곳이 다르면 그 사이가 우주 구간이다(지상국 RF ⟿ 위성 RF)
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

// 맨 위 수치 요약
function summary(n) {
  const cmds = n.commands || [];
  const sent = cmds.filter((c) => c.via === "operator").length;
  const reached = cmds.filter((c) => c.delivered);
  const lat = reached.map((c) => c.latency_ms).filter((x) => x !== null && x !== undefined);
  const avg = lat.length ? Math.round(lat.reduce((a, b) => a + b, 0) / lat.length) : null;
  const [satTx, gsRx, cosmos] = n.down;
  const tile = (k, v, sub, cls = "") => el("div", { class: `n3-kpi ${cls}` }, el("b", {}, v), el("span", {}, k), sub ? el("small", {}, sub) : "");
  return [
    tile("명령(최근)", fmtCount(cmds.length), `대역 내 ${sent} · 대역 외 ${cmds.length - sent}`),
    tile("위성 도달", `${reached.length}/${cmds.length}`, avg !== null ? `평균 지연 ${fmtCount(avg)} ms` : "지연 –", reached.length < cmds.length ? "warn" : "ok"),
    tile("위성 송신 텔레메트리", satTx ? fmtCount(satTx.count) : "–", "위성 탑재 관측(시뮬레이터)"),
    tile("지상국 수신", gsRx ? fmtCount(gsRx.count) : "–", gsRx ? `위성 송신 대비 ${pct(gsRx.ratio)}` : ""),
    tile("COSMOS 수신", cosmos ? fmtCount(cosmos.count) : "–", cosmos ? `지상국 수신 대비 ${pct(cosmos.ratio)}` : "", cosmos && cosmos.ratio < RATIO_WARN ? "warn" : ""),
    tile("프레임 손실", fmtCount((n.downlink && n.downlink.frame_gaps) || 0), "교신 중 우주 링크", (n.downlink && n.downlink.frame_gaps) ? "warn" : "ok"),
  ];
}

function commandRows(cmds, upHops) {
  if (!cmds.length) {
    return [el("tr", {}, el("td", { colspan: 5, class: "muted" }, "관측한 명령이 없다. [NOOP 명령 송신]이나 임무관제(MCS) 셸에서 송신한다."))];
  }
  return cmds.map((c) => {
    const plain = commandPlain(c.name);
    const dots = el("span", { class: "hop-dots" }, ...upHops.map((h, i) =>
      // 점 글자는 지나는 차례(1, 2, 3…). 구간 이름과 정책 흐름 코드는 말풍선에만 둔다
      el("i", { class: c.hops && c.hops[i] ? "on" : "", title: `${(stepOf(h.flow, h.site) || {}).title || CTX.siteLabel(h.site)}: ${c.hops && c.hops[i] ? "도달" : "미도달"} (정책 흐름 ${h.flow})` }, String(i + 1))));
    return el("tr", {},
      el("td", { class: "num nowrap" }, `${c.t.toFixed(1)} s`),
      el("td", {}, el("div", { class: "mono" }, c.name), plain ? el("small", { class: "muted" }, plain) : ""),
      el("td", {}, el("span", { class: `chip v-${c.via === "operator" ? "active" : "staged"}`, title: c.via === "operator" ? "임무관제(MCS) 셸·콘솔 → 망 트윈 관제망 → COSMOS 중계" : "docker exec로 COSMOS 컨테이너에서 실행(망 트윈 외부)" },
        c.via === "operator" ? "대역 내" : "대역 외")),
      el("td", {}, dots),
      el("td", { class: "num nowrap" }, c.latency_ms !== null && c.latency_ms !== undefined ? `${fmtCount(c.latency_ms)} ms` : c.delivered ? "–" : "미도달"));
  });
}

function telemetryGroups(rows) {
  if (!rows.length) return [el("p", { class: "muted" }, "수신한 텔레메트리가 없다.")];
  const groups = new Map();
  for (const r of rows) {
    const p = telemetryPlain(r.name) || { name: r.name.split(" ").pop(), group: "기타", kind: "" };
    if (!groups.has(p.group)) groups.set(p.group, []);
    groups.get(p.group).push({ ...r, plain: p });
  }
  const order = [...groups.keys()].sort((a, b) => ((GROUP_ORDER.indexOf(a) + 99) % 99) - ((GROUP_ORDER.indexOf(b) + 99) % 99));
  return [el("table", { class: "status-table tlm-table" },
    el("thead", {}, el("tr", {}, el("th", {}, "장치"), el("th", {}, "패킷"), el("th", { class: "num" }, "수신"), el("th", { class: "num nowrap" }, "손실"), el("th", { class: "nowrap" }, "최근 수신"))),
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
    n.dictionary.tlm ? `패킷 이름: NOS3 COSMOS 정의(텔레메트리 ${n.dictionary.tlm}종, 명령 ${n.dictionary.cmd}종). ` : "COSMOS 정의 없음: MID만 표시한다. ",
    "시각은 시뮬레이션 시각(pcap)이다. ", viewBadge("ground"), " = 지상 관측점 · ", viewBadge("sim"), " = 위성 탑재 관측점(실제 운용에서는 관측 불가)");
}

// ctx: {nodes, label(id), siteLabel(site), packetsOf(flow, site), showPath(a, b), clearPath(), selectNode(id), openPacket(id), filterPackets(flow, site, title)}
export function renderNos3Tab(n, ctx) {
  CTX = ctx;
  CTX.last = n;
  remember([...n.up, ...n.down]);
  render(n);
}

// 탭을 그리지 않을 때도 속도 추이는 쌓는다
export function rememberNos3(n) {
  remember([...n.up, ...n.down]);
}
