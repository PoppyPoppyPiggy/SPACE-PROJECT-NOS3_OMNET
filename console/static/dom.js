// shared screen helpers: building DOM and SVG, server calls, number formats, remembering
export const TOKEN = new URLSearchParams(location.search).get("token") || "";
export const REDUCED_MOTION = matchMedia("(prefers-reduced-motion: reduce)").matches;

export const $ = (s) => document.querySelector(s);

// splits a parenthetical note at the end of a sentence from the sentence: "… (note)" → ["…", "(note)"], [text, ""] if there is no note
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
      e[k] = v;   // handlers such as onclick are attached as property values (functions), not attributes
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

// if localStorage is blocked (private mode etc.), skip remembering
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
  } catch (_) { /* the screen is the same even without remembering */ }
}

// small button that copies to the clipboard. Briefly changes to "copied" when pressed
export function copyButton(text, label = "Copy") {
  const btn = el("button", { class: "copy", type: "button", title: "Copy to clipboard" }, label);
  btn.onclick = async (e) => {
    e.stopPropagation();
    try {
      await navigator.clipboard.writeText(text);
      btn.textContent = "Copied";
    } catch (_) {
      btn.textContent = "Copy failed";   // browser with the clipboard blocked
    }
    setTimeout(() => (btn.textContent = label), 1400);
  };
  return btn;
}

// briefly highlights a cell whose text changed (does nothing if the value is the same)
export function setText(node, text) {
  if (node.textContent === text) return false;
  const first = node.textContent === "";
  node.textContent = text;
  if (!first && !REDUCED_MOTION) {
    node.classList.remove("changed");
    void node.offsetWidth;   // restart the same animation
    node.classList.add("changed");
  }
  return true;
}
