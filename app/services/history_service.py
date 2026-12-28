"""Histórico local de até 1.000 amostras agregadas, sem saída serial bruta."""
from pathlib import Path
import sqlite3
import threading

from ..schemas.telemetry import Module, Source, Snapshot


class HistoryService:
    def __init__(self, path: str | Path):
        self._lock = threading.RLock()
        self.path = str(path)
        self._conn: sqlite3.Connection | None = None

    def open(self):
        with self._lock:
            if self._conn is not None:
                return
            if self.path != ":memory:":
                Path(self.path).parent.mkdir(parents=True, exist_ok=True)
            self._conn = sqlite3.connect(self.path, check_same_thread=False)
            self._conn.execute("""CREATE TABLE IF NOT EXISTS snapshots (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                module TEXT NOT NULL, source TEXT NOT NULL, timestamp TEXT NOT NULL,
                payload TEXT NOT NULL
            )""")
            self._conn.commit()

    def _db(self):
        self.open()
        return self._conn

    def add(self, snapshot: Snapshot) -> Snapshot:
        with self._lock:
            conn = self._db()
            with conn:
                cursor = conn.execute(
                    "INSERT INTO snapshots(module,source,timestamp,payload) VALUES (?,?,?,?)",
                    (snapshot.module, snapshot.source, snapshot.timestamp, snapshot.model_dump_json()),
                )
                conn.execute("DELETE FROM snapshots WHERE id NOT IN (SELECT id FROM snapshots ORDER BY id DESC LIMIT 1000)")
            return snapshot.model_copy(update={"id": cursor.lastrowid})

    def list(self, module: Module | None = None, source: Source | None = None, limit: int = 100) -> list[Snapshot]:
        with self._lock:
            conn = self._db()
            conditions, args = [], []
            if module is not None:
                conditions.append("module=?")
                args.append(module)
            if source is not None:
                conditions.append("source=?")
                args.append(source)
            where = " WHERE " + " AND ".join(conditions) if conditions else ""
            rows = conn.execute("SELECT id,payload FROM snapshots" + where + " ORDER BY id DESC LIMIT ?", (*args, limit))
            return [Snapshot.model_validate_json(payload).model_copy(update={"id": row_id}) for row_id, payload in rows]

    def clear(self) -> int:
        with self._lock:
            conn = self._db()
            with conn:
                return conn.execute("DELETE FROM snapshots").rowcount

    def close(self):
        with self._lock:
            if self._conn is not None:
                self._conn.close()
                self._conn = None
