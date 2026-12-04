"""인수 점검: 인계 지점에서 두 DB에 기록된 해시값을 대조한다(sot/ot_target/explain.yaml의 `acceptance`).

DB는 주입한 read("db.table.column") -> 값 또는 None 으로 읽는다. 읽기는 관리 경로이며 망 트윈을 경유하지 않는다.
업무 서버가 자리표시자이므로 파일이 아니라 DB에 기록된 해시값을 대조한다.
"""
from __future__ import annotations

from typing import Callable


def check(points: list[dict], read: Callable[[str], str | None]) -> list[dict]:
    """항목마다 {point, stage, flow, plain, left, right, left_spec, right_spec, match}.

    left·right는 읽은 값이다. match는 두 값을 모두 읽었고 같을 때만 참이다(없는 값을 같다고 보지 않는다).
    """
    out = []
    for p in points:
        left, right = read(p["left"]), read(p["right"])
        out.append({"point": p["point"], "stage": p.get("stage"), "flow": p["flow"], "plain": p.get("plain", ""),
                    "left": left, "right": right, "left_spec": p["left"], "right_spec": p["right"],
                    "match": left is not None and right is not None and left == right})
    return out
