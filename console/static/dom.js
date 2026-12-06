// 화면 공통 도우미: DOM·SVG 만들기, 서버 호출, 숫자 형식, 기억하기
export const TOKEN = new URLSearchParams(location.search).get("token") || "";
export const REDUCED_MOTION = matchMedia("(prefers-reduced-motion: reduce)").matches;

export const $ = (s) => document.querySelector(s);

// 문장 끝의 괄호 메모를 문장과 가른다: "…한다 (메모)" → ["…한다", "(메모)"], 메모가 없으면 [글, ""]
export function splitNote(text) {
  const m = /^(.*\S)\s*(\([^()]*\))$/.exec(text || "");
  return m ? [m[1], m[2]] : [text || "", ""];
}

export function el(tag, attrs = {}, ...kids) {
  const e = document.createElement(tag);
  for (const [k, v] of Object.entries(attrs)) {
    if (k === "class") {
      e.className = v;
    } else if (k.startsWith("on")) {
      e[k] = v;   // onclick 같은 처리기는 속성이 아니라 속성값(함수)으로 단다
    } else {
      e.setAttribute(k, v);
    }
  }
  for (const k of kids) e.append(k);
  return e;
}

export function svg(tag, attrs = {}) {
  const e = document.createElementNS("http://www.w3.org/2000/svg", tag);
  for (const [k, v] of Object.entries(attrs)) e.setAttribute(k, v);
  return e;
}

export function svgText(attrs, text) {
  const t = svg("text", attrs);
  t.textContent = text;
  return t;
}

export function api(path, opts = {}) {
  const headers = { "X-DT-Token": TOKEN, "Content-Type": "application/json", ...(opts.headers || {}) };
  return fetch(path, { ...opts, headers }).then((r) => r.json());
}

export const withToken = (path) => `${path}?token=${encodeURIComponent(TOKEN)}`;
export const wsUrl = (path) => `ws://${location.host}${withToken(path)}`;

export const pad2 = (n) => String(n).padStart(2, "0");
export const fmtCount = (n) => n.toLocaleString("en-US");

export function fmtBytes(b) {
  if (b >= 1073741824) return `${(b / 1073741824).toFixed(2)} GB`;
  if (b >= 1048576) return `${(b / 1048576).toFixed(1)} MB`;
  if (b >= 1024) return `${(b / 1024).toFixed(1)} KB`;
  return `${b} B`;
}

// localStorage가 막혀 있으면(사생활 보호 모드 등) 기억하지 않고 넘어간다
export function loadPref(key) {
  try {
    return localStorage.getItem(key);
  } catch (_) {
    return null;
  }
}

export function savePref(key, value) {
  try {
    localStorage.setItem(key, value);
  } catch (_) { /* 기억하지 못해도 화면은 같다 */ }
}

// 클립보드에 복사하는 작은 버튼. 누르면 잠깐 "복사함"으로 바뀐다
export function copyButton(text, label = "Copy") {
  const btn = el("button", { class: "copy", type: "button", title: "Copy to clipboard" }, label);
  btn.onclick = async (e) => {
    e.stopPropagation();
    try {
      await navigator.clipboard.writeText(text);
      btn.textContent = "Copied";
    } catch (_) {
      btn.textContent = "Copy failed";   // 클립보드를 막아 둔 브라우저
    }
    setTimeout(() => (btn.textContent = label), 1400);
  };
  return btn;
}

// 글자가 바뀐 칸을 잠깐 강조한다(값이 같으면 아무것도 하지 않는다)
export function setText(node, text) {
  if (node.textContent === text) return false;
  const first = node.textContent === "";
  node.textContent = text;
  if (!first && !REDUCED_MOTION) {
    node.classList.remove("changed");
    void node.offsetWidth;   // 같은 애니메이션을 다시 시작시킨다
    node.classList.add("changed");
  }
  return true;
}
