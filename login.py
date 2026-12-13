#!/usr/bin/env python3
from __future__ import annotations
"""Open one account's profile headed so you can log in by hand.

  ./login.py handle1 handle2 ...
  ./login.py handle1          # single account, closes on Enter
"""
import asyncio
import sys

from playwright.async_api import async_playwright

from common import CHROME, PROFILES, db, init_db, log


async def one(pw, handle: str, batch: bool) -> None:
    PROFILES.mkdir(parents=True, exist_ok=True)
    ctx = await pw.chromium.launch_persistent_context(
        user_data_dir=str(PROFILES / handle),
        executable_path=CHROME,
        headless=False,
        viewport={"width": 1440, "height": 900},
        args=["--disable-blink-features=AutomationControlled", "--no-first-run"],
    )
    page = ctx.pages[0] if ctx.pages else await ctx.new_page()
    await page.goto("https://x.com/login")
    print(f"\n>>> Log in as @{handle}. Leave 'Remember me' on.")
    if batch:
        input("    press Enter when the home timeline is showing... ")
    else:
        input("    press Enter to close this profile... ")
    if not batch:
        await ctx.close()


async def main(handles, batch):
    for h in handles:
        async with async_playwright() as pw:
            await one(pw, h.lstrip("@"), batch)
        with db() as conn:
            conn.execute("UPDATE accounts SET state='warming' WHERE handle=?", (h.lstrip("@"),))
        log("login", "profile saved", h)
    print("done")


if __name__ == "__main__":
    init_db()
    hs = sys.argv[1:]
    if not hs:
        sys.exit("usage: ./login.py handle [handle ...]")
    asyncio.run(main(hs, batch=len(hs) > 1))
