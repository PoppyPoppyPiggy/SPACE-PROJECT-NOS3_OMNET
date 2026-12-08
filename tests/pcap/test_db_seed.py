"""Work DB sample data (live_ot/services/db/*.sql). The data tab shows table and column descriptions (COMMENT) and rows as they are.

PostgreSQL is not started. Only the standard SQL parts (create table · insert · delete) are run in SQLite to check rows;
PostgreSQL-only statements (set · create function · comment on) are not run, only their text is read.
Catches: value count mismatch, foreign key violations, old rows left after reloading, columns without a description, old words.
Does not catch: syntax or type errors that occur only in PostgreSQL.
"""
import hashlib
import re
import sqlite3
from pathlib import Path

import pytest
import yaml

REPO = Path(__file__).resolve().parents[2]
SOT = REPO / "sot" / "ot_target"
NODES = ("dev-db", "test-db", "ops-db")
SQL = {n: (REPO / "live_ot" / "services" / "db" / f"{n}.sql").read_text(encoding="utf-8") for n in NODES}
PG_ONLY = ("set ", "create or replace function ", "comment on ")
pytestmark = pytest.mark.skipif(sqlite3.sqlite_version_info < (3, 24), reason="SQLite older than 3.24 has no on conflict do update")


def code(sql: str) -> str:
    return "\n".join(x for x in sql.splitlines() if not x.lstrip().startswith("--"))


def statements(sql: str) -> list[str]:
    """Splits on semicolons. Semicolons inside single-quoted text do not split."""
    out, buf, quoted = [], "", False
    for ch in code(sql):
        quoted ^= ch == "'"
        if ch == ";" and not quoted:
            out.append(buf.strip())
            buf = ""
        else:
            buf += ch
    return [s for s in out if s]


def new_db() -> sqlite3.Connection:
    db = sqlite3.connect(":memory:", isolation_level=None)   # begin and commit are run as written in the SQL file
    db.execute("pragma foreign_keys = on")
    db.create_function("dt_digest", 1, lambda t: hashlib.sha256(t.encode("utf-8")).hexdigest())
    return db


def seed(db: sqlite3.Connection, node: str) -> None:
    for s in statements(SQL[node]):
        if not s.lower().startswith(PG_ONLY):
            db.execute(s)


def tables(db: sqlite3.Connection) -> list[str]:
    return [r[0] for r in db.execute("select name from sqlite_master where type = 'table' order by name")]


def dump(db: sqlite3.Connection) -> dict[str, list[tuple]]:
    return {t: sorted(db.execute(f"select * from {t}"), key=repr) for t in tables(db)}


@pytest.mark.parametrize("node", NODES)
def test_seeding_twice_gives_the_same_rows(node):
    db = new_db()
    seed(db, node)
    once = dump(db)
    assert all(once.values())   # every table has sample rows
    seed(db, node)
    assert dump(db) == once


@pytest.mark.parametrize("node", NODES)
def test_reseeding_replaces_rows_of_an_earlier_wording(node):
    """Reloading into a DB that holds an older version with different wording gives the same result as loading into a new DB. The step name is the primary key, so without deleting,
    rows with old step names stay next to the new rows. Rows that are not sample work are left alone."""
    fresh = new_db()
    seed(fresh, node)
    db = new_db()
    seed(db, node)
    wid = db.execute("select min(workflow_id) from workflow_events").fetchone()[0]
    db.execute("update workflow_events set site = 'old name', detail = 'old detail'")
    db.execute("insert into workflow_events values (?, '2026-11-01 00:00+09', 'old name', 'old step name', null)", (wid,))
    other = ("WF-OTHER", "2026-11-01 00:00+09", "other organisation", "other step", None)
    db.execute("insert into workflow_events values (?, ?, ?, ?, ?)", other)
    if "approvals" in tables(db):
        db.execute("update approvals set reason = 'old reason'")
    seed(db, node)
    after = dump(db)
    assert other in after["workflow_events"]
    after["workflow_events"].remove(other)
    assert after == dump(fresh)


def test_step_names_are_the_keys_of_the_flow_mapping():
    """The data tab finds the policy flows a step uses by its step name (explain.yaml workflow_steps)."""
    ex = yaml.safe_load((SOT / "explain.yaml").read_text(encoding="utf-8"))
    steps = set()
    for node in NODES:
        db = new_db()
        seed(db, node)
        steps |= {r[0] for r in db.execute("select step from workflow_events")}
    assert steps == set(ex["workflow_steps"])


def test_site_values_are_the_site_names_of_the_sot():
    """The site value is the SoT name of the site the DB belongs to. The data tab finds the site colour by this name."""
    topo = yaml.safe_load((SOT / "topology.yaml").read_text(encoding="utf-8"))
    site = {z["id"]: z["site"] for z in topo["zones"]}
    name = {s["id"]: s["name"] for s in topo["sites"]}
    zone = {n["id"]: n.get("zone") for n in topo["nodes"]}
    for node in NODES:
        db = new_db()
        seed(db, node)
        assert {r[0] for r in db.execute("select site from workflow_events")} == {name[site[zone[node]]]}, node


@pytest.mark.parametrize("node", NODES)
def test_every_table_and_column_has_a_comment(node):
    """Without a description, the data tab shows the English table and column names as they are."""
    db = new_db()
    seed(db, node)
    cols = {(t, r[1]) for t in tables(db) for r in db.execute(f"pragma table_info({t})")}
    text = code(SQL[node])
    assert set(re.findall(r"^comment on table (\w+) is '[^']+';$", text, re.M)) == set(tables(db))
    assert set(re.findall(r"^comment on column (\w+)\.(\w+) is '[^']+';$", text, re.M)) == cols
