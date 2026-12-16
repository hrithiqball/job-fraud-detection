"""A thin async wrapper over Cloudflare D1, with a SQLite stand-in for tests.

Both speak the same SQL (D1 is SQLite) and return rows as plain dicts.
"""

import sqlite3


def _to_py(value):
    """D1 results arrive as Python objects through the binding wrapper, or as JsProxy."""
    return value.to_py() if hasattr(value, "to_py") else value


class D1:
    def __init__(self, binding):
        self.binding = binding

    def _stmt(self, sql: str, params):
        stmt = self.binding.prepare(sql)
        return stmt.bind(*params) if params else stmt

    async def all(self, sql: str, *params) -> list[dict]:
        result = _to_py(await self._stmt(sql, params).all())
        return [dict(r) for r in (result.get("results") or [])]

    async def first(self, sql: str, *params) -> dict | None:
        row = _to_py(await self._stmt(sql, params).first())
        return dict(row) if row else None

    async def run(self, sql: str, *params) -> dict:
        """Run a write. Returns D1's meta, which has `last_row_id` and `changes`."""
        result = _to_py(await self._stmt(sql, params).run())
        return dict(result.get("meta") or {})


class SQLite:
    """In-process stand-in used by the tests."""

    def __init__(self, path: str = ":memory:"):
        self.conn = sqlite3.connect(path, check_same_thread=False)
        self.conn.row_factory = sqlite3.Row
        self.conn.execute("PRAGMA foreign_keys = ON")

    def executescript(self, sql: str):
        self.conn.executescript(sql)

    async def all(self, sql: str, *params) -> list[dict]:
        return [dict(r) for r in self.conn.execute(sql, params).fetchall()]

    async def first(self, sql: str, *params) -> dict | None:
        row = self.conn.execute(sql, params).fetchone()
        return dict(row) if row else None

    async def run(self, sql: str, *params) -> dict:
        cur = self.conn.execute(sql, params)
        self.conn.commit()
        return {"last_row_id": cur.lastrowid, "changes": cur.rowcount}
