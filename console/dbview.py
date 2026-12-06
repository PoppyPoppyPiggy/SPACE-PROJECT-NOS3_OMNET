"""웹 콘솔 [데이터] 탭: DB 컨테이너의 테이블·한국어 설명·행을 읽는다.

읽기는 관리 경로(docker exec … psql)로 한다. 시뮬레이션 망을 지나지 않으므로 망이 멈춰 있어도 보이고,
측정 트래픽에 섞이지 않는다. 화면에서 바꾸는 일은 예시 데이터 넣기(seed)뿐이다.
테이블 이름은 그 DB의 실제 목록에 있을 때만 SQL에 넣고, 넣을 때도 따옴표로 감싼다.
"""
from __future__ import annotations

import json
import subprocess
from typing import Callable

Run = Callable[..., tuple[int, str]]   # (argv, stdin=None) → (종료 코드, 출력)

PSQL = ["psql", "-X", "-U", "postgres", "-d", "postgres", "-At", "-v", "ON_ERROR_STOP=1"]
ROW_LIMIT = 50
TIMEOUT_S = 20

# 테이블 목록: 이름, 설명(COMMENT), 행 수
TABLES_SQL = """
select coalesce(json_agg(json_build_object(
  'name', c.relname,
  'comment', obj_description(c.oid, 'pg_class'),
  'rows', (xpath('/row/n/text()', query_to_xml(format('select count(*) as n from public.%I', c.relname), false, true, '')))[1]::text::bigint
) order by c.relname), '[]'::json)
from pg_class c join pg_namespace n on n.oid = c.relnamespace
where n.nspname = 'public' and c.relkind = 'r'
"""

# 한 테이블: 열(이름·설명·형식)과 앞쪽 행
ROWS_SQL = """
select json_build_object(
  'columns', (select json_agg(json_build_object('name', a.attname, 'comment', col_description(a.attrelid, a.attnum),
                                                'type', format_type(a.atttypid, a.atttypmod)) order by a.attnum)
              from pg_attribute a where a.attrelid = {lit}::regclass and a.attnum > 0 and not a.attisdropped),
  'rows', (select coalesce(json_agg(r), '[]'::json) from (select * from public.{ident} order by 1 limit {limit}) r),
  'total', (select count(*) from public.{ident}))
"""

# ERD: 테이블마다 열(이름·형식·설명·기본키 여부)과 외래키(어느 열이 어느 테이블의 어느 열을 가리키는지)
ERD_SQL = """
select json_build_object(
  'tables', (select coalesce(json_agg(json_build_object(
      'name', c.relname, 'comment', obj_description(c.oid, 'pg_class'),
      'columns', (select json_agg(json_build_object(
          'name', a.attname, 'type', format_type(a.atttypid, a.atttypmod), 'comment', col_description(c.oid, a.attnum),
          'pk', exists(select 1 from pg_index i where i.indrelid = c.oid and i.indisprimary and a.attnum = any(i.indkey)))
          order by a.attnum)
        from pg_attribute a where a.attrelid = c.oid and a.attnum > 0 and not a.attisdropped)) order by c.relname), '[]'::json)
    from pg_class c join pg_namespace n on n.oid = c.relnamespace where n.nspname = 'public' and c.relkind = 'r'),
  'fks', (select coalesce(json_agg(json_build_object(
      'from', cl.relname,
      'cols', (select json_agg(a.attname order by k.i) from unnest(co.conkey) with ordinality k(n, i)
               join pg_attribute a on a.attrelid = co.conrelid and a.attnum = k.n),
      'to', cf.relname,
      'ref', (select json_agg(a.attname order by k.i) from unnest(co.confkey) with ordinality k(n, i)
              join pg_attribute a on a.attrelid = co.confrelid and a.attnum = k.n))), '[]'::json)
    from pg_constraint co join pg_class cl on cl.oid = co.conrelid join pg_class cf on cf.oid = co.confrelid
    join pg_namespace n on n.oid = cl.relnamespace where co.contype = 'f' and n.nspname = 'public'))
"""

EVENTS_SQL = """
select coalesce(json_agg(e order by e.at), '[]'::json)
from (select workflow_id, at, site, step, detail from public.workflow_events) e
"""


class DbError(Exception):
    """psql이 실패했다. 메시지는 출력의 마지막 줄."""


def default_run(argv: list[str], stdin: str | None = None) -> tuple[int, str]:
    try:
        p = subprocess.run(argv, input=stdin, capture_output=True, text=True, timeout=TIMEOUT_S)
    except (OSError, subprocess.TimeoutExpired) as e:
        return 1, str(e)
    return p.returncode, p.stdout + p.stderr


def quote_ident(name: str) -> str:
    return '"' + name.replace('"', '""') + '"'


def quote_literal(text: str) -> str:
    return "'" + text.replace("'", "''") + "'"


def query(container: str, sql: str, run: Run = default_run):
    rc, out = run(["docker", "exec", container, *PSQL, "-c", sql])
    if rc != 0:
        lines = [x for x in out.strip().splitlines() if x.strip()]
        raise DbError(lines[-1] if lines else f"psql exit code {rc}")
    text = out.strip()
    return json.loads(text) if text else None


def tables(container: str, run: Run = default_run) -> list[dict]:
    return query(container, TABLES_SQL, run) or []


def rows(container: str, table: str, run: Run = default_run, limit: int = ROW_LIMIT) -> dict:
    """열 설명과 앞쪽 행. 목록에 없는 테이블이면 KeyError(psql에 넘기지 않는다)."""
    if table not in {t["name"] for t in tables(container, run)}:
        raise KeyError(table)
    ident = quote_ident(table)
    return query(container, ROWS_SQL.format(ident=ident, lit=quote_literal(f"public.{ident}"), limit=int(limit)), run)


def erd(container: str, run: Run = default_run) -> dict:
    """{"tables": [{name, comment, columns: [{name, type, comment, pk}]}], "fks": [{from, cols, to, ref}]}."""
    return query(container, ERD_SQL, run) or {"tables": [], "fks": []}


def events(container: str, run: Run = default_run) -> list[dict]:
    """업무 단계 기록(workflow_events). 테이블이 없으면 빈 목록."""
    if "workflow_events" not in {t["name"] for t in tables(container, run)}:
        return []
    return query(container, EVENTS_SQL, run) or []


def trace(per_db: dict[str, list[dict]]) -> list[dict]:
    """DB마다의 단계 기록을 업무 번호로 묶어 시간순으로 잇는다.
    돌려주는 것: [{"workflow_id", "sites": [처음 나온 순서], "events": [{…, "db"}]}], 업무 번호순."""
    flows: dict[str, list[dict]] = {}
    for db, items in per_db.items():
        for e in items:
            flows.setdefault(e["workflow_id"], []).append(dict(e, db=db))
    out = []
    for wid in sorted(flows):
        evs = sorted(flows[wid], key=lambda e: e["at"])
        sites: list[str] = []
        for e in evs:
            if e["site"] not in sites:
                sites.append(e["site"])
        out.append({"workflow_id": wid, "sites": sites, "events": evs})
    return out


def seed(container: str, sql_text: str, run: Run = default_run) -> tuple[bool, str]:
    """예시 데이터 SQL을 DB 컨테이너에 넣는다(관리 경로). 같은 내용을 다시 넣어도 결과가 같다."""
    rc, out = run(["docker", "exec", "-i", container, *PSQL, "-q", "-f", "-"], sql_text)
    lines = [x for x in out.strip().splitlines() if x.strip()]
    return rc == 0, (lines[-1] if lines else "")
