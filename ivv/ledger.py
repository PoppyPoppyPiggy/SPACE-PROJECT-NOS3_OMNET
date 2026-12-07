"""Reads the release mismatch (DT&E) table and the approved mission profile from the records of the business DBs.

The DBs are read only through the injected query(DB node, SQL) -> list read as JSON (None if not read). Every SQL is a select and
returns one JSON array. Reading is a management path and does not go through the network model.
"""
from __future__ import annotations

import math
from typing import Callable

from . import judge

Query = Callable[[str, str], "list | None"]

NOTE = "The business servers are placeholders, so the hashes recorded in the DB are compared instead of the files"   # same as DT_NOTE in console/static/judge.js (not written twice)
NOTE_NO_POINTS = "No acceptance check items are defined"
ONE = "select coalesce(json_agg(v), '[]'::json) from ({sql} limit 1) t(v)"
PROFILE_SQL = ("select coalesce(json_agg(json_build_array(item, approved_value) order by item), '[]'::json) "
               "from mission_profiles where profile_id = {id}")
# test input reads the test DB with the test request number from the development DB
REQUEST_SQL = "select w.test_request_id from workflows w join approvals p using (workflow_id) where p.approval_id = {approval}"
# "db.table.column" -> (DB node, SQL that reads one value). {approval}·{release}·{request} are quoted numbers
SPECS = {
    "dev-db.approvals.artifact_digest": ("dev-db", "select artifact_digest from approvals where approval_id = {approval}"),
    "dev-db.artifacts.object_digest": (
        "dev-db", "select a.object_digest from artifacts a join workflows w using (artifact_id) "
                  "join approvals p using (workflow_id) where p.approval_id = {approval}"),
    "test-db.test_jobs.input_digest": ("test-db", "select input_digest from test_jobs where test_request_id = {request}"),
    "dev-db.releases.manifest_digest": ("dev-db", "select manifest_digest from releases where release_id = {release}"),
    "ops-db.handoffs.manifest_digest": ("ops-db", "select manifest_digest from handoffs where release_id = {release}"),
}
APPROVAL = "dev-db.approvals.artifact_digest"


def _lit(text) -> str:
    return "'" + str(text).replace("'", "''") + "'"


def _one(query: Query, db: str, sql: str) -> str | None:
    rows = query(db, ONE.format(sql=sql))
    return rows[0] if rows and isinstance(rows[0], str) else None


def reader(query: Query, approved: dict) -> Callable[[str], str | None]:
    """Function that reads a "db.table.column" value with the test's approval number and release number. None if there is no row or the DB cannot be read."""
    ids = {"approval": _lit(approved.get("approval")), "release": _lit(approved.get("release"))}

    def read(spec: str) -> str | None:
        if spec not in SPECS:
            return None
        db, sql = SPECS[spec]
        if "{request}" in sql:
            request = _one(query, "dev-db", REQUEST_SQL.format(**ids))
            if request is None:
                return None
            return _one(query, db, sql.format(request=_lit(request)))
        return _one(query, db, sql.format(**ids))

    return read


def dt_box(check: Callable, points: list[dict], read: Callable[[str], str | None]) -> dict:
    """Release mismatch (DT&E) table. The approved baseline row is the reference; the verdict uses the other three rows."""
    by_flow = {c["flow"]: c for c in check(points, read)}
    intake, handoff = by_flow.get("F2a"), by_flow.get("F6b")
    if intake is None or handoff is None:
        return {"label": judge.UNKNOWN, "rows": [], "note": NOTE_NO_POINTS}
    approved = read(APPROVAL)
    rows = [
        {"point": "approval", "what": "Approved file", "ref": approved, "seen": None, "role": "baseline"},
        {"point": "build", "what": "Registered package", "ref": approved, "seen": intake["left"]},
        {"point": "ait", "what": "Test input file", "ref": approved, "seen": intake["right"]},
        {"point": "ops", "what": "Release manifest", "ref": handoff["left"], "seen": handoff["right"]},
    ]
    return {"label": judge.judge_mismatch(rows[1:]), "rows": rows, "note": NOTE}


def profile(query: Query, profile_id: str | None) -> dict | None:
    """Approved value (number) per item of the approved mission profile. None if there is no number, no table or row, or the DB cannot be read."""
    if not profile_id:
        return None
    rows = query("ops-db", PROFILE_SQL.format(id=_lit(profile_id)))
    out = {}
    for row in rows or []:
        if not (isinstance(row, list) and len(row) == 2 and isinstance(row[0], str)):
            continue
        try:
            value = float(row[1])
        except (TypeError, ValueError):
            continue
        if math.isfinite(value):
            out[row[0]] = value
    return out or None
