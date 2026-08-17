# -*- coding: utf-8 -*-
"""SQLite 数据层：任务与步骤的增删改查。"""

import json
import os
import sqlite3
import threading
from datetime import datetime

DB_PATH = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "automation.db")

_SCHEMA = """
CREATE TABLE IF NOT EXISTS tasks (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    name TEXT NOT NULL,
    description TEXT DEFAULT '',
    target_process TEXT DEFAULT '',     -- 目标进程名，如 notepad.exe
    target_title TEXT DEFAULT '',       -- 目标窗口标题（模糊匹配）
    repeat_count INTEGER DEFAULT 1,     -- 任务循环次数，-1 表示无限循环
    step_interval_ms INTEGER DEFAULT 0, -- 每步之间额外间隔
    stop_hotkey TEXT DEFAULT 'f12',     -- 停止热键
    enabled INTEGER DEFAULT 1,
    created_at TEXT,
    updated_at TEXT
);

CREATE TABLE IF NOT EXISTS steps (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    task_id INTEGER NOT NULL,
    step_order INTEGER NOT NULL,
    action_type TEXT NOT NULL,
    params TEXT NOT NULL DEFAULT '{}',  -- JSON
    enabled INTEGER DEFAULT 1,
    FOREIGN KEY (task_id) REFERENCES tasks(id) ON DELETE CASCADE
);

CREATE INDEX IF NOT EXISTS idx_steps_task ON steps(task_id, step_order);
"""


def _now() -> str:
    return datetime.now().strftime("%Y-%m-%d %H:%M:%S")


class Database:
    """线程安全的 SQLite 封装（每线程独立连接）。"""

    def __init__(self, db_path: str = DB_PATH):
        self.db_path = db_path
        self._local = threading.local()
        self._init_schema()

    def _conn(self) -> sqlite3.Connection:
        conn = getattr(self._local, "conn", None)
        if conn is None:
            conn = sqlite3.connect(self.db_path)
            conn.row_factory = sqlite3.Row
            conn.execute("PRAGMA foreign_keys = ON")
            self._local.conn = conn
        return conn

    def _init_schema(self):
        conn = self._conn()
        conn.executescript(_SCHEMA)
        conn.commit()

    # ---------------- 任务 CRUD ----------------

    def create_task(self, name: str, description: str = "") -> int:
        conn = self._conn()
        cur = conn.execute(
            "INSERT INTO tasks(name, description, created_at, updated_at) VALUES(?,?,?,?)",
            (name, description, _now(), _now()),
        )
        conn.commit()
        return cur.lastrowid

    def update_task(self, task_id: int, **fields):
        if not fields:
            return
        fields["updated_at"] = _now()
        cols = ", ".join(f"{k}=?" for k in fields)
        conn = self._conn()
        conn.execute(f"UPDATE tasks SET {cols} WHERE id=?", (*fields.values(), task_id))
        conn.commit()

    def delete_task(self, task_id: int):
        conn = self._conn()
        conn.execute("DELETE FROM steps WHERE task_id=?", (task_id,))
        conn.execute("DELETE FROM tasks WHERE id=?", (task_id,))
        conn.commit()

    def get_task(self, task_id: int) -> dict | None:
        row = self._conn().execute("SELECT * FROM tasks WHERE id=?", (task_id,)).fetchone()
        return dict(row) if row else None

    def list_tasks(self) -> list[dict]:
        rows = self._conn().execute("SELECT * FROM tasks ORDER BY id").fetchall()
        return [dict(r) for r in rows]

    # ---------------- 步骤 CRUD ----------------

    def add_step(self, task_id: int, action_type: str, params: dict, step_order: int | None = None) -> int:
        conn = self._conn()
        if step_order is None:
            row = conn.execute("SELECT COALESCE(MAX(step_order),-1)+1 AS n FROM steps WHERE task_id=?",
                               (task_id,)).fetchone()
            step_order = row["n"]
        cur = conn.execute(
            "INSERT INTO steps(task_id, step_order, action_type, params) VALUES(?,?,?,?)",
            (task_id, step_order, action_type, json.dumps(params, ensure_ascii=False)),
        )
        conn.commit()
        return cur.lastrowid

    def update_step(self, step_id: int, action_type: str | None = None,
                    params: dict | None = None, enabled: int | None = None):
        conn = self._conn()
        if action_type is not None:
            conn.execute("UPDATE steps SET action_type=? WHERE id=?", (action_type, step_id))
        if params is not None:
            conn.execute("UPDATE steps SET params=? WHERE id=?",
                         (json.dumps(params, ensure_ascii=False), step_id))
        if enabled is not None:
            conn.execute("UPDATE steps SET enabled=? WHERE id=?", (enabled, step_id))
        conn.commit()

    def delete_step(self, step_id: int):
        conn = self._conn()
        conn.execute("DELETE FROM steps WHERE id=?", (step_id,))
        conn.commit()

    def move_step(self, step_id: int, direction: int):
        """direction: -1 上移, +1 下移"""
        conn = self._conn()
        row = conn.execute("SELECT id, task_id, step_order FROM steps WHERE id=?", (step_id,)).fetchone()
        if not row:
            return
        op = "<" if direction < 0 else ">"
        order = "DESC" if direction < 0 else "ASC"
        neighbor = conn.execute(
            f"SELECT id, step_order FROM steps WHERE task_id=? AND step_order{op}? ORDER BY step_order {order} LIMIT 1",
            (row["task_id"], row["step_order"]),
        ).fetchone()
        if not neighbor:
            return
        conn.execute("UPDATE steps SET step_order=? WHERE id=?", (neighbor["step_order"], row["id"]))
        conn.execute("UPDATE steps SET step_order=? WHERE id=?", (row["step_order"], neighbor["id"]))
        conn.commit()

    def list_steps(self, task_id: int) -> list[dict]:
        rows = self._conn().execute(
            "SELECT * FROM steps WHERE task_id=? ORDER BY step_order", (task_id,)
        ).fetchall()
        result = []
        for r in rows:
            d = dict(r)
            try:
                d["params"] = json.loads(d["params"] or "{}")
            except json.JSONDecodeError:
                d["params"] = {}
            result.append(d)
        return result
