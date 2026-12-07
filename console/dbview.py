"""Web console [Data] tab: reads tables, Korean descriptions and rows from the DB containers.

Reads use the management path (docker exec … psql). They do not go through the simulated network, so they work while the network is stopped
and do not mix with measured traffic. The only change made from the screen is loading sample data (seed).
A table name is put into SQL only when it is in that DB's actual table list, and then it is quoted.
"""
from __future__ import annotations

import json
import subprocess
from typing import Callable

Run = Callable[..., tuple[int, str]]   # (argv, stdin=None) → (exit code, output)

PSQL = ["psql", "-X", "-U", "postgres", "-d", "postgres", "-At", "-v", "ON_ERROR_STOP=1"]
ROW_LIMIT = 50
TIMEOUT_S = 20

# table list: name, description (COMMENT), row count
TABLES_SQL = """
select coalesce(json_agg(json_build_object(
  'name', c.relname,
  'comment', obj_description(c.oid, 'pg_class'),
  'rows', (xpath('/row/n/text()', query_to_xml(format('select count(*) as n from public.%I', c.relname), false, true, '')))[1]::text::bigint
) order by c.relname), '[]'::json)
from pg_class c join pg_namespace n on n.oid = c.relnamespace
where n.nspname = 'public' and c.relkind = 'r'
"""

# one table: columns (name, description, type) and the first rows
ROWS_SQL = """
select json_build_object(
  'columns', (select json_agg(json_build_object('name', a.attname, 'comment', col_description(a.attrelid, a.attnum),
                                                'type', format_type(a.atttypid, a.atttypmod)) order by a.attnum)
              from pg_attribute a where a.attrelid = {lit}::regclass and a.attnum > 0 and not a.attisdropped),
  'rows', (select coalesce(json_agg(r), '[]'::json) from (select * from public.{ident} order by 1 limit {limit}) r),
  'total', (select count(*) from public.{ident}))
"""

# ERD: columns per table (name, type, description, primary key or not) and foreign keys (which column points to which column of which table)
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
    """psql failed. The message is the last line of the output."""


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
    """Column descriptions and the first rows. KeyError for a table not in the list (not passed to psql)."""
    if table not in {t["name"] for t in tables(container, run)}:
        raise KeyError(table)
    ident = quote_ident(table)
    return query(container, ROWS_SQL.format(ident=ident, lit=quote_literal(f"public.{ident}"), limit=int(limit)), run)


def erd(container: str, run: Run = default_run) -> dict:
    """{"tables": [{name, comment, columns: [{name, type, comment, pk}]}], "fks": [{from, cols, to, ref}]}."""
    return query(container, ERD_SQL, run) or {"tables": [], "fks": []}


def events(container: str, run: Run = default_run) -> list[dict]:
    """Business step records (workflow_events). Empty list if the table does not exist."""
    if "workflow_events" not in {t["name"] for t in tables(container, run)}:
        return []
    return query(container, EVENTS_SQL, run) or []


def trace(per_db: dict[str, list[dict]]) -> list[dict]:
    """Groups each DB's step records by workflow number and joins them in time order.
    Returns: [{"workflow_id", "sites": [in order of first appearance], "events": [{…, "db"}]}], ordered by workflow number."""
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
    """Loads the sample data SQL into the DB container (management path). Loading the same content again gives the same result."""
    rc, out = run(["docker", "exec", "-i", container, *PSQL, "-q", "-f", "-"], sql_text)
    lines = [x for x in out.strip().splitlines() if x.strip()]
    return rc == 0, (lines[-1] if lines else "")
