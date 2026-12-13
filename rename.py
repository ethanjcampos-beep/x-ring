#!/usr/bin/env python3
from __future__ import annotations
"""Rename a placeholder slot to the account's real handle after login.

  ./rename.py acct03 sometrade3

Moves profiles/<old> to profiles/<new> and rewrites the account, its posts and
its ring rows. Refuses if the target profile already exists.
"""
import sys

from common import PROFILES, db, init_db, log


def main(old: str, new: str) -> None:
    old, new = old.lstrip("@"), new.lstrip("@")
    if not new.replace("_", "").isalnum():
        raise SystemExit(f"handle {new!r} should be alphanumeric/underscore")
    src, dst = PROFILES / old, PROFILES / new
    if dst.exists():
        raise SystemExit(f"profile {dst} already exists")
    if not src.exists():
        raise SystemExit(f"no profile for {old} — log in first")
    src.rename(dst)
    with db() as conn:
        if not conn.execute("SELECT 1 FROM accounts WHERE handle=?", (new,)).fetchone():
            conn.execute(
                "INSERT INTO accounts(handle, state, daily_cap, ring_max) VALUES(?,?,?,?)",
                (new, "warming", 1, 0),
            )
        conn.execute("UPDATE posts SET account=? WHERE account=?", (new, old))
        conn.execute("UPDATE ring SET account=? WHERE account=?", (new, old))
        conn.execute("DELETE FROM accounts WHERE handle=?", (old,))
    log("rename", f"{old} -> {new}")
    print(f"{old} -> {new}  (state=warming, cap 1)")


if __name__ == "__main__":
    init_db()
    if len(sys.argv) != 3:
        sys.exit("usage: ./rename.py old_handle new_handle")
    main(sys.argv[1], sys.argv[2])
