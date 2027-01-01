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


def base_save(**kw):
    st = {
        "cookies": 10000, "clickValue": 5, "autoValue": 0, "lastUpdate": 0,
        "upgradeLevel": 10, "baseUpgradeCost": 8, "upgradeCostMultiplier": 1.4, "upgradeValueIncrease": 2,
        "reputationLevel": 0, "maxReputationWithoutNewCurrency": 30, "baseReputationCost": 1600,
        "reputationCostMultiplier": 1.95, "reputationAutoGainIncrease": 2,
        "shopUnlocked": True, "shopRowsUnlocked": 1, "itemsPerRow": 8,
        "inventoryUnlocked": True, "inventorySlots": 4, "maxInventorySlots": 104,
        "slotUnlockLevel": 10, "slotUnlockInterval": 5,
        "inventory": [], "totalItemBonus": 0, "activeBuffs": [], "cheatFlag": False,
    }
    st.update(kw)
    return st


async def new_page(b, mobile):
    if mobile:
        ctx = await b.new_context(viewport={"width": 390, "height": 844}, device_scale_factor=2,
                                  is_mobile=True, has_touch=True,
                                  user_agent="Mozilla/5.0 (iPhone; CPU iPhone OS 17_0 like Mac OS X) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/17.0 Mobile/15E148 Safari/604.1")
    else:
        ctx = await b.new_context(viewport={"width": 1280, "height": 900})
    pg = await ctx.new_page()
    errs = []
    pg.on("pageerror", lambda e: errs.append(str(e)))
    await pg.add_init_script("""
        window.__docClickAdds = 0;
        const _add = document.addEventListener.bind(document);
        document.addEventListener = function(type, ...rest) {
            if (type === 'click') window.__docClickAdds++;
            return _add(type, ...rest);
        };
    """)
    return ctx, pg, errs


async def seed(pg, save):
    await pg.goto(CSS, wait_until="load")
    await pg.evaluate("s => { localStorage.clear(); localStorage.setItem('cvz_save', JSON.stringify(s)); }", save)
    await pg.goto(URL, wait_until="load")
    await pg.wait_for_timeout(450)


async def main():
    async with async_playwright() as p:
        b = await p.chromium.launch()

        # ================= 移动端 =================
        ctx, pg, errs = await new_page(b, True)
        save = base_save(lastUpdate=0)
        await pg.goto(CSS, wait_until="load")
        now = await pg.evaluate("Date.now()")
        save["lastUpdate"] = now
        await pg.evaluate("s => { localStorage.clear(); localStorage.setItem('cvz_save', JSON.stringify(s)); }", save)
        await pg.goto(URL, wait_until="load")
        await pg.wait_for_timeout(450)
        check("移动端形态识别", await pg.evaluate("isMobileDevice()") is True)

        # 打开商店
        await pg.click("#shopButton")
        await pg.wait_for_timeout(300)
        check("商店已打开", await pg.is_visible("#shopModal"))

        # --- 监听泄漏：多次重绘商店后 document click 监听不增长 ---
        n0 = await pg.evaluate("window.__docClickAdds")
        for _ in range(5):
            await pg.evaluate("renderShop()")
        await pg.wait_for_timeout(100)
        n1 = await pg.evaluate("window.__docClickAdds")
        check("重绘商店 5 次不新增 document click 监听", n1 == n0, f"{n0} -> {n1}")

        # --- 移动端点按商品：不扣款，先看说明 ---
        first = pg.locator(".shop-item").first
        c0 = await pg.evaluate("gameState.cookies")
        await first.tap()
        await pg.wait_for_timeout(250)
        c1 = await pg.evaluate("gameState.cookies")
        tip_visible = await pg.evaluate("!!activeTooltip")
        tip_text = await pg.evaluate("activeTooltip ? activeTooltip.innerText : ''")
        check("点按商品不扣曲奇", c0 == c1, f"{c0} -> {c1}")
        check("点按后弹出说明弹层", tip_visible and "曲奇戒指" in tip_text, tip_text.replace("\n", " / ")[:80])
        check("弹层带购买按钮", await pg.locator(".tooltip-action-btn").count() == 1)
        check("弹层显示当前持有量", "0/5个" in tip_text, tip_text.replace("\n", " / "))

        # 再点一次商品 = 收起
        await first.tap()
        await pg.wait_for_timeout(200)
        check("再次点按同一商品收起弹层", await pg.evaluate("!!activeTooltip") is False)

        # 点开 → 点购买按钮 → 扣款并入库
        await first.tap()
        await pg.wait_for_timeout(200)
        await pg.locator(".tooltip-action-btn").tap()
        await pg.wait_for_timeout(350)
        c2 = await pg.evaluate("gameState.cookies")
        inv = await pg.evaluate("JSON.stringify(gameState.inventory)")
        tip_after = await pg.evaluate("!!activeTooltip")
        card_text = await pg.locator(".shop-item").first.inner_text()
        check("点购买按钮后扣款 480", c2 == c1 - 480, f"{c1} -> {c2}")
        check("物品入背包 1 个", json.loads(inv) == [{"id": 1, "count": 1}], inv)
        check("购买后弹层关闭", tip_after is False)
        check("商品卡数量刷新为 1/5", "1/5" in card_text.replace("\n", " "), card_text.replace("\n", " "))
        check("商店重绘后监听未额外增长", await pg.evaluate("window.__docClickAdds") == n0)

        # 再点开，确认显示的是最新数量（非购买前快照）
        await pg.locator(".shop-item").first.tap()
        await pg.wait_for_timeout(200)
        tip2 = await pg.evaluate("activeTooltip ? activeTooltip.innerText : ''")
        check("再次点开显示最新数量 1/5个", "1/5个" in tip2, tip2.replace("\n", " / "))

        # 点弹层外区域关闭
        await pg.locator("#shopModal h2").first.click()
        await pg.wait_for_timeout(200)
        check("点空白处关闭弹层", await pg.evaluate("!!activeTooltip") is False)

        # 满叠商品：按钮禁用、不扣款
        await pg.evaluate("setState('inventory', [{id:1,count:5}], 'system'); calculateTotalBonus(); updateInventoryDisplay(); renderShop();")
        await pg.wait_for_timeout(200)
        await pg.locator(".shop-item").first.tap()
        await pg.wait_for_timeout(200)
        btn_disabled = await pg.evaluate("!!(document.querySelector('.tooltip-action-btn') && document.querySelector('.tooltip-action-btn').disabled)")
        label = await pg.evaluate("document.querySelector('.tooltip-action-btn') ? document.querySelector('.tooltip-action-btn').textContent : ''")
        c3 = await pg.evaluate("gameState.cookies")
        if await pg.locator(".tooltip-action-btn").count():
            await pg.locator(".tooltip-action-btn").tap(force=True)
            await pg.wait_for_timeout(150)
        check("满叠商品按钮显示“已满”且禁用", btn_disabled and label == "已满", f"disabled={btn_disabled} label={label}")
        check("满叠商品点击不扣款", await pg.evaluate("gameState.cookies") == c3)

        # 背包格子 tap 仍是纯说明（无购买按钮），分解按钮可用
        await pg.evaluate("hideGlobalTooltip(); shopModal.classList.add('hidden'); invModal.classList.remove('hidden'); updateInventoryDisplay();")
        await pg.wait_for_timeout(200)
        await pg.wait_for_timeout(200)
        slot = pg.locator("#inventoryGridContainer > div > div").first
        await slot.tap()
        await pg.wait_for_timeout(200)
        tip3 = await pg.evaluate("activeTooltip ? activeTooltip.innerText : ''")
        check("背包格子点按只显示说明，无操作按钮", "曲奇戒指" in tip3 and await pg.locator(".tooltip-action-btn").count() == 0, tip3.replace("\n", " / ")[:70])
        await pg.evaluate("hideGlobalTooltip()")
        await pg.locator(".decompose-btn").first.tap()
        await pg.wait_for_timeout(300)
        inv2 = await pg.evaluate("JSON.stringify(gameState.inventory)")
        c4 = await pg.evaluate("gameState.cookies")
        check("分解按钮仍可用（返还 60%）", json.loads(inv2) == [{"id": 1, "count": 4}] and c4 == c3 + 288, f"inv={inv2} cookies={c4}")

        # --- 聊天 XSS ---
        await pg.evaluate("hideGlobalTooltip(); invModal.classList.add('hidden'); mobileChatOpen = true; document.getElementById('chatPanel').classList.add('open');")
        payload = '<img src=x onerror="window.__xss=1">'
        await pg.fill("#chatInput", payload)
        await pg.click("#sendChatBtn")
        await pg.wait_for_timeout(400)
        xss_flag = await pg.evaluate("window.__xss")
        img_count = await pg.evaluate("chatDiv.querySelectorAll('img').length")
        last_txt = await pg.evaluate("chatDiv.lastElementChild ? chatDiv.lastElementChild.innerText : ''")
        check("聊天输入 <img onerror> 不执行", xss_flag is None, f"__xss={xss_flag}")
        check("聊天区未生成 img 元素", img_count == 0, f"img={img_count}")
        check("恶意文本按字面显示", "<img src=x" in last_txt, last_txt[:70])
        check("移动端无未捕获异常", len(errs) == 0, errs[:3])
        await ctx.close()

        # ================= 桌面端 =================
        ctx, pg, errs = await new_page(b, False)
        save = base_save()
        await pg.goto(CSS, wait_until="load")
        now = await pg.evaluate("Date.now()")
        save["lastUpdate"] = now
        await pg.evaluate("s => { localStorage.clear(); localStorage.setItem('cvz_save', JSON.stringify(s)); }", save)
        await pg.goto(URL, wait_until="load")
        await pg.wait_for_timeout(450)
        check("桌面端不进入移动形态", await pg.evaluate("isMobileDevice()") is False)

        await pg.click("#shopButton")
        await pg.wait_for_timeout(300)
        item = pg.locator(".shop-item").first
        await item.hover()
        await pg.wait_for_timeout(200)
        tipd = await pg.evaluate("activeTooltip ? activeTooltip.innerText : ''")
        check("桌面端悬停显示说明", "曲奇戒指" in tipd and "点击收益 +1" in tipd, tipd.replace("\n", " / ")[:80])
        check("桌面端 tooltip 无购买按钮", await pg.locator(".tooltip-action-btn").count() == 0)

        cd0 = await pg.evaluate("gameState.cookies")
        await item.click()
        await pg.wait_for_timeout(300)
        cd1 = await pg.evaluate("gameState.cookies")
        check("桌面端点击仍直接购买", cd1 == cd0 - 480 and json.loads(await pg.evaluate("JSON.stringify(gameState.inventory)")) == [{"id": 1, "count": 1}], f"{cd0} -> {cd1}")

        # 关闭商店弹窗后再测聊天（桌面端聊天面板在弹窗下层）
        await pg.click("#closeShopButton")
        await pg.wait_for_timeout(250)
        check("桌面端关闭商店按钮生效", await pg.evaluate("getComputedStyle(shopModal).display") == "none")

        # 桌面聊天 XSS
        await pg.fill("#chatInput", '<svg onload="window.__xss2=1"></svg><b>bold</b>')
        await pg.click("#sendChatBtn")
        await pg.wait_for_timeout(300)
        check("桌面聊天不执行 SVG onload", await pg.evaluate("window.__xss2") is None)
        check("桌面聊天不解析 HTML 标签", await pg.evaluate("chatDiv.lastElementChild.querySelectorAll('b,svg').length") == 0)
        check("桌面端无未捕获异常", len(errs) == 0, errs[:3])
        await ctx.close()

        await b.close()

    fails = [r for r in RESULTS if not r[1]]
    print(f"\n==== {len(RESULTS) - len(fails)}/{len(RESULTS)} passed ====")
    sys.exit(1 if fails else 0)


asyncio.run(main())
