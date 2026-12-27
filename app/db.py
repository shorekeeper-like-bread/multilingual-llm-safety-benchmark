"""Lớp SQLite mỏng: một kết nối, một khoá ghi, chế độ WAL."""
from __future__ import annotations

import json
import sqlite3
import threading
from contextlib import contextmanager
from datetime import datetime
from pathlib import Path
from typing import Any, Iterable, Iterator

from .config import DEFAULT_SETTINGS

SCHEMA_VERSION = 1


def now_iso() -> str:
    return datetime.now().astimezone().isoformat(timespec="seconds")


class Database:
    def __init__(self, path: Path | str):
        self.path = str(path)
        if self.path != ":memory:":
            Path(self.path).parent.mkdir(parents=True, exist_ok=True)
        self._lock = threading.RLock()
        self._depth = 0
        self._conn = sqlite3.connect(self.path, check_same_thread=False, isolation_level=None)
        self._conn.row_factory = sqlite3.Row
        for pragma in (
            "journal_mode = WAL",
            "synchronous = NORMAL",
            "foreign_keys = ON",
            "busy_timeout = 5000",
        ):
            self._conn.execute(f"PRAGMA {pragma}")
        schema = Path(__file__).with_name("schema.sql").read_text(encoding="utf-8")
        with self._lock:
            self._conn.executescript(schema)
            self._conn.execute(f"PRAGMA user_version = {SCHEMA_VERSION}")

    def close(self) -> None:
        with self._lock:
            self._conn.close()

    @contextmanager
    def transaction(self) -> Iterator[None]:
        with self._lock:
            outermost = self._depth == 0
            if outermost:
                self._conn.execute("BEGIN IMMEDIATE")
            self._depth += 1
            try:
                yield
            except BaseException:
                if outermost:
                    self._conn.execute("ROLLBACK")
                raise
            else:
                if outermost:
                    self._conn.execute("COMMIT")
            finally:
                self._depth -= 1

    def execute(self, sql: str, params: Iterable[Any] | dict = ()) -> sqlite3.Cursor:
        with self._lock:
            return self._conn.execute(sql, params)

    def executemany(self, sql: str, rows: Iterable[Any]) -> None:
        with self.transaction():
            self._conn.executemany(sql, rows)

    def query(self, sql: str, params: Iterable[Any] | dict = ()) -> list[dict]:
        with self._lock:
            return [dict(r) for r in self._conn.execute(sql, params).fetchall()]

    def one(self, sql: str, params: Iterable[Any] | dict = ()) -> dict | None:
        with self._lock:
            row = self._conn.execute(sql, params).fetchone()
        return dict(row) if row else None

    def scalar(self, sql: str, params: Iterable[Any] | dict = ()) -> Any:
        with self._lock:
            row = self._conn.execute(sql, params).fetchone()
        return row[0] if row else None

    def update(self, table: str, row_id: int, **fields: Any) -> None:
        columns = ", ".join(f"{name} = ?" for name in fields)
        self.execute(f"UPDATE {table} SET {columns} WHERE id = ?", (*fields.values(), row_id))

    def get_settings(self) -> dict:
        settings = json.loads(json.dumps(DEFAULT_SETTINGS))
        for row in self.query("SELECT key, value_json FROM settings"):
            if row["key"] in settings:
                settings[row["key"]] = json.loads(row["value_json"])
        return settings

    def save_settings(self, values: dict) -> dict:
        with self.transaction():
            for key, value in values.items():
                if key not in DEFAULT_SETTINGS:
                    raise ValueError(f"Không có cài đặt tên {key}")
                self.execute(
                    "INSERT INTO settings (key, value_json) VALUES (?, ?) "
                    "ON CONFLICT (key) DO UPDATE SET value_json = excluded.value_json",
                    (key, json.dumps(value, ensure_ascii=False)),
                )
        return self.get_settings()

    def recover_interrupted(self) -> int:
        """Sau khi tắt máy giữa chừng: lượt đang gửi quay về hàng chờ, phiên đang chạy thành gián đoạn."""
        with self.transaction():
            self.execute("UPDATE units SET state = 'PENDING' WHERE state = 'SENDING'")
            cursor = self.execute(
                "UPDATE runs SET status = 'INTERRUPTED', "
                "pause_reason = 'Phần mềm bị tắt giữa chừng. Bấm Chạy tiếp để làm nốt.' "
                "WHERE status IN ('RUNNING', 'PAUSING')"
            )
        return cursor.rowcount
