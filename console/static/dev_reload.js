// loaded only in the working preview (console/preview.sh, server.py --dev). Not in the normal console.
// when screen files change or the server restarts, reloads the page and returns to the same tab, test, view and scroll position.
const KEY = "devReload";
const POLL_MS = 1000;
let seen = null;

function place() {   // position currently viewed
  const panel = document.querySelector(".tab.active");
  const views = [...document.querySelectorAll("#tab-judge .m-segbtn")];
  return {
    tab: document.querySelector(".tabs button.active")?.dataset.tab || "",
    top: panel ? panel.scrollTop : 0,
    test: document.getElementById("judge-test")?.value || "",
    view: views.findIndex((b) => b.classList.contains("on")),
  };
}

function until(find, ms = 6000) {   // wait until the screen is drawn
  return new Promise((done) => {
    const end = Date.now() + ms;
    (function look() {
      const got = find();
      if (got || Date.now() > end) done(got || null);
      else setTimeout(look, 100);
    })();
  });
}

async function restore(at) {
  const button = at.tab && document.querySelector(`.tabs [data-tab="${at.tab}"]`);
  if (button) {   // tab buttons respond only after the screen wires them (after the model arrives): keep clicking until it takes
    await until(() => {
      if (!button.classList.contains("active")) button.click();
      return button.classList.contains("active");
    });
  }
  if (at.tab === "judge") {
    const sel = await until(() => document.getElementById("judge-test"));
    if (sel && at.test && sel.value !== at.test && [...sel.options].some((o) => o.value === at.test)) {
      sel.value = at.test;
      sel.dispatchEvent(new Event("change"));
    }
    const view = at.view >= 0 && await until(() => document.querySelectorAll("#tab-judge .m-segbtn")[at.view]);
    if (view && !view.classList.contains("on")) view.click();
  }
  for (const wait of [300, 1200, 2500]) {   // some tabs draw their content late, so align a few times
    setTimeout(() => {
      const panel = document.querySelector(".tab.active");
      if (panel) panel.scrollTop = at.top;
    }, wait);
  }
}

function badge() {   // so it is not confused with the operating console, and so it shows when an edit took effect
  const b = document.createElement("div");
  b.id = "dev-badge";
  const d = new Date(), two = (n) => String(n).padStart(2, "0");
  b.textContent = `Work preview · updated ${two(d.getHours())}:${two(d.getMinutes())}:${two(d.getSeconds())}`;
  b.style.cssText = "position:fixed;left:10px;bottom:10px;z-index:9999;padding:4px 10px;border-radius:999px;"
    + "background:#1d4ed8;color:#fff;font:600 12px/1.4 system-ui,sans-serif;pointer-events:none;opacity:.92";
  document.body.append(b);
}

async function poll() {
  try {
    const r = await fetch("/api/dev/stamp", { cache: "no-store" });
    if (r.ok) {
      const s = JSON.stringify(await r.json());
      if (seen !== null && s !== seen) {
        try { sessionStorage.setItem(KEY, JSON.stringify(place())); } catch (_) { /* reload even if the position could not be kept */ }
        location.reload();
        return;
      }
      seen = s;
    }
  } catch (_) { /* the server is restarting: keep asking until it is up */ }
  setTimeout(poll, POLL_MS);
}

badge();
try {
  const at = JSON.parse(sessionStorage.getItem(KEY) || "null");
  sessionStorage.removeItem(KEY);
  if (at) restore(at);
} catch (_) { /* if the kept position cannot be read, stay on the first screen */ }
poll();
