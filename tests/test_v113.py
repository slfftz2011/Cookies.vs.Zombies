import asyncio, json, os, re, subprocess, sys
from playwright.async_api import async_playwright

BASE = os.environ.get("CVZ_BASE_URL", "http://127.0.0.1:8765/")
if not BASE.endswith("/"):
    BASE += "/"
URL = BASE + "index.html"
REPO = os.environ.get("CVZ_REPO", os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
RESULTS = []
VERSION = json.load(open(os.path.join(REPO, "package.json"), encoding="utf-8"))["version"]


def check(name, cond, detail=""):
    RESULTS.append((name, bool(cond), detail))
    print(("PASS  " if cond else "FAIL  ") + name + (" | " + str(detail) if detail else ""), flush=True)


def repo_checks():
    www = os.path.join(REPO, "www")
    css_path = os.path.join(www, "font-awesome.min.css")
    font_path = os.path.join(www, "fonts", "fontawesome-webfont.woff2")
    src_css = os.path.join(REPO, "vendor", "font-awesome", "4.7.0", "font-awesome.min.css")
    src_font = os.path.join(REPO, "vendor", "font-awesome", "4.7.0", "fonts", "fontawesome-webfont.woff2")
    script = os.path.join(REPO, "scripts", "build_fontawesome.py")

    check("子集 CSS 与 woff2 已生成并入库", os.path.exists(css_path) and os.path.exists(font_path))
    css_size = os.path.getsize(css_path) if os.path.exists(css_path) else 0
    font_size = os.path.getsize(font_path) if os.path.exists(font_path) else 0
    check("子集 CSS 体积已从 30,994 字节大幅缩小（<6KB 且 >1KB）", 1000 < css_size < 6000, f"{css_size} bytes")
    check("子集 woff2 体积已从 77,160 字节大幅缩小（<15KB 且 >3KB）", 3000 < font_size < 15000, f"{font_size} bytes")
    check("图标资源合计小于 10KB（原先约 108KB）", css_size + font_size < 10 * 1024, f"{css_size + font_size} bytes")

    # 动态统计源码中实际使用的图标数（与 build_fontawesome.py 同样的扫描口径）
    used_icons = set()
    for src in ["index.html"] + [x for x in os.listdir(www) if x.endswith(".js")]:
        text = open(os.path.join(www, src), encoding="utf-8").read()
        used_icons.update(x for x in re.findall(r"\bfa-[a-z0-9-]+", text) if x != "fa-fw")
    css = open(css_path, encoding="utf-8").read() if css_size else ""
    check("CSS 只保留 woff2 一种字体格式", ".woff2" in css and all(x not in css for x in (".eot", ".woff)", ".woff'", ".ttf", ".svg")), css[:120])
    check("CSS 含 FontAwesome @font-face 且带 font-display:block",
          "@font-face" in css and "font-family:'FontAwesome'" in css and "font-display:block" in css)
    check("CSS 保留 .fa 基础规则", ".fa{display:inline-block" in css and "font:normal normal normal 14px/1 FontAwesome" in css)
    rules = [x for x in css.split(".fa-") if x.startswith(tuple("abcdefghijklmnopqrstuvwxyz"))]
    check("子集 CSS 仅含实际使用的图标规则", len(rules) == len(used_icons), f"{len(rules)} vs {len(used_icons)}")
    check("子集 CSS 不再包含旧版 600+ 条图标规则", css.count(":before{content:") == len(used_icons), css.count(":before{content:"))

    check("vendor 全量源保留完整", os.path.exists(src_css) and os.path.exists(src_font)
          and os.path.getsize(src_css) == 30994 and os.path.getsize(src_font) == 77160)
    check("构建脚本 scripts/build_fontawesome.py 存在", os.path.exists(script))

    utils = open(os.path.join(www, "utils.js"), encoding="utf-8").read()
    check("背包空闲格子改用 FA4.7 存在的 fa-square-o", "fa-box-open" not in utils and "fa-square-o" in utils)

    idx = open(os.path.join(www, "index.html"), encoding="utf-8").read()
    check("index.html 仍引用本地 font-awesome.min.css", './font-awesome.min.css' in idx)

    pkg = json.load(open(os.path.join(REPO, "package.json"), encoding="utf-8"))
    scripts = pkg.get("scripts", {})
    check("package.json 声明 build:icons / check:icons",
          "build_fontawesome.py" in scripts.get("build:icons", "")
          and "--check" in scripts.get("check:icons", ""), scripts.get("build:icons"))
    check("package.json 版本号与发布版本一致", pkg.get("version") == VERSION, pkg.get("version"))

    cfg = open(os.path.join(www, "config.js"), encoding="utf-8").read()
    check("config.js 的 APP_VERSION 一致", f"APP_VERSION = '{VERSION}'" in cfg)
    check("index.html 的静态版本占位一致", f"v{VERSION}" in idx)

    checks_yml = open(os.path.join(REPO, ".github", "workflows", "checks.yml"), encoding="utf-8").read()
    check("checks.yml 校验图标子集", "build_fontawesome.py --check" in checks_yml
          and "'scripts/**'" in checks_yml and "'vendor/**'" in checks_yml)

    # 直接运行构建脚本的 --check 模式，确认产物与源码同步
    env = dict(os.environ)
    env.pop("PYTHONPATH", None)
    proc = subprocess.run([sys.executable, script, "--check"], cwd=REPO, capture_output=True, text=True, env=env)
    check("build_fontawesome.py --check 通过（产物与源码同步）", proc.returncode == 0, (proc.stdout + proc.stderr).strip()[:200])


async def desktop_tests(browser):
    ctx = await browser.new_context(viewport={"width": 1280, "height": 900})
    pg = await ctx.new_page()
    errs, warns, failed, font_responses = [], [], [], []
    pg.on("pageerror", lambda e: errs.append(str(e)))
    pg.on("console", lambda m: (errs if m.type == "error" else warns).append(m.text) if m.type in ("error", "warning") else None)
    pg.on("requestfailed", lambda r: failed.append(r.url))

    def on_resp(r):
        if "font" in r.url and (r.url.endswith(".css") or ".woff" in r.url or ".ttf" in r.url or ".eot" in r.url or ".svg" in r.url):
            font_responses.append((r.url.split("/")[-1], r.status, r.headers.get("content-length")))
    pg.on("response", on_resp)
    await pg.goto(URL, wait_until="load")
    await pg.wait_for_timeout(500)

    check("桌面端无 pageerror / console error", len(errs) == 0, errs[:2])
    check("桌面端无 console warning", len(warns) == 0, warns[:3])
    check("桌面端无失败请求", len(failed) == 0, failed[:3])

    woff = [r for r in font_responses if ".woff2" in r[0]]
    css = [r for r in font_responses if r[0].endswith(".css")]
    check("只请求了 1 个 woff2 字体且 200", len(woff) == 1 and woff[0][1] == 200, font_responses)
    check("未请求 eot / woff / ttf / svg 等其他字体格式",
          not any(any(r[0].endswith(x) for x in (".eot", ".woff", ".ttf", ".svg")) for r in font_responses), font_responses)
    check("font-awesome.min.css 200 且体积为子集大小", len(css) == 1 and css[0][1] == 200 and css[0][2] == str(len(open(os.path.join(REPO, "www/font-awesome.min.css"), encoding="utf-8").read().encode("utf-8"))), css)
    check("woff2 响应体积为子集大小", len(woff) == 1 and woff[0][2] == str(os.path.getsize(os.path.join(REPO, "www/fonts/fontawesome-webfont.woff2"))), woff)

    info = await pg.evaluate("""async () => {
        await document.fonts.ready;
        const faces = [...document.fonts].map(f => ({family: f.family.replace(/["']/g, ''), status: f.status}));
        const visibleIcons = [...document.querySelectorAll('i.fa')].filter(el => {
            const r = el.getBoundingClientRect();
            return r.width > 0 && r.height > 0;
        }).map(el => {
            const cs = getComputedStyle(el, '::before');
            const r = el.getBoundingClientRect();
            return {cls: el.className, content: cs.content, font: cs.fontFamily, w: r.width, h: r.height};
        });
        return {
            fontsStatus: document.fonts.status,
            check: document.fonts.check('16px FontAwesome'),
            faces,
            visibleIcons,
            boxOpen: document.body.innerHTML.includes('fa-box-open')
        };
    }""")
    check("document.fonts 加载完成且 FontAwesome 可用",
          info["fontsStatus"] == "loaded" and info["check"] is True
          and any(f["family"] == "FontAwesome" and f["status"] == "loaded" for f in info["faces"]), info["faces"])
    check("桌面端存在可见的图标元素", len(info["visibleIcons"]) >= 8, len(info["visibleIcons"]))
    bad = [i for i in info["visibleIcons"]
           if i["content"] in ("none", "normal", '""') or i["w"] <= 0 or "FontAwesome" not in i["font"]]
    check("桌面端所有可见图标都有伪元素内容、非零宽度并使用 FontAwesome", len(bad) == 0, bad[:2])
    check("页面 DOM 不再出现 fa-box-open", info["boxOpen"] is False)

    # 背包空格子（JS 渲染）使用 fa-square-o 且可正常渲染
    inv = await pg.evaluate("""() => {
        gameState.inventory = [];
        gameState.inventorySlots = 4;
        updateInventoryDisplay();
        document.getElementById('inventoryModal').classList.remove('hidden');
        const icons = [...document.querySelectorAll('#inventoryGridContainer i.fa')];
        const first = icons[0];
        if (!first) return {n: 0};
        const cs = getComputedStyle(first, '::before');
        return {n: icons.length, cls: first.className, content: cs.content, font: cs.fontFamily,
                w: first.getBoundingClientRect().width, h: first.getBoundingClientRect().height};
    }""")
    check("背包 4 个空格子均渲染 fa-square-o 图标（非空白）",
          inv.get("n") == 4 and "fa-square-o" in inv.get("cls", "")
          and "\uf096" in inv.get("content", "")
          and inv.get("w", 0) > 0 and "FontAwesome" in inv.get("font", ""), inv)

    # 商店卡片图标（JS 渲染，部分图标只在商店出现）
    shop = await pg.evaluate("""() => {
        gameState.shopRowsUnlocked = shopItemsData.length;
        renderShop();
        document.getElementById('shopModal').classList.remove('hidden');
        const icons = [...document.querySelectorAll('#shopItemsContainer i.fa')];
        const bad = [];
        for (const el of icons) {
            const cs = getComputedStyle(el, '::before');
            const r = el.getBoundingClientRect();
            if (cs.content === 'none' || cs.content === '""' || r.width <= 0 || !cs.fontFamily.includes('FontAwesome')) {
                bad.push({cls: el.className, content: cs.content, w: r.width});
            }
        }
        return {n: icons.length, bad};
    }""")
    check("商店 24 件商品图标全部正常渲染", shop["n"] >= 24 and len(shop["bad"]) == 0, f"{shop['n']} icons, bad={shop['bad'][:2]}")

    await ctx.close()


async def mobile_tests(browser):
    ctx = await browser.new_context(viewport={"width": 390, "height": 844}, is_mobile=True, has_touch=True, device_scale_factor=2)
    pg = await ctx.new_page()
    errs, warns, font_reqs = [], [], []
    pg.on("pageerror", lambda e: errs.append(str(e)))
    pg.on("console", lambda m: (errs if m.type == "error" else warns).append(m.text) if m.type in ("error", "warning") else None)
    pg.on("response", lambda r: font_reqs.append((r.url.split("/")[-1], r.status)) if ".woff" in r.url or ".css" in r.url and "font" in r.url else None)
    await pg.goto(URL, wait_until="load")
    await pg.wait_for_timeout(500)
    m = await pg.evaluate("""async () => {
        await document.fonts.ready;
        const icons = [...document.querySelectorAll('i.fa')].filter(el => el.getBoundingClientRect().width > 0);
        const bad = icons.filter(el => {
            const cs = getComputedStyle(el, '::before');
            return cs.content === 'none' || el.getBoundingClientRect().width <= 0 || !cs.fontFamily.includes('FontAwesome');
        });
        const b = document.getElementById('cookieButton').getBoundingClientRect();
        return {
            overflow: document.documentElement.scrollWidth - document.documentElement.clientWidth,
            fontsStatus: document.fonts.status,
            check: document.fonts.check('16px FontAwesome'),
            icons: icons.length, bad: bad.length,
            btnW: b.width
        };
    }""")
    check("移动端无横向溢出", m["overflow"] <= 0, m["overflow"])
    check("移动端 FontAwesome 加载成功", m["fontsStatus"] == "loaded" and m["check"] is True, m)
    check("移动端可见图标均正常渲染", m["icons"] >= 6 and m["bad"] == 0, m)
    check("移动端只请求 1 个 woff2 字体且 200",
          sum(1 for name, st in font_reqs if name.startswith("fontawesome-webfont.woff2")) == 1
          and all(st == 200 for _, st in font_reqs), font_reqs)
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
