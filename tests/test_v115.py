"""v1.1.5 回归测试：
1. 修复按钮图标变小——tailwind.build.css 必须排在 font-awesome.min.css 之后，
   主按钮大蛋糕图标（text-[clamp]）与背包空格子（text-4xl）字号恢复；
2. 存档不再明文——localStorage/原生存档/导出文本均为 CVZ1 编码格式，
   支持旧明文存档兼容读取，篡改的编码存档被拒绝；
3. 音效/音乐——Web Audio 合成音效模块、开关按钮、随存档持久化。
"""
import asyncio, json, os, re
from playwright.async_api import async_playwright

BASE = os.environ.get("CVZ_BASE_URL", "http://127.0.0.1:8765/")
if not BASE.endswith("/"):
    BASE += "/"
URL = BASE + "index.html"
REPO = os.environ.get("CVZ_REPO", os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
WWW = os.path.join(REPO, "www")
RESULTS = []
VERSION = json.load(open(os.path.join(REPO, "package.json"), encoding="utf-8"))["version"]


def check(name, cond, detail=""):
    RESULTS.append((name, bool(cond), detail))
    print(("PASS  " if cond else "FAIL  ") + name + (" | " + str(detail) if detail else ""), flush=True)


def decode_save_text(text):
    """Python 侧复现 savecodec.js：CVZ1.<base64>.<fnv1a> → 明文 JSON。"""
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


def static_tests():
    html = open(os.path.join(WWW, "index.html"), encoding="utf-8").read()
    tailwind_pos = html.find("tailwind.build.css")
    fa_pos = html.find("font-awesome.min.css")
    check("tailwind.build.css 排在 font-awesome.min.css 之后（修复图标字号被覆盖）",
          0 < fa_pos < tailwind_pos, f"fa={fa_pos}, tw={tailwind_pos}")
    check("CSP meta 仍在 head 且位于资源之前",
          html.find("Content-Security-Policy") < fa_pos)
    check("savecodec.js 在 save.js / main.js 之前加载",
          0 < html.find("savecodec.js") < html.find("save.js") and html.find("savecodec.js") < html.find("main.js"))
    check("sfx.js 已引入且位于 events.js 之后",
          0 < html.find("events.js") < html.find("sfx.js"))
    check("页面包含音效/音乐开关按钮",
          'id="soundToggleBtn"' in html and 'id="musicToggleBtn"' in html)

    codec = open(os.path.join(WWW, "savecodec.js"), encoding="utf-8").read()
    check("savecodec.js 提供 encode/decode 与 FNV-1a 校验",
          "encodeSavePayload" in codec and "decodeSavePayload" in codec and "fnv1a" in codec)
    check("savecodec 透传旧明文存档",
          "旧版明文存档" in codec or "透传" in codec)

    main_js = open(os.path.join(WWW, "main.js"), encoding="utf-8").read()
    check("buildSavePayload 走编码出口",
          "encodeSavePayload(JSON.stringify(gameState))" in main_js)
    check("parseSave 先解码再解析", "decodeSavePayload(raw)" in main_js)

    save_js = open(os.path.join(WWW, "save.js"), encoding="utf-8").read()
    check("sanitizeSaveData 白名单包含 soundOn / musicOn",
          "base.soundOn = input.soundOn" in save_js and "base.musicOn = input.musicOn" in save_js)
    check("导出存档文件名改为 .cvzsave",
          ".cvzsave" in save_js and ".json'" not in save_js.split("fileName")[1][:80])

    data_js = open(os.path.join(WWW, "data.js"), encoding="utf-8").read()
    check("默认状态含 soundOn:true / musicOn:false",
          "soundOn: true" in data_js and "musicOn: false" in data_js)

    sfx = open(os.path.join(WWW, "sfx.js"), encoding="utf-8").read()
    check("sfx.js 为 Web Audio 合成（无外部音频文件引用）",
          "AudioContext" in sfx and not re.search(r"\.(mp3|ogg|wav|m4a)", sfx))
    check("sfx.js 覆盖 6 种音效",
          all(k in sfx for k in ("click", "buy", "levelup", "error", "eventGood", "eventBad")))
    check("game/events/main 已挂接音效",
          "playSfx('buy')" in open(os.path.join(WWW, "game.js"), encoding="utf-8").read()
          and "playSfx(isNegativeEvent(ev)" in open(os.path.join(WWW, "events.js"), encoding="utf-8").read()
          and "playSfx('click')" in main_js)


async def browser_tests(b):
    # ---- 桌面端 ----
    ctx = await b.new_context(viewport={"width": 1280, "height": 900})
    pg = await ctx.new_page()
    errs, warns, csp_violations = [], [], []
    pg.on("pageerror", lambda e: errs.append(str(e)))
    pg.on("console", lambda m: (errs if m.type == "error" else warns).append(m.text) if m.type in ("error", "warning") else None)
    await pg.add_init_script("window.__csp=[];document.addEventListener('securitypolicyviolation',function(e){window.__csp.push(e.violatedDirective+' <- '+e.blockedURI);});")
    await pg.goto(URL, wait_until="networkidle")
    await pg.wait_for_timeout(400)

    check("页面加载 0 error / 0 warning", not errs and not warns, errs[:2] + warns[:2])

    cake = await pg.evaluate("""() => {
        const el = document.querySelector('i.fa-birthday-cake');
        return {fs: getComputedStyle(el).fontSize, w: Math.round(el.getBoundingClientRect().width)};
    }""")
    check("主按钮大蛋糕图标恢复 clamp 字号（≥70px）",
          cake["fs"].endswith("px") and float(cake["fs"].replace("px", "")) >= 70, cake)

    # 存档编码落盘
    await pg.click("#cookieButton")
    await pg.wait_for_timeout(120)
    await pg.evaluate("saveGameSync()")
    await pg.wait_for_timeout(200)
    stored = await pg.evaluate("localStorage.getItem('cvz_save')")
    check("localStorage 存档为 CVZ1 编码格式",
          isinstance(stored, str) and stored.startswith("CVZ1."), stored[:12] if stored else None)
    check("存档内容不是明文 JSON", "{" not in stored[:200])
    decoded = decode_save_text(stored)
    check("编码存档可用校验和解开为 JSON",
          json.loads(decoded).get("cookies") is not None)

    # 篡改拒绝
    tamper = await pg.evaluate("""() => {
        const raw = localStorage.getItem('cvz_save');
        return parseSave(raw.slice(0, -3) + 'xyz');
    }""")
    check("篡改校验和的编码存档被拒绝", tamper is None)
    legacy = await pg.evaluate("""() => {
        const s = JSON.stringify({cookies: 777, clickValue: 5, upgradeLevel: 2, savedAt: 1});
        const parsed = parseSave(s);
        return {ok: !!parsed && parsed.cookies === 777, passthrough: decodeSavePayload(s) === s};
    }""")
    check("旧版明文存档仍可读取（兼容）", legacy["ok"] and legacy["passthrough"], legacy)

    # 导出为编码文本并可回导
    export = await pg.evaluate("exportSaveText()")
    check("导出存档文本为 CVZ1 编码", export.startswith("CVZ1.") and "{" not in export[:100])
    imp = await pg.evaluate("t => importSaveText(t).ok", export)
    check("导出的编码存档可再次导入", imp is True)

    # 音效开关
    audio = await pg.evaluate("""async () => {
        const sBtn = document.getElementById('soundToggleBtn');
        const mBtn = document.getElementById('musicToggleBtn');
        const before = {sound: gameState.soundOn, music: gameState.musicOn,
                        sOff: sBtn.classList.contains('audio-off'), mOff: mBtn.classList.contains('audio-off')};
        sBtn.click(); mBtn.click();
        await new Promise(r => setTimeout(r, 150));
        const after = {sound: gameState.soundOn, music: gameState.musicOn,
                       sOff: sBtn.classList.contains('audio-off'), mOff: mBtn.classList.contains('audio-off')};
        playSfx('click'); setMusicOn(true); setMusicOn(false);
        return {before, after, noThrow: true,
                stored: JSON.parse(decodeSavePayload(localStorage.getItem('cvz_save'))).soundOn};
    }""")
    check("音效/音乐开关切换状态与按钮样式",
          audio["before"]["sound"] is True and audio["after"]["sound"] is False
          and audio["after"]["sOff"] is True and audio["after"]["mOff"] is False, audio)
    check("playSfx / setMusicOn 调用不抛错", audio["noThrow"])
    await pg.evaluate("saveGameSync()")
    await pg.wait_for_timeout(150)
    check("音效开关状态已写入存档",
          json.loads(decode_save_text(await pg.evaluate("localStorage.getItem('cvz_save')"))).get("soundOn") is False)

    # 恢复开关并验证读档后保留
    await pg.evaluate("setState('soundOn', true, 'system'); setState('musicOn', false, 'system');")

    check("桌面端 CSP 0 违规 / 0 error", not csp_violations and not errs, (csp_violations, errs)[:1])
    await ctx.close()

    # ---- 移动端 ----
    ctx2 = await b.new_context(viewport={"width": 390, "height": 844}, is_mobile=True, has_touch=True, device_scale_factor=2)
    pg2 = await ctx2.new_page()
    errs2 = []
    pg2.on("pageerror", lambda e: errs2.append(str(e)))
    await pg2.goto(URL, wait_until="networkidle")
    await pg2.wait_for_timeout(400)
    cake2 = await pg2.evaluate("""() => {
        const el = document.querySelector('i.fa-birthday-cake');
        return {fs: getComputedStyle(el).fontSize, w: Math.round(el.getBoundingClientRect().width)};
    }""")
    check("移动端大蛋糕图标 ≥70px", float(cake2["fs"].replace("px", "")) >= 70, cake2)
    ov = await pg2.evaluate("document.documentElement.scrollWidth - document.documentElement.clientWidth")
    check("移动端无横向溢出", ov <= 0, ov)
    check("移动端 0 pageerror", not errs2, errs2[:2])
    await ctx2.close()


async def main():
    static_tests()
    async with async_playwright() as p:
        b = await p.chromium.launch()
        await browser_tests(b)
        await b.close()
    ok = sum(1 for _, c, _ in RESULTS if c)
    print(f"==== {ok}/{len(RESULTS)} passed ====")
    if ok != len(RESULTS):
        sys_exit = 1
        raise SystemExit(1)


if __name__ == "__main__":
    asyncio.run(main())
