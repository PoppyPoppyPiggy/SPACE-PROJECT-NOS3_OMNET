// 작업 미리보기(console/preview.sh, server.py --dev)에서만 싣는다. 평소 콘솔에는 없다.
// 화면 파일이 바뀌거나 서버가 다시 뜨면 화면을 다시 읽고, 보던 탭·시험·관점·스크롤 위치로 돌아온다.
const KEY = "devReload";
const POLL_MS = 1000;
let seen = null;

function place() {   // 지금 보고 있는 자리
  const panel = document.querySelector(".tab.active");
  const views = [...document.querySelectorAll("#tab-judge .m-segbtn")];
  return {
    tab: document.querySelector(".tabs button.active")?.dataset.tab || "",
    top: panel ? panel.scrollTop : 0,
    test: document.getElementById("judge-test")?.value || "",
    view: views.findIndex((b) => b.classList.contains("on")),
  };
}

function until(find, ms = 6000) {   // 화면이 그려질 때까지 기다린다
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
  if (button) {   // 화면이 탭 단추를 연결한 뒤에야 눌린다(모델을 받은 뒤다): 눌릴 때까지 다시 누른다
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
  for (const wait of [300, 1200, 2500]) {   // 내용이 늦게 그려지는 탭이 있어 몇 번 맞춘다
    setTimeout(() => {
      const panel = document.querySelector(".tab.active");
      if (panel) panel.scrollTop = at.top;
    }, wait);
  }
}

function badge() {   // 운용 중인 콘솔과 헷갈리지 않게, 그리고 고친 것이 언제 반영됐는지 보이게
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
        try { sessionStorage.setItem(KEY, JSON.stringify(place())); } catch (_) { /* 자리를 기억하지 못해도 다시 읽는다 */ }
        location.reload();
        return;
      }
      seen = s;
    }
  } catch (_) { /* 서버를 다시 띄우는 중이다: 뜰 때까지 다시 묻는다 */ }
  setTimeout(poll, POLL_MS);
}

badge();
try {
  const at = JSON.parse(sessionStorage.getItem(KEY) || "null");
  sessionStorage.removeItem(KEY);
  if (at) restore(at);
} catch (_) { /* 기억한 자리를 읽지 못하면 첫 화면에 둔다 */ }
poll();
