"""Reading DB records: the release mismatch (DT&E) table and the approved mission profile. The DBs are read only through a fake query(DB node, SQL)."""
import sys
from pathlib import Path

import yaml

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO))
sys.path.insert(0, str(REPO / "console"))

import acceptance  # noqa: E402
from ivv import ledger  # noqa: E402

EX = yaml.safe_load((REPO / "sot" / "ot_target" / "explain.yaml").read_text(encoding="utf-8"))
APPROVED = {"release": "REL-0117", "approval": "APR-0117", "configuration": "CFG-0117", "profile": "PRF-0117"}
POINTS = [{"point": "Intake", "flow": "F2a", "left": "dev-db.artifacts.object_digest", "right": "test-db.test_jobs.input_digest"},
          {"point": "Release acceptance", "flow": "F6b", "left": "dev-db.releases.manifest_digest", "right": "ops-db.handoffs.manifest_digest"}]
VALS = {"dev-db.approvals.artifact_digest": "9f3c21a7", "dev-db.artifacts.object_digest": "9f3c21a7",
        "test-db.test_jobs.input_digest": "9f3c21a7", "dev-db.releases.manifest_digest": "m1",
        "ops-db.handoffs.manifest_digest": "m1"}


def fake_db(calls: list, missing: set = frozenset(), down: set = frozenset()):
    """Gives values only to SQL with matching approval and release numbers. DBs in down cannot be read (None)."""
    def query(db: str, sql: str):
        calls.append((db, sql))
        if db in down:
            return None
        for key, hit, value in [
                ("approvals", "artifact_digest", "9f3c21a7"), ("artifacts", "object_digest", "9f3c21a7"),
                ("workflows", "test_request_id", "TR-0117"), ("test_jobs", "input_digest", "9f3c21a7"),
                ("releases", "manifest_digest", "m1"), ("handoffs", "manifest_digest", "m1")]:
            if f"select {hit}" in sql.replace("a.", "").replace("w.", "") and key in sql:
                wanted = "'TR-0117'" if key == "test_jobs" else ("'REL-0117'" if key in ("releases", "handoffs") else "'APR-0117'")
                return [] if key in missing or wanted not in sql else [value]
        return []
    return query


def test_reader_reads_each_column_for_this_tests_approval_and_release():
    calls = []
    read = ledger.reader(fake_db(calls), APPROVED)
    assert {spec: read(spec) for spec in VALS} == VALS
    dbs = [db for db, _ in calls]
    assert dbs.count("test-db") == 1 and dbs.count("ops-db") == 1 and set(dbs) == {"dev-db", "test-db", "ops-db"}
    assert all(sql.lstrip().lower().startswith("select") for _, sql in calls), "It only reads"


def test_reader_returns_none_for_a_missing_row_an_unreadable_db_and_an_unknown_column():
    assert ledger.reader(fake_db([], missing={"handoffs"}), APPROVED)("ops-db.handoffs.manifest_digest") is None
    assert ledger.reader(fake_db([], down={"dev-db"}), APPROVED)("dev-db.approvals.artifact_digest") is None
    # test input is read through the test request number in the development DB: if that number cannot be read, the test DB is not asked
    calls = []
    assert ledger.reader(fake_db(calls, down={"dev-db"}), APPROVED)("test-db.test_jobs.input_digest") is None
    assert [db for db, _ in calls] == ["dev-db"]
    assert ledger.reader(fake_db([]), APPROVED)("dev-db.nowhere.nothing") is None


def test_reader_quotes_the_numbers_it_puts_into_sql():
    calls = []
    ledger.reader(fake_db(calls), {**APPROVED, "approval": "APR'; drop table approvals; --"})("dev-db.approvals.artifact_digest")
    assert "'APR''; drop table approvals; --'" in calls[0][1]


def test_every_acceptance_column_is_readable():
    specs = {a[side] for a in EX["acceptance"] for side in ("left", "right")}
    assert specs <= set(ledger.SPECS), "The acceptance check in explain.yaml points to a column with no way to read it"


def test_dt_box_rows_and_verdict():
    vals = dict(VALS)
    box = ledger.dt_box(acceptance.check, POINTS, vals.get)
    assert [r["point"] for r in box["rows"]] == ["approval", "build", "ait", "ops"]
    assert box["rows"][0]["role"] == "baseline" and box["rows"][0]["ref"] == "9f3c21a7"
    assert [(r["ref"], r["seen"]) for r in box["rows"][1:]] == [("9f3c21a7", "9f3c21a7"), ("9f3c21a7", "9f3c21a7"), ("m1", "m1")]
    assert all(r["what"] for r in box["rows"])
    assert box["label"] == "Match"
    vals["ops-db.handoffs.manifest_digest"] = "m2"
    assert ledger.dt_box(acceptance.check, POINTS, vals.get)["label"] == "Mismatch"
    vals["ops-db.handoffs.manifest_digest"] = None
    assert ledger.dt_box(acceptance.check, POINTS, vals.get)["label"] == "Not checked"


def test_dt_box_without_the_approved_digest_cannot_say_match():
    vals = {**VALS, "dev-db.approvals.artifact_digest": None}
    box = ledger.dt_box(acceptance.check, POINTS, vals.get)
    assert box["label"] == "Not checked" and box["rows"][0]["ref"] is None
    vals = {**VALS, "test-db.test_jobs.input_digest": "other"}
    assert ledger.dt_box(acceptance.check, POINTS, vals.get)["label"] == "Mismatch"


def test_dt_box_with_no_acceptance_points_is_unknown():
    box = ledger.dt_box(acceptance.check, [], VALS.get)
    assert box["label"] == "Not checked" and box["rows"] == [] and box["note"]


def test_profile_reads_approved_items():
    q = lambda db, sql: [["pointing_bias_deg", "0"], ["tm_enable_el_deg", "8"]] if db == "ops-db" and "'PRF-0117'" in sql else []   # noqa: E731
    assert ledger.profile(q, "PRF-0117") == {"pointing_bias_deg": 0.0, "tm_enable_el_deg": 8.0}
    assert ledger.profile(q, "PRF-9999") is None
    assert ledger.profile(lambda db, sql: None, "PRF-0117") is None, "If there is no table or the DB cannot be read, there is no profile"
    assert ledger.profile(q, None) is None


def test_profile_ignores_values_that_are_not_numbers():
    q = lambda db, sql: [["pointing_bias_deg", "0"], ["tm_enable_el_deg", "eight"], ["note", "nan"]]   # noqa: E731
    assert ledger.profile(q, "PRF-0117") == {"pointing_bias_deg": 0.0}


def test_ops_seed_has_the_approved_profile():
    sql = (REPO / "live_ot/services/db/ops-db.sql").read_text(encoding="utf-8")
    assert "create table if not exists mission_profiles" in sql
    assert "('PRF-0117', 'CFG-0117', 'pointing_bias_deg', '0'," in sql
    assert "('PRF-0117', 'CFG-0117', 'tm_enable_el_deg', '8'," in sql
    assert "comment on table mission_profiles" in sql
