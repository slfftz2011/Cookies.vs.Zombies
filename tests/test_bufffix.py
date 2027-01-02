# -*- coding: utf-8 -*-
"""验证 P0 修复：限时 buff 以绝对到期时间为准，读档/刷新/缺少 expireTime 都不会永久生效。"""
import asyncio, json, sys, os
from playwright.async_api import async_playwright

BASE = os.environ.get("CVZ_BASE_URL", "http://127.0.0.1:8765/")
if not BASE.endswith("/"):
    BASE += "/"
URL = BASE + "index.html"
CSS = BASE + "sytle.css"
results = []

def check(name, cond, detail=""):
    results.append((name, bool(cond), detail))
    print(("PASS " if cond else "FAIL ") + name + (" | " + detail if detail else ""))

async def new_page(b):
    ctx = await b.new_context()
    pg = await ctx.new_page()
    errs = []
    pg.on("pageerror", lambda e: errs.append(str(e)))
    return ctx, pg, errs

async def seed(pg, save):
    # 先离开游戏页再写 localStorage，避免 beforeunload 的 saveGame 把注入的存档覆盖掉
    await pg.goto(CSS, wait_until="load")
    await pg.evaluate("s => { localStorage.clear(); localStorage.setItem('cvz_save', JSON.stringify(s)); }", save)
    await pg.goto(URL, wait_until="load")
    await pg.wait_for_timeout(500)

def base_save(**kw):
    s = {"cookies": 500, "clickValue": 5, "upgradeLevel": 0, "reputationLevel": 0,
         "autoValue": 1, "totalItemBonus": 0, "lastUpdate": "__now__",
         "inventory": [], "activeBuffs": [], "shopUnlocked": True, "inventoryUnlocked": True}
    s.update(kw)
    return s

async def click_once(pg):
    before = await pg.evaluate("gameState.cookies")
    await pg.evaluate("gainCookies(gameState.clickValue + gameState.totalItemBonus, {clientX:100, clientY:100})")
    after = await pg.evaluate("gameState.cookies")
    return after - before

async def main():
    async with async_playwright() as p:
        b = await p.chromium.launch()

        # 1. 过期 buff 读档后不再生效（原 bug 复现路径）
        ctx, pg, errs = await new_page(b)
        await pg.goto(URL, wait_until="load")
        now = await pg.evaluate("Date.now()")
        save = base_save(lastUpdate=now, activeBuffs=[
            {"id": 1, "target": "click", "value": 0.4, "isMultiplier": True, "expireTime": now - 5000}])
        await seed(pg, save)
        buffs = await pg.evaluate("gameState.activeBuffs")
        delta = await click_once(pg)
        shown = await pg.evaluate("document.getElementById('clickValueDisplay').innerText")
        check("过期 buff 读档即清除", buffs == [], f"activeBuffs={buffs}")
        check("过期 buff 不影响点击收益", abs(delta - 5) < 1e-9, f"单次点击 +{delta}，界面 {shown!r}")
        check("无 pageerror", not errs, str(errs[:2]))
        await ctx.close()

        # 2. 未过期 buff 跨刷新保留，并在到期后自动失效
        ctx, pg, errs = await new_page(b)
        await pg.goto(URL, wait_until="load")
        now = await pg.evaluate("Date.now()")
        save = base_save(lastUpdate=now, activeBuffs=[
            {"id": 2, "target": "click", "value": 0.4, "isMultiplier": True,
             "expireTime": now + 4000, "label": "烘焙灵感"}])
        await seed(pg, save)
        buffs = await pg.evaluate("gameState.activeBuffs.length")
        delta1 = await click_once(pg)
        check("未过期 buff 刷新后仍生效", buffs == 1 and abs(delta1 - 7) < 1e-9, f"len={buffs}, +{delta1}")
        await pg.wait_for_timeout(4500)
        buffs2 = await pg.evaluate("gameState.activeBuffs.length")
        delta2 = await click_once(pg)
        chat = await pg.evaluate("document.getElementById('chatMessages').innerText")
        check("到期后自动失效（无刷新）", buffs2 == 0 and abs(delta2 - 5) < 1e-9, f"len={buffs2}, +{delta2}")
        check("到期有聊天提示", "烘焙灵感已结束" in chat, chat.replace("\n", " / ")[-80:])
        check("无 pageerror", not errs, str(errs[:2]))
        await ctx.close()

        # 3. 永久 buff 不受影响；畸形数据被丢弃
        ctx, pg, errs = await new_page(b)
        await pg.goto(URL, wait_until="load")
        now = await pg.evaluate("Date.now()")
        bad = [
            {"id": 10, "target": "click", "value": 2, "isMultiplier": False, "permanent": True},
            {"id": 11, "target": "click", "value": 100, "isMultiplier": False},          # 缺 expireTime
            {"id": 12, "target": "click", "value": 100, "isMultiplier": False, "expireTime": "oops"},
            "garbage", None,
            {"id": 13, "target": "auto", "value": 0.5, "isMultiplier": True, "expireTime": now - 1},
        ]
        save = base_save(lastUpdate=now, activeBuffs=bad)
        await seed(pg, save)
        buffs = await pg.evaluate("gameState.activeBuffs")
        delta = await click_once(pg)
        check("永久 buff 保留、畸形/过期项被丢弃", [x["id"] for x in buffs] == [10], f"{buffs}")
        check("永久 buff 正确生效（5+2）", abs(delta - 7) < 1e-9, f"+{delta}")
        # 存档写回后不应含过期项
        await pg.evaluate("saveGame()")
        await pg.wait_for_timeout(200)
        raw = await pg.evaluate("JSON.parse(decodeSavePayload(localStorage.getItem('cvz_save'))).activeBuffs")
        check("写档时已过滤过期项", [x["id"] for x in raw] == [10], f"{raw}")
        check("无 pageerror", not errs, str(errs[:2]))
        await ctx.close()

        # 4. 事件仍能正常施加 buff，且只带绝对到期时间（无 setTimeout 依赖）
        ctx, pg, errs = await new_page(b)
        await pg.goto(URL, wait_until="load")
        await pg.wait_for_timeout(400)
        await pg.evaluate("forceEventById(1)")   # 烘焙灵感
        await pg.wait_for_timeout(1200)
        info = await pg.evaluate("""() => {
            const b = gameState.activeBuffs[0];
            return b ? {target:b.target, value:b.value, label:b.label, left: Math.round(b.expireTime - Date.now()), hasId: b.id != null} : null;
        }""")
        delta = await click_once(pg)
        check("事件 buff 带绝对到期时间", info and 57000 <= info["left"] <= 60000 and info["label"] == "烘焙灵感", str(info))
        check("事件 buff 立即生效", abs(delta - 7) < 1e-9, f"+{delta}")
        check("无 pageerror", not errs, str(errs[:2]))
        await ctx.close()

        # 5. 回归：点击 / 升级 / 自动收益 / 存档
        ctx, pg, errs = await new_page(b)
        await pg.goto(URL, wait_until="load")
        await pg.wait_for_timeout(400)
        await pg.evaluate("gainCookies(gameState.clickValue, {clientX:10, clientY:10})")
        c1 = await pg.evaluate("gameState.cookies")
        await pg.evaluate("upgradeClick()")
        lvl = await pg.evaluate("gameState.upgradeLevel")
        cv = await pg.evaluate("gameState.clickValue")
        check("点击与升级正常", abs(c1 - 505) < 1e-9 and lvl == 1 and cv == 7, f"cookies={c1}, lvl={lvl}, click={cv}")
        check("无 pageerror", not errs, str(errs[:2]))
        await ctx.close()

        await b.close()

    failed = [r for r in results if not r[1]]
    print(f"\n{len(results) - len(failed)}/{len(results)} passed")
    sys.exit(1 if failed else 0)

asyncio.run(main())
