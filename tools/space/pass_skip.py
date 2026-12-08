#!/usr/bin/env python3
"""To the next contact: while there is no contact, moves the satellite orbit time to just before the next contact (an action of experiment management).

Changes only the epoch in runtime/scenario.json and appends a record of the skip to jumps in the same file.
- INET (DtOrbitMobility) takes the new epoch during the run. The simulation time base (clock0_unix) stays.
- The follow watcher sees that the epoch changed and re-sets NOS3 (42) (about 40 s).
- The containers (flight dynamics, satellite bus) compute with the new epoch in their next round.
No change during a contact or just before one. Contact gaps are kept as in reality; the only choice is to wait or to skip.

  python3 tools/space/pass_skip.py SCENARIO [--lead 90]
Exit codes: 0 moved, 1 not moved (in contact, contact soon, no contact within 36 hours), 2 file missing
"""
from __future__ import annotations

import argparse
import json
import os
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO / "live_ot" / "services"))
import ot_sim  # noqa: E402  reference implementation of the orbit equations (same as OrbitMath.h)

LEAD_S = 90.0            # until the contact starts after the move. Same as at ▶▶ (follow re-sets NOS3 meanwhile)
SOON_MARGIN_S = 30.0     # no move if the next contact is within LEAD_S + this value (better to wait)
HORIZON_S = 36 * 3600    # range for finding the next contact
STEP_S = 10.0            # search step. Narrowed to 0.1 s after a hit
MIN_PEAK_EL = 15.0       # contacts with a peak elevation below this are skipped. NOS3 telemetry is enabled only above the mask angle + 3° (8°),
                         # and low contacts have a weak signal and are usable for only a few minutes (DtGroundStation: +2 dB at 10°, +5 dB at 20°)


def next_rise(sc: dict, tt: float, mask: float, horizon_s: float = HORIZON_S) -> float | None:
    """First scenario time after tt when elevation exceeds mask. None if not within range."""
    def el(t: float) -> float:
        return ot_sim.orbit_azel(sc, t)[1]
    prev_t, prev = tt, el(tt)
    while prev_t < tt + horizon_s:
        t = prev_t + STEP_S
        cur = el(t)
        if prev < mask <= cur:
            lo, hi = prev_t, t
            while hi - lo > 0.1:
                mid = (lo + hi) / 2
                lo, hi = (mid, hi) if el(mid) < mask else (lo, mid)
            return hi
        prev_t, prev = t, cur
    return None


def pass_peak(sc: dict, rise: float, mask: float) -> tuple[float, float]:
    """(peak elevation °, set scenario time) of the contact that rises at rise (scenario time)."""
    peak, t = mask, rise
    while (el := ot_sim.orbit_azel(sc, t)[1]) >= mask:
        peak = max(peak, el)
        t += STEP_S
    return peak, t


def plan_skip(sc: dict, now: float, lead: float = LEAD_S) -> dict:
    """epoch to move to and orbit time to skip (s). Contacts with a peak elevation below MIN_PEAK_EL are skipped in favour of the next one.
    If not moved, ok is false and reason gives the cause."""
    if "clock0_unix" not in sc:   # written by INET at ▶▶. Missing means an older model that cannot take an epoch during the run
        return {"ok": False, "reason": "This run cannot take an orbit time move (rebuild the model and start the run again)"}
    epoch = float(sc["epoch"])
    mask = float(sc.get("horizon_mask_deg", ot_sim.DEFAULT_MASK_DEG))
    tt = now - epoch
    if ot_sim.orbit_azel(sc, tt)[1] >= mask:
        return {"ok": False, "reason": "Satellite in contact, so the orbit time is not moved"}
    search = tt
    while (rise := next_rise(sc, search, mask, HORIZON_S - (search - tt))) is not None:
        peak, set_t = pass_peak(sc, rise, mask)
        if peak >= MIN_PEAK_EL:
            break
        search = set_t
    if rise is None:
        return {"ok": False, "reason": f"No usable contact (peak {MIN_PEAK_EL:g}° or higher) within {HORIZON_S // 3600} hours"}
    wait = rise - tt
    if wait <= lead + SOON_MARGIN_S:
        return {"ok": False, "reason": f"Contact soon ({wait:.0f} s from now). Waiting"}
    skipped = wait - lead
    return {"ok": True, "epoch": epoch - skipped, "skipped_s": skipped, "aos_in_s": lead}


def apply_skip(path: Path, now: float | None = None, lead: float = LEAD_S) -> dict:
    """Moves the epoch of the scenario file and records it in jumps (temporary file + rename). If not moved, the file stays as it is."""
    now = time.time() if now is None else now
    sc = json.loads(Path(path).read_text(encoding="utf-8"))
    plan = plan_skip(sc, now, lead)
    if not plan["ok"]:
        return plan
    before = float(sc["epoch"])
    sc["epoch"] = plan["epoch"]
    sc["epoch_utc"] = datetime.fromtimestamp(plan["epoch"], timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    sc.setdefault("jumps", []).append({"at_unix": now, "skipped_s": plan["skipped_s"],
                                       "epoch_before": before, "epoch_after": plan["epoch"]})
    tmp = Path(f"{path}.tmp")
    tmp.write_text(json.dumps(sc, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    os.replace(tmp, path)
    return plan


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="While there is no contact, moves the satellite orbit time to just before the next contact")
    ap.add_argument("scenario", type=Path, help="scenario file (usually live_ot/runtime/scenario.json)")
    ap.add_argument("--lead", type=float, default=LEAD_S, help=f"time from the move until the contact starts (s, default {LEAD_S:g})")
    a = ap.parse_args(argv)
    if not a.scenario.exists():
        print(f"Scenario file not found: {a.scenario}", file=sys.stderr)
        return 2
    plan = apply_skip(a.scenario, lead=a.lead)
    if not plan["ok"]:
        print(plan["reason"])
        return 1
    print(f"Skipped {plan['skipped_s'] / 60:.1f} min of orbit time. Contact starts in {plan['aos_in_s']:.0f} s")
    return 0


if __name__ == "__main__":
    sys.exit(main())
