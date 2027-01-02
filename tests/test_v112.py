import asyncio, json, os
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


def repo_checks():
    www = os.path.join(REPO, "www")
    check("407KB 的 Tailwind 运行时已删除", not os.path.exists(os.path.join(www, "tailwind.min.js")))
    idx = open(os.path.join(www, "index.html"), encoding="utf-8").read()
    check("index.html 改为引用构建期 CSS", "./tailwind.build.css" in idx and "tailwind.min.js" not in idx,
          [l.strip() for l in idx.splitlines() if "tailwind" in l][:3])

    build_css = os.path.join(www, "tailwind.build.css")
    check("tailwind.build.css 已生成并入库", os.path.exists(build_css))
    size = os.path.getsize(build_css) if os.path.exists(build_css) else 0
    check("构建期 CSS 体积远小于旧运行时（<100KB 且 >2KB）", 2000 < size < 100 * 1024, f"{size} bytes")
    css = open(build_css, encoding="utf-8").read() if size else ""
    check("构建期 CSS 不再残留 @tailwind 指令", "@tailwind" not in css)
    check("构建期 CSS 含自定义主题色与任意值类", ".bg-cookie" in css and "clamp(160px,55vw,300px)" in css)

    inp = open(os.path.join(www, "tailwind.input.css"), encoding="utf-8").read()
    check("tailwind.input.css 含三条 @tailwind 指令",
          all(k in inp for k in ["@tailwind base", "@tailwind components", "@tailwind utilities"]))
    cfg = open(os.path.join(REPO, "tailwind.config.js"), encoding="utf-8").read()
    check("tailwind.config.js 声明扫描目录与主题色",
          "www/index.html" in cfg and "www/*.js" in cfg and "#d4a76a" in cfg and "Comic Sans MS" in cfg)

    app_cfg = open(os.path.join(www, "config.js"), encoding="utf-8").read()
    check("config.js 不再写入运行时 tailwind.config", "tailwind.config" not in app_cfg and "APP_VERSION" in app_cfg)

    pkg = json.load(open(os.path.join(REPO, "package.json"), encoding="utf-8"))
    scripts, dev = pkg.get("scripts", {}), pkg.get("devDependencies", {})
    check("npm scripts 提供 build:css / watch:css / lint / build",
          all(k in scripts for k in ["build:css", "watch:css", "lint", "build"])
          and "tailwind.input.css" in scripts.get("build:css", "")
          and "tailwind.build.css" in scripts.get("build:css", ""), scripts)
    check("devDependencies 声明 tailwindcss 与 eslint",
          "tailwindcss" in dev and "eslint" in dev, dev)
    check("存在 ESLint 扁平配置", os.path.exists(os.path.join(REPO, "eslint.config.js")))
    check("存在 CI 校验工作流", os.path.exists(os.path.join(REPO, ".github", "workflows", "checks.yml")))


async def desktop_tests(browser):
    ctx = await browser.new_context(viewport={"width": 1280, "height": 900})
    pg = await ctx.new_page()
    errs, warns, failed = [], [], []
    pg.on("pageerror", lambda e: errs.append(str(e)))
    pg.on("console", lambda m: (errs if m.type == "error" else warns).append(m.text) if m.type in ("error", "warning") else None)
    pg.on("requestfailed", lambda r: failed.append(r.url))
    await pg.goto(URL, wait_until="load")
    await pg.wait_for_timeout(400)

    check("无 pageerror / console error", len(errs) == 0, errs[:2])
    check("无 console warning（原先的 Tailwind 生产警告消失）", len(warns) == 0, warns[:3])
    check("无失败请求（不再有 tailwind.min.js 404）", len(failed) == 0, failed[:3])

    env = await pg.evaluate("""() => {
        const b = document.getElementById('cookieButton');
        const up = document.getElementById('upgradeButton');
        const bs = getComputedStyle(document.body), cs = getComputedStyle(b), us = getComputedStyle(up);
        return {
            tailwindGlobal: typeof window.tailwind,
            bodyBg: bs.backgroundImage,
            bodyFont: bs.fontFamily,
            bodyMinH: bs.minHeight,
            cookieBg: cs.backgroundColor,
            cookieRadius: cs.borderRadius,
            cookieW: b.getBoundingClientRect().width,
            upBg: us.backgroundColor,
            upColor: us.color,
            upgradeDisabled: up.disabled,
            modalDisplay: getComputedStyle(document.getElementById('shopModal')).display,
            sheets: Array.from(document.styleSheets).map(s => s.href ? s.href.split('/').pop() : 'inline')
        };
    }""")
    check("页面不再加载 Tailwind 运行时（window.tailwind 未定义）", env["tailwindGlobal"] == "undefined", env["tailwindGlobal"])
    check("页面只加载本地样式表且含构建期 CSS", "tailwind.build.css" in env["sheets"] and "tailwind.min.js" not in json.dumps(env["sheets"]), env["sheets"])
    check("body 渐变背景生效", "linear-gradient" in env["bodyBg"], env["bodyBg"][:60])
    check("自定义字体 glass 生效", "Comic Sans MS" in env["bodyFont"], env["bodyFont"])
    check("min-h-screen 生效（minHeight 等于视口高度）", env["bodyMinH"] == "900px", env["bodyMinH"])
    check("主题色 bg-cookie 生效", env["cookieBg"] == "rgb(212, 167, 106)", env["cookieBg"])
    check("rounded-full 生效", env["cookieRadius"] == "9999px", env["cookieRadius"])
    check("任意值宽高 w-[clamp(160px,55vw,300px)] 生效", 290 <= env["cookieW"] <= 301, env["cookieW"])
    check("主题色 bg-accent 生效", env["upBg"] == "rgb(249, 115, 22)", env["upBg"])
    check("hidden 类使模态框不可见", env["modalDisplay"] == "none", env["modalDisplay"])

    # 运行时由 JS 生成的消息类（data.js 的 System / Player 等）也要被构建期 CSS 覆盖
    chat = await pg.evaluate("""() => {
        addChatMessage('测试', '消息一', System);
        addChatMessage('我', '消息二', Player);
        const nodes = chatDiv.querySelectorAll(':scope > div');
        const sys = getComputedStyle(nodes[nodes.length - 2]);
        const me = getComputedStyle(nodes[nodes.length - 1]);
        return {sysBg: sys.backgroundColor, sysBorder: sys.borderLeftWidth, pad: sys.paddingTop, radius: sys.borderRadius, meBg: me.backgroundColor};
    }""")
    check("JS 动态类名 System 生效（bg-purple-50 / 左边框）", chat["sysBg"] == "rgb(250, 245, 255)" and chat["sysBorder"] == "4px", chat)
    check("消息 p-2 rounded-lg 生效", chat["pad"] == "8px" and chat["radius"] == "8px", chat)
    check("JS 动态类名 Player 生效（无背景色）", chat["meBg"] == "rgba(0, 0, 0, 0)", chat["meBg"])

    # 商店卡片（renderShop 在 JS 里拼类名）
    shop = await pg.evaluate("""() => {
        gameState.shopRowsUnlocked = shopItemsData.length;
        renderShop();
        document.getElementById('shopModal').classList.remove('hidden');
        const item = document.querySelector('#shopItemsContainer .shop-item');
        const cs = getComputedStyle(item);
        return {cls: item.className, w: item.getBoundingClientRect().width, bg: cs.backgroundColor,
                radius: cs.borderRadius, count: document.querySelectorAll('#shopItemsContainer .shop-item').length};
    }""")
    check("商店卡片结构渲染（24 件）", shop["count"] == 24, shop["count"])
    check("商店卡片 w-28 / bg-white / rounded-xl 生效", 111 <= shop["w"] <= 113 and shop["bg"] == "rgb(255, 255, 255)" and shop["radius"] == "12px", shop)
    check("商店卡片 hover/transition 类保留在 DOM 上", "hover:scale-105" in shop["cls"] and "cursor-pointer" in shop["cls"], shop["cls"])

    # 背包格子与分解按钮
    inv = await pg.evaluate("""() => {
        gameState.inventory = [{id: 1, count: 2}];
        gameState.inventorySlots = 4;
        updateInventoryDisplay();
        document.getElementById('inventoryModal').classList.remove('hidden');
        const slots = document.querySelectorAll('#inventoryGridContainer > div > div');
        const grid = document.querySelector('#inventoryGridContainer > div');
        const btn = document.querySelector('.decompose-btn');
        return {n: slots.length, cols: getComputedStyle(grid).gridTemplateColumns.split(' ').length,
                minH: getComputedStyle(slots[0]).minHeight, btnRadius: btn ? getComputedStyle(btn).borderRadius : null};
    }""")
    check("背包格子 4 格、桌面 6 列网格生效", inv["n"] == 4 and inv["cols"] == 6, inv)
    check("背包 min-h-[100px] 与分解按钮 rounded-full 生效", inv["minH"] == "100px" and inv["btnRadius"] == "9999px", inv)
    await ctx.close()


async def mobile_tests(browser):
    ctx = await browser.new_context(viewport={"width": 390, "height": 844}, is_mobile=True, has_touch=True, device_scale_factor=2)
    pg = await ctx.new_page()
    errs, warns = [], []
    pg.on("pageerror", lambda e: errs.append(str(e)))
    pg.on("console", lambda m: (errs if m.type == "error" else warns).append(m.text) if m.type in ("error", "warning") else None)
    await pg.goto(URL, wait_until="load")
    await pg.wait_for_timeout(400)
    m = await pg.evaluate("""() => {
        const b = document.getElementById('cookieButton'), bs = getComputedStyle(b);
        const fab = document.getElementById('chatFab');
        return {
            overflow: document.documentElement.scrollWidth - document.documentElement.clientWidth,
            btnW: b.getBoundingClientRect().width, bg: bs.backgroundColor,
            fabPos: getComputedStyle(fab).position, bodyCls: document.body.classList.contains('is-mobile'),
            p: getComputedStyle(document.body).paddingLeft
        };
    }""")
    check("移动端无横向溢出", m["overflow"] <= 0, m["overflow"])
    check("移动端 55vw 圆形按钮与主题色生效", 200 <= m["btnW"] <= 220 and m["bg"] == "rgb(212, 167, 106)", m)
    check("移动端 FAB 固定定位与 is-mobile 类生效", m["fabPos"] == "fixed" and m["bodyCls"] is True, m)
    check("移动端 p-4 内边距生效", m["p"] == "16px", m["p"])
    check("移动端无 pageerror / warning", len(errs) == 0 and len(warns) == 0, (errs + warns)[:3])
    await ctx.close()


async def main():
    repo_checks()
    async with async_playwright() as p:
        browser = await p.chromium.launch()
        await desktop_tests(browser)
        await mobile_tests(browser)
        await browser.close()
    passed = sum(1 for _, ok, _ in RESULTS if ok)
    failed = [n for n, ok, _ in RESULTS if not ok]
    print(f"==== {passed}/{len(RESULTS)} passed ====")
    if failed:
        print("FAILED:", failed)
        raise SystemExit(1)


asyncio.run(main())
