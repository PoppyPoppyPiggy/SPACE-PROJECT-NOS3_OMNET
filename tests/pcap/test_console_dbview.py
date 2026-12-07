"""Web console DB view: read only, table names not in the list are not passed to psql, and one work item is joined across the three DBs."""
import json
import sys
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO / "console"))
import dbview  # noqa: E402

TABLES = [{"name": "artifacts", "comment": "패키지", "rows": 3}, {"name": "workflow_events", "comment": "기록", "rows": 2}]


class FakeRun:
    def __init__(self, answers):
        self.answers, self.calls = list(answers), []

    def __call__(self, argv, stdin=None):
        self.calls.append((argv, stdin))
        return self.answers.pop(0)


def test_tables_parses_psql_json():
    run = FakeRun([(0, json.dumps(TABLES) + "\n")])
    assert dbview.tables("dev-db", run) == TABLES
    argv = run.calls[0][0]
    assert argv[:3] == ["docker", "exec", "dev-db"] and "psql" in argv


def test_rows_rejects_unknown_table_before_querying_it():
    run = FakeRun([(0, json.dumps(TABLES))])
    with pytest.raises(KeyError):
        dbview.rows("dev-db", 'artifacts"; drop table artifacts; --', run)
    assert len(run.calls) == 1   # only the list was asked for


def test_rows_quotes_the_table_name():
    payload = {"columns": [{"name": "artifact_id", "comment": "패키지 번호", "type": "text"}], "rows": [], "total": 0}
    run = FakeRun([(0, json.dumps(TABLES)), (0, json.dumps(payload))])
    assert dbview.rows("dev-db", "artifacts", run) == payload
    sql = run.calls[1][0][-1]
    assert 'public."artifacts"' in sql and "limit 50" in sql


def test_psql_failure_raises_with_the_last_line():
    run = FakeRun([(2, "psql: error: connection refused\nmore\nFATAL: no such db\n")])
    with pytest.raises(dbview.DbError, match="FATAL: no such db"):
        dbview.tables("dev-db", run)


def test_quote_ident_doubles_quotes():
    assert dbview.quote_ident('a"b') == '"a""b"'


def test_trace_joins_events_by_workflow_in_time_order():
    per_db = {
        "dev-db": [{"workflow_id": "WF-1", "at": "2026-11-02T09:12:00+09:00", "site": "DT&E 클러스터", "step": "패키지 등록", "detail": ""},
                   {"workflow_id": "WF-1", "at": "2026-11-04T18:02:00+09:00", "site": "DT&E 클러스터", "step": "시험 결과 수신", "detail": ""}],
        "test-db": [{"workflow_id": "WF-1", "at": "2026-11-03T10:00:00+09:00", "site": "OT&E 클러스터", "step": "시험 시작", "detail": ""}],
        "ops-db": [{"workflow_id": "WF-2", "at": "2026-11-01T00:00:00+09:00", "site": "임무 운용", "step": "인수 완료", "detail": ""}],
    }
    flows = dbview.trace(per_db)
    assert [f["workflow_id"] for f in flows] == ["WF-1", "WF-2"]   # in number order, not by most recently started work
    assert [e["step"] for e in flows[0]["events"]] == ["패키지 등록", "시험 시작", "시험 결과 수신"]
    assert flows[0]["events"][1]["db"] == "test-db"
    assert flows[0]["sites"] == ["DT&E 클러스터", "OT&E 클러스터"]


def test_seed_sends_the_file_on_stdin():
    run = FakeRun([(0, "")])
    ok, msg = dbview.seed("ops-db", "select 1;", run)
    assert ok and run.calls[0][1] == "select 1;" and "-i" in run.calls[0][0]


def test_erd_parses_tables_and_foreign_keys():
    payload = {"tables": [{"name": "artifacts", "comment": "패키지", "columns": [{"name": "artifact_id", "type": "text", "comment": "번호", "pk": True}]}],
               "fks": [{"from": "workflows", "cols": ["artifact_id"], "to": "artifacts", "ref": ["artifact_id"]}]}
    run = FakeRun([(0, json.dumps(payload))])
    assert dbview.erd("dev-db", run) == payload
    assert "pg_constraint" in run.calls[0][0][-1]
