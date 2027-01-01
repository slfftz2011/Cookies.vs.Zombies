import asyncio, json, os, re, subprocess, sys
from playwright.async_api import async_playwright

BASE = os.environ.get("CVZ_BASE_URL", "http://127.0.0.1:8765/")
if not BASE.endswith("/"):
    BASE += "/"
URL = BASE + "index.html"
CSS = BASE + "sytle.css"
REPO = os.environ.get("CVZ_REPO", os.path.dirname(os.path.dirname(os.path.abspath(__file__))))


def read_current_version():
    try:
        with open(os.path.join(REPO, "package.json"), encoding="utf-8") as fh:
            return json.load(fh).get("version", "")
    except Exception:
        return ""


CURRENT = read_current_version()
API = "https://api.github.com/repos/slfftz2011/Cookies.vs.Zombies/releases/latest"
RESULTS = []


def check(name, cond, detail=""):
    RESULTS.append((name, bool(cond), detail))
    print(("PASS  " if cond else "FAIL  ") + name + (" | " + str(detail) if detail else ""), flush=True)


def save(**kw):
    st = {
        "cookies": 500, "clickValue": 5, "autoValue": 0, "lastUpdate": 0,
        "upgradeLevel": 4, "baseUpgradeCost": 8, "upgradeCostMultiplier": 1.4, "upgradeValueIncrease": 2,
        "reputationLevel": 0, "maxReputationWithoutNewCurrency": 30, "baseReputationCost": 1600,
        "reputationCostMultiplier": 1.95, "reputationAutoGainIncrease": 2,
        "shopUnlocked": False, "shopRowsUnlocked": 1, "itemsPerRow": 8,
        "inventoryUnlocked": False, "inventorySlots": 4, "maxInventorySlots": 104,
        "slotUnlockLevel": 10, "slotUnlockInterval": 5,
        "inventory": [], "totalItemBonus": 0, "activeBuffs": [], "cheatFlag": False,
    }
    st.update(kw)
    return st


def release(tag, body="", assets=None):
    owner = "slfftz2011"
    repo = "Cookies.vs.Zombies"
    tag_clean = tag.lstrip("v")
    if assets is None:
        assets = [
            {"name": f"Cookies vs Zombies {tag_clean}.apk", "size": 4000000, "browser_download_url": f"https://github.com/{owner}/{repo}/releases/download/{tag}/{tag_clean}.apk"},
            {"name": f"Cookies vs Zombies {tag_clean} (Windows 7).msi", "size": 2000000, "browser_download_url": f"https://github.com/{owner}/{repo}/releases/download/{tag}/{tag_clean}-win7.msi"},
            {"name": f"Cookies vs Zombies {tag_clean} (Windows).msi", "size": 3600000, "browser_download_url": f"https://github.com/{owner}/{repo}/releases/download/{tag}/{tag_clean}-win.msi"},
        ]
    return {
        "tag_name": tag,
        "name": tag,
        "html_url": f"https://github.com/{owner}/{repo}/releases/tag/{tag}",
        "published_at": "2027-01-01T04:00:00Z",
        "body": body,
        "assets": assets,
        "prerelease": False,
        "draft": False,
    }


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


async def about_tests(b):
    ctx = await b.new_context(viewport={"width": 1280, "height": 900})
    pg = await ctx.new_page()
    errs, bad = [], []
    pg.on("pageerror", lambda e: errs.append(str(e)))
    pg.on("console", lambda m: errs.append(m.text) if m.type == "error" else None)
    pg.on("response", lambda r: bad.append((r.status, r.url.split("/")[-1])) if r.status >= 400 and "api.github.com" not in r.url else None)

    mock = {"mode": "latest", "calls": 0}

    async def handler(route):
        mock["calls"] += 1
        mode = mock["mode"]
        if mode == "latest":
            await route.fulfill(status=200, content_type="application/json", body=json.dumps(release("v" + CURRENT, "本版本为正式版")))
        elif mode == "newer":
            await route.fulfill(status=200, content_type="application/json", body=json.dumps(release("v1.2.0", '<img src=x onerror="window.__xss=1"> 新玩法')))
        elif mode == "error":
            await route.fulfill(status=403, content_type="application/json", body='{"message":"rate limit"}')
        else:
            await route.abort()

    await ctx.route(API, handler)

    await pg.goto(CSS, wait_until="load")
    now = await pg.evaluate("Date.now()")
    await seed(pg, save(lastUpdate=now))

    # 入口与版本
    btn = await pg.evaluate("""() => { const b = document.getElementById('aboutButton'); const r = b.getBoundingClientRect();
        return {text: b.textContent.trim(), w: r.width, h: r.height, visible: r.width > 0 && r.height > 0}; }""")
    check("关于入口可见并显示版本号", btn["visible"] and btn["text"].find("v" + CURRENT) >= 0 and btn["h"] >= 28, btn)
    check("加载后关于按钮版本与 config.js 一致", await pg.evaluate("document.getElementById('aboutButtonVersion').textContent.trim()") == "v" + CURRENT)
    check("有存档时不显示新手指引", "新手指引" not in await pg.evaluate("chatDiv.textContent"))

    # 打开关于页：自动检查更新（最新）
    await pg.click("#aboutButton")
    await pg.wait_for_timeout(500)
    opened = await pg.evaluate("""() => { const m = document.getElementById('aboutModal');
        return {hidden: m.classList.contains('hidden'), version: document.getElementById('aboutVersion').textContent.trim(),
                text: m.textContent, result: document.getElementById('updateResult').textContent,
                versionOk: document.getElementById('updateResult').className}; }""")
    check("点击关于按钮打开关于弹窗", opened["hidden"] is False, opened["hidden"])
    check("关于页显示当前版本", opened["version"] == "v" + CURRENT, opened["version"])
    check("关于页包含目标形态与无作弊说明", "肉鸽" in opened["text"] and "不含任何作弊功能" in opened["text"] and "MIT" in opened["text"], opened["text"][:80])
    check("打开关于页自动检查更新（已是最新）", mock["calls"] == 1 and ("已是最新版本（v" + CURRENT + "）") in opened["result"] and "ok" in opened["versionOk"], f'calls={mock["calls"]} {opened["result"]}')
    check("已是最新时不显示下载项", await pg.evaluate("document.getElementById('updateAssets').children.length") == 0)
    links = await pg.evaluate("""() => ({
        latest: document.getElementById('getLatestLink').href,
        latestTarget: document.getElementById('getLatestLink').target,
        latestRel: document.getElementById('getLatestLink').rel,
        repo: document.getElementById('aboutRepoLink').href,
        issues: document.getElementById('aboutIssuesLink').href })""")
    check("获取最新版本链接指向最新 Release 且新窗口安全属性齐全", links["latest"] == "https://github.com/slfftz2011/Cookies.vs.Zombies/releases/tag/v" + CURRENT and links["latestTarget"] == "_blank" and "noopener" in links["latestRel"] and "noreferrer" in links["latestRel"], links)
    check("仓库与问题反馈链接正确", links["repo"] == "https://github.com/slfftz2011/Cookies.vs.Zombies" and links["issues"] == "https://github.com/slfftz2011/Cookies.vs.Zombies/issues", links)

    # 关闭：按钮、Esc、背景
    await pg.click("#closeAboutButton")
    check("关闭按钮可关闭关于页", await pg.evaluate("document.getElementById('aboutModal').classList.contains('hidden')") is True)
    await pg.click("#aboutButton"); await pg.wait_for_timeout(300)
    await pg.keyboard.press("Escape")
    check("Esc 可关闭关于页", await pg.evaluate("document.getElementById('aboutModal').classList.contains('hidden')") is True)
    await pg.click("#aboutButton"); await pg.wait_for_timeout(300)
    await pg.mouse.click(6, 6)
    check("点击背景遮罩可关闭关于页", await pg.evaluate("document.getElementById('aboutModal').classList.contains('hidden')") is True)

    # 有新版本：再次打开（自动检查）-> 新版本与下载项、XSS 不执行
    mock["mode"] = "newer"
    calls_before = mock["calls"]
    await pg.click("#aboutButton")
    await pg.wait_for_timeout(550)
    new = await pg.evaluate("""() => ({result: document.getElementById('updateResult').textContent,
        cls: document.getElementById('updateResult').className,
        html: document.getElementById('updateResult').innerHTML,
        assets: [...document.querySelectorAll('#updateAssets a')].map(a => ({asset: a.dataset.asset, href: a.href, text: a.textContent, target: a.target, rel: a.rel})),
        xss: window.__xss, btn: document.getElementById('checkUpdateBtn').textContent, disabled: document.getElementById('checkUpdateBtn').disabled,
        latest: document.getElementById('getLatestLink').href})""")
    check("检查到新版本时提示并标注", mock["calls"] == calls_before + 1 and "发现新版本 v1.2.0" in new["result"] and ("当前 v" + CURRENT) in new["result"] and "new" in new["cls"], f'calls={mock["calls"]} {new["result"]}')
    ids = [a["asset"] for a in new["assets"]]
    check("新版本提供 Android/Windows7/Windows 三个下载入口", ids == ["android", "win7", "windows"] and all(a["href"].startswith("https://github.com/slfftz2011/Cookies.vs.Zombies/releases/download/v1.2.0/") for a in new["assets"]), new["assets"])
    check("下载链接均为新窗口安全属性", all(a["target"] == "_blank" and "noopener" in a["rel"] and "noreferrer" in a["rel"] for a in new["assets"]))
    check("发布说明按纯文本渲染，无 XSS 执行", new["xss"] is None and "<img" not in new["html"] and "更新说明" in new["result"], new["html"][:160])
    check("检查完成后按钮恢复可用", new["btn"] == "检查更新" and new["disabled"] is False, (new["btn"], new["disabled"]))
    check("获取最新版本链接更新到新 Release", new["latest"] == "https://github.com/slfftz2011/Cookies.vs.Zombies/releases/tag/v1.2.0", new["latest"])

    # 手动点击“检查更新”再次请求
    mock["calls"] = 0
    await pg.click("#checkUpdateBtn")
    await pg.wait_for_timeout(500)
    check("手动点击检查更新会重新请求并刷新结果", mock["calls"] == 1 and "发现新版本 v1.2.0" in await pg.evaluate("document.getElementById('updateResult').textContent"), mock["calls"])

    # 接口失败（限流）时的降级
    mock["mode"] = "error"
    await pg.click("#checkUpdateBtn")
    await pg.wait_for_timeout(500)
    err = await pg.evaluate("""() => ({result: document.getElementById('updateResult').textContent,
        cls: document.getElementById('updateResult').className,
        latest: document.getElementById('getLatestLink').href,
        disabled: document.getElementById('checkUpdateBtn').disabled,
        assets: document.getElementById('updateAssets').children.length})""")
    check("检查更新失败时给出降级提示并保留发布页链接", "暂时无法检查更新" in err["result"] and "err" in err["cls"] and err["latest"].startswith("https://github.com/slfftz2011/Cookies.vs.Zombies/releases/") and err["disabled"] is False and err["assets"] == 0, err)

    # 纯函数版本比较
    cmp = await pg.evaluate("""() => [
        compareVersions('1.1.0', '1.1.0'), compareVersions('1.1.0', 'v1.1.0'),
        compareVersions('1.1.0', '1.2.0'), compareVersions('1.2.0', '1.1.0'),
        compareVersions('1.1.0', '1.1.0-pre.4'), compareVersions('1.1.0-pre.4', '1.1.0'),
        compareVersions('1.1.0-pre.4', '1.1.0-pre.3'), compareVersions('1.10.0', '1.9.0'),
        compareVersions('bad', '1.0.0'), parseVersionTag('v1.1.0')]""")
    check("compareVersions 版本比较逻辑正确", cmp[:8] == [0, 0, -1, 1, 1, -1, 1, 1] and cmp[8] is None and cmp[9]["major"] == 1, cmp)

    check("关于页全流程无 pageerror/console error", len([e for e in errs if "403" not in e]) == 0, errs[:3])
    check("关于页全流程无本地 4xx 请求", len(bad) == 0, bad)
    await ctx.close()


async def mobile_about_tests(b):
    ctx = await b.new_context(viewport={"width": 390, "height": 844}, device_scale_factor=2, is_mobile=True, has_touch=True,
                              user_agent="Mozilla/5.0 (iPhone; CPU iPhone OS 17_0 like Mac OS X) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/17.0 Mobile/15E148 Safari/604.1")
    await ctx.route(API, lambda route: route.fulfill(status=200, content_type="application/json", body=json.dumps(release("v" + CURRENT))))
    pg = await ctx.new_page()
    errs = []
    pg.on("pageerror", lambda e: errs.append(str(e)))
    await pg.goto(CSS, wait_until="load")
    now = await pg.evaluate("Date.now()")
    await seed(pg, save(lastUpdate=now))
    vis = await pg.evaluate("""() => { const b = document.getElementById('aboutButton'); const r = b.getBoundingClientRect();
        return {w: r.width, h: r.height, x: r.x, y: r.y}; }""")
    check("移动端关于入口可见（高度≥28）", vis["w"] > 50 and vis["h"] >= 28 and vis["y"] >= 0 and vis["y"] < 844, vis)
    await pg.locator("#aboutButton").tap()
    await pg.wait_for_timeout(500)
    modal = await pg.evaluate("""() => { const m = document.getElementById('aboutModal'); const c = document.querySelector('.about-card');
        const r = c.getBoundingClientRect(); const cs = getComputedStyle(m);
        return {open: !m.classList.contains('hidden'), display: cs.display, cardW: r.width, cardL: r.left, cardR: r.right,
                vw: window.innerWidth, overflowX: document.documentElement.scrollWidth - document.documentElement.clientWidth,
                result: document.getElementById('updateResult').textContent,
                btn: (() => { const b = document.getElementById('checkUpdateBtn').getBoundingClientRect(); return {w: b.width, h: b.height}; })(),
                close: (() => { const b = document.getElementById('closeAboutButton').getBoundingClientRect(); return {w: b.width, h: b.height}; })()}; }""")
    check("移动端关于弹窗打开且不超出屏幕", modal["open"] and modal["display"] == "flex" and modal["cardW"] <= 390 and modal["cardL"] >= 0 and modal["cardR"] <= 390 and modal["overflowX"] == 0, modal)
    check("移动端检查更新按钮与关闭按钮可点区域足够", modal["btn"]["h"] >= 36 and modal["close"]["w"] >= 24 and modal["close"]["h"] >= 24, modal)
    check("移动端自动检查更新可用", ("已是最新版本（v" + CURRENT + "）") in modal["result"], modal["result"])
    await pg.locator("#closeAboutButton").tap()
    check("移动端可关闭关于弹窗", await pg.evaluate("document.getElementById('aboutModal').classList.contains('hidden')") is True)
    check("移动端关于页无 pageerror", len(errs) == 0, errs[:2])
    await ctx.close()


async def security_tests(b):
    ctx = await b.new_context(viewport={"width": 1280, "height": 900})
    pg = await ctx.new_page()
    errs = []
    pg.on("pageerror", lambda e: errs.append(str(e)))
    await pg.goto(CSS, wait_until="load")
    now = await pg.evaluate("Date.now()")
    await pg.goto(URL, wait_until="load")
    await pg.wait_for_timeout(500)

    base = await pg.evaluate("""() => ({
        devType: typeof window.isDev, mode: isDevMode(), marker: typeof window.__CVZ_DEV__,
        dMode: Object.getOwnPropertyDescriptor(window, 'isDevMode'),
        dCmd: Object.getOwnPropertyDescriptor(window, 'handleCommand') })""")
    check("公开版不再定义 window.isDev", base["devType"] == "undefined", base["devType"])
    check("默认 isDevMode() 为 false", base["mode"] is False)
    check("加载后一次性 dev 标记已删除", base["marker"] == "undefined", base["marker"])
    check("isDevMode 为只读不可配置", base["dMode"]["writable"] is False and base["dMode"]["configurable"] is False, base["dMode"])
    check("handleCommand 为只读不可配置", base["dCmd"]["writable"] is False and base["dCmd"]["configurable"] is False, base["dCmd"])

    # 控制台常见绕过尝试
    probe = await pg.evaluate("""() => {
        window.isDev = true;
        window.__CVZ_DEV__ = true;
        return {mode: isDevMode(), isDev: window.isDev}; }""")
    check("控制台设置 window.isDev / __CVZ_DEV__ 无效", probe["mode"] is False and probe["isDev"] is True, probe)

    c0 = await pg.evaluate("gameState.cookies")
    msg = await send(pg, "/cookie add 100")
    c1 = await pg.evaluate("gameState.cookies")
    check("绕过尝试后 /cookie 仍被拦截", c1 == c0 and "作弊模式未开启" in msg, f"{c0}->{c1} | {msg}")
    msg = await send(pg, "/help")
    check("绕过尝试后 /help 仍标注作弊未开启", "作弊指令未开启" in msg and "/cookie" not in msg, msg[:120])
    msg = await send(pg, "/event stop")
    check("绕过尝试后 /event stop 仍被锁定拒绝", "锁定开启" in msg and await pg.evaluate("isEventEnabled()") is True, msg)

    overwrite = await pg.evaluate("""() => {
        try { window.isDevMode = () => true; } catch (e) {}
        try { window.handleCommand = () => {}; } catch (e) {}
        let defineErr = false;
        try { Object.defineProperty(window, 'isDevMode', { value: () => true }); } catch (e) { defineErr = true; }
        return {mode: isDevMode(), cmd: typeof handleCommand, defineErr}; }""")
    check("覆盖 isDevMode / handleCommand 无效", overwrite["mode"] is False and overwrite["cmd"] == "function" and overwrite["defineErr"] is True, overwrite)

    c2 = await pg.evaluate("gameState.cookies")
    msg = await send(pg, "/cookie add 999")
    c3 = await pg.evaluate("gameState.cookies")
    check("覆盖尝试后作弊指令仍被拦截", c3 == c2 and "作弊模式未开启" in msg, f"{c2}->{c3} | {msg}")

    # 篡改存档中的 eventEnabled / cheatFlag 不能解锁或关闭事件
    res = await pg.evaluate("""() => { gameState.cheatFlag = true; return {mode: isDevMode()}; }""")
    check("篡改 cheatFlag 不解锁作弊模式", res["mode"] is False, res)
    check("安全测试全程无 pageerror", len(errs) == 0, errs[:2])
    await ctx.close()

    # 加载时通过 dev.js 一次性标记开启（本地开发方式）
    dctx = await b.new_context(viewport={"width": 1280, "height": 900})
    await dctx.add_init_script("window.__CVZ_DEV__ = true;")
    dpg = await dctx.new_page()
    derrs = []
    dpg.on("pageerror", lambda e: derrs.append(str(e)))
    await dpg.goto(CSS, wait_until="load")
    now = await dpg.evaluate("Date.now()")
    await dpg.goto(URL, wait_until="load")
    await dpg.wait_for_timeout(500)
    d0 = await dpg.evaluate("({mode: isDevMode(), marker: typeof window.__CVZ_DEV__})")
    check("加载期 dev.js 标记可开启作弊模式且随即被删除", d0["mode"] is True and d0["marker"] == "undefined", d0)
    before = await dpg.evaluate("gameState.cookies")
    msg = await send(dpg, "/cookie add 100")
    after = await dpg.evaluate("gameState.cookies")
    check("本地开发模式下作弊指令恢复可用", after == before + 100 and "曲奇增加" in msg, f"{before}->{after} | {msg}")
    msg = await send(dpg, "/help")
    check("本地开发模式下 /help 列出作弊指令", "/cookie" in msg and "作弊指令未开启" not in msg, msg[:120])
    check("本地开发模式无 pageerror", len(derrs) == 0, derrs[:2])
    await dctx.close()


async def playability_tests(b):
    ctx = await b.new_context(viewport={"width": 390, "height": 844}, is_mobile=True, has_touch=True,
                              user_agent="Mozilla/5.0 (iPhone; CPU iPhone OS 17_0 like Mac OS X) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/17.0 Mobile/15E148 Safari/604.1")
    pg = await ctx.new_page()
    errs = []
    pg.on("pageerror", lambda e: errs.append(str(e)))
    await pg.goto(CSS, wait_until="load")
    await pg.evaluate("localStorage.clear()")
    await pg.goto(URL, wait_until="load")
    await pg.wait_for_timeout(500)

    wel = await pg.evaluate("({chat: chatDiv.textContent, hint: document.getElementById('unlockHint').textContent, shown: getComputedStyle(document.getElementById('unlockHint')).display !== 'none'})")
    check("新玩家进入聊天区出现新手指引", "新手指引" in wel["chat"] and "大曲奇" in wel["chat"] and "10 级" in wel["chat"], wel["chat"][:80])
    check("0 级时解锁提示显示当前等级与差值", wel["shown"] and "当前 0 级，还差 10 级" in wel["hint"], wel["hint"])

    hint = await pg.evaluate("""() => {
        setState('upgradeLevel', 4, 'system'); updateUI();
        const t4 = document.getElementById('unlockHint').textContent;
        setState('upgradeLevel', 9, 'system'); updateUI();
        const t9 = document.getElementById('unlockHint').textContent;
        setState('upgradeLevel', 10, 'system'); updateUI();
        return {t4, t9, hiddenAt10: getComputedStyle(document.getElementById('unlockHint')).display === 'none',
                feature: getComputedStyle(document.getElementById('featureButtons')).display}; }""")
    check("解锁提示随等级更新（4 级还差 6 级）", "当前 4 级，还差 6 级" in hint["t4"], hint["t4"])
    check("解锁提示随等级更新（9 级还差 1 级）", "当前 9 级，还差 1 级" in hint["t9"], hint["t9"])
    check("达到 10 级后隐藏解锁提示并显示商店/背包", hint["hiddenAt10"] is True and hint["feature"] != "none", hint)
    check("可玩性测试无 pageerror", len(errs) == 0, errs[:2])
    await ctx.close()


async def native_link_tests(b):
    ctx = await b.new_context(viewport={"width": 390, "height": 844}, is_mobile=True, has_touch=True)
    await ctx.add_init_script("""
        window.__opened = [];
        window.Capacitor = {
            isNativePlatform: () => true,
            Plugins: { Browser: { open: (opts) => { window.__opened.push(opts.url); return Promise.resolve(); } } }
        };
    """)
    await ctx.route(API, lambda route: route.fulfill(status=200, content_type="application/json", body=json.dumps(release("v1.2.0"))))
    pg = await ctx.new_page()
    errs = []
    pg.on("pageerror", lambda e: errs.append(str(e)))
    await pg.goto(CSS, wait_until="load")
    now = await pg.evaluate("Date.now()")
    await seed(pg, save(lastUpdate=now))
    await pg.locator("#aboutButton").tap()
    await pg.wait_for_timeout(500)
    await pg.locator("#getLatestLink").tap(force=True)
    await pg.wait_for_timeout(200)
    opened = await pg.evaluate("window.__opened")
    check("Android 原生端点击获取最新版本走 Capacitor Browser 外部打开", len(opened) == 1 and opened[0] == "https://github.com/slfftz2011/Cookies.vs.Zombies/releases/tag/v1.2.0", opened)
    check("原生外链拦截后页面未跳离游戏", pg.url.startswith(URL), pg.url)
    await pg.locator("#updateAssets a[data-asset='android']").tap(force=True)
    await pg.wait_for_timeout(200)
    opened = await pg.evaluate("window.__opened")
    check("Android 原生端下载按钮同样走外部浏览器", len(opened) == 2 and opened[1].endswith(".apk"), opened)
    check("原生外链测试无 pageerror", len(errs) == 0, errs[:3])
    await ctx.close()


def repo_checks():
    pkg = json.load(open(os.path.join(REPO, "package.json"), encoding="utf-8"))
    cfg = open(os.path.join(REPO, "www", "config.js"), encoding="utf-8").read()
    m = re.search(r"APP_VERSION\s*=\s*'([^']+)'", cfg)
    cfg_ver = m.group(1) if m else None
    idx = open(os.path.join(REPO, "www", "index.html"), encoding="utf-8").read()
    check("package.json 版本与 config.js 一致且格式合法", bool(CURRENT) and pkg.get("version") == CURRENT, pkg.get("version"))
    check("config.js APP_VERSION 与 package.json 一致", cfg_ver == pkg.get("version") == CURRENT, cfg_ver)
    check("index.html 关于页静态版本与配置一致", ('id="aboutVersion">v' + CURRENT + '<') in idx and ('id="aboutButtonVersion">v' + CURRENT + '<') in idx)
    check("index.html 引入 about.js 且不再引用 dev.js", 'src="./about.js"' in idx and 'src="./dev.js"' not in idx)

    readme = open(os.path.join(REPO, "README.md"), encoding="utf-8").read()
    for kw in ["v" + CURRENT, "肉鸽", "检查更新", "isDev", "assembleRelease", "KEYSTORE_BASE64", "MIT", "dev.example.js", "普通玩家目前完全没有作弊功能"]:
        check(f"README 包含关键信息：{kw}", kw in readme)
    lic = open(os.path.join(REPO, "LICENSE"), encoding="utf-8").read()
    check("LICENSE 为 MIT 且署名 slfftz2011", lic.startswith("MIT License") and "Copyright (c) 2026 slfftz2011" in lic)
    chg = open(os.path.join(REPO, "CHANGELOG.md"), encoding="utf-8").read()
    for kw in ["[" + CURRENT + "]", "[1.1.0]", "关于页", "检查更新", "isDev", "assembleRelease", "pre.4"]:
        check(f"CHANGELOG 包含：{kw}", kw in chg)

    apk = open(os.path.join(REPO, ".github", "workflows", "build-apk.yml"), encoding="utf-8").read()
    check("APK 工作流改为 assembleRelease", "assembleRelease" in apk and "assembleDebug" not in apk)
    check("APK 工作流校验版本一致性", "Verify version consistency" in apk and "APP_VERSION" in apk)
    check("APK 工作流写入 versionName / versionCode", "versionCode ${VERSION_CODE}" in apk and 'versionName \\"${VERSION}\\"' in apk)
    check("APK 工作流为 release 与 debug 注入固定签名", "signingConfig signingConfigs.release" in apk and "enableV1Signing true" in apk and "enableV2Signing true" in apk)
    check("APK 工作流在 CI 中校验签名", "jarsigner -verify" in apk and "apksigner" in apk and "jar verified" in apk)
    check("APK 工作流产物来自 release 目录", "outputs/apk/release/app-release.apk" in apk)
    check("APK 工作流标记预发布规则存在", "prerelease: ${{ contains(github.ref_name, '-') }}" in apk)
    win7 = open(os.path.join(REPO, ".github", "workflows", "build-desktop-win7.yml"), encoding="utf-8").read()
    check("Win7 工作流去除了重复的 pake 构建", win7.count("pake \"https://slfftz2011.github.io/Cookies.vs.Zombies/\"") == 1, win7.count("pake "))
    desk = open(os.path.join(REPO, ".github", "workflows", "build-desktop.yml"), encoding="utf-8").read()
    check("桌面与 Win7 工作流均标记预发布规则", "prerelease: ${{ contains(github.ref_name, '-') }}" in win7 and "prerelease: ${{ contains(github.ref_name, '-') }}" in desk)

    r = subprocess.run(["npm", "run", "build"], cwd=REPO, capture_output=True, text=True)
    check("npm run build 正常退出", r.returncode == 0, (r.stdout + r.stderr).strip()[:80])


async def main():
    repo_checks()
    async with async_playwright() as p:
        b = await p.chromium.launch()
        await about_tests(b)
        await mobile_about_tests(b)
        await security_tests(b)
        await playability_tests(b)
        await native_link_tests(b)
        await b.close()
    fails = [r for r in RESULTS if not r[1]]
    print(f"\n==== {len(RESULTS) - len(fails)}/{len(RESULTS)} passed ====")
    sys.exit(1 if fails else 0)


asyncio.run(main())
