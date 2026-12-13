#!/usr/bin/env python3
from __future__ import annotations
"""Turn a content bank into per-account queue files, then ship them.

Bank format: blocks separated by a line of '---'. Each block is one idea and
may carry `media: path` on its own first line.

  ./feed.py bank.txt                       # 1 post per account, dry run summary
  ./feed.py bank.txt --per-account 2
  ./feed.py bank.txt --per-account 2 --push box@host:/Users/x/x-ring/inbox/
"""
import argparse
import json
import random
import sqlite3
import subprocess
import tempfile
from pathlib import Path

from common import db, init_db

HOOKS = ["", "", "", "honestly, ", "reminder: ", "hot take: ", "listen — ", "real talk: "]
TAILS = [
    "", "", "",
    "\n\nsave this one.",
    "\n\nyou'll want this later.",
    "\n\nbookmark it.",
    "\n\nthoughts?",
]


def blocks(text: str) -> list[dict]:
    out = []
    for raw in text.split("\n---\n"):
        raw = raw.strip()
        if not raw:
            continue
        media = None
        if raw.lower().startswith("media:"):
            first, _, rest = raw.partition("\n")
            media = first.split(":", 1)[1].strip()
            raw = rest.strip()
        if raw:
            out.append({"text": raw, "media": media})
    return out


def variant(text: str) -> str:
    head = random.choice(HOOKS)
    body = text
    if head and body[:1].isupper():
        body = body[0].lower() + body[1:]
    return head + body + random.choice(TAILS)


def recent_texts(conn, handle: str, limit: int = 40) -> set[str]:
    rows = conn.execute(
        "SELECT text FROM posts WHERE account=? ORDER BY created_at DESC LIMIT ?",
        (handle, limit),
    )
    return {r["text"][:60] for r in rows}


def main(bank_path, per_account, push, limits):
    items = blocks(Path(bank_path).read_text())
    if not items:
        raise SystemExit("bank empty")
    init_db()
    with db() as conn:
        accounts = [
            dict(r)
            for r in conn.execute(
                "SELECT handle, state, daily_cap FROM accounts WHERE state<>'paused'"
            )
        ]
        if not accounts:
            raise SystemExit("no accounts in accounts.json")
        files: dict[str, list[dict]] = {}
        pool = items[:]
        random.shuffle(pool)
        for acct in accounts:
            n = per_account if acct["state"] != "new" else max(1, per_account // 2)
            n = min(n, acct["daily_cap"], limits)
            seen = recent_texts(conn, acct["handle"])
            picked = []
            for item in pool:
                if len(picked) >= n:
                    break
                if item["text"][:60] in seen:
                    continue
                picked.append(item)
            for item in picked:
                files.setdefault(acct["handle"], []).append(
                    {"account": acct["handle"], "text": variant(item["text"]), "media": item["media"]}
                )

    if not push:
        for handle, rows in files.items():
            print(f"@{handle}: {len(rows)}")
        print(f"\n{sum(len(v) for v in files.values())} posts across {len(files)} accounts "
              f"(bank has {len(items)} blocks)")
        return

    tmp = Path(tempfile.mkdtemp())
    for handle, rows in files.items():
        (tmp / f"{handle}.jsonl").write_text("\n".join(json.dumps(r) for r in rows))
    subprocess.run(["scp", "-q", *map(str, tmp.glob("*.jsonl")), push], check=True)
    print(f"pushed {len(files)} queue file(s) to {push}")


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("bank")
    ap.add_argument("--per-account", type=int, default=1)
    ap.add_argument("--push", default=None)
    ap.add_argument("--max", dest="limits", type=int, default=99)
    a = ap.parse_args()
    main(a.bank, a.per_account, a.push, a.limits)
