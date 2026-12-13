#!/usr/bin/env python3
from __future__ import annotations
"""x-ring worker.

Long-running daemon. Owns one scheduled queue in SQLite and executes it with
persistent per-account Chrome profiles. One browser at a time: safe on an
Intel laptop and keeps fingerprints clean.

  worker.py            # run forever (launchd keeps it alive)
  worker.py --once     # process whatever is due right now and exit
"""
import argparse
import asyncio
import json
import random
import re
import signal
import sqlite3
from contextlib import asynccontextmanager
from pathlib import Path

from playwright.async_api import async_playwright

from common import (
    CHROME, DB, DONE, HEADLESS, INBOX, PROFILES, STEALTH_JS, db, human_pause,
    init_db, iso, jitter, log, now,
)

HOME = "https://x.com/home"
COMPOSE = "https://x.com/compose/post"
VIEWPORTS = [(1280, 800), (1366, 768), (1440, 900), (1512, 982), (1536, 864)]
STOP = False


# ---------------------------------------------------------------- scheduling
def seed_due_times() -> None:
    """Spread queued posts across the next 24h, honouring per-account caps."""
    with db() as conn:
        accounts = {r["handle"]: r for r in conn.execute("SELECT * FROM accounts")}
        pending = conn.execute(
            "SELECT id, account FROM posts WHERE state='queued' AND seeded=0 "
            "ORDER BY created_at",
        ).fetchall()
        buckets: dict[str, int] = {}
        for row in pending:
            acct = accounts.get(row["account"])
            if acct is None:
                continue
            buckets[row["account"]] = buckets.get(row["account"], 0) + 1
            n = buckets[row["account"]]
            lead = acct["daily_cap"] and 86400 / max(acct["daily_cap"], 1) or 7200
            due = now().timestamp() + (n - 1) * lead + jitter(120, 1500)
            conn.execute(
                "UPDATE posts SET due_at=?, seeded=1 WHERE id=?",
                (iso(from_ts(due)), row["id"]),
            )


def from_ts(ts: float):
    from datetime import datetime, timezone
    return datetime.fromtimestamp(ts, tz=timezone.utc)


def ingest_inbox() -> None:
    """Each .jsonl line: {"account": h, "text": ..., "media": ..., "due": iso?}"""
    for path in sorted(INBOX.glob("*.jsonl")):
        ok = 0
        for line in path.read_text().splitlines():
            line = line.strip()
            if not line:
                continue
            try:
                item = json.loads(line)
                handle = item["account"].lstrip("@")
                with db() as conn:
                    conn.execute(
                        "INSERT OR IGNORE INTO posts(id, account, text, media, due_at, created_at) "
                        "VALUES(?,?,?,?,?,?)",
                        (
                            item.get("id") or f"p_{abs(hash(line)) % 10**10}",
                            handle,
                            item["text"],
                            item.get("media"),
                            item.get("due") or iso(now()),
                            iso(now()),
                        ),
                    )
                ok += 1
            except (json.JSONDecodeError, KeyError) as exc:
                log("warn", f"bad inbox line in {path.name}: {exc}")
        DONE.mkdir(exist_ok=True)
        path.rename(DONE / path.name)
        log("ingest", f"{path.name}: {ok} line(s)")


# ------------------------------------------------------------------ browser
@asynccontextmanager
async def session(pw, handle: str):
    profile = PROFILES / handle
    profile.mkdir(parents=True, exist_ok=True)
    w, h = random.choice(VIEWPORTS)
    ctx = await pw.chromium.launch_persistent_context(
        user_data_dir=str(profile),
        executable_path=CHROME if Path(CHROME).exists() else None,
        headless=HEADLESS,
        viewport={"width": w, "height": h},
        locale="en-US",
        timezone_id="America/Toronto",
        args=[
            "--disable-blink-features=AutomationControlled",
            "--no-first-run",
            "--no-default-browser-check",
            "--disable-dev-shm-usage",
        ],
    )
    try:
        await ctx.add_init_script(STEALTH_JS)
        page = ctx.pages[0] if ctx.pages else await ctx.new_page()
        yield page
    finally:
        try:
            await ctx.close()
        except Exception:  # noqa: BLE001
            pass


async def type_human(page, selector: str, text: str) -> None:
    await page.click(selector)
    await human_pause(0.3, 0.9)
    for chunk in re.findall(r".{1,14}", text, re.S):
        await page.keyboard.type(chunk, delay=random.randint(28, 110))
        if random.random() < 0.12:
            await human_pause(0.15, 0.7)


async def logged_in(page) -> bool:
    await page.goto(HOME, wait_until="domcontentloaded")
    try:
        await page.wait_for_selector('[data-testid="SideNav_NewTweet_Button"]', timeout=15000)
        return True
    except Exception:  # noqa: BLE001
        return False


def extract_post_id(url: str) -> str | None:
    m = re.search(r"/status/(\d+)", url)
    return m.group(1) if m else None


# ------------------------------------------------------------------- actions
async def do_post(page, row) -> tuple[bool, str | None, str | None]:
    handle = row["account"]
    if not await logged_in(page):
        return False, None, "not logged in"

    media = row["media"]
    if media:
        await page.goto(COMPOSE, wait_until="domcontentloaded")
        await human_pause()
        inputs = page.locator('input[type="file"]')
        if await inputs.count():
            await inputs.first.set_input_files(media)
            await asyncio.sleep(jitter(4, 9))
    await page.goto(COMPOSE, wait_until="domcontentloaded")
    await page.wait_for_selector('[data-testid="tweetTextarea_0"]', timeout=20000)
    await type_human(page, '[data-testid="tweetTextarea_0"]', row["text"])
    await human_pause(0.8, 2.2)

    btn = page.locator('[data-testid="tweetButton"]').last
    await btn.click()
    try:
        await page.wait_for_selector('[data-testid="toast"]', timeout=25000)
    except Exception:  # noqa: BLE001
        if await page.locator('[data-testid="tweetTextarea_0"]').is_visible():
            return False, None, "composer still open (post likely rejected)"

    await page.goto(f"https://x.com/{handle}", wait_until="domcontentloaded")
    await human_pause(2.0, 4.0)
    links = await page.locator('a[href*="/status/"]').all()
    for link in links[:6]:
        href = await link.get_attribute("href")
        if href:
            pid = extract_post_id(href)
            if pid and row["text"][:24] in (await link.inner_text()):
                return True, pid, None
    if links:
        href = await links[0].get_attribute("href")
        return True, extract_post_id(href or ""), None
    return False, None, "posted but id not found"


async def do_ring(page, row) -> tuple[bool, str | None, str | None]:
    target = row["target_id"]
    await page.goto(f"https://x.com/i/status/{target}", wait_until="domcontentloaded")
    try:
        await page.wait_for_selector("article", timeout=20000)
    except Exception:  # noqa: BLE001
        return False, None, "post not found"
    await human_pause(1.5, 5.0)
    await page.mouse.wheel(0, random.randint(180, 700))
    await human_pause(0.6, 1.8)

    if row["kind"] == "like":
        await page.locator('[data-testid="like"]').first.click()
    elif row["kind"] == "repost":
        await page.locator('[data-testid="retweet"]').first.click()
        await human_pause(0.6, 1.6)
        await page.locator('[data-testid="retweetConfirm"]').click()
    elif row["kind"] == "quote":
        await page.locator('[data-testid="retweet"]').first.click()
        await human_pause(0.5, 1.4)
        await page.locator('a[href="/compose/post"]').first.click()
        await page.wait_for_selector('[data-testid="tweetTextarea_0"]', timeout=20000)
        await type_human(page, '[data-testid="tweetTextarea_0"]', row["comment"] or "")
        await human_pause(1.0, 2.0)
        await page.locator('[data-testid="tweetButton"]').last.click()
    else:
        return False, None, f"unknown kind {row['kind']}"
    await asyncio.sleep(jitter(1.5, 4.0))
    return True, target, None


# --------------------------------------------------------------------- loop
async def run_due(limit: int = 1) -> int:
    did = 0
    with db() as conn:
        posts = conn.execute(
            "SELECT * FROM posts WHERE state='queued' AND due_at<=? ORDER BY due_at LIMIT ?",
            (iso(now()), limit),
        ).fetchall()
        ring = conn.execute(
            "SELECT * FROM ring WHERE state='queued' AND due_at<=? ORDER BY due_at LIMIT ?",
            (iso(now()), limit),
        ).fetchall()

    for table, rows, fn in (("posts", posts, do_post), ("ring", ring, do_ring)):
        for row in rows:
            if STOP:
                return did
            handle = row["account"]
            with db() as conn:
                conn.execute(f"UPDATE {table} SET state='working' WHERE id=?", (row["id"],))
            log("start", f"{row['kind'] if table == 'ring' else 'post'} {row['id']}", handle)
            ok, xid, err = False, None, None
            try:
                async with async_playwright() as pw:
                    async with session(pw, handle) as page:
                        ok, xid, err = await fn(page, row)
                        await asyncio.sleep(jitter(2.0, 6.0))
            except Exception as exc:  # noqa: BLE001
                import traceback
                err = f"{type(exc).__name__}: {exc} @ {traceback.extract_tb(exc.__traceback__)[-1].lineno}"[:300]
            with db() as conn:
                if ok:
                    if table == "posts":
                        conn.execute(
                            "UPDATE posts SET state='done', x_id=?, error=NULL WHERE id=?",
                            (xid, row["id"]),
                        )
                    else:
                        conn.execute("UPDATE ring SET state='done', error=NULL WHERE id=?", (row["id"],))
                else:
                    tries = (row["tries"] or 0) + 1
                    conn.execute(
                        f"UPDATE {table} SET state=?, tries=?, error=? WHERE id=?",
                        ("queued" if tries < 3 else "failed", tries, err, row["id"]),
                    )
            log("ok" if ok else "fail", f"{row['id']}: {xid or err}", handle)
            did += 1
            if table == "posts" and ok and xid:
                schedule_ring(handle, xid)
            await asyncio.sleep(jitter(20, 70))
    return did


def schedule_ring(poster: str, xid: str) -> None:
    """Fan out reposts with jitter and partial coverage."""
    with db() as conn:
        cands = [
            r["handle"]
            for r in conn.execute("SELECT handle, ring_max FROM accounts WHERE handle<>? AND state<>'paused'", (poster,))
        ]
        if not cands:
            return
        pick = random.sample(cands, min(len(cands), random.randint(4, 12)))
        for i, handle in enumerate(pick):
            due = now().timestamp() + jitter(180, 60 * 45) + i * jitter(60, 420)
            kind = "repost"
            roll = random.random()
            if roll < 0.12:
                kind = "quote"
            elif roll < 0.3:
                kind = "like"
            conn.execute(
                "INSERT INTO ring(id, account, target_id, kind, due_at) VALUES(?,?,?,?,?)",
                (f"r_{abs(hash(handle + xid)) % 10**12}", handle, xid, kind, iso(from_ts(due))),
            )
    log("ring", f"queued {len(pick)} engagement tasks for {xid}", poster)


def housekeeping() -> None:
    with db() as conn:
        conn.execute(
            "UPDATE posts SET state='failed', error='stuck' "
            "WHERE state='working' AND due_at < ?",
            (iso(from_ts(now().timestamp() - 3600)),),
        )
        conn.execute("DELETE FROM runlog WHERE ts < ?", (iso(from_ts(now().timestamp() - 7 * 86400)),))
        for r in conn.execute(
            "SELECT handle FROM accounts WHERE state<>'paused' AND daily_cap>0"
        ).fetchall():
            conn.execute("UPDATE accounts SET last_post_at=last_post_at WHERE handle=?", (r["handle"],))


async def main(once: bool = False) -> None:
    signal.signal(signal.SIGTERM, lambda *_: globals().__setitem__("STOP", True))
    init_db()
    seed_due_times()
    log("boot", f"worker up (headless={HEADLESS})")
    while not STOP:
        ingest_inbox()
        try:
            await run_due(limit=1 if once else 3)
        except Exception as exc:  # noqa: BLE001
            log("error", f"loop: {type(exc).__name__}: {exc}"[:300])
        housekeeping()
        if once:
            break
        await asyncio.sleep(45)


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--once", action="store_true")
    args = ap.parse_args()
    asyncio.run(main(args.once))
