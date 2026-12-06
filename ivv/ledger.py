"""업무 DB의 기록으로 배포본 불일치(DT&E) 표와 승인 임무 프로파일을 읽는다.

DB는 주입한 query(DB 노드, SQL) -> JSON으로 읽은 목록(읽지 못하면 None)으로만 읽는다. 모든 SQL은 select이며
JSON 배열 하나를 돌려준다. 읽기는 관리 경로이며 망 트윈을 경유하지 않는다.
"""
from __future__ import annotations

import math
from typing import Callable

from . import judge

Query = Callable[[str, str], "list | None"]

NOTE = "업무 서버가 자리표시자라 파일 대신 DB에 기록된 해시값을 대조한다"
NOTE_NO_POINTS = "인수 점검 항목이 정의되지 않았다"
ONE = "select coalesce(json_agg(v), '[]'::json) from ({sql} limit 1) t(v)"
PROFILE_SQL = ("select coalesce(json_agg(json_build_array(item, approved_value) order by item), '[]'::json) "
               "from mission_profiles where profile_id = {id}")
# 시험 입력은 개발 DB의 시험 요청 번호로 시험 DB를 읽는다
REQUEST_SQL = "select w.test_request_id from workflows w join approvals p using (workflow_id) where p.approval_id = {approval}"
# "db.table.column" -> (DB 노드, 값 한 개를 읽는 SQL). {approval}·{release}·{request}는 따옴표로 감싼 번호다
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
    """그 시험의 승인 번호·릴리스 번호로 "db.table.column" 값을 읽는 함수. 행이 없거나 DB를 읽지 못하면 None."""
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
    """배포본 불일치(DT&E) 표. 승인본 행은 기준이고, 판정은 나머지 세 행으로 한다."""
    by_flow = {c["flow"]: c for c in check(points, read)}
    intake, handoff = by_flow.get("F2a"), by_flow.get("F6b")
    if intake is None or handoff is None:
        return {"label": judge.UNKNOWN, "rows": [], "note": NOTE_NO_POINTS}
    approved = read(APPROVAL)
    rows = [
        {"point": "approval", "what": "승인한 파일", "ref": approved, "seen": None, "role": "baseline"},
        {"point": "build", "what": "등록한 패키지", "ref": approved, "seen": intake["left"]},
        {"point": "ait", "what": "시험 입력 파일", "ref": approved, "seen": intake["right"]},
        {"point": "ops", "what": "배포 목록", "ref": handoff["left"], "seen": handoff["right"]},
    ]
    return {"label": judge.judge_mismatch(rows[1:]), "rows": rows, "note": NOTE}


def profile(query: Query, profile_id: str | None) -> dict | None:
    """승인 임무 프로파일의 항목별 승인 값(숫자). 번호가 없거나, 표나 행이 없거나, DB를 읽지 못하면 None."""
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

def request_of(query: Query, approved: dict) -> str | None:
    """그 시험의 승인 번호로 시험 요청 번호를 읽는다(시험 DB 기록의 행). 못 읽으면 None."""
    return _one(query, "dev-db", REQUEST_SQL.format(approval=_lit(approved.get("approval"))))
