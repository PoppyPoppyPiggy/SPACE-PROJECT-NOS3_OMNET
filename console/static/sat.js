// [위성] 탭: 위성 상태 한 줄(NOS3 운용 모드), 위성이 지금 어디 있는지(문장·세계 지도·하늘 지도), 위성이 보낸 상태값과 패스 동안의 흐름.
// 위치는 서버(/api/space)가 컨테이너 FDS·INET과 같은 궤도 식으로 계산한 값, 상태값은 NOS3 텔레메트리(/api/nos3의 status)다.
// 세계 지도에는 밤(지구 그늘)과 NOS3 GPS 자취를, 하늘 지도에는 안테나(ACU)가 보는 곳을 함께 그린다.
import { el, svg, svgText, fmtCount } from "./dom.js";
import { LAND } from "./world.js";
import { term, viewBadge } from "./explain.js";
import { renderTrends } from "./satchart.js";

const ANTENNA_FRESH_S = 10;   // ACU 응답이 이보다 오래되면(시뮬레이션 시각) 안테나 십자를 그리지 않는다
const R_EARTH_KM = 6378.137;
const rad = (d) => (d * Math.PI) / 180, deg = (r) => (r * 180) / Math.PI;
const wrap180 = (d) => ((((d + 180) % 360) + 360) % 360) - 180;

function titleOf(text) {   // SVG 도형에 마우스를 올리면 보이는 글
  const t = svg("title");
  t.textContent = text;
  return t;
}

const R = 1;                         // 하늘 지도 반지름(지평선)
const rOf = (elev) => (R * (90 - Math.max(0, Math.min(90, elev)))) / 90;
const skyXY = (az, elev) => {
  const r = rOf(elev), a = (az * Math.PI) / 180;
  return [r * Math.sin(a), -r * Math.cos(a)];
};
const COMPASS = ["N", "NE", "E", "SE", "S", "SW", "W", "NW"];
const dirWord = (az) => COMPASS[Math.floor((((az % 360) + 360) % 360 + 22.5) / 45) % 8];

// 표본 [t, a, b] 사이를 직선으로 이어 t의 값. 각도(방위·경도)는 360을 넘어가는 것을 고려한다
function sampleAt(list, t, wrap = [false, false]) {
  if (!list || !list.length) return null;
  if (t <= list[0][0]) return list[0].slice(1);
  for (let i = 1; i < list.length; i++) {
    if (list[i][0] >= t) {
      const p = list[i - 1], q = list[i], k = (t - p[0]) / (q[0] - p[0] || 1);
      return [1, 2].map((j, n) => {
        let d = q[j] - p[j];
        if (wrap[n] && Math.abs(d) > 180) d -= Math.sign(d) * 360;
        let v = p[j] + d * k;
        if (wrap[n]) v = ((v + 540) % 360) - 180;
        return v;
      });
    }
  }
  return list[list.length - 1].slice(1);
}

function fmtMin(sec) {
  const s = Math.max(0, Math.round(sec)), m = Math.floor(s / 60);
  return m ? `${m} min ${s % 60} s` : `${s} s`;
}

// ---------------------------------------------------------------- 태양
// 태양 바로 아래 지점(위도·경도). 천문 연감의 간단한 식이라 0.1° 안팎 틀린다. 밤 그늘과 위성 그림자에만 쓴다
function subsolar(ms) {
  const d = ms / 86400000 - 10957.5;   // J2000.0(2000-01-01 12:00 UTC)부터 지난 날
  const g = rad(357.529 + 0.98560028 * d);
  const L = rad(280.459 + 0.98564736 * d + 1.915 * Math.sin(g) + 0.02 * Math.sin(2 * g));
  const e = rad(23.439 - 0.00000036 * d);
  const ra = deg(Math.atan2(Math.cos(e) * Math.sin(L), Math.cos(L)));
  const gmst = 280.46061837 + 360.98564736629 * d;   // 그리니치 항성시(도)
  return { lat: deg(Math.asin(Math.sin(e) * Math.sin(L))), lon: wrap180(ra - gmst) };
}

// 밤인 땅: 해가 지평선에 걸린 선(tan 위도 = −cos 시간각 / tan 적위)과, 해가 없는 쪽 극을 잇는다
function nightPolygon(sun) {
  const dec = rad(Math.abs(sun.lat) < 0.1 ? (sun.lat < 0 ? -0.1 : 0.1) : sun.lat);
  const pts = [];
  for (let lon = -180; lon <= 180; lon += 3) {
    const lat = deg(Math.atan(-Math.cos(rad(lon - sun.lon)) / Math.tan(dec)));
    pts.push(`${mx(lon).toFixed(1)},${my(lat).toFixed(1)}`);
  }
  const pole = my(sun.lat > 0 ? -90 : 90);   // 해가 북반구 쪽이면 남극이 밤이다
  return `${pts.join(" ")} ${mx(180)},${pole} ${mx(-180)},${pole}`;
}

const ecef = (lat, lon, r) => [r * Math.cos(rad(lat)) * Math.cos(rad(lon)), r * Math.cos(rad(lat)) * Math.sin(rad(lon)), r * Math.sin(rad(lat))];

// 위성이 지구 그림자(원기둥으로 본다) 속인가
function inShadow(lat, lon, altKm, sun) {
  const p = ecef(lat, lon, R_EARTH_KM + altKm), u = ecef(sun.lat, sun.lon, 1);
  const along = p[0] * u[0] + p[1] * u[1] + p[2] * u[2];
  if (along >= 0) return false;
  return Math.hypot(p[0] - along * u[0], p[1] - along * u[1], p[2] - along * u[2]) < R_EARTH_KM;
}

// ---------------------------------------------------------------- 위성 상태 한 줄(NOS3 운용 모드)
function healthLine(status) {
  if (!status || !status.received) {
    return el("div", { class: "sat-health none" }, el("p", {}, "No telemetry received. Turn it on during a pass with ",
      el("b", {}, "[Turn on telemetry output] in the NOS3 tab"), ". If ", term("따라가기", "Follow"), " is on, it turns on automatically at elevation 8° or more."));
  }
  const m = status.mode;
  const lines = [];
  if (m) {
    const warn = m.state !== "ok";
    lines.push(el("p", { class: "sat-health-lead" }, el("span", { class: "sat-health-mark", "aria-hidden": "true" }, warn ? "▲" : "●"),
      "Operating mode ", el("b", {}, m.name), `: ${String(m.note).replace(/\.$/, "")}.`));
    if (m.boots !== null) {
      const when = ageText(m.age) || "just now";
      lines.push(el("p", {}, `On-board computer boots: ${m.boots}` + (m.anom ? `, of which abnormal reboots: ${m.anom}` : "") + ` (received ${when})`));
    }
  }
  if (status.tm_enabled === false) {
    lines.push(el("p", {}, "Telemetry output is off. Turn it on with [Turn on telemetry output] in the NOS3 tab."));
  }
  if (!lines.length) lines.push(el("p", {}, "Operating mode not received yet."));
  const state = !m ? "none" : m.state === "ok" && status.tm_enabled !== false ? "ok" : "warn";
  return el("div", { class: `sat-health ${state}` }, ...lines);
}

// ---------------------------------------------------------------- 문장
function nowSentence(sp, dt, clock, dayClock) {
  // 하늘 경로 표본은 그 패스 앞뒤 구간만 있다. 그 밖이면(다음 패스가 몇 시간 뒤) 받은 순간의 방위·앙각을 쓴다
  const sky = sp.sky || [];
  const inSky = sky.length > 1 && dt >= sky[0][0] && dt <= sky[sky.length - 1][0];
  const azel = inSky ? sampleAt(sky, dt, [true, false]) : null;
  const az = azel ? ((azel[0] % 360) + 360) % 360 : sp.az;
  const elev = azel ? azel[1] : sp.el;
  const dir = dirWord(az), mask = sp.mask;
  const cur = (sp.passes || []).find((p) => p.aos <= dt && dt < p.los);
  const next = (sp.passes || []).find((p) => p.aos > dt) || sp.next_far || null;
  let lead, cls;
  if (cur && elev >= mask) {
    lead = ["The satellite is at ", el("b", {}, `azimuth ${dir}, elevation ${elev.toFixed(0)}°`), ". Contact is possible."];
    cls = "live";
  } else if (elev >= 0) {
    lead = ["The satellite is at ", el("b", {}, `azimuth ${dir}, elevation ${elev.toFixed(1)}°`), `. It is below the ${mask}° mask angle, so there is no contact.`];
    cls = "near";
  } else {
    lead = ["The satellite is ", el("b", {}, "below the horizon"), ` (azimuth ${dir}, elevation −${Math.abs(elev).toFixed(0)}°). It is outside the visibility of the ground station.`];
    cls = "below";
  }
  let follow;
  if (cur) {
    follow = `${fmtMin(cur.los - dt)} to LOS (${clock(cur.los)}${sp.sky_words ? `, azimuth ${sp.sky_words.set}` : ""}). The maximum elevation of this pass is ${cur.max_el}°.`;
  } else if (next) {
    const w = sp.sky_words;
    const wait = next.aos - dt > 3600 ? `${Math.floor((next.aos - dt) / 3600)} h ${Math.round(((next.aos - dt) % 3600) / 60)} min` : fmtMin(next.aos - dt);
    follow = `Next pass ${dayClock ? dayClock(next.aos) : clock(next.aos)} (in ${wait}, about ${Math.round((next.los - next.aos) / 60)} min)` +
      (w ? `: maximum elevation ${next.max_el}°, azimuth ${w.rise} → ${w.peak} → ${w.set}.` : `: maximum elevation ${next.max_el}°.`);
  } else {
    follow = "No pass over this ground station within 36 hours.";
  }
  return { az, elev, cls, node: el("div", { class: `sat-now ${cls}` },
    el("div", { class: "sat-head" }, "Current position", viewBadge("ground")),
    el("p", { class: "sat-lead" }, ...lead), el("p", { class: "sat-follow" }, follow)) };
}

function facts(sp, pos, lit) {
  const on = sp.orbit_numbers || {};
  const sub = pos ? `${Math.abs(pos[0]).toFixed(1)}°\u00a0${pos[0] >= 0 ? "N" : "S"}, ${Math.abs(pos[1]).toFixed(1)}°\u00a0${pos[1] >= 0 ? "E" : "W"}` : "–";
  const item = (k, v, t, view) => el("div", { class: "fact", title: t || "" }, el("dt", {}, k, " ", viewBadge(view)), el("dd", {}, v));
  return el("dl", { class: "sat-facts" },
    item("Ground station–satellite range", `${fmtCount(sp.range_km)} km`, "Straight-line distance from the ground station to the satellite", "ground"),
    item("Altitude", `${sp.orbit.altitude_km} km`, "Height above the surface (scenario orbit)", "sim"),
    item("Speed", on.speed_kms ? `${on.speed_kms} km/s` : "–", "Orbital speed (scenario orbit)", "sim"),
    item("Orbital period", on.period_min ? `${on.period_min} min` : "–", "Time for one orbit", "sim"),
    item("Subsatellite point", sub, "Latitude and longitude of the surface point directly below the satellite (simulator true value)", "sim"),
    ...(lit === null ? [] : [item("Sunlight", lit ? "In sunlight" : "Eclipse (Earth's shadow)",
      "Calculated from the twin orbit and the sun position. It can be compared with the sun sensor report below", "sim")]));
}

// ---------------------------------------------------------------- 하늘 지도(지상국에서 올려다본 하늘)
function skyPlot(sp, dt, now, clock, ant) {
  const s = svg("svg", { viewBox: "-1.32 -1.32 2.64 2.64", class: "sky", role: "img", "aria-label": "Ground station sky map (azimuth, elevation)" });
  s.append(svg("circle", { r: R, class: "sky-disc" }));
  for (const e of [30, 60]) s.append(svg("circle", { r: rOf(e), class: "sky-ring" }));
  s.append(svg("circle", { r: rOf(sp.mask), class: "sky-mask" }));
  for (const a of [0, 90, 180, 270]) {
    const [x, y] = skyXY(a, 0);
    s.append(svg("line", { x1: 0, y1: 0, x2: x, y2: y, class: "sky-spoke" }));
    const [lx, ly] = skyXY(a, -14);
    s.append(svgText({ x: lx * 1.08, y: ly * 1.08 + 0.05, class: "sky-dir", "text-anchor": "middle" }, ["N", "E", "S", "W"][a / 90]));
  }
  s.append(svgText({ x: 0.02, y: -rOf(30) - 0.03, class: "sky-lbl" }, "30°"),
    svgText({ x: 0.02, y: -rOf(60) - 0.03, class: "sky-lbl" }, "60°"),
    svgText({ x: 0, y: 0.05, class: "sky-lbl", "text-anchor": "middle" }, "Zenith"));

  const sky = (sp.sky || []).filter((p) => p[2] >= 0);
  if (sky.length > 1) {
    const pts = (list) => list.map(([, a, e]) => skyXY(a, e).map((v) => v.toFixed(3)).join(",")).join(" ");
    const past = sky.filter((p) => p[0] <= dt), future = sky.filter((p) => p[0] >= dt);
    if (past.length > 1) s.append(svg("polyline", { points: pts(past), class: "sky-path past" }));
    if (future.length > 1) s.append(svg("polyline", { points: pts(future), class: "sky-path" }));
    const p = sp.sky_pass;
    if (p) {   // 1분마다 눈금. 천정 부근에서는 간격이 넓고 지평선 부근에서는 좁다(하늘에서의 각속도 차이)
      for (let t = p.aos + 60; t < p.los; t += 60) {
        const ae = sampleAt(sp.sky, t, [true, false]);
        if (!ae || ae[1] < 0) continue;
        const [x, y] = skyXY(ae[0], ae[1]);
        const tick = svg("circle", { cx: x, cy: y, r: 0.018, class: `sky-tick${t <= dt ? " past" : ""}` });
        tick.append(titleOf(`${clock(t).slice(0, 5)} elevation ${ae[1].toFixed(0)}°`));
        s.append(tick);
      }
    }
    if (p) {   // AOS·LOS 지점(차폐각을 지나는 시각). 글자는 두 줄(이름, 시각)로 써서 그림 밖으로 나가지 않게 한다
      for (const [t, label] of [[p.aos, "AOS"], [p.los, "LOS"]]) {
        const ae = sampleAt(sp.sky, t, [true, false]);
        if (!ae) continue;
        const [x, y] = skyXY(ae[0], Math.max(sp.mask, ae[1]));
        const side = x >= 0 ? 1 : -1;   // 점 옆(가로)에 둔다. 위아래에는 방위 글자(북·동·남·서)가 있다
        const at = { x: x + side * 0.07, class: "sky-time", "text-anchor": side > 0 ? "start" : "end" };
        s.append(svg("circle", { cx: x, cy: y, r: 0.035, class: "sky-edge" }),
          svgText({ ...at, y: y - 0.015 }, label), svgText({ ...at, y: y + 0.08 }, clock(t).slice(0, 5)));
      }
    }
  }
  if (ant) {   // 안테나가 보는 곳: 가운데가 빈 십자(위성 점을 가리지 않는다)
    const [x, y] = skyXY(ant.az, Math.max(0, ant.el));
    const cls = `sky-ant${ant.out ? " out" : ""}`;
    s.append(svg("circle", { cx: x, cy: y, r: 0.085, class: cls }),
      ...[[1, 0], [-1, 0], [0, 1], [0, -1]].map(([a, b]) =>
        svg("line", { x1: x + a * 0.085, y1: y + b * 0.085, x2: x + a * 0.14, y2: y + b * 0.14, class: cls })));
  }
  if (now.elev >= 0) {
    const [x, y] = skyXY(now.az, now.elev);
    s.append(svg("circle", { cx: x, cy: y, r: 0.11, class: "sky-sat-halo" }), svg("circle", { cx: x, cy: y, r: 0.055, class: "sky-sat" }));
  } else {   // 지평선 아래: 가장자리에 방향만
    const [x, y] = skyXY(now.az, 0);
    s.append(svg("circle", { cx: x, cy: y, r: 0.05, class: "sky-sat below" }),
      svgText({ x: x * 0.82, y: y * 0.82 + 0.04, class: "sky-time", "text-anchor": "middle" }, "Below horizon"));
  }
  return s;
}

// ---------------------------------------------------------------- 세계 지도(위성 궤적·지상국·교신 가능 범위)
const mx = (lon) => lon + 180, my = (lat) => 90 - lat;

function footprint(lat0, lon0, deg) {   // 지상국 중심, 지구 중심각 deg인 작은 원
  const p1 = (lat0 * Math.PI) / 180, l1 = (lon0 * Math.PI) / 180, d = (deg * Math.PI) / 180, out = [];
  for (let b = 0; b <= 360; b += 6) {
    const th = (b * Math.PI) / 180;
    const p2 = Math.asin(Math.sin(p1) * Math.cos(d) + Math.cos(p1) * Math.sin(d) * Math.cos(th));
    const l2 = l1 + Math.atan2(Math.sin(th) * Math.sin(d) * Math.cos(p1), Math.cos(d) - Math.sin(p1) * Math.sin(p2));
    out.push(`${mx((l2 * 180) / Math.PI).toFixed(2)},${my((p2 * 180) / Math.PI).toFixed(2)}`);
  }
  return out.join(" ");
}

function trackSegments(list) {   // 날짜 변경선(경도 ±180)을 넘는 곳에서 끊는다
  const segs = [];
  let cur = [];
  for (let i = 0; i < list.length; i++) {
    if (i && Math.abs(list[i][2] - list[i - 1][2]) > 180) {
      segs.push(cur);
      cur = [];
    }
    cur.push(list[i]);
  }
  if (cur.length) segs.push(cur);
  return segs.filter((g) => g.length > 1);
}

let ZOOM = false;   // false = 지구 전체, true = 지상국 주변(가로 100°)
const ZOOM_W = 100, ZOOM_H = 50;

function worldMap(sp, dt, gps, trail, sun) {
  const st0 = sp.station;
  let vb = "0 0 360 180", k = 1;
  if (ZOOM && st0) {
    const x0 = Math.max(0, Math.min(360 - ZOOM_W, mx(st0.lon) - ZOOM_W / 2));
    const y0 = Math.max(0, Math.min(180 - ZOOM_H, my(st0.lat) - ZOOM_H / 2));
    vb = `${x0} ${y0} ${ZOOM_W} ${ZOOM_H}`;
    k = ZOOM_W / 360;   // 표시·글자 크기를 화면에서 같게 유지
  }
  const s = svg("svg", { viewBox: vb, class: `world${ZOOM ? " zoomed" : ""}`, role: "img", "aria-label": "Satellite ground track and ground station" });
  s.append(svg("rect", { x: 0, y: 0, width: 360, height: 180, class: "w-sea" }), svg("path", { d: LAND, class: "w-land" }),
    svg("polygon", { points: nightPolygon(sun), class: "w-night" }));
  for (let lon = -150; lon <= 150; lon += 30) s.append(svg("line", { x1: mx(lon), x2: mx(lon), y1: 0, y2: 180, class: "w-grid" }));
  for (let lat = -60; lat <= 60; lat += 30) s.append(svg("line", { x1: 0, x2: 360, y1: my(lat), y2: my(lat), class: `w-grid${lat ? "" : " eq"}` }));
  const st = sp.station;
  if (st && sp.footprint_deg) s.append(svg("polygon", { points: footprint(st.lat, st.lon, sp.footprint_deg), class: "w-foot" }));
  const ground = sp.ground || [];
  const pts = (g) => g.map(([, la, lo]) => `${mx(lo).toFixed(2)},${my(la).toFixed(2)}`).join(" ");
  for (const g of trackSegments(ground.filter((p) => p[0] <= dt))) s.append(svg("polyline", { points: pts(g), class: "w-track past" }));
  for (const g of trackSegments(ground.filter((p) => p[0] >= dt))) s.append(svg("polyline", { points: pts(g), class: "w-track" }));
  if (st) {
    const x = mx(st.lon), y = my(st.lat);
    const d = 2.6 * k;
    s.append(svg("path", { d: `M${x},${y - d}L${x + d},${y}L${x},${y + d}L${x - d},${y}Z`, class: "w-station" }),
      svgText({ x: x + 4 * k, y: y + 6 * k, class: "w-lbl", style: `font-size:${4.2 * k}px;stroke-width:${k}px` }, "Ground station"));
  }
  for (const [, la, lo] of trail) {   // NOS3 GPS 자취(10초마다 한 점). 트윈 궤적 위에 놓이면 두 궤도가 맞는 것이다
    s.append(svg("rect", { x: mx(lo) - 0.9 * k, y: my(la) - 0.9 * k, width: 1.8 * k, height: 1.8 * k, class: "w-gps-trail" }));
  }
  if (gps) {   // NOS3 위성의 GPS가 마지막으로 알린 위치
    const x = mx(gps.lon), y = my(gps.lat);
    const mark = svg("rect", { x: x - 1.8 * k, y: y - 1.8 * k, width: 3.6 * k, height: 3.6 * k, class: "w-gps" });
    mark.append(titleOf(`NOS3 GPS: ${gps.lat.toFixed(2)}°, ${gps.lon.toFixed(2)}°`));
    s.append(mark);
  }
  const pos = sampleAt(ground, dt, [false, true]);
  let lit = null;
  if (pos) {
    lit = !inShadow(pos[0], pos[1], Number(sp.orbit.altitude_km), sun);
    const x = mx(pos[1]), y = my(pos[0]);
    s.append(svg("circle", { cx: x, cy: y, r: 5 * k, class: "w-sat-halo" }),
      svg("circle", { cx: x, cy: y, r: 2.4 * k, class: `w-sat${lit ? "" : " shadow"}` }),
      svgText({ x: x + 4 * k, y: y - 3 * k, class: "w-lbl sat", style: `font-size:${4.2 * k}px;stroke-width:${k}px` },
        lit ? "Satellite" : "Satellite (eclipse)"));
  }
  return { node: s, pos, lit };
}

// NOS3 GPS와 트윈 궤도 계산의 거리(같은 순간끼리). 위성이 그만큼 가는 데 걸리는 시간으로도 말한다
function twinLine(twin, speed) {
  if (!twin) return "";
  const sec = speed ? ` That is the distance the satellite travels in ${(twin.median_km / speed).toFixed(1)} s.` : "";
  return el("p", { class: "sat-cap twin" }, viewBadge("sat"), " ", viewBadge("sim"),
    ` The GPS-reported position and the twin-calculated position at the same time differ by a median of ${twin.median_km} km (maximum ${twin.max_km} km, ${fmtCount(twin.n)} pairs compared).${sec}`);
}

// 하늘 지도 아래 안테나 문장. 시뮬레이션이 돌 때 들어온 ACU 응답으로만 말한다
function antennaLine(ant, raw, beam, simOn) {
  if (ant) {
    const where = `azimuth ${ant.az.toFixed(0)}°, elevation ${ant.el.toFixed(0)}°`;
    if (ant.state === "STOW") return `Antenna (cross): waiting for the next pass at ${where}.`;
    if (ant.err === null) return `Antenna (cross): ${where}. Pointing error not checked (no simulator response).`;
    if (ant.out) return `Antenna pointing error ${ant.err.toFixed(1)}° (above the ${beam}° beam half-width). The satellite is outside the beam, so there is no contact.`;
    return `Antenna (cross): ${where}. Pointing error ${ant.err.toFixed(1)}°, within the beam.`;
  }
  if (raw && !simOn) return "Antenna pointing is shown only while the simulation runs.";
  return "";
}

// ---------------------------------------------------------------- 위성 상태(텔레메트리)
function ageText(sec) {
  if (sec === null || sec === undefined) return "";
  if (sec < 2) return "just now";
  if (sec < 120) return `${Math.round(sec)} s ago`;
  if (sec < 7200) return `${Math.round(sec / 60)} min ago`;
  return `${(sec / 3600).toFixed(1)} h ago`;
}

function statusCards(status) {
  if (!status || !status.received) {
    return [el("p", { class: "sat-empty" }, "No telemetry received.")];
  }
  // 운용 모드는 맨 위 위성 상태 줄에 있다
  return status.groups.filter((g) => g.key !== "mode").map((g) => el("section", { class: "stat-card" },
    el("header", {}, el("h4", {}, g.title), el("span", { class: "muted" }, g.about)),
    g.readings.length
      ? el("dl", {}, ...g.readings.map((r) => el("div", { class: `stat-row ${r.state || ""}`, title: r.note || "" },
        el("dt", {}, r.label), el("dd", {}, r.value), el("small", {}, ageText(r.age)))))
      : el("p", { class: "muted" }, "No values received")));
}

// ---------------------------------------------------------------- 그리기
// v: {sp: /api/space, dt: 받은 뒤 지난 초, nowMs: 지금 벽시계(ms), clock, dayClock, status: /api/nos3 status,
//     trends: /api/nos3/trends, simOn: 시뮬레이션이 돌고 있는가}
export function renderSat(parts, v) {
  const { sp, dt, clock, dayClock, status, trends, simOn } = v;
  parts.health.replaceChildren(healthLine(status));
  parts.status.replaceChildren(...statusCards(status));
  renderTrends(parts.trends, trends);
  if (!sp) {
    parts.now.replaceChildren(el("p", { class: "muted" }, "This run has no space segment."));
    parts.sky.replaceChildren();
    parts.map.replaceChildren();
    return;
  }
  const sun = subsolar(v.nowMs);
  const raw = sp.antenna, beam = sp.beam_half_deg;
  // 대기 자세(STOW)는 위성이 지평선 아래라 차이가 큰 것이 정상이다: 빔 이탈(빨강)로 치지 않는다
  const ant = raw && simOn && raw.age <= ANTENNA_FRESH_S
    ? { ...raw, out: raw.state !== "STOW" && raw.err !== null && raw.err > beam } : null;
  const now = nowSentence(sp, dt, clock, dayClock);
  const trail = (trends && trends.gps && trends.gps.trail) || [];
  const world = worldMap(sp, dt, status && status.gps, trail, sun);
  parts.now.replaceChildren(now.node, facts(sp, world.pos, world.lit));
  const antText = antennaLine(ant, raw, beam, simOn);
  parts.sky.replaceChildren(
    el("h3", {}, "Ground station sky map ", viewBadge("ground")),
    skyPlot(sp, dt, now, clock, ant),
    el("div", { class: "sky-notes" },
      el("p", { class: "sat-cap" }, "Centre = zenith, outer circle = horizon, dotted line = ", term("차폐각", `mask angle ${sp.mask}°`, "mask angle"),
        " (contact only inside it). Line = satellite track of the current or next ", term("교신 구간", "pass"), ", dots = 1 min apart."),
      ...(antText ? [el("p", { class: `sat-cap ant${ant && ant.out ? " out" : ""}` }, antText)] : [])));
  const zoomBtn = (on, label) => el("button", { class: `small${ZOOM === on ? " on" : ""}`, "aria-pressed": String(ZOOM === on),
    onclick: () => { ZOOM = on; renderSat(parts, v); } }, label);
  const twin = trends && trends.gps ? trends.gps.twin : null;
  parts.map.replaceChildren(
    el("h3", { class: "map-head" }, el("span", {}, "Ground track ", viewBadge("sim"), " ", viewBadge("sat")),
      el("span", { class: "map-zoom" }, zoomBtn(false, "Whole Earth"), zoomBtn(true, "Around ground station"))),
    world.node,
    el("p", { class: "sat-cap" },
      el("i", { class: "key sat" }), "Satellite (twin calculation) ",
      el("i", { class: "key track" }), term("지상 궤적", "Ground track"), " (past part faded) ",
      el("i", { class: "key foot" }), term("교신 가능 범위", "Contact range"), " ",
      el("i", { class: "key night" }), "Night area ",
      el("i", { class: "key gps" }), status && status.gps
        ? `GPS-reported position (received ${ageText(status.gps.age)}, small dots = earlier reports)` : "GPS-reported position (not received)"),
    twinLine(twin, sp.orbit_numbers && sp.orbit_numbers.speed_kms));
}
