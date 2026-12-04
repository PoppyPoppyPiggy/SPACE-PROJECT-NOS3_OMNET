"""업무 DB 예시 데이터(live_ot/services/db/*.sql). 데이터 탭이 테이블·열 설명(COMMENT)과 행을 그대로 보인다.

PostgreSQL은 띄우지 않는다. 표준 SQL 부분(create table · insert · delete)만 SQLite로 실행해 행을 확인하고,
PostgreSQL 전용 문장(set · create function · comment on)은 실행하지 않고 글자만 읽는다.
잡는 것: 값 개수 불일치, 외래키 위반, 다시 넣은 뒤 남는 이전 행, 설명이 없는 열, 이전 낱말.
못 잡는 것: PostgreSQL에서만 나는 문법·형식 오류.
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
pytestmark = pytest.mark.skipif(sqlite3.sqlite_version_info < (3, 24), reason="SQLite 3.24 미만에는 on conflict do update가 없다")


def code(sql: str) -> str:
    return "\n".join(x for x in sql.splitlines() if not x.lstrip().startswith("--"))


def statements(sql: str) -> list[str]:
    """세미콜론으로 가른다. 작은따옴표 글 안의 세미콜론은 가르지 않는다."""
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
    db = sqlite3.connect(":memory:", isolation_level=None)   # begin·commit은 SQL 파일의 것을 그대로 실행한다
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
    assert all(once.values())   # 모든 테이블에 예시 행이 있다
    seed(db, node)
    assert dump(db) == once


@pytest.mark.parametrize("node", NODES)
def test_reseeding_replaces_rows_of_an_earlier_wording(node):
    """문구가 다른 이전 판을 넣은 DB에 다시 넣어도 새 DB에 넣은 것과 같다. 단계 이름이 기본키라, 지우지 않으면
    이전 단계 이름의 행이 새 행 옆에 남는다. 예시 업무가 아닌 행은 그대로 둔다."""
    fresh = new_db()
    seed(fresh, node)
    db = new_db()
    seed(db, node)
    wid = db.execute("select min(workflow_id) from workflow_events").fetchone()[0]
    db.execute("update workflow_events set site = '이전 이름', detail = '이전 내용'")
    db.execute("insert into workflow_events values (?, '2026-11-01 00:00+09', '이전 이름', '이전 단계 이름', null)", (wid,))
    other = ("WF-OTHER", "2026-11-01 00:00+09", "다른 기관", "다른 단계", None)
    db.execute("insert into workflow_events values (?, ?, ?, ?, ?)", other)
    if "approvals" in tables(db):
        db.execute("update approvals set reason = '이전 이유'")
    seed(db, node)
    after = dump(db)
    assert other in after["workflow_events"]
    after["workflow_events"].remove(other)
    assert after == dump(fresh)


def test_step_names_are_the_keys_of_the_flow_mapping():
    """데이터 탭은 단계 이름으로 그 단계가 쓰는 정책 흐름을 찾는다(explain.yaml workflow_steps)."""
    ex = yaml.safe_load((SOT / "explain.yaml").read_text(encoding="utf-8"))
    steps = set()
    for node in NODES:
        db = new_db()
        seed(db, node)
        steps |= {r[0] for r in db.execute("select step from workflow_events")}
    assert steps == set(ex["workflow_steps"])


def test_site_values_are_the_site_names_of_the_sot():
    """site 값은 그 DB가 속한 사이트의 SoT 이름이다. 데이터 탭이 이 이름으로 사이트 색을 찾는다."""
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
    """설명이 없으면 데이터 탭이 테이블·열의 영문 이름을 그대로 보인다."""
    db = new_db()
    seed(db, node)
    cols = {(t, r[1]) for t in tables(db) for r in db.execute(f"pragma table_info({t})")}
    text = code(SQL[node])
    assert set(re.findall(r"^comment on table (\w+) is '[^']+';$", text, re.M)) == set(tables(db))
    assert set(re.findall(r"^comment on column (\w+)\.(\w+) is '[^']+';$", text, re.M)) == cols


OLD_WORDS = ("지문", "까닭", "창구", "장부", "열쇠", "사이트", "보냄", "받음", "넘김", "넘긴", "넘길", "넘겨", "돌려", "안쪽", "바깥")


@pytest.mark.parametrize("node", NODES)
def test_visible_text_uses_the_standard_terms(node):
    """설명과 예시 값에 이전 낱말(지문·까닭·창구 등)이 돌아오지 않게 한다. 글자를 그대로 찾을 뿐이다."""
    shown = re.findall(r"'([^']*)'", code(SQL[node]))
    assert [(w, s) for s in shown for w in OLD_WORDS if w in s] == []
    assert [s for s in shown if re.search(r"(^| )때$", s)] == []   # 시각을 '때'로 쓰지 않는다
