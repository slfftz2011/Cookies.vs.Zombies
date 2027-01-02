import asyncio, json, os, re, subprocess, sys
from playwright.async_api import async_playwright

BASE = os.environ.get("CVZ_BASE_URL", "http://127.0.0.1:8765/")
if not BASE.endswith("/"):
    BASE += "/"
URL = BASE + "index.html"
CSS = BASE + "sytle.css"
REPO = os.environ.get("CVZ_REPO", os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
RESULTS = []


def decode_save_text(text):
    """Python 侧复现 savecodec.js：CVZ1.<base64>.<fnv1a> → 明文 JSON；旧档明文直接返回。"""
    if not text.startswith("CVZ1."):
        return text
    import base64
    rest = text[len("CVZ1."):]
    b64, _sum = rest.rsplit(".", 1)
    raw = bytearray(base64.b64decode(b64))
    secret = b"CookieVsZombies-save-v1"
    for i in range(len(raw)):
        raw[i] ^= secret[i % len(secret)]
    h = 0x811C9DC5
    for b in raw:
        h ^= b
        h = (h * 0x01000193) & 0xFFFFFFFF
    assert format(h, "08x") == _sum, "校验和不匹配"
    return raw.decode("utf-8")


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
        "eventEnabled": True, "lastNegativeEventAt": 0,
    }
    st.update(kw)
    return st


async def seed(pg, state):
    await pg.goto(CSS, wait_until="load")
    await pg.evaluate("s => { localStorage.clear(); localStorage.setItem('cvz_save', JSON.stringify(s)); }", state)


async def open_modal(pg, mobile=False):
    if mobile:
        await pg.locator("#saveManageButton").scroll_into_view_if_needed()
        await pg.locator("#saveManageButton").tap()
    else:
        await pg.click("#saveManageButton")
    await pg.wait_for_timeout(250)


async def floating_at(pg, x_ratio, y_ratio, mobile=False):
    box = await pg.locator("#cookieButton").bounding_box()
    x = box["x"] + box["width"] * x_ratio
    y = box["y"] + box["height"] * y_ratio
    if mobile:
        await pg.touchscreen.tap(x, y)
    else:
        await pg.mouse.click(x, y)
    await pg.wait_for_timeout(40)
    info = await pg.evaluate("""() => {
        const list = document.querySelectorAll('#cookieButton .floating');
        const fl = list[list.length - 1];
        if (!fl) return null;
        const r = fl.getBoundingClientRect();
        return {cx: r.left + r.width / 2, cy: r.top + r.height / 2, text: fl.textContent,
                left: fl.style.left, top: fl.style.top, count: list.length,
                offsetParent: fl.offsetParent && fl.offsetParent.id,
                anim: getComputedStyle(fl).animationName, pos: getComputedStyle(fl).position};
    }""")
    return (x, y), info


async def floating_tests(b):
    ctx = await b.new_context(viewport={"width": 1280, "height": 900})
    pg = await ctx.new_page()
    errs = []
    pg.on("pageerror", lambda e: errs.append(str(e)))
    await seed(pg, save(cookies=5000))
    await pg.goto(URL, wait_until="load")
    await pg.wait_for_timeout(500)

    geo = await pg.evaluate("""() => {
        const r = cookieBtn.getBoundingClientRect();
        return {pos: getComputedStyle(cookieBtn).position, w: r.width, h: r.height};
    }""")
    check("曲奇按钮自身为定位上下文（floating 相对按钮定位）", geo["pos"] == "relative", geo)

    # 左上位置点击
    (tx, ty), info = await floating_at(pg, 0.25, 0.3)
    check("桌面点击生成漂浮文字", info is not None and info["text"].startswith("+"), info)
    if info:
        check("漂浮文字以点击位置为中心（左上）", abs(info["cx"] - tx) <= 6 and abs(info["cy"] - ty) <= 8,
              f"click=({tx:.1f},{ty:.1f}) center=({info['cx']:.1f},{info['cy']:.1f})")
        check("漂浮文字挂在曲奇按钮内且相对按钮定位", info["offsetParent"] == "cookieButton" and info["pos"] == "absolute", info)
        check("漂浮动画为 floatUp", info["anim"] == "floatUp", info["anim"])

    # 上飘与移除：记录初始中心，再等 300ms
    start = await pg.evaluate("""() => {
        const fl = document.querySelectorAll('#cookieButton .floating');
        const el = fl[fl.length - 1]; const r = el.getBoundingClientRect();
        return {cx: r.left + r.width / 2, cy: r.top + r.height / 2, opacity: getComputedStyle(el).opacity};
    }""")
    await pg.wait_for_timeout(300)
    later = await pg.evaluate("""() => {
        const fl = document.querySelectorAll('#cookieButton .floating');
        const el = fl[fl.length - 1];
        if (!el) return null;
        const r = el.getBoundingClientRect();
        return {cx: r.left + r.width / 2, cy: r.top + r.height / 2, opacity: Number(getComputedStyle(el).opacity)};
    }""")
    check("漂浮文字沿点击位置向上移动", later is not None and (start["cy"] - later["cy"]) >= 8 and abs(later["cx"] - start["cx"]) <= 2,
          f"start={start} later={later}")
    check("漂浮过程中逐渐变透明", later is not None and later["opacity"] < 1.0, later)
    await pg.wait_for_timeout(600)
    left = await pg.evaluate("document.querySelectorAll('#cookieButton .floating').length")
    check("漂浮文字 0.85 秒后自动移除", left == 0, left)

    # 右下位置点击（与左上不同坐标）
    (tx2, ty2), info2 = await floating_at(pg, 0.75, 0.72)
    check("右下点击位置同样生效", info2 is not None and abs(info2["cx"] - tx2) <= 6 and abs(info2["cy"] - ty2) <= 8,
          f"click=({tx2:.1f},{ty2:.1f}) center=({info2['cx']:.1f},{info2['cy']:.1f})" if info2 else info2)
    check("两次点击的漂浮位置不同（不再固定点位）", info2 is not None and info is not None and
          abs(float(info2["left"][:-2]) - float(info["left"][:-2])) > 30, (info, info2))

    # 键盘触发（clientX/clientY=0）回退按钮中心
    await pg.wait_for_timeout(900)
    await pg.evaluate("""() => {
        cookieBtn.focus();
        cookieBtn.dispatchEvent(new MouseEvent('click', {bubbles: true, clientX: 0, clientY: 0}));
    }""")
    await pg.wait_for_timeout(30)
    kb = await pg.evaluate("""() => {
        const list = document.querySelectorAll('#cookieButton .floating');
        const el = list[list.length - 1];
        if (!el) return null;
        const r = el.getBoundingClientRect(); const b = cookieBtn.getBoundingClientRect();
        return {cx: r.left + r.width / 2, cy: r.top + r.height / 2, bx: b.left + b.width / 2, by: b.top + b.height / 2};
    }""")
    check("无坐标事件（键盘触发）回退到按钮中心", kb is not None and abs(kb["cx"] - kb["bx"]) <= 6 and abs(kb["cy"] - kb["by"]) <= 8, kb)

    # 连续快速点击不串位置
    await pg.wait_for_timeout(900)
    b1 = await pg.locator("#cookieButton").bounding_box()
    await pg.mouse.click(b1["x"] + b1["width"] * 0.2, b1["y"] + b1["height"] * 0.5)
    await pg.mouse.click(b1["x"] + b1["width"] * 0.8, b1["y"] + b1["height"] * 0.5)
    await pg.wait_for_timeout(40)
    multi = await pg.evaluate("""() => Array.from(document.querySelectorAll('#cookieButton .floating')).map(el => {
        const r = el.getBoundingClientRect(); return {cx: r.left + r.width / 2, left: el.style.left};
    })""")
    check("连续点击各自生成漂浮文字", len(multi) == 2, multi)
    if len(multi) == 2:
        check("连续点击位置互相独立", abs(multi[0]["cx"] - multi[1]["cx"]) > 100, multi)

    check("桌面点击流程无 pageerror", len(errs) == 0, errs[:2])
    await ctx.close()


async def mobile_floating_tests(b):
    ctx = await b.new_context(viewport={"width": 390, "height": 844}, is_mobile=True, has_touch=True, device_scale_factor=2)
    pg = await ctx.new_page()
    errs = []
    pg.on("pageerror", lambda e: errs.append(str(e)))
    await seed(pg, save(cookies=5000))
    await pg.goto(URL, wait_until="load")
    await pg.wait_for_timeout(500)

    (tx, ty), info = await floating_at(pg, 0.72, 0.28, mobile=True)
    check("移动端点按生成漂浮文字", info is not None and info["text"].startswith("+"), info)
    if info:
        check("移动端漂浮文字位于点按位置（修复 touch 无 clientX 固定定位问题）",
              abs(info["cx"] - tx) <= 7 and abs(info["cy"] - ty) <= 9,
              f"tap=({tx:.1f},{ty:.1f}) center=({info['cx']:.1f},{info['cy']:.1f})")
        check("移动端漂浮文字有有效定位值", info["left"].endswith("px") and info["top"].endswith("px"), info)
        check("移动端漂浮文字挂在按钮内并相对按钮定位", info["offsetParent"] == "cookieButton" and info["pos"] == "absolute", info)

    s1 = await pg.evaluate("""() => {
        const list = document.querySelectorAll('#cookieButton .floating');
        const r = list[list.length - 1].getBoundingClientRect(); return {cy: r.top + r.height / 2};
    }""")
    await pg.wait_for_timeout(280)
    s2 = await pg.evaluate("""() => {
        const list = document.querySelectorAll('#cookieButton .floating');
        if (!list.length) return null; const r = list[list.length - 1].getBoundingClientRect(); return {cy: r.top + r.height / 2};
    }""")
    check("移动端漂浮文字从点按位置向上移动", s2 is not None and s1["cy"] - s2["cy"] >= 8, (s1, s2))

    # 点按另一处
    await pg.wait_for_timeout(700)
    (tx2, ty2), info2 = await floating_at(pg, 0.3, 0.72, mobile=True)
    check("移动端不同点按位置产生不同漂浮位置", info2 is not None and abs(info2["cx"] - tx2) <= 7 and abs(info2["cy"] - ty2) <= 9 and info is not None
          and abs(float(info2["left"][:-2]) - float(info["left"][:-2])) > 50, (info, info2))

    # 单次点按只加一次收益
    await pg.wait_for_timeout(900)
    before = await pg.evaluate("gameState.cookies")
    box = await pg.locator("#cookieButton").bounding_box()
    await pg.touchscreen.tap(box["x"] + box["width"] * 0.5, box["y"] + box["height"] * 0.5)
    await pg.wait_for_timeout(350)
    after = await pg.evaluate("gameState.cookies")
    check("移动端单次点按只结算一次（防 touchstart+click 双计）", after - before == 5, f"{before}->{after}")

    check("移动端点击流程无 pageerror", len(errs) == 0, errs[:2])
    await ctx.close()


async def desktop_save_tests(b):
    ctx = await b.new_context(viewport={"width": 1280, "height": 900}, accept_downloads=True)
    await ctx.grant_permissions(["clipboard-read", "clipboard-write"], origin=BASE.rstrip("/"))
    pg = await ctx.new_page()
    errs = []
    pg.on("pageerror", lambda e: errs.append(str(e)))
    await seed(pg, save(cookies=123456, clickValue=77, upgradeLevel=15, upgradeValueIncrease=2,
                        shopUnlocked=True, inventoryUnlocked=True, inventorySlots=8,
                        inventory=[{"id": 1, "count": 2}], totalItemBonus=2))
    await pg.goto(URL, wait_until="load")
    await pg.wait_for_timeout(500)

    # 入口按钮
    btn = await pg.evaluate("""() => { const b = document.getElementById('saveManageButton'); const r = b.getBoundingClientRect();
        return {text: b.textContent.trim(), w: r.width, h: r.height}; }""")
    check("存档管理入口可见", "存档管理" in btn["text"] and btn["w"] > 60 and btn["h"] >= 28, btn)

    await open_modal(pg)
    modal = await pg.evaluate("""() => {
        const m = document.getElementById('saveModal'); const s = document.getElementById('saveSummary').textContent;
        return {open: !m.classList.contains('hidden'), summary: s,
                buttons: ['exportSaveBtn','copySaveBtn','importSaveBtn','resetSaveBtn','closeSaveButton'].filter(id => !!document.getElementById(id)).length,
                result: document.getElementById('saveResult').textContent};
    }""")
    check("点击入口打开存档管理弹窗", modal["open"] is True and modal["buttons"] == 5, modal)
    check("弹窗显示当前存档摘要", "123.456k" in modal["summary"] and "Lv 15" in modal["summary"] and "1/8 格" in modal["summary"], modal["summary"])

    # 导出文本
    text = await pg.evaluate("exportSaveText()")
    parsed = json.loads(decode_save_text(text))
    check("导出文本为合法 JSON 且包含当前进度",
          parsed["cookies"] == 123456 and parsed["upgradeLevel"] == 15 and parsed["inventory"][0]["id"] == 1
          and isinstance(parsed.get("savedAt"), int) and parsed["savedAt"] > 0, list(parsed.items())[:6])

    # 下载文件
    async with pg.expect_download() as dl_info:
        await pg.click("#exportSaveBtn")
    dl = await dl_info.value
    fname = dl.suggested_filename
    path = await dl.path()
    with open(path, encoding="utf-8") as fh:
        downloaded = json.loads(decode_save_text(fh.read()))
    check("下载存档文件名规范", re.match(r"^cookies-vs-zombies-save-\d{8}-\d{6}\.cvzsave$", fname) is not None, fname)
    check("下载文件内容与当前进度一致", downloaded["cookies"] == 123456 and downloaded["upgradeLevel"] == 15)
    res = await pg.evaluate("document.getElementById('saveResult').textContent")
    check("导出后给出成功反馈", "已导出存档文件" in res and fname in res, res)

    # 复制文本
    await pg.click("#copySaveBtn")
    await pg.wait_for_timeout(300)
    clip = await pg.evaluate("navigator.clipboard.readText()")
    clip_ok = False
    try:
        clip_ok = json.loads(decode_save_text(clip))["cookies"] == 123456
    except Exception:
        clip_ok = False
    res = await pg.evaluate("document.getElementById('saveResult').textContent")
    check("复制存档文本到剪贴板并提示", clip_ok and "已复制存档文本" in res, f"{res} | clip_len={len(clip)}")

    # 导入合法存档
    now = await pg.evaluate("Date.now()")
    payload = save(cookies=999888, clickValue=42, upgradeLevel=22, shopUnlocked=True, inventoryUnlocked=True,
                   inventorySlots=10, inventory=[{"id": 3, "count": 2}, {"id": 99, "count": 5}, {"id": 2, "count": 999}],
                   activeBuffs=[
                       {"id": "perm1", "target": "click", "value": 2, "isMultiplier": False, "permanent": True, "label": "永久"},
                       {"id": "temp1", "target": "click", "value": 0.4, "isMultiplier": True, "expireTime": now + 60000, "label": "临时"},
                       {"id": "expired", "target": "auto", "value": -0.3, "isMultiplier": True, "expireTime": now - 1000, "label": "过期"},
                       {"id": "badtarget", "target": "hack", "value": 5, "expireTime": now + 60000},
                       {"id": 12345, "target": "auto", "value": 1, "isMultiplier": False, "permanent": True}
                   ],
                   eventEnabled=False, cheatFlag=True, totalItemBonus=5)
    await pg.set_input_files("#importSaveInput", {"name": "backup.json", "mimeType": "application/json",
                                                   "buffer": json.dumps(payload).encode("utf-8")})
    await pg.wait_for_timeout(400)
    st = await pg.evaluate("""() => ({
        cookies: gameState.cookies, clickValue: gameState.clickValue, upgradeLevel: gameState.upgradeLevel,
        bonus: gameState.totalItemBonus, inv: gameState.inventory, buffs: gameState.activeBuffs.map(b => b.id),
        buffCount: gameState.activeBuffs.length, dev: isDevMode(), eventEnabled: gameState.eventEnabled,
        enabled: isEventEnabled(), cheatFlag: gameState.cheatFlag, shopUnlocked: gameState.shopUnlocked,
        stored: JSON.parse(decodeSavePayload(localStorage.getItem('cvz_save')) || '{}'), result: document.getElementById('saveResult').textContent
    })""")
    check("导入合法存档：核心数值恢复，总加成按背包重算", st["cookies"] == 999888 and st["clickValue"] == 42 and st["upgradeLevel"] == 22 and st["bonus"] == 25, st)
    check("导入存档：背包过滤不存在商品并修正超上限数量",
          st["inv"] == [{"id": 3, "count": 2}, {"id": 2, "count": 5}], st["inv"])
    check("导入存档：buff 过滤过期/非法项，保留永久与未过期限时",
          sorted(map(str, st["buffs"])) == sorted(["perm1", "temp1", "12345"]) and st["buffCount"] == 3, st["buffs"])
    check("导入存档不会开启作弊（cheatFlag 清零、isDevMode 仍 false）", st["dev"] is False and st["cheatFlag"] is False, st)
    check("普通模式导入 eventEnabled:false 仍锁定事件开启", st["enabled"] is True and st["eventEnabled"] is True, st)
    check("导入后立即写入本地存档", st["stored"].get("cookies") == 999888 and st["stored"].get("upgradeLevel") == 22, st["stored"].get("cookies"))
    check("导入成功提示", "存档已导入并保存" in st["result"], st["result"])
    ui = await pg.evaluate("({c: cookieCountSpan.textContent, lv: upgradeLvSpan.textContent, slots: invSlotsSpan.textContent})")
    check("导入后界面同步刷新", "999.888k" in ui["c"] and "22" in ui["lv"], ui)

    # 导入非法内容
    bad_cases = [
        ("not-json", b"hello world", "不是有效的存档"),
        ("empty-json", b"{}", "没有找到游戏存档字段"),
        ("array-json", b"[1,2,3]", "不是有效的存档"),
        ("bad-types", json.dumps({"cookies": "abc", "upgradeLevel": -5, "reputationLevel": 999, "inventory": "x",
                                  "activeBuffs": {"a": 1}, "savedAt": "not"}).encode(), None),
    ]
    before = await pg.evaluate("({c: gameState.cookies, lv: gameState.upgradeLevel})")
    for tag, buf, err in bad_cases:
        await pg.set_input_files("#importSaveInput", {"name": tag + ".json", "mimeType": "application/json", "buffer": buf})
        await pg.wait_for_timeout(300)
        r = await pg.evaluate("document.getElementById('saveResult').textContent")
        if err:
            check(f"非法导入被拒绝（{tag}）", err in r, r)
        else:
            # 仅含可识别字段但类型全错：按默认值清洗，不崩溃
            st2 = await pg.evaluate("({c: gameState.cookies, lv: gameState.upgradeLevel, rep: gameState.reputationLevel, inv: gameState.inventory, buffs: gameState.activeBuffs})")
            check("类型错误的导入内容被清洗为安全默认值",
                  st2["c"] == 500 and st2["lv"] == 0 and st2["rep"] == 0 and st2["inv"] == [] and st2["buffs"] == [] and "存档已导入" in r, (st2, r))
    # 拒绝的导入不改变当前状态（从 bad-types 之前的存档看：只有 bad-types 会应用默认值，这里用拒绝类再验证）
    await pg.set_input_files("#importSaveInput", {"name": "backup2.json", "mimeType": "application/json",
                                                   "buffer": json.dumps(payload).encode("utf-8")})
    await pg.wait_for_timeout(300)
    await pg.set_input_files("#importSaveInput", {"name": "bad.json", "mimeType": "application/json", "buffer": b"{{{"})
    await pg.wait_for_timeout(300)
    after_reject = await pg.evaluate("({c: gameState.cookies, r: document.getElementById('saveResult').textContent})")
    check("被拒绝的非法文件不改变当前存档", after_reject["c"] == 999888 and "不是有效的存档" in after_reject["r"], after_reject)

    # 超大文件（>512KB）拒绝：用伪文件测试文件大小校验路径（直接调用文本导入超长）
    huge = await pg.evaluate("importSaveText('x'.repeat(600 * 1024))")
    check("超大存档文本被拒绝", huge.get("ok") is False and "过大" in huge.get("error", ""), huge)

    # 存档内容 XSS 文本不会执行/注入
    xss = await pg.evaluate("""() => {
        const res = importSaveText(JSON.stringify({cookies: 10, savedAt: 1700000000000,
            activeBuffs: [{id: '<img src=x onerror=window.__xss=1>', target: 'click', value: 1, permanent: true, label: '<script>window.__xss=2<\\/script>'}]}));
        return {ok: res.ok, xss: !!window.__xss, html: document.getElementById('saveSummary').innerHTML};
    }""")
    check("导入含 HTML 的字段只作文本处理（无注入）", xss["ok"] and xss["xss"] is False and "<img" not in xss["html"], xss)

    # 重新导入合法存档后测试重置
    await pg.set_input_files("#importSaveInput", {"name": "backup3.json", "mimeType": "application/json",
                                                   "buffer": json.dumps(payload).encode("utf-8")})
    await pg.wait_for_timeout(300)
    r1 = await pg.evaluate("""() => { const b = document.getElementById('resetSaveBtn'); b.click(); return {
        text: b.textContent, cls: b.classList.contains('confirm'), cookies: gameState.cookies,
        result: document.getElementById('saveResult').textContent, pressed: b.getAttribute('aria-pressed')}; }""")
    check("重置第一次点击进入确认态且不清档", r1["text"] == "再次点击确认重置" and r1["cls"] and r1["pressed"] == "true" and r1["cookies"] == 999888 and "再次点击" in r1["result"], r1)
    await pg.wait_for_timeout(100)
    r2 = await pg.evaluate("""() => { const b = document.getElementById('resetSaveBtn'); b.click(); return {
        cookies: gameState.cookies, clickValue: gameState.clickValue, lv: gameState.upgradeLevel, rep: gameState.reputationLevel,
        inv: gameState.inventory, buffs: gameState.activeBuffs, slots: gameState.inventorySlots,
        shopUnlocked: gameState.shopUnlocked, dev: isDevMode(),
        text: b.textContent, result: document.getElementById('saveResult').textContent,
        stored: JSON.parse(decodeSavePayload(localStorage.getItem('cvz_save')) || '{}'), summary: document.getElementById('saveSummary').textContent,
        featureDisplay: document.getElementById('featureButtons').style.display}; }""")
    check("重置第二次点击完成清档并回到初始状态",
          r2["cookies"] == 500 and r2["clickValue"] == 5 and r2["lv"] == 0 and r2["rep"] == 0 and r2["inv"] == [] and r2["buffs"] == []
          and r2["slots"] == 4 and r2["shopUnlocked"] is False and r2["featureDisplay"] == "none", r2)
    check("重置后提示成功并恢复按钮文案", "存档已重置" in r2["result"] and r2["text"] == "重置存档", (r2["result"], r2["text"]))
    check("重置后本地存档写入初始值且摘要刷新", r2["stored"].get("cookies") == 500 and r2["stored"].get("upgradeLevel") == 0 and "500" in r2["summary"] and "Lv 0" in r2["summary"], (r2["stored"].get("cookies"), r2["summary"]))
    check("重置不会开启作弊", r2["dev"] is False, r2["dev"])
    ui2 = await pg.evaluate("({c: cookieCountSpan.textContent, lv: upgradeLvSpan.textContent, cookies: gameState.cookies})")
    check("重置后界面同步刷新", ui2["lv"] == "等级 0" and "500" in ui2["c"], ui2)

    # 重构确认超时自动取消
    await pg.evaluate("document.getElementById('resetSaveBtn').click()")
    await pg.wait_for_timeout(200)
    btn_txt = await pg.evaluate("document.getElementById('resetSaveBtn').textContent")
    await pg.wait_for_timeout(4200)
    after_timeout = await pg.evaluate("({text: document.getElementById('resetSaveBtn').textContent, cls: document.getElementById('resetSaveBtn').classList.contains('confirm')})")
    check("重置确认 4 秒未确认自动取消（不会误触清档）", btn_txt == "再次点击确认重置" and after_timeout["text"] == "重置存档" and not after_timeout["cls"], after_timeout)

    # 刷新后保持重置后的初始状态（并确认存档读取走新清洗逻辑）
    await pg.reload(wait_until="load")
    await pg.wait_for_timeout(500)
    rl = await pg.evaluate("({cookies: gameState.cookies, lv: gameState.upgradeLevel, inv: gameState.inventory.length, dev: isDevMode(), enabled: isEventEnabled()})")
    check("重置后刷新页面仍为初始存档", rl["cookies"] >= 500 and rl["cookies"] < 520 and rl["lv"] == 0 and rl["inv"] == 0 and rl["dev"] is False and rl["enabled"] is True, rl)

    # 关闭弹窗：关闭按钮 / 遮罩 / Esc
    await open_modal(pg)
    await pg.click("#closeSaveButton")
    closed1 = await pg.evaluate("document.getElementById('saveModal').classList.contains('hidden')")
    await open_modal(pg)
    await pg.keyboard.press("Escape")
    closed2 = await pg.evaluate("document.getElementById('saveModal').classList.contains('hidden')")
    await open_modal(pg)
    await pg.mouse.click(10, 10)
    closed3 = await pg.evaluate("document.getElementById('saveModal').classList.contains('hidden')")
    check("存档弹窗可通过关闭按钮 / Esc / 遮罩关闭", closed1 and closed2 and closed3, (closed1, closed2, closed3))

    check("存档管理桌面流程无 pageerror", len(errs) == 0, errs[:2])
    await ctx.close()


async def mobile_save_tests(b):
    ctx = await b.new_context(viewport={"width": 390, "height": 844}, is_mobile=True, has_touch=True, device_scale_factor=2)
    pg = await ctx.new_page()
    errs = []
    pg.on("pageerror", lambda e: errs.append(str(e)))
    await seed(pg, save(cookies=4321, upgradeLevel=12, shopUnlocked=True, inventoryUnlocked=True))
    await pg.goto(URL, wait_until="load")
    await pg.wait_for_timeout(500)
    await open_modal(pg, mobile=True)
    m = await pg.evaluate("""() => {
        const modal = document.getElementById('saveModal'); const card = modal.querySelector('.about-card').getBoundingClientRect();
        const btns = Array.from(modal.querySelectorAll('.about-btn')).map(b => { const r = b.getBoundingClientRect(); return {id: b.id, w: r.width, h: r.height}; });
        return {open: !modal.classList.contains('hidden'), cardW: card.width, cardH: card.height,
                overflow: document.documentElement.scrollWidth - document.documentElement.clientWidth,
                btns, summary: document.getElementById('saveSummary').textContent};
    }""")
    check("移动端可打开存档管理弹窗", m["open"] is True and len(m["btns"]) == 4, m)
    check("移动端弹窗按钮触控高度足够", all(x["h"] >= 38 and x["w"] > 60 for x in m["btns"]), m["btns"])
    check("移动端弹窗无横向溢出", m["overflow"] == 0 and m["cardW"] <= 390, (m["overflow"], m["cardW"]))
    await pg.locator("#copySaveBtn").tap()
    await pg.wait_for_timeout(300)
    r = await pg.evaluate("document.getElementById('saveResult').textContent")
    check("移动端点按复制存档给出反馈", ("已复制存档文本" in r) or ("复制失败" in r), r)
    await pg.locator("#resetSaveBtn").tap()
    await pg.wait_for_timeout(150)
    t1 = await pg.evaluate("document.getElementById('resetSaveBtn').textContent")
    await pg.locator("#resetSaveBtn").tap()
    await pg.wait_for_timeout(300)
    after = await pg.evaluate("({cookies: gameState.cookies, lv: gameState.upgradeLevel, r: document.getElementById('saveResult').textContent})")
    check("移动端二次点按重置生效", t1 == "再次点击确认重置" and after["cookies"] == 500 and after["lv"] == 0 and "存档已重置" in after["r"], (t1, after))
    await pg.locator("#closeSaveButton").tap()
    closed = await pg.evaluate("document.getElementById('saveModal').classList.contains('hidden')")
    check("移动端可关闭弹窗", closed is True)
    check("存档管理移动端流程无 pageerror", len(errs) == 0, errs[:2])
    await ctx.close()


def repo_checks():
    idx = open(os.path.join(REPO, "www/index.html"), encoding="utf-8").read()
    check("index.html 引入 save.js", '<script src="./save.js"></script>' in idx)
    check("曲奇按钮带 relative 定位类", 'id="cookieButton" class="relative ' in idx)
    check("页面包含存档管理入口与弹窗", 'id="saveManageButton"' in idx and 'id="saveModal"' in idx)
    css = open(os.path.join(REPO, "www/sytle.css"), encoding="utf-8").read()
    check("漂浮样式以点击点为中心上飘", "translate(-50%, -50%)" in css and "calc(-50% - 46px)" in css and "white-space: nowrap" in css)
    game = open(os.path.join(REPO, "www/game.js"), encoding="utf-8").read()
    check("game.js 兼容触摸事件坐标并回退按钮中心", "changedTouches" in game and "resolveClickPoint" in game and "spawnFloatingText" in game)


def main():
    repo_checks()
    async def run():
        async with async_playwright() as p:
            b = await p.chromium.launch()
            await floating_tests(b)
            await mobile_floating_tests(b)
            await desktop_save_tests(b)
            await mobile_save_tests(b)
            await b.close()
    asyncio.run(run())
    passed = sum(1 for _, ok, _ in RESULTS if ok)
    print(f"\n{passed}/{len(RESULTS)} passed")
    sys.exit(0 if passed == len(RESULTS) else 1)


if __name__ == "__main__":
    main()
