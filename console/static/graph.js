// 네트워크 그래프: 기관을 나란히, 그 안은 방화벽 깊이로 배치한 구역·노드·링크, 확대·이동, 패킷 움직임, 상태·경로 표시.
// 배치(layout)는 DOM 없이 좌표만 만들고, createGraph가 그것을 그린다
import { el, svg, REDUCED_MOTION } from "./dom.js";

// 치수(px, 확대 1배 기준). 기본 화면(맞춤)에서 글자가 읽히도록 칩을 촘촘히 쌓는다
const D = {
  chipH: 24, rowGap: 5, hostMin: 92, hostMax: 214,   // 단말 칩: 높이, 줄 사이, 폭(이름 길이에 맞춘다)
  font: 13,                                          // 칩 글자 크기(app.css의 .g-node와 같다)
  rail: 20, dot: 12,                                 // 구역 왼쪽의 스위치 자리(점과 줄기)와 스위치 점
  zonePad: 8, zoneTop: 22, zoneGap: 12, colGap: 14,
  gutter: 36,                                        // 행 사이 틈(방화벽 자리)
  skyGap: 34,                                        // 지상국 안테나·RF와 우주 구간 사이에 더 두는 틈(우주 링크와 그 상태 글의 자리)
  chain: 20,                                         // 같은 틈에 나란히 놓는 방화벽·중계 스위치 사이
  sitePad: 10, siteGap: 16, siteTab: 26, bandGap: 12,
  corner: 5,
};
const MAX_COMETS = 40;      // 한꺼번에 움직이는 점 수
const FLASH_MS = 1400;      // 패킷이 지난 링크를 물들이는 시간
const COMET_SPEED = 0.85;   // px/ms
const LOAD_DECAY = 0.6;     // 1초마다 링크 부하에 곱한다
const ZOOM_MIN = 0.25, ZOOM_MAX = 2.5;

const isInfra = (n) => n.role === "switch" || n.role === "router";
const isGate = (n) => n.role === "firewall" || !n.zone;   // 구역에 속하지 않고 구역 사이에 서는 장비

// 한글은 전각, 나머지는 반각으로 어림한 글자 폭
function textWidth(text, size = 12) {
  let w = 0;
  for (const ch of text) w += ch.charCodeAt(0) > 0x2e80 ? size : size * 0.64;
  return w;
}

// 구역 메타. 예전 서버는 zone_info가 없어 구역 이름("OT&E 클러스터 · L3.5 DMZ")에서 읽는다
function zoneMeta(model, id) {
  const info = model.zone_info && model.zone_info[id];
  const name = (model.zones && model.zones[id]) || id;
  if (info) return { ...info, name };
  const m = /^(.+?) · L([\d.]+)/.exec(name);
  return m ? { site: m[1], site_name: m[1], level: +m[2], name } : { site: null, site_name: null, level: 9, name };
}

// 사이트 이름을 뺀 짧은 이름: 칸 제목에 이미 사이트가 있다
function shortLabel(label, siteName) {
  if (!siteName) return label;
  for (const lead of [`${siteName} · `, `${siteName} `]) {
    if (label.startsWith(lead) && label.length > lead.length) return label.slice(lead.length);
  }
  return label;
}

// ---------------------------------------------------------------- 배치
// 기관(사이트)을 왼쪽에서 오른쪽으로 나란히 두고, 사업자 WAN은 그 위에 둔다. 기관 안의 행 = WAN에서부터 지나온 방화벽 수이고
// 방화벽은 행 사이 틈에 놓는다. 구역 안에서는 단말 칩을 한 열로 쌓고, 스위치는 구역 왼쪽의 점으로 그려 줄기로 칩을 잇는다.
// 단말이 없는 중계 구역(기업망 백본)은 행을 따로 두지 않고, 그 스위치를 다음 방화벽과 같은 틈에 놓는다.
// 돌려주는 것: { size: [W, H], nodes: Map(id → 자리), zones: [], sites: [], links: [{id, a, b, d, start}] }
export function layout(model) {
  const N = new Map(model.nodes.map((n) => [n.id, { n, id: n.id, nbr: [] }]));
  for (const l of model.links) {
    if (!N.has(l.a) || !N.has(l.b)) continue;
    N.get(l.a).nbr.push(l.b);
    N.get(l.b).nbr.push(l.a);
  }
  const zmeta = new Map();
  const metaOf = (zid) => {
    if (!zmeta.has(zid)) zmeta.set(zid, zoneMeta(model, zid));
    return zmeta.get(zid);
  };

  // 깊이 = 뿌리(WAN)에서 지나온 방화벽 수
  let roots = [...N.values()].filter((r) => r.n.zone && metaOf(r.n.zone).site === null);
  if (!roots.length) roots = [...N.values()].filter((r) => r.n.role === "router");
  if (!roots.length) roots = [...N.values()].slice(0, 1);
  for (const r of N.values()) r.depth = Infinity;
  roots.forEach((r) => (r.depth = 0));
  for (let changed = true; changed;) {
    changed = false;
    for (const r of N.values()) {
      for (const id of r.nbr) {
        const v = N.get(id);
        const d = r.depth + (v.n.role === "firewall" ? 1 : 0);
        if (d < v.depth) {
          v.depth = d;
          changed = true;
        }
      }
    }
  }
  for (const r of N.values()) if (!Number.isFinite(r.depth)) r.depth = 1;   // 이어지지 않은 노드

  // 구역과 사이트 묶기
  const zones = new Map();
  for (const r of N.values()) {
    if (isGate(r.n)) continue;
    if (!zones.has(r.n.zone)) zones.set(r.n.zone, { id: r.n.zone, meta: metaOf(r.n.zone), members: [] });
    zones.get(r.n.zone).members.push(r);
  }
  const sites = new Map();
  const rootZones = [];
  for (const z of zones.values()) {
    if (z.meta.site === null) {
      rootZones.push(z);
      continue;
    }
    z.depth = Math.max(1, Math.min(...z.members.map((r) => r.depth)));
    if (!sites.has(z.meta.site)) sites.set(z.meta.site, { id: z.meta.site, name: z.meta.site_name || z.meta.site, zones: [], gates: [], inline: [] });
    sites.get(z.meta.site).zones.push(z);
  }
  for (const r of N.values()) {
    if (!isGate(r.n)) continue;
    const tally = {};
    for (const id of r.nbr) {
      const zid = N.get(id).n.zone;
      const s = zid ? metaOf(zid).site : null;
      if (s !== null && s !== undefined) tally[s] = (tally[s] || 0) + 1;
    }
    const site = Object.keys(tally).sort((a, b) => tally[b] - tally[a])[0];
    if (site !== undefined && sites.has(site)) {
      r.depth = Math.max(1, r.depth);
      sites.get(site).gates.push(r);
    } else if (rootZones.length) {
      rootZones[0].members.push(r);   // 사이트에 닿지 않는 장비는 WAN 상자에 둔다
    }
  }
  for (const s of sites.values()) s.maxDepth = Math.max(...s.zones.map((z) => z.depth), ...s.gates.map((g) => g.depth));

  const isDot = (r) => r.n.role === "switch";
  const chipW = (r, siteName) => {
    r.label = shortLabel(r.n.label || r.id, siteName);
    if (isGate(r.n) || r.n.role === "router") return Math.round(textWidth(r.label, D.font) + 38);
    return Math.max(D.hostMin, Math.min(D.hostMax, Math.round(textWidth(r.label, D.font) + 30)));
  };

  // 구역 안: 칩을 한 열로 쌓는다. 스위치는 왼쪽 자리의 점이고, 그 스위치에 달린 칩이 점 아래로 이어진다. 좌표는 구역 왼쪽 위 기준
  function layoutZone(z, siteName) {
    const dots = z.members.filter(isDot);
    const chips = z.members.filter((r) => !isDot(r));
    z.transit = chips.length === 0;
    z.label = shortLabel(z.meta.name, siteName);
    for (const r of chips) r.w = chipW(r, siteName);
    const colW = Math.max(0, ...chips.map((r) => r.w));
    const taken = new Set();
    const groups = dots.map((d) => {
      const rows = chips.filter((r) => !taken.has(r) && r.nbr.includes(d.id));
      rows.sort((a, b) => (a.n.role === "router" ? 0 : 1) - (b.n.role === "router" ? 0 : 1));   // 라우터가 위(위쪽 방화벽을 본다)
      rows.forEach((r) => taken.add(r));
      return { head: d, rows };
    });
    let y = D.zoneTop;
    const place = (r, head) => {
      Object.assign(r, { x: D.rail + colW / 2, y: y + D.chipH / 2, w: colW, h: D.chipH, parent: head ? head.id : null, zone: z });
      y += D.chipH + D.rowGap;
    };
    for (const r of chips.filter((c) => !taken.has(c))) place(r, null);
    groups.forEach((g, i) => {
      const top = y;
      if (g.rows.length) g.rows.forEach((r) => place(r, g.head));
      else y += D.dot + 4 + D.rowGap;
      Object.assign(g.head, { x: D.rail / 2, y: top + (g.rows.length ? D.chipH : D.dot + 4) / 2, w: D.dot, h: D.dot, rail: true, order: i, zone: z });
    });
    z.labelW = Math.round(textWidth(z.label, 12.5));
    z.w = Math.max(D.rail + Math.max(colW, 24) + D.zonePad, z.labelW + 22);
    z.h = y - D.rowGap + D.zonePad;
  }
  // WAN 상자: 장비를 가로로 늘어놓는다
  function layoutRoot(z) {
    z.label = z.meta.name;
    let x = D.zonePad;
    for (const r of z.members) {
      const w = isDot(r) ? D.dot : chipW(r, null), h = isDot(r) ? D.dot : D.chipH;
      Object.assign(r, { x: x + w / 2, y: D.zoneTop + D.chipH / 2, w, h, zone: z });
      x += w + D.colGap;
    }
    z.w = Math.max(x - D.colGap + D.zonePad, Math.round(textWidth(z.label, 12)) + 22);
    z.h = D.zoneTop + D.chipH + D.zonePad;
  }
  for (const s of sites.values()) s.zones.forEach((z) => layoutZone(z, s.name));
  rootZones.forEach(layoutRoot);

  const all = [...sites.values()];
  const deep = all.filter((s) => s.maxDepth > 1);
  const rowH = (list, d) => Math.max(0, ...list.flatMap((s) => s.zones.filter((z) => z.depth === d && !z.inline).map((z) => z.h)));

  // 사이트 상자 안 자리(상자 왼쪽 위 기준). 방화벽은 그 깊이의 행 위 틈에 놓는다
  function layoutSite(s, peers) {
    const rows = [];
    for (let d = 1; d <= s.maxDepth; d++) {
      const zs = s.zones.filter((z) => z.depth === d).sort((a, b) => b.meta.level - a.meta.level);
      const inline = d < s.maxDepth && zs.length > 0 && zs.every((z) => z.transit);   // 단말이 없는 중계 구역뿐인 행
      if (inline) zs.forEach((z) => (z.inline = true));
      rows.push({ d, zs, inline, w: inline ? 0 : zs.reduce((a, z) => a + z.w, 0) + D.zoneGap * Math.max(0, zs.length - 1) });
    }
    s.gates.forEach((g) => Object.assign(g, { w: chipW(g, s.name), h: D.chipH, gate: true }));
    const inner = Math.max(...rows.map((r) => r.w), 150);
    s.w = inner + 2 * D.sitePad;
    let y = 0, carry = [];   // carry: 다음 행의 틈에 함께 놓을 것(앞 행의 방화벽과 중계 스위치)
    for (const row of rows) {
      const gates = s.gates.filter((g) => g.depth === row.d);
      if (row.inline) {
        carry.push(...gates, ...row.zs.flatMap((z) => z.members));
        continue;
      }
      const gateY = y + D.gutter / 2;
      y += D.gutter + (row.zs.some((z) => z.meta.level === 0) ? D.skyGap : 0);   // 우주 구간(L0) 위에는 우주 링크의 자리를 둔다
      let x = D.sitePad + (inner - row.w) / 2;
      for (const z of row.zs) {
        Object.assign(z, { x, y });
        x += z.w + D.zoneGap;
      }
      for (const g of gates) {
        const kids = row.zs.filter((z) => z.members.some((m) => g.nbr.includes(m.id)));
        const cx = kids.length ? kids.reduce((a, z) => a + z.x + z.w / 2, 0) / kids.length : s.w / 2;
        Object.assign(g, { x: cx, y: gateY });
      }
      gates.sort((a, b) => a.x - b.x);
      for (let i = 1; i < gates.length; i++) {   // 같은 틈의 방화벽이 겹치지 않게 민다
        const min = gates[i - 1].x + (gates[i - 1].w + gates[i].w) / 2 + 12;
        if (gates[i].x < min) gates[i].x = min;
      }
      if (carry.length) {   // 앞 행의 방화벽 → 중계 스위치 → 이 행의 방화벽을 한 줄로
        const line = [...carry, ...gates];
        let edge = gates.length ? gates[0].x - gates[0].w / 2 : s.w / 2;
        for (const c of [...carry].reverse()) {
          const w = isDot(c) ? D.dot : c.w, h = isDot(c) ? D.dot : D.chipH;
          Object.assign(c, { x: edge - D.chain - w / 2, y: gateY, w, h });
          edge = c.x - w / 2;
          if (isDot(c)) s.inline.push(c);
        }
        const shift = Math.max(0, D.sitePad - edge);   // 왼쪽으로 넘치면 줄 전체를 오른쪽으로 민다
        if (shift) line.forEach((c) => (c.x += shift));
        const right = Math.max(...line.map((c) => c.x + c.w / 2)) + D.sitePad;
        if (right > s.w) s.w = right;
        carry = [];
      }
      y += rowH(peers, row.d);
    }
    s.h = y + D.sitePad;
  }

  // 구역 안 좌표를 사이트 좌표로 옮긴다
  function settle(s, ox, oy) {
    Object.assign(s, { x: ox, y: oy });
    for (const z of s.zones) {
      if (z.inline) continue;
      z.x += ox;
      z.y += oy;
      for (const r of z.members) {
        r.x += z.x;
        r.y += z.y;
        if (r.rail) Object.assign(r, { gapX: z.x - 5, zTop: z.y, zBot: z.y + z.h });   // 구역 왼쪽 틈의 세로줄 하나를 함께 쓴다
      }
    }
    for (const g of [...s.gates, ...s.inline]) {
      g.x += ox;
      g.y += oy;
    }
  }

  all.forEach((s) => layoutSite(s, s.maxDepth > 1 ? deep : [s]));
  const mainW = all.reduce((a, s) => a + s.w, 0) + D.siteGap * Math.max(0, all.length - 1);
  const rootW = rootZones.reduce((a, z) => a + z.w, 0) + D.zoneGap * Math.max(0, rootZones.length - 1);

  // 위: 사업자 WAN(가운데)
  let rx = Math.max(0, (mainW - rootW) / 2), bandH = 0;
  for (const z of rootZones) {
    z.members.forEach((r, i) => {   // WAN 장비마다 상자 아래에 가로줄 하나: 기관의 경계 방화벽으로 가는 링크가 이 줄을 따라간다
      r.x += rx;
      Object.assign(r, { busY: z.h + 4 + i * 4, busI: i, busN: z.members.length });
    });
    Object.assign(z, { x: rx, y: 0 });
    rx += z.w + D.zoneGap;
    bandH = Math.max(bandH, z.h);
  }
  // 아래: 기관을 나란히
  let mx = Math.max(0, (rootW - mainW) / 2);
  const mainY = bandH + (bandH ? D.bandGap : 0) + D.siteTab;
  for (const s of all) {
    settle(s, mx, mainY);
    mx += s.w + D.siteGap;
  }
  const W = Math.max(mainW, rootW);
  const H = Math.max(bandH, ...all.map((s) => s.y + s.h));

  const placed = new Map([...N.values()].filter((r) => r.x !== undefined).map((r) => [r.id, r]));
  const out = {
    size: [Math.ceil(W), Math.ceil(H)],
    nodes: placed,
    zones: [...zones.values()].filter((z) => z.x !== undefined),
    sites: all.map((s) => ({ id: s.id, x: s.x, y: s.y, w: s.w, h: s.h,
      title: ((model.sites || []).find((t) => t.id === s.id)
        || (model.sites || []).find((t) => (t.text || "").startsWith(s.name)) || { text: s.name }).text })),
    links: [],
  };
  const seen = {};
  for (const l of model.links) {
    const a = placed.get(l.a), b = placed.get(l.b);
    if (!a || !b) continue;
    const key = [l.a, l.b].sort().join("|");
    seen[key] = (seen[key] || 0) + 1;
    out.links.push({ ...l, ...route(a, b, seen[key] - 1, placed) });
  }
  return out;
}

// 링크 곡선. { d: 경로, start: 경로가 시작하는 노드 ID }
function route(a, b, dup, placed) {
  const r = D.corner;
  // 1) 스위치 점과 그 줄기에 달린 칩: 점에서 내려와 칩 왼쪽으로 꺾는다
  const [head, leaf] = a.parent === b.id ? [b, a] : b.parent === a.id ? [a, b] : [null, null];
  if (head) {
    const lx = leaf.x - leaf.w / 2;
    if (Math.abs(leaf.y - head.y) < 2) return { start: head.id, d: `M${head.x + head.w / 2},${head.y} L${lx},${leaf.y}` };
    const dir = Math.sign(leaf.y - head.y);
    return { start: head.id, d: `M${head.x},${head.y + dir * head.h / 2} L${head.x},${leaf.y - dir * r} Q${head.x},${leaf.y} ${head.x + r},${leaf.y} L${lx},${leaf.y}` };
  }
  // 2) 같은 구역의 스위치 점끼리(링): 구역 왼쪽 바깥으로 휘는 호
  if (a.rail && b.rail && a.zone === b.zone) {
    const [u, v] = a.y < b.y ? [a, b] : [b, a];
    const x = u.x - u.w / 2, bulge = Math.min(15, 7 + (v.y - u.y) * 0.12);
    return { start: u.id, d: `M${x},${u.y} C${x - bulge},${u.y} ${x - bulge},${v.y} ${x},${v.y}` };
  }
  // 3) 같은 줄: 사이에 다른 노드가 없으면 곧게, 있으면 위로 넘어간다
  if (Math.abs(a.y - b.y) < 6) {
    const [p, q] = a.x <= b.x ? [a, b] : [b, a];
    const blocked = [...placed.values()].some((o) => o !== p && o !== q && Math.abs(o.y - p.y) < o.h && o.x > p.x && o.x < q.x);
    if (!blocked) {
      const x1 = p.x + p.w / 2, x2 = q.x - q.w / 2, bow = dup * 9;
      return { start: p.id, d: bow ? `M${x1},${p.y} Q${(x1 + x2) / 2},${p.y + bow * 2} ${x2},${q.y}` : `M${x1},${p.y} L${x2},${q.y}` };
    }
    const y0 = p.y - p.h / 2, yc = y0 - 20;
    return { start: p.id, d: `M${p.x},${y0} C${p.x},${yc} ${q.x},${yc} ${q.x},${q.y - q.h / 2}` };
  }
  const [u, v] = a.y < b.y ? [a, b] : [b, a];
  // 4) WAN 장비 → 기관의 경계 방화벽: WAN 상자 아래의 가로줄을 따라가 방화벽 위에서 내려온다
  if (u.busY !== undefined && v.gate) {
    const x = v.x + (u.busI - (u.busN - 1) / 2) * 8, y0 = u.y + u.h / 2, yv = v.y - v.h / 2, by = u.busY;
    const dir = Math.sign(x - u.x) || 1;
    if (Math.abs(x - u.x) < 2 * r) return { start: u.id, d: `M${u.x},${y0} L${x},${yv}` };
    return { start: u.id, d: `M${u.x},${y0} L${u.x},${by - r} Q${u.x},${by} ${u.x + dir * r},${by} L${x - dir * r},${by} Q${x},${by} ${x},${by + r} L${x},${yv}` };
  }
  // 5) 위아래. 스위치 점은 줄기와 칩이 위아래를 막고 있으므로 구역 왼쪽 틈으로 드나든다
  let d, x1, y1, x2, y2, tail = "";
  if (u.rail) {
    d = `M${u.x - u.w / 2},${u.y} L${u.gapX + r},${u.y} Q${u.gapX},${u.y} ${u.gapX},${u.y + r} L${u.gapX},${u.zBot}`;
    [x1, y1] = [u.gapX, u.zBot];
  } else {
    [x1, y1] = [u.x, u.y + u.h / 2];
    d = `M${x1},${y1}`;
  }
  if (v.rail) {
    tail = ` L${v.gapX},${v.y - r} Q${v.gapX},${v.y} ${v.gapX + r},${v.y} L${v.x - v.w / 2},${v.y}`;
    [x2, y2] = [v.gapX, v.zTop];
  } else {
    [x2, y2] = [v.x, v.y - v.h / 2];
    // 구역의 첫 줄 칩으로 위에서 들어올 때는 구역 이름 오른쪽으로 들어간다(이름을 긋지 않는다)
    const z = v.zone;
    if (z && z.labelW && y2 - z.y < D.zoneTop + 2) x2 = Math.max(x2, Math.min(v.x + v.w / 2 - 12, z.x + 8 + z.labelW + 12));
  }
  const my = (y1 + y2) / 2;
  return { start: u.id, d: `${d} C${x1},${my} ${x2},${my} ${x2},${y2}${tail}` };
}

// ---------------------------------------------------------------- 그리기
const GLYPH = {
  switch: "M3 6h9M9.5 3.5 12 6 9.5 8.5M13 10H4M6.5 7.5 4 10l2.5 2.5",
  router: "M8 2.5a5.5 5.5 0 1 0 0 11a5.5 5.5 0 1 0 0-11M8 5v6M5 8h6",
  firewall: "M2.5 3.5h11v9h-11zM2.5 6.5h11M2.5 9.5h11M6 3.5v3M10 3.5v3M8 6.5v3M6 9.5v3M10 9.5v3",
  dish: "M3 3.2a6.6 6.6 0 0 0 9.4 8.6M7.2 7.8 11.4 3.4M12.4 2.6v.1M7.6 11.4 6.4 13.8h4.6",       // 지상국 안테나
  sat: "M6 6h4v4H6zM1.5 7h3.5v2H1.5zM11 7h3.5v2H11zM8 10v2.2M5.8 13.6a2.9 2.9 0 0 1 4.4 0",   // 위성(본체와 태양전지판)
};

function glyph(kind) {
  const s = svg("svg", { viewBox: "0 0 16 16", class: "g-glyph", "aria-hidden": "true" });
  s.append(svg("path", { d: GLYPH[kind], fill: "none", stroke: "currentColor", "stroke-width": 1.4, "stroke-linecap": "round", "stroke-linejoin": "round" }));
  return s;
}

const kindOf = (n) => (n.role === "firewall" ? "firewall" : n.role === "switch" ? "switch" : n.role === "router" ? "router" : "host");
const easeInOut = (k) => (k < 0.5 ? 2 * k * k : 1 - ((-2 * k + 2) ** 2) / 2);

export function createGraph(host, model, opts = {}) {
  const L = layout(model);
  const [W, H] = L.size;
  const zoneName = (id) => (model.zones && model.zones[id]) || id || "";
  const colorOf = opts.colorOf || (() => "#8a99ab");

  const world = el("div", { class: "g-world", style: `width:${W}px;height:${H}px` });
  const edges = svg("svg", { class: "g-edges", width: W, height: H, viewBox: `0 0 ${W} ${H}` });
  const gLinks = svg("g"), gComets = svg("g");
  edges.append(gLinks, gComets);
  const tip = el("div", { class: "g-tip hidden", role: "tooltip" });
  const tools = el("div", { class: "g-tools" },
    el("button", { title: "Fit all (double-click an empty area)", onclick: () => fit(true) }, "Fit"),
    el("button", { title: "Zoom in", "aria-label": "Zoom in", onclick: () => zoomBy(1.25) }, "+"),
    el("button", { title: "Zoom out", "aria-label": "Zoom out", onclick: () => zoomBy(0.8) }, "−"));

  for (const s of L.sites) {
    const [name, ...rest] = String(s.title).split(" · ");
    world.append(el("div", { class: "g-site", style: `left:${s.x}px;top:${s.y}px;width:${s.w}px;height:${s.h}px` },
      el("span", { class: "g-site-name", title: s.title, style: `max-width:${s.w - 4}px` },
        el("b", {}, name), rest.length ? el("i", {}, rest.join(" · ")) : "")));
  }
  for (const z of L.zones) {
    const space = z.meta.level === 0;   // 우주 구간: 하늘 바탕과 위성 표지로 지상 구역과 구분한다
    world.append(el("div", { class: `g-zone${z.meta.site === null ? " root" : ""}${space ? " space" : ""}`, "data-level": String(z.meta.level ?? ""),
      "data-zone": z.id, "data-site": z.meta.site || "",
      title: opts.zoneTitle ? opts.zoneTitle(z.id) : zoneName(z.id),
      style: `left:${z.x}px;top:${z.y}px;width:${z.w}px;height:${z.h}px;--i:${z.depth || 0}` },
    el("span", { class: "g-zone-name" }, space ? glyph("sat") : "", z.label)));
  }
  world.append(edges);

  const LINK = new Map();   // 링크 ID → { el, a, b, start, len, load, timer }
  for (const l of L.links) {
    const radio = /space|radio|rf/i.test(l.channel || "");
    const p = svg("path", { d: l.d, class: `g-link${radio ? " radio" : ""}`, "data-id": l.id });
    const t = svg("title");
    const len = l.length_m >= 1000 ? `${l.length_m / 1000} km` : `${l.length_m} m`;
    t.textContent = `${l.id} · ${L.nodes.get(l.a).n.label} ↔ ${L.nodes.get(l.b).n.label} · ${l.channel} · ${len}`;
    p.append(t);
    gLinks.append(p);
    LINK.set(l.id, { el: p, a: l.a, b: l.b, start: l.start, load: 0, width: 0, cnt: 0, pps: 0, tag: null, title: t, base: t.textContent });
  }

  const NODE = new Map();   // 노드 ID → { el, badge, r(자리) }
  for (const r of L.nodes.values()) {
    const kind = kindOf(r.n);
    const badge = el("b", { class: "g-badge hidden" });
    const dot = kind === "switch" && r.w <= D.dot;
    const cls = `g-node ${kind}${dot ? " dot" : ""}${r.n.realization === "docker" ? " docker" : ""}`;
    const b = el("button", { class: cls, "data-id": r.id, "aria-label": r.n.label || r.id,
      style: `left:${r.x - r.w / 2}px;top:${r.y - r.h / 2}px;width:${r.w}px;height:${r.h}px;--i:${r.depth}` });
    if (kind === "host") b.append(el("i", { class: "g-dot" }), el("span", { class: "g-label" }, r.label));
    else if (kind === "switch") { if (!dot) b.append(glyph("switch")); }
    else b.append(glyph(r.n.type === "DtGroundStation" ? "dish" : kind), el("span", { class: "g-label" }, r.label));
    b.append(badge);
    b.addEventListener("pointerenter", () => hover(r.id));
    b.addEventListener("pointerleave", () => hover(null));
    b.addEventListener("focus", () => hover(r.id));
    b.addEventListener("blur", () => hover(null));
    world.append(b);
    NODE.set(r.id, { el: b, badge, r, state: "" });
  }
  host.classList.add("graph");
  host.replaceChildren(world, tools, tip);

  // ------------------------------------------------------------ 확대·이동
  const view = { k: 1, x: 0, y: 0, auto: true };
  const apply = () => (world.style.transform = `translate(${view.x}px,${view.y}px) scale(${view.k})`);

  function fit(smooth) {
    const vw = host.clientWidth, vh = host.clientHeight;
    if (!vw || !vh) return;   // 접혀 있으면 펼칠 때 다시 맞춘다
    const k = Math.min((vw - 16) / W, (vh - 16) / H, 1.3);
    Object.assign(view, { k, x: (vw - W * k) / 2, y: (vh - H * k) / 2, auto: true });
    world.classList.toggle("smooth", !!smooth && !REDUCED_MOTION);
    apply();
  }

  function zoomAt(px, py, factor) {
    const k = Math.max(ZOOM_MIN, Math.min(ZOOM_MAX, view.k * factor));
    view.x = px - ((px - view.x) * k) / view.k;
    view.y = py - ((py - view.y) * k) / view.k;
    view.k = k;
    view.auto = false;
    apply();
  }

  function zoomBy(factor) {
    world.classList.toggle("smooth", !REDUCED_MOTION);
    zoomAt(host.clientWidth / 2, host.clientHeight / 2, factor);
  }

  host.addEventListener("wheel", (e) => {
    e.preventDefault();
    const box = host.getBoundingClientRect();
    world.classList.remove("smooth");
    zoomAt(e.clientX - box.left, e.clientY - box.top, Math.exp(-e.deltaY * 0.0015));
  }, { passive: false });

  let drag = null;
  host.addEventListener("pointerdown", (e) => {
    if (e.button !== 0 || e.target.closest(".g-tools")) return;
    drag = { x: e.clientX, y: e.clientY, vx: view.x, vy: view.y, moved: false, node: e.target.closest(".g-node") };
  });
  window.addEventListener("pointermove", (e) => {
    if (!drag) return;
    const dx = e.clientX - drag.x, dy = e.clientY - drag.y;
    if (!drag.moved && Math.hypot(dx, dy) < 4) return;
    if (!drag.moved) {
      drag.moved = true;
      host.classList.add("dragging");
      world.classList.remove("smooth");
      hover(null);
    }
    Object.assign(view, { x: drag.vx + dx, y: drag.vy + dy, auto: false });
    apply();
  });
  window.addEventListener("pointerup", () => {
    if (!drag) return;
    const { moved, node } = drag;
    drag = null;
    host.classList.remove("dragging");
    if (moved) return;
    if (node) pick(node.dataset.id);   // 끌지 않고 뗐으면 누른 것이다
    else pick(null);
  });
  host.addEventListener("dblclick", (e) => {
    if (!e.target.closest(".g-node, .g-tools")) fit(true);
  });
  host.addEventListener("keydown", (e) => {
    const node = e.target.closest && e.target.closest(".g-node");
    if (node && (e.key === "Enter" || e.key === " ")) {
      e.preventDefault();
      e.stopPropagation();
      pick(node.dataset.id);
    }
  });
  new ResizeObserver(() => {
    if (view.auto) fit(false);
  }).observe(host);

  // ------------------------------------------------------------ 올려 보기·고르기
  let selected = null;

  function hover(id) {
    if (drag && drag.moved) return;
    world.classList.toggle("focus", !!id);
    for (const [nid, nd] of NODE) nd.el.classList.toggle("hl", !!id && (nid === id || nd.r.nbr.includes(id)));
    for (const lk of LINK.values()) lk.el.classList.toggle("hl", !!id && (lk.a === id || lk.b === id));
    if (!id) {
      tip.classList.add("hidden");
      return;
    }
    const nd = NODE.get(id), n = nd.r.n;
    const where = n.realization === "docker" ? "Real container" : "INET simulation";
    const plain = opts.describe ? opts.describe(id) : null;   // 쉬운 풀이(explain.yaml): 무엇·하는 일
    tip.replaceChildren(
      el("b", {}, n.label || id),
      ...(plain && plain.what !== n.label ? [el("em", { class: "g-tip-what" }, plain.what)] : []),
      ...(plain ? [el("span", { class: "g-tip-does" }, plain.does)] : []),
      el("span", { class: "mono" }, [id, n.ip].filter(Boolean).join("  ")),
      el("span", {}, [zoneName(n.zone), where, nd.state].filter(Boolean).join(", ")));
    tip.classList.remove("hidden");
    const box = host.getBoundingClientRect(), nb = nd.el.getBoundingClientRect();
    const left = Math.max(6, Math.min(box.width - tip.offsetWidth - 6, nb.left - box.left + nb.width / 2 - tip.offsetWidth / 2));
    const below = nb.bottom - box.top + 8;
    const top = below + tip.offsetHeight > box.height ? nb.top - box.top - tip.offsetHeight - 8 : below;
    tip.style.left = `${left}px`;
    tip.style.top = `${Math.max(6, top)}px`;
  }

  function select(id) {
    selected = id && NODE.has(id) ? id : null;
    for (const [nid, nd] of NODE) nd.el.classList.toggle("sel", nid === selected);
  }

  function pick(id) {
    select(id);
    if (opts.onSelect) opts.onSelect(selected);
  }

  // ------------------------------------------------------------ 경로 표시(흐름·패킷 행)
  function pathBetween(src, dst) {   // 너비 우선 최단 경로. 서버(networkx)와 같은 뜻이다
    if (!NODE.has(src) || !NODE.has(dst)) return null;
    const prev = new Map([[src, null]]);
    const queue = [src];
    while (queue.length) {
      const cur = queue.shift();
      if (cur === dst) break;
      for (const [lid, lk] of LINK) {
        const next = lk.a === cur ? lk.b : lk.b === cur ? lk.a : null;
        if (next && !prev.has(next)) {
          prev.set(next, { node: cur, link: lid });
          queue.push(next);
        }
      }
    }
    if (!prev.has(dst)) return null;
    const links = [], nodes = [dst];
    for (let p = prev.get(dst); p; p = prev.get(p.node)) {
      links.push(p.link);
      nodes.push(p.node);
    }
    return { links, nodes };
  }

  function clearPath() {
    world.classList.remove("pathing");
    world.removeAttribute("data-tone");
    world.querySelectorAll(".on-path, .end").forEach((e) => e.classList.remove("on-path", "end"));
  }

  function showPath(src, dst, tone = "idle", linkIds = null) {
    clearPath();
    const p = pathBetween(src, dst);
    const links = linkIds && linkIds.length ? linkIds : p && p.links;
    if (!links) return;
    world.classList.add("pathing");
    world.dataset.tone = tone;
    const on = new Set([src, dst]);
    for (const id of links) {
      const lk = LINK.get(id);
      if (!lk) continue;
      lk.el.classList.add("on-path");
      on.add(lk.a).add(lk.b);
    }
    for (const id of on) if (NODE.has(id)) NODE.get(id).el.classList.add("on-path");
    for (const id of [src, dst]) if (NODE.has(id)) NODE.get(id).el.classList.add("end");
  }

  // ------------------------------------------------------------ 패킷 움직임
  const comets = [];
  let ticking = false;

  function restart(node, cls) {   // 같은 애니메이션을 처음부터 다시
    node.classList.remove(cls);
    void node.offsetWidth;
    node.classList.add(cls);
  }

  function packet(pkt) {
    if (pkt.proto === "drop") {
      const fw = NODE.get((pkt.sites || [])[0]);
      if (fw && !REDUCED_MOTION && host.clientWidth) restart(fw.el, "hit");
      return;
    }
    if (!pkt.path || !pkt.path.length) return;
    const color = colorOf(pkt.proto);
    const segs = [];
    let cur = pkt.src, whole = NODE.has(cur);
    for (const id of pkt.path) {
      const lk = LINK.get(id);
      if (!lk) {
        whole = false;
        continue;
      }
      lk.load += 1;
      lk.cnt += 1;
      lk.el.style.setProperty("--c", color);
      lk.el.classList.add("hot");
      clearTimeout(lk.timer);
      lk.timer = setTimeout(() => lk.el.classList.remove("hot"), FLASH_MS);
      if (whole && (lk.a === cur || lk.b === cur)) {
        segs.push({ lk, back: lk.start !== cur });
        cur = lk.a === cur ? lk.b : lk.a;
      } else {
        whole = false;
      }
    }
    if (!whole || REDUCED_MOTION || !host.clientWidth || comets.length >= MAX_COMETS) return;
    let total = 0;
    for (const s of segs) {
      if (s.lk.len === undefined) s.lk.len = s.lk.el.getTotalLength();
      total += s.lk.len;
    }
    const dot = svg("g", { class: "g-comet" });
    dot.append(svg("circle", { r: 9, fill: color, opacity: 0.22 }), svg("circle", { r: 4, fill: color }), svg("circle", { r: 1.6, fill: "#fff", opacity: 0.9 }));
    gComets.append(dot);
    comets.push({ dot, segs, total, t0: performance.now(), dur: Math.max(260, Math.min(1500, total / COMET_SPEED)), dst: cur });
    if (!ticking) {
      ticking = true;
      requestAnimationFrame(tick);
    }
  }

  function tick(now) {
    for (let i = comets.length - 1; i >= 0; i--) {
      const c = comets[i];
      const k = Math.max(0, Math.min(1, (now - c.t0) / c.dur));
      let at = easeInOut(k) * c.total;
      let seg = c.segs[c.segs.length - 1];
      for (const s of c.segs) {
        if (at <= s.lk.len) {
          seg = s;
          break;
        }
        at -= s.lk.len;
      }
      const pt = seg.lk.el.getPointAtLength(seg.back ? seg.lk.len - Math.min(at, seg.lk.len) : Math.min(at, seg.lk.len));
      c.dot.setAttribute("transform", `translate(${pt.x.toFixed(1)},${pt.y.toFixed(1)})`);
      if (k >= 1) {
        c.dot.remove();
        comets.splice(i, 1);
        const nd = NODE.get(c.dst);
        if (nd && !nd.el.classList.contains("ping")) {
          nd.el.classList.add("ping");
          setTimeout(() => nd.el.classList.remove("ping"), 520);
        }
      }
    }
    if (comets.length) requestAnimationFrame(tick);
    else ticking = false;
  }

  // 링크 초당 패킷: 1초마다 센 수를 링크 가운데 꼬리표로. 바쁜 링크 RATE_TAGS개만 보인다(관제 화면처럼)
  const RATE_TAGS = 14;
  function rateTag(lk) {
    if (!lk.tag) {
      const mid = lk.el.getPointAtLength(lk.el.getTotalLength() / 2);
      lk.tag = el("span", { class: "g-rate hidden", style: `left:${mid.x}px;top:${mid.y}px` });
      world.append(lk.tag);
    }
    return lk.tag;
  }
  setInterval(() => {
    const busy = [];
    for (const lk of LINK.values()) {
      lk.pps = lk.cnt;
      lk.cnt = 0;
      if (lk.pps) busy.push(lk);
      else if (lk.tag && !lk.tag.classList.contains("hidden")) lk.tag.classList.add("hidden");
      lk.title.textContent = lk.pps ? `${lk.base} · now ${lk.pps} packets/s` : lk.base;
    }
    busy.sort((a, b) => b.pps - a.pps);
    busy.forEach((lk, i) => {
      if (!host.clientWidth) return;
      const tag = rateTag(lk);
      tag.classList.toggle("hidden", i >= RATE_TAGS);
      tag.textContent = `${lk.pps >= 1000 ? `${(lk.pps / 1000).toFixed(1)}k` : lk.pps}/s`;
      tag.style.setProperty("--c", getComputedStyle(lk.el).getPropertyValue("--c") || "");
    });
  }, 1000);

  // 최근 트래픽이 많은 링크일수록 굵다
  setInterval(() => {
    for (const lk of LINK.values()) {
      if (!lk.load && !lk.width) continue;
      lk.load = lk.load < 0.05 ? 0 : lk.load * LOAD_DECAY;
      const width = Math.round(Math.min(2.5, Math.log2(1 + lk.load) * 0.5) * 4) / 4;
      if (width !== lk.width) {
        lk.width = width;
        lk.el.style.setProperty("--load", width);
      }
    }
  }, 1000);

  // ------------------------------------------------------------ 상태
  function setStatus(s) {
    const drops = s.drops || {};
    for (const [id, nd] of NODE) {
      if (id in (s.containers || {})) {
        const up = s.containers[id].startsWith("Up"), wired = s.wired && s.wired[id];
        nd.state = !up ? "Container off" : wired ? "Running" : "Not connected";
        nd.el.classList.toggle("ok", up && !!wired);
        nd.el.classList.toggle("warn", up && !wired);
        nd.el.classList.toggle("bad", !up);
      }
      const n = drops[id] || 0;
      if (nd.r.n.role === "firewall" || n) {
        nd.badge.classList.toggle("hidden", !n);
        nd.badge.textContent = n > 999 ? "999+" : String(n);
        nd.badge.title = `${n} blocked in this run`;
        if (n) nd.state = `${n} blocked`;
      }
    }
  }

  // 우주 링크: 위성이 지평선 위에 있을 때만 도달한다. 지상국 안테나·RF와 우주 구간 사이의 틈에 지금 상태를 적는다
  const radios = [...LINK.values()].filter((lk) => lk.el.classList.contains("radio"));
  const radioTags = radios.map((lk) => {
    const a = L.nodes.get(lk.a), b = L.nodes.get(lk.b), [up, low] = a.y <= b.y ? [a, b] : [b, a];
    const gapTop = up.y + up.h / 2, gapBot = low.y - low.h / 2 - D.zoneTop;   // 위 노드의 아래 끝 ~ 아래 구역의 위 끝
    const tag = el("span", { class: "g-linktag side", style: `left:${up.x + 14}px;top:${(gapTop + gapBot) / 2}px` });
    world.append(tag);
    return tag;
  });
  const skies = [...world.querySelectorAll(".g-zone.space")];

  function setRadio(live, text) {
    for (const lk of radios) lk.el.classList.toggle("live", live);
    for (const z of skies) z.classList.toggle("live", live);
    for (const tag of radioTags) {
      tag.classList.toggle("live", live);
      if (tag.textContent !== text) tag.textContent = text;
    }
  }

  // 침해 가정: 공격자가 확보했다고 가정하는 영역의 구역에 붉은 점선 테두리를 친다. a가 없으면 지운다
  // a: { site, zone(그 구역만), skip: [뺄 구역] }
  function setBreach(a) {
    for (const z of world.querySelectorAll(".g-zone[data-zone]")) {
      const on = !!a && (a.zone ? z.dataset.zone === a.zone : z.dataset.site === a.site && !(a.skip || []).includes(z.dataset.zone));
      z.classList.toggle("breach", on);
    }
  }

  function setFailed(ids) {
    for (const [id, nd] of NODE) nd.el.classList.toggle("flow-fail", ids.has(id));
  }

  fit(false);
  if (!REDUCED_MOTION) {
    world.classList.add("intro");
    setTimeout(() => world.classList.remove("intro"), 1400);
  }
  return { packet, setStatus, setFailed, setRadio, setBreach, showPath, clearPath, select, fit: () => fit(true), has: (id) => NODE.has(id) };
}
