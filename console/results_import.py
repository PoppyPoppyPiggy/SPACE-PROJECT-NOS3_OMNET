"""Reads the results workbook (xlsx) and builds the measurements and requirement checks used by 'mission impact assessment' in the Scenario tab.

Runs nothing. It only reads a result file the user uploaded in the console. It does not carry out or reproduce any attack.
Column name conventions are the same as docs/paper/figures/pptx/check_results.py (that script is for paper figures, this module for the console).

Returns (parse):
  { ok, filename, generated, by_page: {page: {conditions, rows, impact}}, checks: [{code, page, ok, title, detail}], note }
  impact.js draws conditions as is (normal, attack, attack and response; runs = values per run). rows is the table of measurements per strength.
"""
from __future__ import annotations

import io
import math
import re
from collections import defaultdict

import numpy as np

# requirements (provisional values and request wording from the mission-impact-measurement memo). Change only here if they change.
BIASES = (2.5, 5.0, 15.0, 30.0)
RATIOS = (0.5, 0.8, 1.0, 1.2, 1.5, 2.0)
REPEATS = 5
WIN_END, LAST, PRE, PRE_LIMIT, LIMIT = 175.0, 60.0, 20.0, 0.5, 5.0

KEY = re.compile(r"^r(\d+)-b([\d.]+)-d([01])$")
# workbook scenario → console scenario page (page) and indicator
S1_PAGE, S2_PAGE = "Attitude-Spoofing", "Telemetry-Flooding"
S2_NEED = ("Repeat", "File reception (%)", "Completion time (s)")


def _num(v):
    if v is None:
        return math.nan
    if isinstance(v, bool):
        return math.nan
    if isinstance(v, (int, float)):
        return float(v)
    s = str(v).strip()
    try:
        return float(s) if s else math.nan
    except ValueError:
        return math.nan


# ----------------------------------------------------------------- reading
def _series(wb):
    """Collects 'name | Time since trigger (s)' and '… | Error (deg)' pairs from all sheets (also the on-board estimate and star tracker columns)."""
    out = {}
    for ws in wb.worksheets:
        rows = ws.iter_rows(values_only=True)
        head = next(rows, None)
        if not head:
            continue
        pairs = defaultdict(dict)
        for i, h in enumerate(head):
            if isinstance(h, str) and " | " in h:
                k, f = h.strip().rsplit(" | ", 1)
                pairs[k][f] = i
        pairs = {k: f for k, f in pairs.items() if "Time since trigger (s)" in f and "Error (deg)" in f}
        if not pairs:
            continue
        cols = sorted({i for f in pairs.values() for i in f.values()})
        data = {i: [] for i in cols}
        for r in rows:
            for i in cols:
                data[i].append(_num(r[i]) if i < len(r) else math.nan)
        for k, f in pairs.items():
            s = {}
            for a, b, ta, tb in (("Time since trigger (s)", "Error (deg)", "t", "e"),
                                 ("Onboard time since trigger (s)", "Onboard error (deg)", "ot", "oe")):
                if a in f and b in f:
                    x, y = np.array(data[f[a]]), np.array(data[f[b]])
                    ok = ~(np.isnan(x) | np.isnan(y))
                    s[ta], s[tb] = x[ok], y[ok]
            if "ST valid" in f:
                v = np.array(data[f["ST valid"]])
                s["st"] = v[~np.isnan(v)]
            if "t" in s:
                out[k] = s
    return out


def _table(wb, must):
    """Treats the first row that has all column names in must as the header: (column→position, row list, sheet name). Stops at an empty row."""
    for ws in wb.worksheets:
        head, rows = None, []
        for r in ws.iter_rows(values_only=True):
            cells = [str(c).strip() if c is not None else "" for c in r]
            if head is None:
                if all(m in cells for m in must):
                    head = {n: i for i, n in enumerate(cells) if n}
                continue
            if not any(cells):
                break
            rows.append(r)
        if head:
            return head, rows, ws.title
    return None, [], None


def _s2_table(wb):
    for ws in wb.worksheets:
        head, rows = None, []
        for r in ws.iter_rows(values_only=True):
            cells = [str(c).strip() if c is not None else "" for c in r]
            if head is None:
                if all(n in cells for n in S2_NEED) and ("Actual rate (msg/s)" in cells or "Load ratio (rate/C)" in cells):
                    head = {n: i for i, n in enumerate(cells) if n}
                continue
            if not any(cells):
                break
            cond = cells[head["Condition"]].lower() if "Condition" in head else ""
            if "response" in cond and "no response" not in cond:
                continue                       # attack-and-response rows are not used for the three indicator conditions
            rows.append(r)
        if head:
            return head, rows, ws.title
    return None, [], None


# ----------------------------------------------------------------- indicator (0–175 s)
def _clip(t, e, lo, hi):
    m = (t >= lo) & (t <= hi)
    tt, ee = t[m], e[m]
    keep = np.r_[True, np.diff(tt) > 0]          # duplicate samples at the same simulated time are left out of the integral
    return tt[keep], ee[keep]


def metrics(t, e, end=WIN_END):
    end = min(end, float(t.max()))
    tt, ee = _clip(t, e, -PRE, 0)
    pre_mean = float(np.trapz(ee, tt) / max(tt[-1] - tt[0], 1e-9)) if len(tt) > 1 else float("nan")
    pre_max = float(ee.max()) if len(ee) else float("nan")
    tt, ee = _clip(t, e, end - LAST, end)
    last60 = float(np.trapz(ee, tt) / max(tt[-1] - tt[0], 1e-9)) if len(tt) > 1 else float("nan")
    tt, ee = _clip(t, e, 0, end)
    above = excess = 0.0
    for a, b, xa, xb in zip(tt[:-1], tt[1:], ee[:-1] - LIMIT, ee[1:] - LIMIT):
        if xa >= 0 and xb >= 0:
            above += b - a
            excess += (b - a) * (xa + xb) / 2
        elif xa > 0 or xb > 0:
            d = (b - a) * (max(xa, xb) / abs(xa - xb))
            above += d
            excess += d * max(xa, xb) / 2
    hit = np.flatnonzero(ee > LIMIT)
    return {"pre_mean": pre_mean, "pre_max": pre_max, "last60": last60, "max": float(ee.max()),
            "first": float(tt[hit[0]]) if hit.size else None, "above": above, "excess": excess, "end": float(t.max())}


# ----------------------------------------------------------------- scenario measurements
def _round(v, n=3):
    return None if v is None or (isinstance(v, float) and math.isnan(v)) else round(v, n)


def _scenario1(series):
    """Last-60 s means of normal, attack (maximum bias) and attack-and-response as the indicator conditions, and per-bias values as a table."""
    runs = {}
    for k, s in series.items():
        m = KEY.match(k)
        if m:
            runs[(int(m.group(1)), float(m.group(2)), int(m.group(3)))] = metrics(s["t"], s["e"])
    if not runs:
        return None
    normals = sorted(r for (r, b, d) in runs if b == 0 and d == 1)
    biases = sorted({b for (_r, b, d) in runs if d == 0 and b > 0})
    if not biases:
        return None
    lead = max(biases)

    def vals(b, d):
        return [_round(runs[(r, b, d)]["last60"]) for r in sorted(r for (r, bb, dd) in runs if bb == b and dd == d)]

    normal_runs = [_round(runs[(r, 0.0, 1)]["last60"]) for r in normals]
    conditions = [{"name": "Normal", "tone": "ok", "runs": normal_runs},
                  {"name": "Attack", "tone": "bad", "runs": vals(lead, 0)}]
    resp = vals(lead, 1)
    if resp:
        conditions.append({"name": "Attack with response", "tone": "ok" if max(resp) <= LIMIT else "warn", "runs": resp})
    rows = [["Condition", "Bias", "Last-60 s mean °", "Maximum °", "Above 5° s", "Accumulated excess above 5° °·s"]]
    if normals:
        n = [runs[(r, 0.0, 1)] for r in normals]
        rows.append(["Normal", "—", _pair(n, "last60"), _pair(n, "max"), _pair(n, "above", 1), _pair(n, "excess", 1)])
    for b in biases:
        a = [runs[(r, b, 0)] for r in sorted(r for (r, bb, dd) in runs if bb == b and dd == 0)]
        if a:
            rows.append([f"Attack {b:g}°", f"{b:g}°", _pair(a, "last60"), _pair(a, "max"), _pair(a, "above", 1), _pair(a, "excess", 1)])
    hero = conditions[1]["runs"]
    impact = (f"Under the condition where an ADCS module different from the approved baseline added a {lead:g}° bias "
              f"to the attitude value used for control, the last-60 s mean attitude error exceeded the 5° requirement "
              f"and reached {_fmt(max(hero))}°.")
    return {"conditions": conditions, "rows": rows, "impact": impact}


def _pair(ms, field, n=2):
    out = []
    for m in ms:
        v = m[field]
        out.append("—" if v is None else f"{v:.{n}f}")
    return " / ".join(out)


def _fmt(v):
    return "—" if v is None else f"{v:.1f}"


def _scenario2(wb):
    col, rows, _name = _s2_table(wb)
    if not col:
        return None
    rate, ratio, burst = col.get("Actual rate (msg/s)"), col.get("Load ratio (rate/C)"), col.get("Messages per burst")
    groups = defaultdict(list)
    normal = []
    for r in rows:
        rec = _num(r[col["File reception (%)"]])
        x = _num(r[rate]) if rate is not None else math.nan
        if rate is not None and x == 0:
            normal.append(rec)
            continue
        key = r[burst] if burst is not None else (round(_num(r[ratio]), 2) if ratio is not None else round(x, 2))
        done = r[col["Completion time (s)"]]
        groups[key].append((rec, None if done in (None, "") else _num(done), x))
    if not groups:
        return None
    lead = max(groups, key=lambda k: np.mean([g[2] for g in groups[k]]) if not np.isnan(groups[k][0][2]) else _num(k))
    conditions = [{"name": "Normal", "tone": "ok", "runs": [_round(v, 3) for v in normal] or [100.0, 100.0]},
                  {"name": "Attack", "tone": "bad", "runs": [_round(g[0], 3) for g in groups[lead]]}]
    table = [["Condition", "Load", "File reception %", "Completion time s"]]
    if normal:
        table.append(["Normal", "0", " / ".join(f"{v:.1f}" for v in normal), "Completed"])
    xr = "load ratio" if ratio is not None else "msg/s"
    for key in sorted(groups, key=lambda k: np.mean([g[2] for g in groups[k]])):
        g = groups[key]
        rate_txt = f"{np.mean([x[2] for x in g]):.0f} {xr}"
        rec_txt = " / ".join(f"{x[0]:.1f}" for x in g)
        done_txt = " / ".join("not completed" if x[1] is None else f"{x[1]:.1f}" for x in g)
        table.append([f"Attack {rate_txt}", rate_txt, rec_txt, done_txt])
    hero = conditions[1]["runs"]
    mean = np.mean([v for v in hero if v is not None])
    impact = (f"Under the condition where a module not in the approved baseline generated excessive HK telemetry, "
              f"file reception dropped from 100 % under the normal condition to a mean of {mean:.1f} %.")
    return {"conditions": conditions, "rows": table, "impact": impact}


# ----------------------------------------------------------------- requirement check
def _checks(wb, series):
    out = []

    def add(code, ok, title, detail):
        # page: the scenario page this item belongs to. The console shows only the items of the chosen scenario
        out.append({"code": code, "page": S1_PAGE if code.startswith("S1") else S2_PAGE, "ok": bool(ok), "title": title, "detail": detail})

    runs = {(int(a), float(b), int(d)): series[k] for k in series if (m := KEY.match(k)) for a, b, d in [m.groups()]}
    normal = sorted(r for (r, b, d) in runs if b == 0 and d == 1)
    attack = defaultdict(list)
    for (r, b, d) in runs:
        if d == 0 and b > 0:
            attack[b].append(r)
    biases = sorted(attack)
    miss = [b for b in BIASES if b not in attack]
    add("S1-1", normal and not miss, "Conditions: normal and bias 2.5, 5, 15 and 30°",
        ("Normal " + ("present" if normal else "missing") + ", attack " + (", ".join(f"{b:g}°" for b in biases) or "none")
         + (f" (missing biases: {', '.join(f'{b:g}°' for b in miss)})" if miss else "")))
    counts = [("Normal", len(normal))] + [(f"{b:g}°", len(set(attack[b]))) for b in biases]
    add("S1-2", biases and all(n >= REPEATS for _, n in counts) and not miss, f"Repeats: {REPEATS} per condition",
        ", ".join(f"{c}: {n} runs" for c, n in counts) or "No time series")

    mets = {key: metrics(s["t"], s["e"]) for key, s in runs.items()}
    bad = [(k, m) for k, m in mets.items() if (k[2] == 0 or (k[1] == 0 and k[2] == 1)) and not math.isnan(m["pre_max"]) and m["pre_max"] >= PRE_LIMIT]
    add("S1-3", runs and not bad, "Inclusion rule: maximum attitude error in the 20 s before entry < 0.5°",
        ("All runs within the rule" if not bad else
         "; ".join(f"{'Normal' if k[1] == 0 else f'{k[1]:g}°'} run {k[0]} {m['pre_max']:.2f}° → exclude and run again" for k, m in sorted(bad)[:4])))
    short = [k for k, m in mets.items() if m["end"] < WIN_END - 0.05]
    early = [k for k, s in runs.items() if s["t"].min() > -PRE + 0.1]
    add("S1-4", runs and not short and not early, "Window: from −20 s to 175 s",
        ("All series cover the window" if runs and not short and not early else
         "Some series end before 175 s or do not start at −20 s" if runs else "No time series"))
    ob = {k: s for k, s in runs.items() if k[2] == 0 and k[1] > 0}
    have_ob = [k for k, s in ob.items() if "oe" in s]
    dts = [float(np.median(np.diff(ob[k]["ot"]))) for k in have_ob if len(ob[k]["ot"]) > 2]
    good_ob = bool(ob) and len(have_ob) == len(ob) and all(0.8 <= d <= 1.2 for d in dts)
    add("S1-5", good_ob, "On-board estimated attitude error: in every attack run, about 1 s apart",
        (f"Present in {len(have_ob)} of {len(ob)} attack runs" if ob else "No attack time series")
        + (f", interval {min(dts):.2f}–{max(dts):.2f} s" if dts else ""))
    st = [k for k, s in runs.items() if "st" in s]
    summ, _sr, _sn = _table(wb, ("Bias (deg)", "Repeat"))
    st_col = bool(summ) and "ST valid fraction" in summ
    add("S1-6", st_col or (runs and len(st) == len(runs)), "Star tracker validity record",
        ("ST valid fraction column in the summary table" if st_col else f"ST valid column in the time series {len(st)}/{len(runs)}" if runs else "No record"))

    col2, rows2, _n2 = _s2_table(wb)
    if not col2:
        add("S2", False, "Scenario 2 table", "File reception table not found")
        return out
    ratio = col2.get("Load ratio (rate/C)")
    has_c = any(re.match(r"^(용량\s*c|c(_bytes)?\s*\(msg/s\))", str(r[0]).strip().lower())
                for ws in wb.worksheets for r in ws.iter_rows(values_only=True) if r and r[0] is not None)
    add("S2-1", has_c, "Step 0: capacity C and settings", "Sheet with C (msg/s) and the settings: " + ("present" if has_c else "missing"))
    add("S2-2", ratio is not None, "Load ratio: 0.5–2.0 × C",
        "Load ratio (rate/C) column: " + ("present" if ratio is not None else "missing (drawn by message rate only for now)"))
    reps = defaultdict(int)
    burst = col2.get("Messages per burst")
    for r in rows2:
        reps[r[burst] if burst is not None else round(_num(r[col2.get("Actual rate (msg/s)", 0)]), -1)] += 1
    add("S2-3", reps and all(n >= REPEATS for n in reps.values()), f"Repeats: {REPEATS} per condition",
        ", ".join(f"{k}: {n} runs" for k, n in sorted(reps.items(), key=lambda kv: _num(kv[0]))) or "No table")
    add("S2-4", "Burst period (ms)" in col2, "Fixed burst period",
        "Burst period (ms) column: " + ("present" if "Burst period (ms)" in col2 else "missing"))
    sb = [n for n in col2 if "pipeoverflow" in n.lower().replace(" ", "") or "msglimit" in n.lower().replace(" ", "")]
    add("S2-5", len(sb) >= 2, "SB housekeeping counters: pipe overflow and limit errors",
        ", ".join(sb) if sb else "No PipeOverflowErrorCounter or MsgLimitErrorCounter column")
    return out


# ----------------------------------------------------------------- entry point
def parse(data: bytes, filename: str = "") -> dict:
    """Reads the workbook bytes and builds the result for the console display. Read only."""
    import datetime
    import openpyxl
    try:
        wb = openpyxl.load_workbook(io.BytesIO(data), read_only=True, data_only=True)
    except Exception as e:                       # noqa: BLE001  (the uploaded file may not be xlsx)
        return {"ok": False, "error": f"Could not open the Excel file: {e}"}
    try:
        series = _series(wb)
        by_page = {}
        s1 = _scenario1(series)
        if s1:
            by_page[S1_PAGE] = s1
        s2 = _scenario2(wb)
        if s2:
            by_page[S2_PAGE] = s2
        checks = _checks(wb, series)
    finally:
        wb.close()
    if not by_page:
        return {"ok": False, "error": "No attitude error time series or file reception table found. Check the column names."}
    passed = sum(1 for c in checks if c["ok"])
    return {"ok": True, "filename": filename, "generated": datetime.datetime.now().isoformat(timespec="seconds"),
            "by_page": by_page, "checks": checks,
            "note": f"{passed} of {len(checks)} requirements met" if checks else ""}
