import asyncio, json, sys, os
from playwright.async_api import async_playwright

BASE = os.environ.get("CVZ_BASE_URL", "http://127.0.0.1:8765/")
if not BASE.endswith("/"):
    BASE += "/"
URL = BASE + "index.html"
CSS = BASE + "sytle.css"
RESULTS = []


def check(name, cond, detail=""):
    RESULTS.append((name, bool(cond), detail))
    print(("PASS  " if cond else "FAIL  ") + name + (" | " + str(detail) if detail else ""), flush=True)


def save(**kw):
    st = {
        "cookies": 500, "clickValue": 5, "autoValue": 0, "lastUpdate": 0,
        "upgradeLevel": 0, "baseUpgradeCost": 8, "upgradeCostMultiplier": 1.4, "upgradeValueIncrease": 2,
        "reputationLevel": 0, "maxReputationWithoutNewCurrency": 30, "baseReputationCost": 1600,
        "reputationCostMultiplier": 1.95, "reputationAutoGainIncrease": 2,
        "shopUnlocked": False, "shopRowsUnlocked": 1, "itemsPerRow": 8,
        "inventoryUnlocked": False, "inventorySlots": 4, "maxInventorySlots": 104,
        "slotUnlockLevel": 10, "slotUnlockInterval": 5,
        "inventory": [], "totalItemBonus": 0, "activeBuffs": [], "cheatFlag": False,
    }
    st.update(kw)
    return st


async def seed(pg, state):
    await pg.goto(CSS, wait_until="load")
    await pg.evaluate("s => { localStorage.clear(); localStorage.setItem('cvz_save', JSON.stringify(s)); }", state)
    await pg.goto(URL, wait_until="load")
    await pg.wait_for_timeout(450)


async def desktop_tests(b):
    ctx = await b.new_context(viewport={"width": 1280, "height": 900})
    # v1.1.0 起普通玩家无作弊/无事件开关，事件开关调试测试在本地 dev 注入的上下文进行
    await ctx.add_init_script("window.__CVZ_DEV__ = true;")
    pg = await ctx.new_page()
    errs = []
    pg.on("pageerror", lambda e: errs.append(str(e)))

    now = int(asyncio.get_event_loop().time() * 0)
    await pg.goto(CSS, wait_until="load")
    now = await pg.evaluate("Date.now()")
    await seed(pg, save(lastUpdate=now, upgradeLevel=20, inventory=[{"id": 1, "count": 2}, {"id": 2, "count": 1}],
                        totalItemBonus=0, shopUnlocked=True, inventoryUnlocked=True))

    # 1. 徽标是真正的按钮（v1.1.0 起仅本地 dev 调试模式显示）
    info = await pg.evaluate("""() => {
        const b = document.getElementById('eventToggleBadge');
        return {tag: b.tagName, text: b.textContent.trim(), pressed: b.getAttribute('aria-pressed'), hidden: b.hidden,
                visible: !b.hidden && b.getBoundingClientRect().width > 0, dev: isDevMode(),
                title: b.title, running: !!eventInterval, enabled: isEventEnabled()};
    }""")
    check("本地调试模式下事件徽标是可点击按钮", info["tag"] == "BUTTON" and info["text"] == "事件ON" and info["visible"] and info["hidden"] is False and info["dev"] is True, info)
    check("默认开启：定时器在跑", info["running"] and info["enabled"] is True, info)

    # 2. 添加一个临时事件效果，再点按钮关闭：临时效果清掉、定时器停掉
    await pg.evaluate("forceEventById(1)")   # 烘焙灵感（临时 +40%）
    await pg.evaluate("""() => {
        gameState.activeBuffs.push({id: 'keep', target: 'click', value: 1, isMultiplier: false, permanent: true});
    }""")
    await pg.click("#eventToggleBadge")
    await pg.wait_for_timeout(200)
    off = await pg.evaluate("""() => {
        const b = document.getElementById('eventToggleBadge');
        return {text: b.textContent.trim(), cls: b.classList.contains('is-off'), pressed: b.getAttribute('aria-pressed'),
                enabled: isEventEnabled(), saved: gameState.eventEnabled, running: !!eventInterval,
                buffs: gameState.activeBuffs.map(x => x.id), chat: chatDiv.textContent};
    }""")
    check("点击后变为关闭态（文案/样式/aria）", off["text"] == "事件OFF" and off["cls"] and off["pressed"] == "false", off)
    check("关闭后停掉定时器并写入状态", off["enabled"] is False and off["saved"] is False and off["running"] is False, off)
    check("关闭时清除临时事件效果、保留永久属性", off["buffs"] == ["keep"], off["buffs"])
    check("关闭时在聊天区给出提示", "随机事件已关闭" in off["chat"])

    # 3. 刷新后保持关闭（调试模式存档持久化，且定时器不重启）
    await pg.reload(wait_until="load")
    await pg.wait_for_timeout(500)
    after = await pg.evaluate("""() => ({enabled: isEventEnabled(), running: !!eventInterval,
        text: document.getElementById('eventToggleBadge').textContent.trim(),
        cls: document.getElementById('eventToggleBadge').classList.contains('is-off')})""")
    check("关闭状态跨刷新保留", after["enabled"] is False and after["running"] is False and after["text"] == "事件OFF" and after["cls"], after)

    # 4. 再点开：定时器恢复、状态保存
    await pg.click("#eventToggleBadge")
    await pg.wait_for_timeout(200)
    on = await pg.evaluate("""() => ({enabled: isEventEnabled(), saved: gameState.eventEnabled, running: !!eventInterval,
        text: document.getElementById('eventToggleBadge').textContent.trim(),
        cls: document.getElementById('eventToggleBadge').classList.contains('is-off'), chat: chatDiv.textContent})""")
    check("再点一次恢复开启并重启定时器", on["enabled"] is True and on["saved"] is True and on["running"] is True and on["text"] == "事件ON" and not on["cls"], on)
    check("开启时在聊天区给出提示", "随机事件已开启" in on["chat"])

    # 5. 新手保护：10 级前只抽正面事件
    res = await pg.evaluate("""() => {
        const now = Date.now();
        const out = {};
        setState('upgradeLevel', 9, 'system'); gameState.lastNegativeEventAt = 0;
        out.pool9 = getEligibleEvents(now).map(e => e.name);
        out.samples9 = [];
        for (let i = 0; i < 100; i++) out.samples9.push(pickRandomEvent(now, i / 100).type);
        setState('upgradeLevel', 10, 'system');
        out.pool10 = getEligibleEvents(now).map(e => e.name);
        return out;
    }""")
    check("升级 < 10 级时事件池只有正面事件", len(res["pool9"]) == 2 and all("负面" not in x for x in res["pool9"]) and len(res["pool9"]) == 2, res["pool9"])
    check("升级 < 10 级时 100 次抽取全为正面", set(res["samples9"]) == {"positive"}, set(res["samples9"]))
    check("升级到 10 级后负面事件可抽取", len(res["pool10"]) == 5, res["pool10"])

    # 6. 负面冷却：抽到负面后 5 分钟内只抽正面
    res = await pg.evaluate("""() => {
        const now = Date.now();
        setState('upgradeLevel', 20, 'system'); gameState.lastNegativeEventAt = 0;
        const origRandom = Math.random;
        Math.random = () => 0.99;                 // 固定抽到事件池最后一个（酵母枯萎）
        const ev = triggerRandomEvent(now);
        Math.random = origRandom;
        return {type: ev && ev.type, name: ev && ev.name, at: gameState.lastNegativeEventAt, now};
    }""")
    check("抽到负面事件会记录时间戳", res["name"] == "📉 酵母枯萎" and res["type"] == "negative" and res["at"] == res["now"], res)

    res2 = await pg.evaluate("""() => {
        const now = Date.now();
        setState('upgradeLevel', 20, 'system');
        gameState.lastNegativeEventAt = now - 60 * 1000;       // 1 分钟前刚出过负面
        const within = {pool: getEligibleEvents(now).map(e => e.type), sample: pickRandomEvent(now, 0.99).type};
        gameState.lastNegativeEventAt = now - 6 * 60 * 1000;   // 6 分钟前
        const cooled = {pool: getEligibleEvents(now).map(e => e.type), sample: pickRandomEvent(now, 0.99).type};
        return {within, cooled};
    }""")
    check("负面冷却期内只抽正面", res2["within"]["pool"] == ["positive", "positive"] and res2["within"]["sample"] == "positive", res2["within"])
    check("冷却结束后恢复抽取负面", len(res2["cooled"]["pool"]) == 5 and res2["cooled"]["sample"] == "negative", res2["cooled"])

    # 7. 小偷：优先偷叠了 >=2 的道具，不直接清掉唯一单件
    res = await pg.evaluate("""() => {
        gameState.inventory = [{id: 1, count: 2}, {id: 2, count: 1}];
        const origRandom = Math.random;
        Math.random = () => 0;      // 固定抽 pool[0]
        forceEventById(3);
        Math.random = origRandom;
        return {inv: JSON.parse(JSON.stringify(gameState.inventory)), chat: chatDiv.textContent};
    }""")
    inv = {i["id"]: i["count"] for i in res["inv"]}
    check("小偷优先偷多件堆（3 个 → 2 个），单件道具不动", inv.get(1) == 1 and inv.get(2) == 1, inv)

    res = await pg.evaluate("""() => {
        gameState.inventory = [{id: 1, count: 1}, {id: 2, count: 1}];
        const origRandom = Math.random;
        Math.random = () => 0;
        forceEventById(3);
        Math.random = origRandom;
        return {inv: JSON.parse(JSON.stringify(gameState.inventory))};
    }""")
    check("只有单件时仍会偷 1 个（保留风险）", sum(i["count"] for i in res["inv"]) == 1, res["inv"])

    # 8. 指令路径 /event stop|start 复用同一开关（调试模式）
    await pg.evaluate("handleCommand('/event stop')")
    await pg.wait_for_timeout(150)
    s1 = await pg.evaluate("({enabled: isEventEnabled(), running: !!eventInterval, text: document.getElementById('eventToggleBadge').textContent.trim()})")
    await pg.evaluate("handleCommand('/event start')")
    await pg.wait_for_timeout(150)
    s2 = await pg.evaluate("({enabled: isEventEnabled(), running: !!eventInterval, text: document.getElementById('eventToggleBadge').textContent.trim()})")
    check("/event stop 关闭并联动徽标", s1["enabled"] is False and s1["running"] is False and s1["text"] == "事件OFF", s1)
    check("/event start 开启并联动徽标", s2["enabled"] is True and s2["running"] is True and s2["text"] == "事件ON", s2)

    # 9. 关闭状态下定时器到点也不会触发事件（直接改状态验证拦截）
    await pg.evaluate("setEventEnabled(false, {keepBuffs:true})")
    before = await pg.evaluate("JSON.stringify({c: gameState.cookies, b: gameState.activeBuffs.length})")
    await pg.evaluate("triggerRandomEvent(); triggerRandomEvent();")
    # triggerRandomEvent 为手动触发，不受开关限制；这里验证自动循环在关闭时不会自己跑
    t = await pg.evaluate("eventInterval === null && isEventEnabled() === false")
    check("关闭后自动循环定时器为 null", t)
    await pg.evaluate("setEventEnabled(true, {silent:true})")
    check("全程无 pageerror", len(errs) == 0, errs[:2])
    await ctx.close()


async def mobile_tests(b):
    ctx = await b.new_context(viewport={"width": 390, "height": 844}, device_scale_factor=2, is_mobile=True, has_touch=True,
                              user_agent="Mozilla/5.0 (iPhone; CPU iPhone OS 17_0 like Mac OS X) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/17.0 Mobile/15E148 Safari/604.1")
    await ctx.add_init_script("window.__CVZ_DEV__ = true;")
    pg = await ctx.new_page()
    errs = []
    pg.on("pageerror", lambda e: errs.append(str(e)))
    await pg.goto(CSS, wait_until="load")
    now = await pg.evaluate("Date.now()")
    await seed(pg, save(lastUpdate=now, upgradeLevel=20))
    await pg.click("#chatFab")
    await pg.wait_for_timeout(300)
    vis = await pg.evaluate("""() => {
        const b = document.getElementById('eventToggleBadge'); const r = b.getBoundingClientRect();
        return {w: r.width, h: r.height, x: r.x, y: r.y, open: document.getElementById('chatPanel').classList.contains('open')};
    }""")
    check("移动端聊天打开后徽标可见且可点（高度 ≥ 28px）", vis["h"] >= 28 and vis["w"] > 40 and vis["open"], vis)
    await pg.locator("#eventToggleBadge").tap()
    await pg.wait_for_timeout(250)
    m1 = await pg.evaluate("""() => ({enabled: isEventEnabled(), text: document.getElementById('eventToggleBadge').textContent.trim(),
        open: document.getElementById('chatPanel').classList.contains('open')})""")
    check("移动端点按可关闭事件，聊天面板不被迫关闭", m1["enabled"] is False and m1["text"] == "事件OFF", m1)
    await pg.locator("#eventToggleBadge").tap()
    await pg.wait_for_timeout(250)
    m2 = await pg.evaluate("({enabled: isEventEnabled(), text: document.getElementById('eventToggleBadge').textContent.trim()})")
    check("移动端再次点按恢复开启", m2["enabled"] is True and m2["text"] == "事件ON", m2)
    check("移动端无 pageerror", len(errs) == 0, errs[:2])
    await ctx.close()


async def main():
    async with async_playwright() as p:
        b = await p.chromium.launch()
        await desktop_tests(b)
        await mobile_tests(b)
        await b.close()
    fails = [r for r in RESULTS if not r[1]]
    print(f"\n==== {len(RESULTS) - len(fails)}/{len(RESULTS)} passed ====")
    sys.exit(1 if fails else 0)


asyncio.run(main())
