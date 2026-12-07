"""Acceptance check: compare the hashes recorded in two DBs at the handover point (`acceptance` in sot/ot_target/explain.yaml).

The DB is read through the injected read("db.table.column") -> value or None. Reads use the management path and do not go through the network model.
The business servers are placeholders, so the check compares the hashes recorded in the DB, not files.
"""
from __future__ import annotations

from typing import Callable


def check(points: list[dict], read: Callable[[str], str | None]) -> list[dict]:
    """One entry per item: {point, stage, flow, plain, left, right, left_spec, right_spec, match}.

    left and right are the values read. match is true only when both values were read and are equal (a missing value never counts as equal).
    """
    out = []
    for p in points:
        left, right = read(p["left"]), read(p["right"])
        out.append({"point": p["point"], "stage": p.get("stage"), "flow": p["flow"], "plain": p.get("plain", ""),
                    "left": left, "right": right, "left_spec": p["left"], "right_spec": p["right"],
                    "match": left is not None and right is not None and left == right})
    return out
