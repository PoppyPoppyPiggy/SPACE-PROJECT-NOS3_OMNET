// 시나리오 탭의 Attack Flow: Attack Flow Builder 파일(.afb)로 만든 대표 시나리오의 흐름을 빌더가 내보낸 그림으로 표시한다.
// 그림은 빌더의 File › Save as Image로 내보낸 것이다(밝은 바탕, 어두운 바탕). 화면의 테마에 맞는 그림을 싣는다.
// 그림 아래에는 행위마다 위키 문서로 가는 링크를 전술 순서로 적는다(서버가 빌더 파일에서 읽은 행위: /api/attack-flow).
// 공격 절차는 파일에도 화면에도 없다.
import { el, api, withToken } from "./dom.js";

const BUILDER = "https://center-for-threat-informed-defense.github.io/attack-flow/ui/";
// 대조 지점 상자(번호 A·B)가 가리키는 불일치 판정: /api/ivv의 mismatch 열쇠
const CHECK_KEY = { A: "dt", B: "ot" };
const CHECK_TONE = { "일치": "ok", "불일치": "diff" };
const ZOOM_STEP = 1.25, ZOOM_MIN = 0.2, ZOOM_MAX = 2;

let FLOWS = null;       // 받은 흐름 목록(한 번 받는다)
let picked = "";        // 고른 흐름의 id
let CTX = { openWiki: () => {}, openCheck: () => {}, mismatch: () => null };

// ctx: { openWiki(page), openCheck(key), mismatch() → /api/ivv의 mismatch | null }
export function setFlowCtx(ctx) {
  CTX = { ...CTX, ...ctx };
}

const fileUrl = (name) => withToken(`/api/attack-flow/${encodeURIComponent(name)}`);
const isLight = () => document.documentElement.dataset.theme === "light";
// 화면 테마에 맞는 빌더 그림. 어두운 바탕 그림이 없으면 밝은 바탕 그림을 쓴다
const shot = (flow) => (isLight() ? flow.files.png : flow.files.png_dark || flow.files.png) || "";

// ------------------------------------------------------------------ 크게 보기
// 그림을 창 가득 띄우고 확대·축소한다. 끌어서 옮기고, Ctrl+휠이나 단추로 확대한다. Esc로 닫는다
function openZoom(flow) {
  const img = el("img", { class: "af-zoom-img", src: fileUrl(shot(flow)), alt: flow.name, draggable: "false" });
  const pane = el("div", { class: "af-zoom-pane" }, img);
  let scale = 1;
  const pct = el("span", { class: "af-zoom-pct" });
  const apply = (next, cx, cy) => {
    const s = Math.min(ZOOM_MAX, Math.max(ZOOM_MIN, next));
    if (!img.naturalWidth) return;
    // 가리킨 점(없으면 가운데)이 제자리에 있게 스크롤을 옮긴다
    const px = cx ?? pane.clientWidth / 2, py = cy ?? pane.clientHeight / 2;
    const fx = (pane.scrollLeft + px) / (img.naturalWidth * scale), fy = (pane.scrollTop + py) / (img.naturalHeight * scale);
    scale = s;
    img.style.width = `${img.naturalWidth * s}px`;
    pane.scrollLeft = fx * img.naturalWidth * s - px;
    pane.scrollTop = fy * img.naturalHeight * s - py;
    pct.textContent = `${Math.round(s * 100)} %`;
  };
  const fit = () => {
    scale = 1;
    apply(Math.min(1, (pane.clientWidth - 24) / img.naturalWidth));
    pane.scrollTop = 0;
  };
  const close = () => { box.remove(); document.removeEventListener("keydown", onKey, true); };
  const onKey = (e) => {
    if (e.key === "Escape") { e.stopPropagation(); close(); }
    else if (e.key === "+" || e.key === "=") apply(scale * ZOOM_STEP);
    else if (e.key === "-") apply(scale / ZOOM_STEP);
  };
  const btn = (text, title, fn) => el("button", { class: "small", type: "button", title, onclick: fn }, text);
  const shut = btn("닫기", "Esc", close);
  const box = el("div", { class: "af-zoom", role: "dialog", "aria-modal": "true", "aria-label": `${flow.name} 크게 보기` },
    el("header", {}, el("b", {}, flow.name),
      el("span", { class: "af-zoom-tools" }, pct, btn("맞춤", "창 폭에 맞춘다", fit), btn("100 %", "빌더가 내보낸 크기", () => apply(1)),
        btn("+", "확대", () => apply(scale * ZOOM_STEP)), btn("−", "축소", () => apply(scale / ZOOM_STEP)), shut)),
    pane);
  pane.addEventListener("wheel", (e) => {
    if (!e.ctrlKey && !e.metaKey) return;   // 휠만 돌리면 스크롤한다
    e.preventDefault();
    const r = pane.getBoundingClientRect();
    apply(scale * (e.deltaY < 0 ? ZOOM_STEP : 1 / ZOOM_STEP), e.clientX - r.left, e.clientY - r.top);
  }, { passive: false });
  let drag = null;
  pane.addEventListener("pointerdown", (e) => { drag = { x: e.clientX, y: e.clientY, l: pane.scrollLeft, t: pane.scrollTop }; pane.setPointerCapture(e.pointerId); pane.classList.add("grab"); });
  pane.addEventListener("pointermove", (e) => { if (drag) { pane.scrollLeft = drag.l - (e.clientX - drag.x); pane.scrollTop = drag.t - (e.clientY - drag.y); } });
  const drop = () => { drag = null; pane.classList.remove("grab"); };
  pane.addEventListener("pointerup", drop);
  pane.addEventListener("pointercancel", drop);
  document.addEventListener("keydown", onKey, true);
  document.body.append(box);
  if (img.complete && img.naturalWidth) fit(); else img.addEventListener("load", fit, { once: true });
  shut.focus();
}

// ------------------------------------------------------------------ 탭 안의 칸
function fileLinks(flow) {
  const f = flow.files || {};
  const link = (name, text, tip) => el("a", { class: "af-file", href: fileUrl(name), title: tip, download: name }, text);
  return el("div", { class: "af-files" },
    shot(flow) ? el("button", { class: "af-file", type: "button", onclick: () => openZoom(flow) }, "크게 보기") : "",
    f.afb ? link(f.afb, "빌더 파일(.afb)", "Attack Flow Builder의 File › Open File로 연다") : "",
    f.stix ? link(f.stix, "STIX 묶음(.json)", "빌더의 Export STIX File로 내보낸 Attack Flow STIX 2.1 묶음") : "",
    el("a", { class: "af-file ext", href: BUILDER, target: "_blank", rel: "noopener noreferrer", title: "MITRE CTID의 Attack Flow Builder(외부 사이트)" }, "Attack Flow Builder 열기"));
}

// 행위를 흐름의 순서(위에서 아래, 왼쪽에서 오른쪽)로 전술마다 묶어 위키 문서로 잇는다
function actionLinks(flow) {
  const acts = flow.nodes.filter((n) => n.kind === "action").sort((a, b) => a.y - b.y || a.x - b.x);
  const groups = new Map();
  for (const n of acts) {
    const t = n.tactic || n.tactic_id || "";
    if (!groups.has(t)) groups.set(t, []);
    groups.get(t).push(n);
  }
  if (!groups.size) return "";
  return el("dl", { class: "af-steps", "aria-label": "행위와 위키 문서" }, ...[...groups].flatMap(([t, list]) => [
    el("dt", { ...(list[0].tactic_id ? { title: list[0].tactic_id } : {}) }, t),
    el("dd", {}, ...list.map((n) => el("span", { class: "af-step" },
      n.page ? el("button", { class: "link m-link", type: "button", ...(n.text ? { title: n.text } : {}), onclick: () => CTX.openWiki(n.page) }, n.name) : n.name,
      n.technique_id ? el("code", { title: n.technique || "" }, n.technique_id) : ""))),
  ]));
}

// 흐름에 놓인 대조 지점(빌더의 detection 상자 가운데 번호가 A·B인 것): 현재 불일치 판정과 카드로 가는 단추
function checkLine(flow) {
  const checks = flow.nodes.filter((n) => CHECK_KEY[n.ident]);
  if (!checks.length) return "";
  return el("div", { class: "af-checks" }, ...checks.map((n) => el("button", { class: "af-check", type: "button", onclick: () => CTX.openCheck(CHECK_KEY[n.ident]) },
    el("span", { class: "vm-pin still off", "data-check": CHECK_KEY[n.ident] }, el("i", {}, n.ident)),
    el("span", {}, n.name.replace(/^대조 지점 [AB] · /, "")), el("span", { class: "m-v off", "data-check-word": CHECK_KEY[n.ident] }, "확인 안 됨"))));
}

function build(flow) {
  const [lead, ...rest] = flow.name.split(": ");
  const title = rest.length ? [lead, el("small", {}, rest.join(": "))] : [flow.name];
  const many = FLOWS.length > 1
    ? el("select", { class: "m-select", "aria-label": "시나리오 선택", onchange: (e) => { picked = e.target.value; draw(); } },
      ...FLOWS.map((x) => el("option", { value: x.id, ...(x.id === flow.id ? { selected: "" } : {}) }, x.name))) : "";
  if (flow.error) return [el("h3", { id: "scn-flow-h" }, flow.name), el("p", { class: "m-note" }, `빌더 파일을 읽지 못했다(${flow.error}).`)];
  const png = shot(flow);
  return [
    el("div", { class: "af-head" }, el("h3", { id: "scn-flow-h" }, ...title), many),
    flow.description ? el("p", { class: "af-desc" }, flow.description) : "",
    fileLinks(flow),
    png ? el("button", { class: "af-shot", type: "button", title: "크게 보기", onclick: () => openZoom(flow) },
      el("img", { src: fileUrl(png), alt: `${flow.name}. Attack Flow Builder가 내보낸 그림`, loading: "lazy" }))
      : el("p", { class: "m-note" }, "빌더가 내보낸 그림이 없다. 빌더에서 File › Save as Image로 내보내 같은 폴더에 둔다."),
    checkLine(flow),
    actionLinks(flow),
  ];
}

function draw() {
  const sec = document.getElementById("scn-flow");
  if (!sec || !FLOWS) return;
  const flow = FLOWS.find((f) => f.id === picked) || FLOWS[0];
  if (!flow) { sec.hidden = true; return; }
  sec.replaceChildren(...build(flow));
  sec.hidden = false;
  sec.dataset.theme = isLight() ? "light" : "dark";
  markFlowChecks();
}

// 대조 지점의 표지와 낱말을 현재 불일치 판정에 맞춘다. 테마가 바뀌었으면 그림을 바꿔 싣는다
export function markFlowChecks() {
  const sec = document.getElementById("scn-flow");
  if (!sec || sec.hidden) return;
  if (sec.dataset.theme && sec.dataset.theme !== (isLight() ? "light" : "dark")) { draw(); return; }
  const mm = CTX.mismatch();
  for (const pin of sec.querySelectorAll(".vm-pin[data-check]")) {
    const label = ((mm || {})[pin.dataset.check] || {}).label || "확인 안 됨";
    pin.className = `vm-pin still ${CHECK_TONE[label] || "off"}`;
  }
  for (const word of sec.querySelectorAll("[data-check-word]")) {
    const label = ((mm || {})[word.dataset.checkWord] || {}).label || "확인 안 됨";
    word.className = `m-v ${CHECK_TONE[label] || "off"}`;
    word.textContent = label;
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

// 첫 흐름(대표 시나리오)의 행위가 가리키는 위키 문서 이름들. 아직 받지 않았으면 빈 집합
export function flowPagesNow() {
  const flow = FLOWS && FLOWS[0];
  return new Set(flow ? flow.nodes.map((n) => n.page).filter(Boolean) : []);
}

export async function flowPages() {
  await load();
  return flowPagesNow();
}
