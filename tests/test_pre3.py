import asyncio, json, os, subprocess, sys
from playwright.async_api import async_playwright

BASE = os.environ.get("CVZ_BASE_URL", "http://127.0.0.1:8765/")
if not BASE.endswith("/"):
    BASE += "/"
URL = BASE + "index.html"
CSS = BASE + "sytle.css"
REPO = os.environ.get("CVZ_REPO", os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
RESULTS = []


def check(name, cond, detail=""):
    RESULTS.append((name, bool(cond), detail))
    print(("PASS  " if cond else "FAIL  ") + name + (" | " + str(detail) if detail else ""), flush=True)


def save(**kw):
    st = {
        "cookies": 500, "clickValue": 5, "autoValue": 0, "lastUpdate": 0,
        "upgradeLevel": 20, "baseUpgradeCost": 8, "upgradeCostMultiplier": 1.4, "upgradeValueIncrease": 2,
        "reputationLevel": 0, "maxReputationWithoutNewCurrency": 30, "baseReputationCost": 1600,
        "reputationCostMultiplier": 1.95, "reputationAutoGainIncrease": 2,
        "shopUnlocked": True, "shopRowsUnlocked": 1, "itemsPerRow": 8,
        "inventoryUnlocked": True, "inventorySlots": 8, "maxInventorySlots": 104,
        "slotUnlockLevel": 10, "slotUnlockInterval": 5,
        "inventory": [], "totalItemBonus": 0, "activeBuffs": [], "cheatFlag": False,
    }
    st.update(kw)
    return st


async def send(pg, cmd):
    await pg.fill("#chatInput", cmd)
    await pg.press("#chatInput", "Enter")
    await pg.wait_for_timeout(200)
    return await pg.evaluate("chatDiv.lastElementChild ? chatDiv.lastElementChild.textContent : ''")


async def desktop_tests(b):
    ctx = await b.new_context(viewport={"width": 1280, "height": 900})
    pg = await ctx.new_page()
    bad_resp, failed, console_errors, page_errors = [], [], [], []
    pg.on("response", lambda r: bad_resp.append((r.status, r.url.split("/")[-1])) if r.status >= 400 else None)
    pg.on("requestfailed", lambda r: failed.append(r.url))
    pg.on("console", lambda m: console_errors.append(m.text) if m.type == "error" else None)
    pg.on("pageerror", lambda e: page_errors.append(str(e)))

    await pg.goto(CSS, wait_until="load")
    now = await pg.evaluate("Date.now()")
    await pg.evaluate("s => { localStorage.clear(); localStorage.setItem('cvz_save', JSON.stringify(s)); }", save(lastUpdate=now))
    bad_resp.clear(); failed.clear(); console_errors.clear()
    await pg.goto(URL, wait_until="load")
    await pg.wait_for_timeout(800)

    check("加载页面无 4xx/5xx 请求", len(bad_resp) == 0, bad_resp)
    check("未再请求 capacitor.js / dev.js", not any("capacitor.js" in u or "dev.js" in u for u in failed + [x[1] for x in bad_resp]), failed)
    check("控制台无 error", len(console_errors) == 0, console_errors[:3])
    check("无 pageerror", len(page_errors) == 0, page_errors[:2])

    # 默认非作弊模式（v1.1.0 起不再定义全局 isDev，控制台无法解锁）
    st = await pg.evaluate("({devType: typeof window.isDev, mode: isDevMode()})")
    check("普通模式不暴露 isDev 且 isDevMode 为 false", st["devType"] == "undefined" and st["mode"] is False, st)
    await pg.evaluate("window.isDev = true; window.__CVZ_DEV__ = true")
    check("控制台设置 window.isDev / __CVZ_DEV__ 无法开启作弊", await pg.evaluate("isDevMode()") is False and "/cookie" not in await send(pg, "/help"))

    # /help 公开（pre.4 起事件锁定开启，通用指令只有 /help）
    msg = await send(pg, "/help")
    check("/help 普通玩家可用且说明事件固定开启", "通用" in msg and "固定开启" in msg and "/event stop" not in msg and "作弊指令未开启" in msg, msg[:120])
    check("/help 非作弊模式不列作弊指令", "/cookie" not in msg and "作弊指令未开启" in msg, msg[:160])

    # 普通玩家：/event stop / start / clear 被锁定拒绝，事件保持开启
    c0 = await pg.evaluate("gameState.cookies")
    msg = await send(pg, "/event stop")
    s1 = await pg.evaluate("({enabled: isEventEnabled(), running: !!eventInterval, saved: gameState.eventEnabled, hidden: document.getElementById('eventToggleBadge').hidden})")
    check("/event stop 普通玩家被锁定提示拒绝", "锁定开启" in msg and s1["enabled"] is True and s1["running"] is True and s1["saved"] is True and s1["hidden"] is True, f"{s1} | {msg}")

    msg = await send(pg, "/event start")
    check("/event start 普通玩家收到锁定提示", "锁定开启" in msg, msg)

    await pg.evaluate("forceEventById(1)")
    has_tmp = await pg.evaluate("gameState.activeBuffs.length > 0")
    msg = await send(pg, "/event clear")
    s3 = await pg.evaluate("({buffs: gameState.activeBuffs.length, enabled: isEventEnabled(), running: !!eventInterval})")
    check("/event clear 普通玩家被拒绝、临时效果保留", "锁定开启" in msg and has_tmp and s3["buffs"] == 1 and s3["enabled"] is True and s3["running"] is True, f"{s3} | {msg}")

    # 普通玩家：作弊类指令仍被拦截
    msg = await send(pg, "/cookie add 100")
    c1 = await pg.evaluate("gameState.cookies")
    check("作弊指令 /cookie 仍被拦截", c1 == c0 and "作弊模式未开启" in msg, f"{c0}->{c1} | {msg}")
    msg = await send(pg, "/event happen 0")
    check("/event happen 仍需要作弊权限", "作弊模式未开启" in msg, msg)
    msg = await send(pg, "/event xxx")
    check("/event 未知子命令被拦截", "作弊模式未开启" in msg, msg)

    # 开启作弊模式：仅可通过加载前注入的本地 dev 标记
    await pg.add_init_script("window.__CVZ_DEV__ = true;")
    await pg.reload(wait_until="load")
    await pg.wait_for_timeout(600)
    check("加载期本地 dev 标记可开启作弊模式", await pg.evaluate("isDevMode()") is True and await pg.evaluate("typeof window.__CVZ_DEV__") == "undefined")
    msg = await send(pg, "/help")
    check("作弊模式下 /help 同时列出作弊指令", "/cookie" in msg and "作弊指令未开启" not in msg, msg[:160])
    msg = await send(pg, "/cookie add 100")
    c2 = await pg.evaluate("gameState.cookies")
    check("作弊模式下 /cookie add 生效", c2 == c1 + 100, f"{c1}->{c2}")

    before = await pg.evaluate("gameState.cookies")
    msg = await send(pg, "/event happen 0")
    after = await pg.evaluate("gameState.cookies")
    check("作弊模式下 /event happen 生效", after > before, f"{before}->{after} | {msg[:80]}")

    await pg.evaluate("forceEventById(1)")
    msg = await send(pg, "/event clear")
    check("作弊模式下 /event clear 仍可用", await pg.evaluate("gameState.activeBuffs.length") == 0 and "已清除" in msg, msg)

    await send(pg, "/event stop")
    check("/event stop 在作弊模式下同样生效", await pg.evaluate("isEventEnabled()") is False)
    await send(pg, "/event start")
    check("/event start 在作弊模式下同样生效", await pg.evaluate("isEventEnabled()") is True)

    # 作弊属性指令回归
    msg = await send(pg, "/attribute click add 5 testuuid")
    check("作弊属性指令仍可用", await pg.evaluate("gameState.activeBuffs.some(b => b.id === 'testuuid' && b.permanent === true)") is True, msg[:80])
    await send(pg, "/attribute remove testuuid")
    check("作弊属性移除仍可用", await pg.evaluate("gameState.activeBuffs.some(b => b.id === 'testuuid')") is False)

    check("切换作弊模式过程无 pageerror", len(page_errors) == 0, page_errors[:2])
    await ctx.close()


async def mobile_tests(b):
    ctx = await b.new_context(viewport={"width": 390, "height": 844}, device_scale_factor=2, is_mobile=True, has_touch=True,
                              user_agent="Mozilla/5.0 (iPhone; CPU iPhone OS 17_0 like Mac OS X) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/17.0 Mobile/15E148 Safari/604.1")
    pg = await ctx.new_page()
    errs = []
    pg.on("pageerror", lambda e: errs.append(str(e)))
    await pg.goto(CSS, wait_until="load")
    now = await pg.evaluate("Date.now()")
    await pg.evaluate("s => { localStorage.clear(); localStorage.setItem('cvz_save', JSON.stringify(s)); }", save(lastUpdate=now))
    await pg.goto(URL, wait_until="load")
    await pg.wait_for_timeout(500)
    check("移动端输入框提示已更新", "查看可用指令" in await pg.get_attribute("#chatInput", "placeholder"))
    await pg.click("#chatFab")
    await pg.wait_for_timeout(300)
    await pg.fill("#chatInput", "/event stop")
    await pg.press("#chatInput", "Enter")
    await pg.wait_for_timeout(250)
    s = await pg.evaluate("({enabled: isEventEnabled(), running: !!eventInterval, hidden: document.getElementById('eventToggleBadge').hidden, msg: chatDiv.lastElementChild.textContent})")
    check("移动端普通玩家 /event stop 被锁定提示拒绝且开关隐藏", "锁定开启" in s["msg"] and s["enabled"] is True and s["running"] is True and s["hidden"] is True, s)
    check("移动端无 pageerror", len(errs) == 0, errs[:2])
    await ctx.close()


def repo_checks():
    pkg = json.load(open(os.path.join(REPO, "package.json"), encoding="utf-8"))
    scripts = pkg.get("scripts", {})
    check("sync 脚本不再串接 build:css", "build:css" not in str(scripts.get("sync", "")), scripts.get("sync"))
    check("build:css 指向已存在的输入与输出", "tailwind.input.css" in str(scripts.get("build:css", "")) and "tailwind.build.css" in str(scripts.get("build:css", "")), scripts.get("build:css"))
    check("sync 脚本已可执行", scripts.get("sync") == "npx cap sync android", scripts.get("sync"))
    r = subprocess.run(["npm", "run", "build"], cwd=REPO, capture_output=True, text=True)
    check("npm run build 正常退出", r.returncode == 0, (r.stdout + r.stderr).strip()[:80])
    # sync 指向 npx cap sync，不再串联不存在的 npm 子脚本（不实际执行 npx cap，避免联网安装 CLI）
    r = subprocess.run(["npm", "pkg", "get", "scripts.sync"], cwd=REPO, capture_output=True, text=True)
    out = (r.stdout + r.stderr).strip()
    check("npm 读取 sync 脚本正常且无 build:css 串接", r.returncode == 0 and "npx cap sync android" in out and "build:css" not in out, out)
    idx = open(os.path.join(REPO, "www", "index.html"), encoding="utf-8").read()
    check("index.html 不再引用 capacitor.js / dev.js", "capacitor.js" not in idx and "dev.js" not in idx)
    ex = open(os.path.join(REPO, "www", "dev.example.js"), encoding="utf-8").read()
    check("dev.example.js 存在并给出开启方式", "window.isDev = true" in ex)


async def main():
    repo_checks()
    async with async_playwright() as p:
        b = await p.chromium.launch()
        await desktop_tests(b)
        await mobile_tests(b)
        await b.close()
    fails = [r for r in RESULTS if not r[1]]
    print(f"\n==== {len(RESULTS) - len(fails)}/{len(RESULTS)} passed ====")
    sys.exit(1 if fails else 0)


asyncio.run(main())
