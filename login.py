#!/usr/bin/env python3
from __future__ import annotations
"""Open one account's profile and get it logged in.

  ./login.py handle1 handle2 ...     # batch: opens each profile in turn
  ./login.py handle1                 # single account, closes on Enter

If ~/x-ring/creds.json holds the handle, the username and password are typed
for you; you only solve the OTP / captcha and press Enter once the timeline
loads.

creds.json shape: {"handle": {"user": "login", "pass": "secret"}, ...}
"""
import asyncio
import json
import sys

from playwright.async_api import async_playwright

from common import CHROME, PROFILES, ROOT, db, human_pause, init_db, log

CREDS = ROOT / "creds.json"


def creds_for(handle: str):
    if not CREDS.exists():
        return None
    try:
        return json.loads(CREDS.read_text()).get(handle)
    except json.JSONDecodeError:
        return None


async def logged_in(page) -> bool:
    await page.goto("https://x.com/home", wait_until="domcontentloaded")
    try:
        await page.wait_for_selector('[data-testid="SideNav_NewTweet_Button"]', timeout=12000)
        return True
    except Exception:  # noqa: BLE001
        return False


async def fill_login(page, cred: dict) -> None:
    """Type identifier and password the way a person would. Best effort."""
    try:
        await page.wait_for_selector('input[name="text"]', timeout=20000)
    except Exception:  # noqa: BLE001
        print("    (no login form — maybe already signed in)")
        return
    await page.click('input[name="text"]')
    await human_pause(0.3, 0.8)
    await page.keyboard.type(cred["user"], delay=70)
    await page.keyboard.press("Enter")
    await human_pause(1.5, 3.0)

    # X sometimes asks to confirm the username before showing the password.
    try:
        confirm = page.locator('input[data-testid="ocfEnterTextTextInput"]')
        if await confirm.count() and await confirm.is_visible():
            await confirm.click()
            await page.keyboard.type(cred["user"], delay=60)
            await page.keyboard.press("Enter")
            await human_pause(1.5, 3.0)
    except Exception:  # noqa: BLE001
        pass

    try:
        pw = page.locator('input[name="password"]')
        await pw.wait_for(timeout=25000)
        await pw.click()
        await human_pause(0.3, 0.7)
        await page.keyboard.type(cred["pass"], delay=55)
        await page.keyboard.press("Enter")
        print("    credentials submitted — solve the code/captcha if X shows one")
    except Exception:  # noqa: BLE001
        print("    password field not found — finish by hand")


async def one(pw, handle: str, batch: bool) -> bool:
    PROFILES.mkdir(parents=True, exist_ok=True)
    ctx = await pw.chromium.launch_persistent_context(
        user_data_dir=str(PROFILES / handle),
        executable_path=CHROME,
        headless=False,
        viewport={"width": 1440, "height": 900},
        locale="en-US",
        args=["--disable-blink-features=AutomationControlled", "--no-first-run"],
    )
    ok = True
    try:
        page = ctx.pages[0] if ctx.pages else await ctx.new_page()
        if await logged_in(page):
            print(f">>> @{handle} already logged in")
        else:
            await page.goto("https://x.com/i/flow/login", wait_until="domcontentloaded")
            cred = creds_for(handle)
            if cred:
                print(f">>> @{handle}: filling saved credentials ({cred['user']})")
                await fill_login(page, cred)
            else:
                print(f">>> @{handle}: no saved creds, log in by hand")

            if batch:
                input("    press Enter when the home timeline is showing... ")
                await human_pause(1.0, 2.0)
                if not await logged_in(page):
                    print(f"    !! @{handle} is still not signed in")
                    ok = False
            else:
                input("    press Enter to close this window... ")
    finally:
        if not batch:
            await ctx.close()
    return ok


async def main(handles, batch):
    good = []
    for h in handles:
        h = h.lstrip("@")
        async with async_playwright() as pw:
            if await one(pw, h, batch):
                good.append(h)
                with db() as conn:
                    conn.execute(
                        "UPDATE accounts SET state=CASE WHEN state='new' THEN 'warming' ELSE state END "
                        "WHERE handle=?",
                        (h,),
                    )
                log("login", "profile saved", h)
    print(f"signed in: {len(good)}/{len(handles)} {good}")


if __name__ == "__main__":
    init_db()
    hs = sys.argv[1:]
    if not hs:
        sys.exit("usage: ./login.py handle [handle ...]")
    asyncio.run(main(hs, batch=len(hs) > 1))
