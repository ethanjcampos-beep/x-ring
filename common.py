from __future__ import annotations
"""Shared helpers: db, logging, account registry."""
import json
import os
import random
import sqlite3
import sys
import time
import uuid
from datetime import datetime, timedelta, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent
DB = ROOT / "state.db"
PROFILES = ROOT / "profiles"
INBOX = ROOT / "inbox"
DONE = ROOT / "inbox_done"
LOG = ROOT / "worker.log"
ACCOUNTS_FILE = ROOT / "accounts.json"

CHROME = os.environ.get(
    "X_CHROME", "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome"
)
HEADLESS = os.environ.get("X_HEADLESS", "0") == "1"

STEALTH_JS = """
Object.defineProperty(navigator, 'webdriver', {get: () => undefined});
Object.defineProperty(navigator, 'languages', {get: () => ['en-US', 'en']});
Object.defineProperty(navigator, 'plugins', {get: () => [1, 2, 3, 4, 5]});
window.chrome = window.chrome || {runtime: {}};
const q = navigator.permissions && navigator.permissions.query;
if (q) navigator.permissions.query = (p) => (
  p.name === 'notifications' ? Promise.resolve({state: Notification.permission}) : q(p)
);
"""


def now() -> datetime:
    return datetime.now(timezone.utc)


def iso(dt: datetime) -> str:
    return dt.astimezone(timezone.utc).isoformat()


def db() -> sqlite3.Connection:
    conn = sqlite3.connect(DB)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA busy_timeout=15000")
    return conn


def init_db() -> None:
    for d in (PROFILES, INBOX, DONE):
        d.mkdir(parents=True, exist_ok=True)
    with db() as conn:
        conn.executescript((ROOT / "schema.sql").read_text())
        cols = {r["name"] for r in conn.execute("PRAGMA table_info(posts)")}
        if "seeded" not in cols:
            conn.execute("ALTER TABLE posts ADD COLUMN seeded INTEGER DEFAULT 0")
    load_accounts()


def load_accounts() -> None:
    """Seed the accounts table from accounts.json (handles + caps)."""
    if not ACCOUNTS_FILE.exists():
        return
    data = json.loads(ACCOUNTS_FILE.read_text())
    with db() as conn:
        for row in data.get("accounts", []):
            conn.execute(
                "INSERT INTO accounts(handle, weight, daily_cap, ring_max, state) "
                "VALUES(?,?,?,?,?) ON CONFLICT(handle) DO UPDATE SET "
                "weight=excluded.weight, daily_cap=excluded.daily_cap, "
                "ring_max=excluded.ring_max, state=excluded.state",
                (
                    row["handle"].lstrip("@"),
                    row.get("weight", 1.0),
                    row.get("daily_cap", 4),
                    row.get("ring_max", 8),
                    row.get("state", "new"),
                ),
            )


def log(level: str, msg: str, account: str | None = None) -> None:
    line = f"{iso(now())}\t{level}\t{account or '-'}\t{msg}"
    print(line, flush=True)
    try:
        with LOG.open("a") as fh:
            fh.write(line + "\n")
        with db() as conn:
            conn.execute(
                "INSERT INTO runlog(ts, level, account, msg) VALUES(?,?,?,?)",
                (iso(now()), level, account, msg),
            )
    except sqlite3.Error:
        pass


def new_id(prefix: str) -> str:
    return f"{prefix}_{uuid.uuid4().hex[:12]}"


def jitter(seconds_min: int, seconds_max: int) -> float:
    return random.uniform(seconds_min, seconds_max)


async def human_pause(a: float = 0.4, b: float = 1.6) -> None:
    import asyncio
    await asyncio.sleep(jitter(a, b))
