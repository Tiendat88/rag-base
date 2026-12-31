"""Connection pool and migrations."""

from __future__ import annotations

import threading
from collections.abc import Iterator
from contextlib import contextmanager
from importlib import resources
from typing import Any, cast

import psycopg
from pgvector.psycopg import register_vector
from psycopg.rows import dict_row
from psycopg.types.json import Jsonb
from psycopg_pool import ConnectionPool

from ragbase.config import settings

type Conn = psycopg.Connection[dict[str, Any]]

_pool: ConnectionPool | None = None
_lock = threading.Lock()


def _configure(c: psycopg.Connection) -> None:
    register_vector(c)
    c.commit()


def pool() -> ConnectionPool:
    global _pool
    with _lock:
        if _pool is None:
            _pool = ConnectionPool(
                settings().database_url,
                min_size=1,
                max_size=12,
                kwargs={"row_factory": dict_row},
                configure=_configure,
                open=True,
            )
    return _pool


def close() -> None:
    global _pool
    with _lock:
        if _pool is not None:
            _pool.close()
            _pool = None


@contextmanager
def connect() -> Iterator[Conn]:
    """One transaction: commits at the end, rolls back on an exception."""
    with pool().connection() as c:
        yield cast(Conn, c)


def migrate() -> list[str]:
    """Run the SQL files that have not run yet, in name order, each in its own transaction."""
    done: list[str] = []
    folder = resources.files("ragbase") / "migrations"
    with psycopg.connect(settings().database_url, row_factory=dict_row, autocommit=True) as c:
        c.execute(
            "create table if not exists migrations (name text primary key, at timestamptz not null default now())"
        )
        c.execute("select pg_advisory_lock(hashtext('ragbase.migrate'))")
        have = {r["name"] for r in c.execute("select name from migrations")}
        for f in sorted(folder.iterdir(), key=lambda f: f.name):
            if not f.name.endswith(".sql") or f.name in have:
                continue
            sql = f.read_text(encoding="utf-8").replace("{dim}", str(settings().embed_dim))
            with c.transaction():
                c.execute(sql)  # type: ignore[call-overload]
                c.execute("insert into migrations (name) values (%s)", (f.name,))
            done.append(f.name)
    return done


def get_state(key: str) -> Any:
    with connect() as c:
        row = c.execute("select value from state where key = %s", (key,)).fetchone()
    return row["value"] if row else None


def set_state(key: str, value: Any) -> None:
    with connect() as c:
        c.execute(
            """insert into state (key, value) values (%s, %s)
               on conflict (key) do update set value = excluded.value, at = now()""",
            (key, Jsonb(value)),
        )
