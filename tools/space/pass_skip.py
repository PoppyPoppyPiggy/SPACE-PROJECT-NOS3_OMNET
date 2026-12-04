#!/usr/bin/env python3
"""다음 교신으로: 교신이 없는 동안 위성 궤도 시각을 다음 교신 직전으로 옮긴다(실험 관리 영역의 조작).

runtime/scenario.json의 epoch만 바꾸고, 건너뛴 기록을 같은 파일의 jumps에 덧붙인다.
- INET(DtOrbitMobility)이 실행 중에 새 epoch를 받아들인다. 시뮬레이션 시각 기준(clock0_unix)은 그대로다.
- follow 감시가 epoch가 바뀐 것을 보고 NOS3(42)를 다시 맞춘다(약 40 s).
- 컨테이너(비행역학·위성 본체)는 다음 차례에 새 epoch로 계산한다.
교신 중이거나 곧 교신이면 바꾸지 않는다. 교신 공백은 현실대로 두고, 기다릴지 건너뛸지만 고른다.

  python3 tools/space/pass_skip.py SCENARIO [--lead 90]
종료 코드: 0 옮김, 1 옮기지 않음(교신 중·곧 교신·36시간 안에 교신 없음), 2 파일 없음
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
import ot_sim  # noqa: E402  궤도 식의 기준 구현(OrbitMath.h와 같다)

LEAD_S = 90.0            # 옮긴 뒤 교신이 시작될 때까지. ▶▶ 때와 같다(그사이 follow가 NOS3를 다시 맞춘다)
SOON_MARGIN_S = 30.0     # 다음 교신이 LEAD_S + 이 값 안이면 옮기지 않는다(기다리는 편이 낫다)
HORIZON_S = 36 * 3600    # 다음 교신을 찾는 범위
STEP_S = 10.0            # 찾는 간격. 찾은 뒤 0.1 s까지 좁힌다
MIN_PEAK_EL = 15.0       # 이보다 최고 앙각이 낮은 교신은 건너뛴다. NOS3 텔레메트리는 차폐각 + 3°(8°)를 넘어야 켜고,
                         # 낮은 교신은 신호가 약해 몇 분 쓰지 못한다(DtGroundStation: 10°에서 +2 dB, 20°에서 +5 dB)


def next_rise(sc: dict, tt: float, mask: float, horizon_s: float = HORIZON_S) -> float | None:
    """시나리오 시각 tt 뒤 앙각이 처음 mask를 넘는 시나리오 시각. 범위 안에 없으면 None."""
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
    """rise(시나리오 시각)에 뜬 교신의 (최고 앙각°, 지는 시나리오 시각)."""
    peak, t = mask, rise
    while (el := ot_sim.orbit_azel(sc, t)[1]) >= mask:
        peak = max(peak, el)
        t += STEP_S
    return peak, t


def plan_skip(sc: dict, now: float, lead: float = LEAD_S) -> dict:
    """옮길 epoch와 건너뛸 궤도 시간(s). 최고 앙각이 MIN_PEAK_EL보다 낮은 교신은 건너뛰고 그다음 교신으로 간다.
    옮기지 않으면 ok가 거짓이고 reason에 까닭을 쓴다."""
    if "clock0_unix" not in sc:   # ▶▶ 때 INET이 쓴다. 없으면 실행 중 epoch를 받아들이지 못하는 예전 모델이다
        return {"ok": False, "reason": "지금 실행은 궤도 시각 옮기기를 받지 못한다(모델을 다시 빌드하고 실행을 다시 시작한다)"}
    epoch = float(sc["epoch"])
    mask = float(sc.get("horizon_mask_deg", ot_sim.DEFAULT_MASK_DEG))
    tt = now - epoch
    if ot_sim.orbit_azel(sc, tt)[1] >= mask:
        return {"ok": False, "reason": "교신 중이라 옮기지 않는다"}
    search = tt
    while (rise := next_rise(sc, search, mask, HORIZON_S - (search - tt))) is not None:
        peak, set_t = pass_peak(sc, rise, mask)
        if peak >= MIN_PEAK_EL:
            break
        search = set_t
    if rise is None:
        return {"ok": False, "reason": f"{HORIZON_S // 3600}시간 안에 쓸 만한 교신(최고 {MIN_PEAK_EL:g}° 이상)이 없다"}
    wait = rise - tt
    if wait <= lead + SOON_MARGIN_S:
        return {"ok": False, "reason": f"곧 교신이다({wait:.0f} s 뒤). 기다린다"}
    skipped = wait - lead
    return {"ok": True, "epoch": epoch - skipped, "skipped_s": skipped, "aos_in_s": lead}


def apply_skip(path: Path, now: float | None = None, lead: float = LEAD_S) -> dict:
    """시나리오 파일의 epoch를 옮기고 jumps에 남긴다(임시 파일 + 이름 바꾸기). 옮기지 않으면 파일을 그대로 둔다."""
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
    ap = argparse.ArgumentParser(description="교신이 없는 동안 위성 궤도 시각을 다음 교신 직전으로 옮긴다")
    ap.add_argument("scenario", type=Path, help="시나리오 파일(보통 live_ot/runtime/scenario.json)")
    ap.add_argument("--lead", type=float, default=LEAD_S, help=f"옮긴 뒤 교신이 시작될 때까지(초, 기본 {LEAD_S:g})")
    a = ap.parse_args(argv)
    if not a.scenario.exists():
        print(f"시나리오 파일이 없다: {a.scenario}", file=sys.stderr)
        return 2
    plan = apply_skip(a.scenario, lead=a.lead)
    if not plan["ok"]:
        print(plan["reason"])
        return 1
    print(f"궤도 시각을 {plan['skipped_s'] / 60:.1f}분 건너뛰었다. {plan['aos_in_s']:.0f} s 뒤 교신이 시작된다")
    return 0


if __name__ == "__main__":
    sys.exit(main())
