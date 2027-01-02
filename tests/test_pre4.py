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


async def seed(pg, state):
    await pg.goto(CSS, wait_until="load")
    await pg.evaluate("s => { localStorage.clear(); localStorage.setItem('cvz_save', JSON.stringify(s)); }", state)
    await pg.goto(URL, wait_until="load")
    await pg.wait_for_timeout(500)


BADGE = """() => {
  const b = document.getElementById('eventToggleBadge');
  const r = b.getBoundingClientRect();
  const cs = getComputedStyle(b);
  return {hidden: b.hidden, display: cs.display, visible: !b.hidden && cs.display !== 'none' && r.width > 0 && r.height > 0,
          w: r.width, h: r.height, text: b.textContent.trim(), tabIndex: b.tabIndex,
          ariaHidden: b.getAttribute('aria-hidden')};
}"""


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
    await seed(pg, save(lastUpdate=now))

    check("普通模式加载页面无 4xx/5xx 请求", len(bad_resp) == 0, bad_resp)
    check("普通模式控制台无 error", len(console_errors) == 0, console_errors[:3])
    check("普通模式无 pageerror", len(page_errors) == 0, page_errors[:2])

    # 1. 普通玩家：没有关闭入口，事件固定开启
    st = await pg.evaluate("({type: typeof window.isDev, mode: isDevMode(), locked: isEventsLockedOn(), can: canControlEvents()})")
    check("公开模式不暴露 isDev、事件锁定开启且无控制权限", st["type"] == "undefined" and st["mode"] is False and st["locked"] is True and st["can"] is False, st)

    bd = await pg.evaluate(BADGE)
    check("普通玩家不显示事件开关按钮", bd["hidden"] is True and bd["display"] == "none" and bd["visible"] is False and bd["tabIndex"] == -1 and bd["ariaHidden"] == "true", bd)

    ev = await pg.evaluate("({enabled: isEventEnabled(), running: !!eventInterval, saved: gameState.eventEnabled})")
    check("普通模式事件默认在跑", ev["enabled"] is True and ev["running"] is True and ev["saved"] is True, ev)

    # 2. /help 不再把 /event 开关列为通用指令
    msg = await send(pg, "/help")
    check("/help 普通玩家只列通用指令并说明事件固定开启", "/help" in msg and "固定开启" in msg and "/event stop" not in msg and "作弊指令未开启" in msg, msg[:160])
    check("/help 非作弊模式不列作弊指令", "/cookie" not in msg and "/attribute" not in msg, msg[:160])

    # 3. 普通玩家输入 /event stop|start|clear 均被锁定拒绝
    await pg.evaluate("forceEventById(1)")
    has_tmp = await pg.evaluate("gameState.activeBuffs.length > 0")
    msg = await send(pg, "/event stop")
    s = await pg.evaluate("({enabled: isEventEnabled(), running: !!eventInterval, saved: gameState.eventEnabled, buffs: gameState.activeBuffs.length})")
    check("/event stop 被拒绝且给出锁定提示", "锁定开启" in msg and s["enabled"] is True and s["running"] is True and s["saved"] is True and s["buffs"] == 1, f"{s} | {msg}")

    msg = await send(pg, "/event start")
    s = await pg.evaluate("({enabled: isEventEnabled(), running: !!eventInterval})")
    check("/event start 普通玩家同样收到锁定提示", "锁定开启" in msg and s["enabled"] is True and s["running"] is True, f"{s} | {msg}")

    msg = await send(pg, "/event clear")
    s = await pg.evaluate("({enabled: isEventEnabled(), running: !!eventInterval, buffs: gameState.activeBuffs.length})")
    check("/event clear 普通玩家被拒绝、临时效果未被清除", "锁定开启" in msg and has_tmp and s["buffs"] == 1 and s["running"] is True, f"{s} | {msg}")

    msg = await send(pg, "/event happen 0")
    check("/event happen 仍需作弊权限", "作弊模式未开启" in msg, msg)
    msg = await send(pg, "/event xxx")
    check("/event 未知子命令仍被拦截", "作弊模式未开启" in msg, msg)
    c0 = await pg.evaluate("gameState.cookies")
    msg = await send(pg, "/cookie add 100")
    c1 = await pg.evaluate("gameState.cookies")
    check("/cookie 仍被拦截", c1 == c0 and "作弊模式未开启" in msg, f"{c0}->{c1} | {msg}")

    # 4. 绕过尝试：按钮点击、控制台调用、直接改状态
    await pg.evaluate("document.getElementById('eventToggleBadge').click()")
    s = await pg.evaluate("({enabled: isEventEnabled(), running: !!eventInterval})")
    check("程序化点击隐藏按钮无法关闭事件", s["enabled"] is True and s["running"] is True, s)

    msg = await pg.evaluate("""() => {
        const r = setEventEnabled(false);
        return {r, enabled: isEventEnabled(), running: !!eventInterval, saved: gameState.eventEnabled,
                chat: chatDiv.textContent};
    }""")
    check("控制台调用 setEventEnabled(false) 返回 true 且不生效", msg["r"] is True and msg["enabled"] is True and msg["running"] is True and msg["saved"] is True and "锁定开启" in msg["chat"], msg)

    await pg.evaluate("gameState.eventEnabled = false")
    s = await pg.evaluate("({enabled: isEventEnabled(), running: !!eventInterval})")
    check("普通模式直接篡改 eventEnabled=false 仍视为开启", s["enabled"] is True and s["running"] is True, s)

    # 普通模式保存时 eventEnabled 一定是 true
    await pg.evaluate("saveGameSync()")
    saved = await pg.evaluate("JSON.parse(decodeSavePayload(localStorage.getItem('cvz_save'))).eventEnabled")
    check("普通模式存档中 eventEnabled 保持为 true", saved is True, saved)

    # 5. 旧存档（eventEnabled:false）读档恢复开启并提示
    await pg.goto(CSS, wait_until="load")
    await pg.evaluate("s => { localStorage.clear(); localStorage.setItem('cvz_save', JSON.stringify(s)); }", save(lastUpdate=now, eventEnabled=False))
    await pg.goto(URL, wait_until="load")
    await pg.wait_for_timeout(600)
    mig = await pg.evaluate("""() => ({enabled: isEventEnabled(), running: !!eventInterval, saved: gameState.eventEnabled,
        chat: chatDiv.textContent, badgeHidden: document.getElementById('eventToggleBadge').hidden})""")
    check("旧存档 eventEnabled:false 读档后恢复开启并提示", mig["enabled"] is True and mig["running"] is True and mig["saved"] is True and "固定开启" in mig["chat"] and mig["badgeHidden"] is True, mig)

    check("普通模式全流程无 pageerror", len(page_errors) == 0, page_errors[:2])
    await ctx.close()
    await desktop_dev_tests(b)


async def desktop_dev_tests(b):
    # v1.1.0：作弊模式仅能由加载前的本地 dev 标记开启
    ctx = await b.new_context(viewport={"width": 1280, "height": 900})
    await ctx.add_init_script("window.__CVZ_DEV__ = true;")
    pg = await ctx.new_page()
    page_errors = []
    pg.on("pageerror", lambda e: page_errors.append(str(e)))
    await pg.goto(CSS, wait_until="load")
    now = await pg.evaluate("Date.now()")
    await pg.evaluate("s => { localStorage.clear(); localStorage.setItem('cvz_save', JSON.stringify(s)); }", save(lastUpdate=now))
    await pg.goto(URL, wait_until="load")
    await pg.wait_for_timeout(500)

    check("加载期本地 dev 标记开启调试模式", await pg.evaluate("isDevMode()") is True)
    bd = await pg.evaluate(BADGE)
    check("作弊模式显示调试开关按钮", bd["hidden"] is False and bd["visible"] is True and bd["w"] > 40 and bd["h"] >= 24 and bd["text"] == "事件ON", bd)

    msg = await send(pg, "/help")
    check("作弊模式 /help 同时列作弊指令与事件开关", "/event stop" in msg and "/cookie" in msg and "作弊指令未开启" not in msg, msg[:200])

    await pg.evaluate("gameState.activeBuffs.push({id: 'keep', target: 'click', value: 1, isMultiplier: false, permanent: true})")
    await pg.click("#eventToggleBadge")
    await pg.wait_for_timeout(200)
    off = await pg.evaluate("""() => ({enabled: isEventEnabled(), saved: gameState.eventEnabled, running: !!eventInterval,
        text: document.getElementById('eventToggleBadge').textContent.trim(), cls: document.getElementById('eventToggleBadge').classList.contains('is-off'),
        buffs: gameState.activeBuffs.map(x => x.id), chat: chatDiv.textContent})""")
    check("作弊模式点击开关可关闭事件并清除临时效果", off["enabled"] is False and off["saved"] is False and off["running"] is False and off["text"] == "事件OFF" and off["cls"] and off["buffs"] == ["keep"] and "随机事件已关闭" in off["chat"], off)

    await pg.click("#eventToggleBadge")
    await pg.wait_for_timeout(200)
    on = await pg.evaluate("""() => ({enabled: isEventEnabled(), saved: gameState.eventEnabled, running: !!eventInterval,
        text: document.getElementById('eventToggleBadge').textContent.trim()})""")
    check("作弊模式再次点击恢复开启", on["enabled"] is True and on["saved"] is True and on["running"] is True and on["text"] == "事件ON", on)

    await send(pg, "/event stop")
    check("作弊模式 /event stop 生效", await pg.evaluate("isEventEnabled()") is False and await pg.evaluate("!!eventInterval") is False)
    await send(pg, "/event start")
    check("作弊模式 /event start 生效", await pg.evaluate("isEventEnabled()") is True and await pg.evaluate("!!eventInterval") is True)
    await send(pg, "/event start")
    msg = await pg.evaluate("chatDiv.lastElementChild.textContent")
    check("作弊模式重复 start 提示已在运行中", "已在运行中" in msg, msg)

    before = await pg.evaluate("gameState.cookies")
    await send(pg, "/event happen 0")
    after = await pg.evaluate("gameState.cookies")
    check("作弊模式 /event happen 生效", after > before, f"{before}->{after}")

    await pg.evaluate("forceEventById(1)")
    await send(pg, "/event clear")
    check("作弊模式 /event clear 生效", await pg.evaluate("gameState.activeBuffs.filter(b => !b.permanent).length") == 0)

    # 作弊模式关闭事件后保存，再以普通模式加载：应恢复开启
    await send(pg, "/event stop")
    await pg.evaluate("saveGameSync()")
    payload = await pg.evaluate("localStorage.getItem('cvz_save')")
    check("调试模式下关闭事件的存档可写出 eventEnabled:false", await pg.evaluate("JSON.parse(decodeSavePayload(localStorage.getItem('cvz_save'))).eventEnabled") is False)
    check("调试模式无 pageerror", len(page_errors) == 0, page_errors[:2])
    await ctx.close()

    nctx = await b.new_context(viewport={"width": 1280, "height": 900})
    npg = await nctx.new_page()
    await npg.goto(CSS, wait_until="load")
    await npg.evaluate("p => { localStorage.clear(); localStorage.setItem('cvz_save', p); }", payload)
    await npg.goto(URL, wait_until="load")
    await npg.wait_for_timeout(600)
    rec = await npg.evaluate("({dev: isDevMode(), enabled: isEventEnabled(), running: !!eventInterval, saved: gameState.eventEnabled, chat: chatDiv.textContent})")
    check("作弊模式关闭并保存后，普通模式加载自动恢复开启", rec["dev"] is False and rec["enabled"] is True and rec["running"] is True and rec["saved"] is True and "固定开启" in rec["chat"], rec)
    await nctx.close()


async def mobile_tests(b):
    ctx = await b.new_context(viewport={"width": 390, "height": 844}, device_scale_factor=2, is_mobile=True, has_touch=True,
                              user_agent="Mozilla/5.0 (iPhone; CPU iPhone OS 17_0 like Mac OS X) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/17.0 Mobile/15E148 Safari/604.1")
    pg = await ctx.new_page()
    errs = []
    pg.on("pageerror", lambda e: errs.append(str(e)))
    await pg.goto(CSS, wait_until="load")
    now = await pg.evaluate("Date.now()")
    await seed(pg, save(lastUpdate=now))

    await pg.click("#chatFab")
    await pg.wait_for_timeout(300)
    bd = await pg.evaluate(BADGE)
    check("移动端普通玩家同样不显示事件开关", bd["hidden"] is True and bd["display"] == "none" and bd["visible"] is False, bd)

    await pg.fill("#chatInput", "/event stop")
    await pg.press("#chatInput", "Enter")
    await pg.wait_for_timeout(250)
    s = await pg.evaluate("({enabled: isEventEnabled(), running: !!eventInterval, saved: gameState.eventEnabled, msg: chatDiv.lastElementChild.textContent})")
    check("移动端 /event stop 被锁定提示拒绝", "锁定开启" in s["msg"] and s["enabled"] is True and s["running"] is True and s["saved"] is True, s)

    check("移动端普通模式无 pageerror", len(errs) == 0, errs[:2])
    await ctx.close()
    await mobile_dev_tests(b)


async def mobile_dev_tests(b):
    ctx = await b.new_context(viewport={"width": 390, "height": 844}, device_scale_factor=2, is_mobile=True, has_touch=True,
                              user_agent="Mozilla/5.0 (iPhone; CPU iPhone OS 17_0 like Mac OS X) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/17.0 Mobile/15E148 Safari/604.1")
    await ctx.add_init_script("window.__CVZ_DEV__ = true;")
    pg = await ctx.new_page()
    errs = []
    pg.on("pageerror", lambda e: errs.append(str(e)))
    await pg.goto(CSS, wait_until="load")
    now = await pg.evaluate("Date.now()")
    await pg.evaluate("s => { localStorage.clear(); localStorage.setItem('cvz_save', JSON.stringify(s)); }", save(lastUpdate=now))
    await pg.goto(URL, wait_until="load")
    await pg.wait_for_timeout(500)
    await pg.click("#chatFab")
    await pg.wait_for_timeout(300)

    bd = await pg.evaluate(BADGE)
    check("移动端作弊模式显示调试开关且高度足够", bd["visible"] is True and bd["h"] >= 28 and bd["w"] > 40, bd)
    await pg.locator("#eventToggleBadge").tap()
    await pg.wait_for_timeout(250)
    m1 = await pg.evaluate("({enabled: isEventEnabled(), text: document.getElementById('eventToggleBadge').textContent.trim(), open: document.getElementById('chatPanel').classList.contains('open')})")
    check("移动端作弊模式点按可关闭事件", m1["enabled"] is False and m1["text"] == "事件OFF" and m1["open"] is True, m1)
    await pg.locator("#eventToggleBadge").tap()
    await pg.wait_for_timeout(250)
    m2 = await pg.evaluate("({enabled: isEventEnabled(), text: document.getElementById('eventToggleBadge').textContent.trim()})")
    check("移动端作弊模式再次点按恢复开启", m2["enabled"] is True and m2["text"] == "事件ON", m2)

    check("移动端作弊模式无 pageerror", len(errs) == 0, errs[:2])
    await ctx.close()


def repo_checks():
    ev = open(os.path.join(REPO, "www", "events.js"), encoding="utf-8").read()
    check("events.js 声明事件锁定策略常量与权限函数", "EVENTS_LOCKED_ON = true" in ev and "function canControlEvents" in ev and "function enforceEventPolicy" in ev)
    check("events.js 锁定期间 isEventEnabled 恒为 true", "if(!canControlEvents()) return true;" in ev)
    idx = open(os.path.join(REPO, "www", "index.html"), encoding="utf-8").read()
    check("index.html 事件按钮默认 hidden", 'id="eventToggleBadge"' in idx and 'hidden aria-hidden="true" tabindex="-1"' in idx)
    css = open(os.path.join(REPO, "www", "sytle.css"), encoding="utf-8").read()
    check("样式表显式隐藏 hidden 状态的事件按钮", ".event-toggle[hidden] { display: none; }" in css)
    ex = open(os.path.join(REPO, "www", "dev.example.js"), encoding="utf-8").read()
    check("dev.example.js 说明作弊模式才显示事件调试开关", "调试开关" in ex and "固定开启" in ex)
    r = subprocess.run(["npm", "run", "build"], cwd=REPO, capture_output=True, text=True)
    check("npm run build 正常退出", r.returncode == 0, (r.stdout + r.stderr).strip()[:80])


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
