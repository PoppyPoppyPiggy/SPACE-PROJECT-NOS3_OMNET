"""같은 교신 구간 다시 맞추기: 시험이 쓸 교신의 기하, 재생 시각, 시나리오 파일 쓰기, NOS3 맞춤 확인."""
from __future__ import annotations

import json
import os
import sys
from datetime import datetime, timezone
from pathlib import Path

_CONSOLE = str(Path(__file__).resolve().parents[1] / "console")
if _CONSOLE not in sys.path:
    sys.path.insert(0, _CONSOLE)
import space  # noqa: E402

LEAD_S = 150
EPOCH_MATCH_S = 0.01
_WINDOW_BEFORE_S = 120
_WINDOW_AFTER_S = 1800
_AOS_TOL_S = 30


def pass_geometry(azel, sc: dict, aos_tt: float, tm_enable_el: float) -> dict:
    """aos_tt 근처(30초 안)에서 시작하는 교신의 시작·끝·원격측정 켜짐 시각. 없으면 ValueError."""
    mask = sc.get("horizon_mask_deg", 5)
    found = [p for p in space.passes(azel, sc, aos_tt - _WINDOW_BEFORE_S, aos_tt + _WINDOW_AFTER_S, mask)
             if abs(p["aos"] - aos_tt) <= _AOS_TOL_S]
    if not found:
        raise ValueError(f"궤도 시각 {aos_tt:g}초 근처에 교신이 없다")
    p = min(found, key=lambda q: abs(q["aos"] - aos_tt))
    aos, los = p["aos"], p["los"]
    tm_on = None
    t = aos
    while t <= los:
        if azel(sc, t)[1] >= tm_enable_el:
            tm_on = t
            break
        t += 1.0
    if tm_on is None:
        raise ValueError(f"궤도 시각 {aos_tt:g}초의 교신은 최고 앙각 {p['max_el']:.1f}°라 "
                         f"텔레메트리를 켜는 앙각 {tm_enable_el:g}°에 미치지 못한다")
    return {"aos_tt": aos, "los_tt": los, "tm_on_tt": tm_on, "max_el": p["max_el"], "length_s": los - aos}


def replay_epoch(aos_tt: float, now: float, lead_s: float = LEAD_S) -> float:
    """지금부터 lead_s 초 뒤에 궤도 시각 aos_tt가 오도록 하는 시나리오 epoch."""
    return now + lead_s - aos_tt


def to_sim(tt: float, epoch: float, clock0: float) -> float:
    """궤도 시각 tt를 시뮬레이션 시각으로."""
    return epoch + tt - clock0


def apply_epoch(path: Path, epoch: float, now: float, test_id: str) -> dict:
    """시나리오 파일의 epoch를 바꾸고 jumps에 남긴다(임시 파일 + 이름 바꾸기). clock0_unix가 없으면 고치지 않는다."""
    path = Path(path)
    sc = json.loads(path.read_text(encoding="utf-8"))
    if "clock0_unix" not in sc:
        raise RuntimeError("현재 모델은 실행 중 궤도 시각 변경을 지원하지 않는다")
    epoch = float(epoch)
    rec = {"at_unix": now, "epoch_before": float(sc["epoch"]), "epoch_after": epoch, "by": "ivv", "test": test_id}
    sc["epoch"] = epoch
    sc["epoch_utc"] = datetime.fromtimestamp(epoch, timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    sc.setdefault("jumps", []).append(rec)
    tmp = Path(f"{path}.tmp")
    try:
        tmp.write_text(json.dumps(sc, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        os.replace(tmp, path)
    except BaseException:
        tmp.unlink(missing_ok=True)
        raise
    return rec


def nos3_synced(time_json: dict | None, epoch: float) -> bool:
    """NOS3 시각 파일의 epoch가 epoch와 EPOCH_MATCH_S 안이면 참."""
    if not time_json or "epoch" not in time_json:
        return False
    try:
        return abs(float(time_json["epoch"]) - epoch) <= EPOCH_MATCH_S
    except (TypeError, ValueError):
        return False
