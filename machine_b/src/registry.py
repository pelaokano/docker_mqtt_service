"""
registry.py — Registro SQLite de archivos RAW recibidos y procesados.

Tabla: files
  id           INTEGER PRIMARY KEY
  filename     TEXT UNIQUE
  received_at  TEXT
  status       TEXT  ('received' | 'processing' | 'done' | 'error')
  processed_at TEXT
  output_path  TEXT
  error_msg    TEXT
"""
import sqlite3, time, logging, os
from pathlib import Path
from contextlib import contextmanager
from dotenv import load_dotenv

load_dotenv()

DB_PATH = Path(os.getenv("REGISTRY_DB", "/data/output/registry.db"))
log = logging.getLogger(__name__)

CREATE_SQL = """
CREATE TABLE IF NOT EXISTS files (
    id           INTEGER PRIMARY KEY AUTOINCREMENT,
    filename     TEXT UNIQUE NOT NULL,
    received_at  TEXT NOT NULL,
    status       TEXT NOT NULL DEFAULT 'received',
    processed_at TEXT,
    output_path  TEXT,
    error_msg    TEXT
);
"""

@contextmanager
def _conn():
    DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    con = sqlite3.connect(str(DB_PATH), timeout=10, check_same_thread=False)
    con.row_factory = sqlite3.Row
    try:
        con.execute(CREATE_SQL)
        con.commit()
        yield con
    finally:
        con.close()


def register_received(filename: str) -> bool:
    """Registra un archivo como recibido. Retorna False si ya existía."""
    now = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
    try:
        with _conn() as con:
            con.execute(
                "INSERT INTO files (filename, received_at, status) VALUES (?,?,?)",
                (filename, now, "received"),
            )
            con.commit()
        log.info("Registered: %s", filename)
        return True
    except sqlite3.IntegrityError:
        log.warning("Already registered (skipped): %s", filename)
        return False


def mark_processing(filename: str):
    with _conn() as con:
        con.execute("UPDATE files SET status='processing' WHERE filename=?", (filename,))
        con.commit()


def mark_done(filename: str, output_path: str):
    now = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
    with _conn() as con:
        con.execute(
            "UPDATE files SET status='done', processed_at=?, output_path=? WHERE filename=?",
            (now, output_path, filename),
        )
        con.commit()
    log.info("Done: %s → %s", filename, output_path)


def mark_error(filename: str, error_msg: str):
    now = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
    with _conn() as con:
        con.execute(
            "UPDATE files SET status='error', processed_at=?, error_msg=? WHERE filename=?",
            (now, error_msg, filename),
        )
        con.commit()
    log.warning("Error: %s — %s", filename, error_msg)


def get_pending() -> list[dict]:
    """Retorna archivos con status='received'."""
    with _conn() as con:
        rows = con.execute(
            "SELECT filename FROM files WHERE status='received' ORDER BY received_at"
        ).fetchall()
    return [dict(r) for r in rows]


def get_all() -> list[dict]:
    with _conn() as con:
        rows = con.execute("SELECT * FROM files ORDER BY received_at DESC").fetchall()
    return [dict(r) for r in rows]
