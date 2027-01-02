import asyncio, json, os, re
from playwright.async_api import async_playwright

BASE = os.environ.get("CVZ_BASE_URL", "http://127.0.0.1:8765/")
if not BASE.endswith("/"):
    BASE += "/"
URL = BASE + "index.html"
REPO = os.environ.get("CVZ_REPO", os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
RESULTS = []
VERSION = json.load(open(os.path.join(REPO, "package.json"), encoding="utf-8"))["version"]
RELEASE = {
    "tag_name": "v1.1.5",
    "html_url": "https://github.com/slfftz2011/Cookies.vs.Zombies/releases/tag/v1.1.5",
    "body": "测试用新版本",
    "published_at": "2027-01-02T05:00:00Z",
    "assets": [
        {"name": "Cookies.vs.Zombies.1.1.5.apk", "size": 3100000,
         "browser_download_url": "https://github.com/slfftz2011/Cookies.vs.Zombies/releases/download/v1.1.5/Cookies.vs.Zombies.1.1.5.apk"},
        {"name": "Cookies.vs.Zombies.1.1.5.Windows.msi", "size": 3790000,
         "browser_download_url": "https://github.com/slfftz2011/Cookies.vs.Zombies/releases/download/v1.1.5/Cookies.vs.Zombies.1.1.5.Windows.msi"},
    ],
}


def check(name, cond, detail=""):
    RESULTS.append((name, bool(cond), detail))
    print(("PASS  " if cond else "FAIL  ") + name + (" | " + str(detail) if detail else ""), flush=True)


def parse_csp(content):
    d = {}
    for part in content.split(";"):
        part = part.strip()
        if not part:
            continue
        bits = part.split()
        d[bits[0]] = bits[1:]
    return d


def repo_checks():
    www = os.path.join(REPO, "www")
    idx = open(os.path.join(www, "index.html"), encoding="utf-8").read()
    head = idx.split("</head>")[0]

    m = re.search(r'<meta\s+http-equiv="Content-Security-Policy"\s+content="([^"]+)"', head)
    check("index.html 的 head 中声明了 CSP meta", m is not None)
    csp_text = m.group(1) if m else ""
    d = parse_csp(csp_text)

    check("CSP 位于第一个 script 与第一个 link 之前（先于资源加载）",
          m is not None and m.start() < head.find("<script") and m.start() < head.find("<link"))

    check("default-src 只允许 'self'", d.get("default-src") == ["'self'"], d.get("default-src"))
    check("script-src 只允许 'self'，不含 unsafe-inline / unsafe-eval",
          d.get("script-src") == ["'self'"], d.get("script-src"))
    check("style-src 允许 'self' 与内联样式（页面有 style 属性）",
          d.get("style-src") == ["'self'", "'unsafe-inline'"], d.get("style-src"))
    check("font-src 只允许 'self'", d.get("font-src") == ["'self'"], d.get("font-src"))
    check("img-src 允许 'self' 与 data:", d.get("img-src") == ["'self'", "data:"], d.get("img-src"))
    check("media-src 只允许 'self'", d.get("media-src") == ["'self'"], d.get("media-src"))
    check("object-src 为 'none'", d.get("object-src") == ["'none'"], d.get("object-src"))
    check("base-uri 为 'self'", d.get("base-uri") == ["'self'"], d.get("base-uri"))
    check("form-action 为 'none'", d.get("form-action") == ["'none'"], d.get("form-action"))
    conn = d.get("connect-src", [])
    check("connect-src 只放行 'self'、GitHub API 与桌面壳 IPC",
          conn == ["'self'", "https://api.github.com", "ipc://localhost", "http://ipc.localhost"], conn)
    check("CSP 中没有任何通配符来源（* / https: / http:）",
          all("*" not in v and v not in ("https:", "http:", "blob:") for k, vals in d.items() for v in vals),
          csp_text)
    check("CSP 未使用 unsafe-eval", "unsafe-eval" not in csp_text)

    # 页面没有内联脚本块与内联事件属性（否则会被 CSP 拦截）
    scripts = re.findall(r"<script\b[^>]*>", idx)
    check("所有 <script> 均为外链脚本（无内联脚本块）",
          len(scripts) > 0 and all("src=" in s for s in scripts) and "</script>" in idx and
          not re.search(r"<script\b(?![^>]*\bsrc=)[^>]*>\s*[^<\s]", idx), scripts)
    on_attrs = re.findall(r"\son[a-z]+\s*=\s*[\"']", idx)
    check("index.html 无内联事件属性（onclick= 等）", len(on_attrs) == 0, on_attrs[:3])

    js_files = sorted(f for f in os.listdir(www) if f.endswith(".js"))
    all_js = {f: open(os.path.join(www, f), encoding="utf-8").read() for f in js_files}
    bad_dynamic = []
    for f, t in all_js.items():
        code = re.sub(r"//[^\n]*", "", t)
        for pat in (r"\beval\s*\(", r"new\s+Function\s*\(", r"document\.write\s*\(",
                    r"createElement\s*\(\s*['\"]script['\"]", r"\bsetTimeout\s*\(\s*['\"]", r"\bsetInterval\s*\(\s*['\"]"):
            if re.search(pat, code):
                bad_dynamic.append((f, pat))
    check("业务脚本不使用 eval / new Function / document.write / 动态 script / 字符串定时器",
          len(bad_dynamic) == 0, bad_dynamic[:3])

    fetch_sites = [(f, m.group(0)) for f, t in all_js.items() for m in re.finditer(r"fetch\s*\([^)]{0,40}", t)]
    check("唯一的外部网络请求是 about.js 的 GitHub API",
          len(fetch_sites) <= 2 and all(f == "about.js" for f, _ in fetch_sites), fetch_sites)
    about = all_js.get("about.js", "")
    check("about.js 的检查更新请求 https://api.github.com", "https://api.github.com/repos/" in about)

    pkg = json.load(open(os.path.join(REPO, "package.json"), encoding="utf-8"))
    cfg = open(os.path.join(www, "config.js"), encoding="utf-8").read()
    about_js = open(os.path.join(www, "about.js"), encoding="utf-8").read()
    check("版本号三处一致为 1.1.4",
          pkg.get("version") == VERSION and f"APP_VERSION = '{VERSION}'" in cfg
          and f"v{VERSION}" in idx and f"'{VERSION}'" in about_js)
    changelog = open(os.path.join(REPO, "CHANGELOG.md"), encoding="utf-8").read()
    check("CHANGELOG 记录 [1.1.4] 且说明 CSP", "[1.1.4]" in changelog and "Content-Security-Policy" in changelog)
    readme = open(os.path.join(REPO, "README.md"), encoding="utf-8").read()
    check("README 说明 CSP 约束", "## 内容安全策略（CSP）" in readme and "script-src 'self'" in readme)


async def setup_page(ctx, errs, warns, failed, violations):
    pg = await ctx.new_page()
    pg.on("pageerror", lambda e: errs.append(str(e)))
    pg.on("console", lambda m: (errs if m.type == "error" else warns).append(m.text) if m.type in ("error", "warning") else None)
    pg.on("requestfailed", lambda r: failed.append(r.url))
    await pg.add_init_script(
        "window.__csp=[];document.addEventListener('securitypolicyviolation',function(e){"
        "window.__csp.push({d:e.violatedDirective,b:e.blockedURI});});")
    return pg


async def mock_github(ctx, hits):
    async def handler(route):
        hits.append(route.request.url)
        await route.fulfill(status=200, content_type="application/json",
                            headers={"Access-Control-Allow-Origin": "*"}, body=json.dumps(RELEASE))
    await ctx.route("https://api.github.com/**", handler)


async def desktop_tests(browser):
    ctx = await browser.new_context(viewport={"width": 1280, "height": 900})
    errs, warns, failed, hits = [], [], [], []
    await mock_github(ctx, hits)
    pg = await setup_page(ctx, errs, warns, failed, None)
    await pg.goto(URL, wait_until="networkidle")
    await pg.wait_for_timeout(500)
    await pg.evaluate("document.fonts.ready")

    base = await pg.evaluate("""() => ({
        csp: window.__csp.slice(),
        fonts: document.fonts.status,
        check: document.fonts.check('16px FontAwesome'),
        ver: document.getElementById('aboutButtonVersion').textContent.trim(),
        meta: (document.querySelector('meta[http-equiv="Content-Security-Policy"]') || {}).content || ''
    })""")
    check("桌面端初始加载 0 条 CSP 违规", len(base["csp"]) == 0, base["csp"][:2])
    check("桌面端无 pageerror / console error / warning / 失败请求",
          len(errs) == 0 and len(warns) == 0 and len(failed) == 0, (errs + warns + failed)[:3])
    check("CSP 下字体仍加载成功", base["fonts"] == "loaded" and base["check"] is True, base["fonts"])
    check("CSP 指令在页面生效（meta 可读）", "default-src 'self'" in base["meta"] and "script-src 'self'" in base["meta"])
    check("页面版本显示 v1.1.4", base["ver"] == f"v{VERSION}", base["ver"])

    # 检查更新：connect-src 白名单放行 api.github.com（mock 才能收到请求）
    await pg.click("#aboutButton")
    await pg.wait_for_timeout(150)
    await pg.click("#checkUpdateBtn")
    await pg.wait_for_timeout(600)
    about = await pg.evaluate("""() => ({
        result: document.getElementById('updateResult').textContent.trim(),
        assets: document.querySelectorAll('#updateAssets a').length,
        csp: window.__csp.slice()
    })""")
    check("connect-src 放行 GitHub API：检查更新拿到 mock 的新版本",
          "v1.1.5" in about["result"] and "发现新版本" in about["result"] and len(hits) >= 1, about["result"][:80])
    check("检查更新渲染出 APK 与 Windows 资产链接", about["assets"] == 2, about["assets"])
    check("检查更新过程 0 CSP 违规", len(about["csp"]) == 0, about["csp"][:2])
    await pg.keyboard.press("Escape")
    await pg.wait_for_timeout(100)

    # 正常功能冒烟：点击、聊天、四个弹窗开关
    await pg.evaluate("""() => {
        document.getElementById('shopModal').classList.remove('hidden');
        document.getElementById('shopModal').classList.add('hidden');
        document.getElementById('inventoryModal').classList.remove('hidden');
        document.getElementById('inventoryModal').classList.add('hidden');
        document.getElementById('saveModal').classList.remove('hidden');
        document.getElementById('saveModal').classList.add('hidden');
    }""")
    before = await pg.evaluate("() => document.getElementById('cookieCount').textContent.trim()")
    await pg.click("#cookieButton")
    await pg.wait_for_timeout(120)
    await pg.fill("#chatInput", "CSP 冒烟测试")
    await pg.click("#sendChatBtn")
    await pg.wait_for_timeout(120)
    smoke = await pg.evaluate("""() => ({
        csp: window.__csp.slice(),
        cookies: document.getElementById('cookieCount').textContent.trim(),
        lastChat: chatDiv.lastElementChild ? chatDiv.lastElementChild.textContent.includes('CSP 冒烟测试') : false
    })""")
    check("CSP 下点击曲奇正常加分", smoke["cookies"] != before, f"{before} -> {smoke['cookies']}")
    check("CSP 下聊天发送正常", smoke["lastChat"] is True)
    check("正常交互流程 0 CSP 违规", len(smoke["csp"]) == 0, smoke["csp"][:2])
    check("正常交互流程无 console error / warning", len(errs) == 0 and len(warns) == 0, (errs + warns)[:3])

    # 主动探测：CSP 确实在拦截
    probe = await pg.evaluate("""async () => {
        const out = {};
        window.__csp.length = 0;
        const s = document.createElement('script');
        s.textContent = 'window.__inlineExec = true;';
        document.head.appendChild(s);
        out.inlineScript = window.__inlineExec === true ? 'EXECUTED' : 'BLOCKED';
        const btn = document.createElement('button');
        btn.setAttribute('onclick', 'window.__inlineClick = true;');
        document.body.appendChild(btn);
        btn.click();
        out.inlineHandler = window.__inlineClick === true ? 'EXECUTED' : 'BLOCKED';
        try { await fetch('https://example.com/csp-probe'); out.outsideFetch = 'ALLOWED'; }
        catch (e) { out.outsideFetch = 'BLOCKED'; }
        const div = document.createElement('div');
        div.setAttribute('style', 'color: rgb(1, 2, 3)');
        document.body.appendChild(div);
        out.inlineStyle = getComputedStyle(div).color;
        await new Promise(r => setTimeout(r, 300));
        out.violations = window.__csp.map(v => v.d + ' <- ' + v.b);
        return out;
    }""")
    check("动态插入的内联脚本被 CSP 拦截", probe["inlineScript"] == "BLOCKED", probe["inlineScript"])
    check("动态设置的内联 onclick 被 CSP 拦截", probe["inlineHandler"] == "BLOCKED", probe["inlineHandler"])
    check("白名单外域名 fetch 被 CSP 拦截", probe["outsideFetch"] == "BLOCKED", probe["outsideFetch"])
    check("内联 style 属性仍可用（style-src 含 unsafe-inline）", probe["inlineStyle"] == "rgb(1, 2, 3)", probe["inlineStyle"])
    check("拦截产生对应 CSP 违规记录（script-src 与 connect-src）",
          any(v.startswith("script-src") for v in probe["violations"])
          and any(v.startswith("connect-src") for v in probe["violations"])
          and len(probe["violations"]) == 3, probe["violations"])
    await ctx.close()


async def mobile_tests(browser):
    ctx = await browser.new_context(viewport={"width": 390, "height": 844}, is_mobile=True, has_touch=True, device_scale_factor=2)
    errs, warns, failed, hits = [], [], [], []
    await mock_github(ctx, hits)
    pg = await setup_page(ctx, errs, warns, failed, None)
    await pg.goto(URL, wait_until="networkidle")
    await pg.wait_for_timeout(500)
    await pg.tap("#aboutButton")
    await pg.wait_for_timeout(150)
    await pg.tap("#checkUpdateBtn")
    await pg.wait_for_timeout(600)
    m = await pg.evaluate("""async () => {
        await document.fonts.ready;
        const vis = [...document.querySelectorAll('i.fa')].filter(el => el.getBoundingClientRect().width > 0);
        return {
            overflow: document.documentElement.scrollWidth - document.documentElement.clientWidth,
            csp: window.__csp.slice(),
            result: document.getElementById('updateResult').textContent.trim(),
            vis: vis.length, fonts: document.fonts.status,
            meta: !!document.querySelector('meta[http-equiv="Content-Security-Policy"]')
        };
    }""")
    check("移动端加载与检查更新 0 CSP 违规", len(m["csp"]) == 0, m["csp"][:2])
    check("移动端无横向溢出且字体、图标正常", m["overflow"] <= 0 and m["fonts"] == "loaded" and m["vis"] >= 6, m)
    check("移动端检查更新同样放行 GitHub API", "v1.1.5" in m["result"], m["result"][:60])
    check("移动端无 pageerror / console error / warning / 失败请求",
          len(errs) == 0 and len(warns) == 0 and len(failed) == 0 and len(hits) >= 1, (errs + warns + failed)[:3])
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
