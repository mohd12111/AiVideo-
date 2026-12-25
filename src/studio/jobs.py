#!/usr/bin/env python3
"""
Persistent SQLite Job Queue, Worker (1 heavy render at a time), Cancel & SSE Event Stream.
Pure Python stdlib — zero external web or queue dependencies.
"""
from __future__ import annotations

import json
import os
import sqlite3
import subprocess
import threading
import time
import uuid
from pathlib import Path
from typing import Any, Callable

DB_LOCK = threading.Lock()
_NO_WIN = 0x08000000 if os.name == "nt" else 0


class JobManager:
    def __init__(self, db_path: Path) -> None:
        self.db_path = db_path
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._init_db()
        self._active_procs: dict[str, subprocess.Popen[str]] = {}
        self._cancelled: set[str] = set()
        self._queue: list[tuple[str, Callable[[str], None]]] = []
        self._cv = threading.Condition()
        self._worker = threading.Thread(target=self._loop, daemon=True)
        self._worker.start()

    def _conn(self) -> sqlite3.Connection:
        c = sqlite3.connect(str(self.db_path), timeout=15)
        c.row_factory = sqlite3.Row
        return c

    def _init_db(self) -> None:
        with DB_LOCK, self._conn() as c:
            c.execute("""
                CREATE TABLE IF NOT EXISTS jobs (
                    id TEXT PRIMARY KEY,
                    job_key TEXT NOT NULL,
                    label TEXT NOT NULL,
                    client TEXT NOT NULL,
                    project TEXT NOT NULL,
                    status TEXT NOT NULL,
                    stage TEXT NOT NULL DEFAULT '',
                    progress INTEGER NOT NULL DEFAULT 0,
                    logs_json TEXT NOT NULL DEFAULT '[]',
                    result_json TEXT NOT NULL DEFAULT '{}',
                    created_at REAL NOT NULL,
                    updated_at REAL NOT NULL
                )
            """)
            c.commit()

    def has_active(self, job_key: str) -> bool:
        with DB_LOCK, self._conn() as c:
            row = c.execute(
                "SELECT 1 FROM jobs WHERE job_key=? AND status IN ('queued','running') LIMIT 1",
                (job_key,),
            ).fetchone()
            return row is not None

    def enqueue(self, job_key: str, label: str, client: str, project: str, fn: Callable[[str], None]) -> str:
        jid = uuid.uuid4().hex[:10]
        now = time.time()
        with DB_LOCK, self._conn() as c:
            c.execute(
                "INSERT INTO jobs (id,job_key,label,client,project,status,stage,progress,created_at,updated_at) VALUES (?,?,?,?,?,?,?,?,?,?)",
                (jid, job_key, label, client, project, "queued", "Waiting in queue", 0, now, now),
            )
            c.commit()
        with self._cv:
            self._queue.append((jid, fn))
            self._cv.notify()
        return jid

    def update(self, jid: str, *, status: str | None = None, stage: str | None = None,
               progress: int | None = None, log: str | None = None, result: dict[str, Any] | None = None) -> None:
        with DB_LOCK, self._conn() as c:
            row = c.execute("SELECT status,stage,progress,logs_json,result_json FROM jobs WHERE id=?", (jid,)).fetchone()
            if not row:
                return
            logs = json.loads(row["logs_json"])
            if log:
                for line in str(log).splitlines():
                    logs.append(line)
                logs = logs[-160:]
            res = json.loads(row["result_json"])
            if result is not None:
                res.update(result)
            c.execute(
                "UPDATE jobs SET status=?,stage=?,progress=?,logs_json=?,result_json=?,updated_at=? WHERE id=?",
                (
                    status if status is not None else row["status"],
                    stage if stage is not None else row["stage"],
                    progress if progress is not None else row["progress"],
                    json.dumps(logs),
                    json.dumps(res),
                    time.time(),
                    jid,
                ),
            )
            c.commit()

    def is_cancelled(self, jid: str) -> bool:
        return jid in self._cancelled

    def cancel(self, jid: str) -> bool:
        self._cancelled.add(jid)
        proc = self._active_procs.get(jid)
        if proc and proc.poll() is None:
            try:
                proc.terminate()
            except Exception:
                pass
        self.update(jid, status="cancelled", stage="Cancelled by user", log="[CANCELLED]")
        return True

    def clear_finished(self) -> int:
        with DB_LOCK, self._conn() as c:
            cur = c.execute("DELETE FROM jobs WHERE status IN ('done','error','cancelled')")
            c.commit()
            return cur.rowcount

    def run_cmd(self, jid: str, cmd: list[str], stage: str = "") -> tuple[bool, str]:
        if self.is_cancelled(jid):
            return False, "cancelled"
        if stage:
            self.update(jid, stage=stage, log=f"$ {' '.join(cmd)}")
        else:
            self.update(jid, log=f"$ {' '.join(cmd)}")
        proc = subprocess.Popen(
            cmd,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True,
            creationflags=_NO_WIN,
        )
        self._active_procs[jid] = proc
        out_lines: list[str] = []
        assert proc.stdout is not None
        for line in proc.stdout:
            s = line.rstrip()
            if s:
                out_lines.append(s)
                if len(out_lines) % 3 == 0 or s.startswith(("ERROR", "WARN", "QA_", "ACTOR_", "AUDIO_", "CAMERA_", "CINE_", "STORY_", "UNDERSTAND_", "THUMBNAILS_", "EXPORT_")):
                    self.update(jid, log=s)
        proc.wait()
        self._active_procs.pop(jid, None)
        tail = "\n".join(out_lines[-12:])
        if self.is_cancelled(jid):
            return False, "cancelled"
        if out_lines and len(out_lines) % 3 != 0:
            self.update(jid, log=out_lines[-1])
        return proc.returncode == 0, tail

    def list_jobs(self, limit: int = 25) -> list[dict[str, Any]]:
        with DB_LOCK, self._conn() as c:
            rows = c.execute("SELECT * FROM jobs ORDER BY created_at DESC LIMIT ?", (limit,)).fetchall()
            out = []
            for r in rows:
                out.append({
                    "id": r["id"], "job_key": r["job_key"], "label": r["label"],
                    "client": r["client"], "project": r["project"], "status": r["status"],
                    "stage": r["stage"], "progress": r["progress"],
                    "logs": json.loads(r["logs_json"])[-30:],
                    "result": json.loads(r["result_json"]),
                    "created_at": r["created_at"], "updated_at": r["updated_at"],
                })
            return out

    def get_job(self, jid: str) -> dict[str, Any] | None:
        with DB_LOCK, self._conn() as c:
            r = c.execute("SELECT * FROM jobs WHERE id=?", (jid,)).fetchone()
            if not r:
                return None
            return {
                "id": r["id"], "job_key": r["job_key"], "label": r["label"],
                "client": r["client"], "project": r["project"], "status": r["status"],
                "stage": r["stage"], "progress": r["progress"],
                "logs": json.loads(r["logs_json"]),
                "result": json.loads(r["result_json"]),
                "created_at": r["created_at"], "updated_at": r["updated_at"],
            }

    def _loop(self) -> None:
        while True:
            with self._cv:
                while not self._queue:
                    self._cv.wait()
                jid, fn = self._queue.pop(0)
            if self.is_cancelled(jid):
                continue
            self.update(jid, status="running", stage="Starting", progress=2)
            try:
                fn(jid)
            except Exception as exc:
                self.update(jid, status="error", stage="Failed", log=f"ERROR: {exc}")
