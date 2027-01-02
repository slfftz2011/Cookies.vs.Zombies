import asyncio, json, sys, os
from playwright.async_api import async_playwright

BASE = os.environ.get("CVZ_BASE_URL", "http://127.0.0.1:8765/")
if not BASE.endswith("/"):
    BASE += "/"
URL = BASE + "index.html"
CSS = BASE + "sytle.css"
RESULTS = []

NATIVE_INIT = """
window.__native = { prefs: {}, setCalls: 0, listeners: {} };
try {
  const seed = sessionStorage.getItem('__native_seed');
  if (seed) window.__native.prefs['cvz_save'] = seed;
} catch (e) {}
window.Capacitor = {
  isNativePlatform: () => true,
  Plugins: {
    Preferences: {
      get: async ({ key }) => {
        if (window.__native.failGet) throw new Error('native get failed');
        return { value: window.__native.prefs[key] ?? null };
      },
      set: async ({ key, value }) => {
        window.__native.setCalls++;
        await new Promise(r => setTimeout(r, 20));
        window.__native.prefs[key] = value;
      },
      remove: async ({ key }) => { delete window.__native.prefs[key]; }
    },
    App: {
      addListener: (ev, cb) => {
        (window.__native.listeners[ev] = window.__native.listeners[ev] || []).push(cb);
        return { remove() {} };
      }
    }
  }
};
"""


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


async def web_tests(b):
    ctx = await b.new_context(viewport={"width": 1280, "height": 900})
    pg = await ctx.new_page()
    errs = []
    pg.on("pageerror", lambda e: errs.append(str(e)))

    # 预置一份旧格式存档（无 savedAt）
    await pg.goto(CSS, wait_until="load")
    now = await pg.evaluate("Date.now()")
    s = save(cookies=777, lastUpdate=now)
    await pg.evaluate("s => { localStorage.clear(); localStorage.setItem('cvz_save', JSON.stringify(s)); }", s)
    await pg.goto(URL, wait_until="load")
    await pg.wait_for_timeout(400)
    check("旧格式存档（无 savedAt）可正常读取", await pg.evaluate("gameState.cookies") == 777, await pg.evaluate("gameState.cookies"))

    # 点击后立即触发 pagehide：同步落盘，不等 15 秒
    await pg.click("#cookieButton")
    await pg.wait_for_timeout(100)
    after_click = await pg.evaluate("gameState.cookies")
    res = await pg.evaluate("""() => {
        window.dispatchEvent(new Event('pagehide'));
        const raw = localStorage.getItem('cvz_save');
        const d = JSON.parse(decodeSavePayload(raw));
        return { cookies: d.cookies, savedAt: d.savedAt, now: Date.now() };
    }""")
    check("pagehide 时同步写入最新进度", res["cookies"] == after_click, f"{after_click} -> {res['cookies']}")
    check("存档带 savedAt 时间戳", isinstance(res["savedAt"], (int, float)) and res["now"] - res["savedAt"] < 5000, res["savedAt"])

    # 刷新后进度保留
    await pg.reload(wait_until="load")
    await pg.wait_for_timeout(400)
    check("刷新后页面读取到刚保存的进度", await pg.evaluate("gameState.cookies") == after_click, await pg.evaluate("gameState.cookies"))

    # visibilitychange(hidden) 同步保存
    await pg.click("#cookieButton")
    await pg.wait_for_timeout(80)
    c2 = await pg.evaluate("gameState.cookies")
    r2 = await pg.evaluate("""() => {
        Object.defineProperty(document, 'visibilityState', { configurable: true, get: () => 'hidden' });
        document.dispatchEvent(new Event('visibilitychange'));
        return { saved: JSON.parse(decodeSavePayload(localStorage.getItem('cvz_save'))).cookies, mem: gameState.cookies };
    }""")
    check("切后台（visibilitychange hidden）立即保存", r2["saved"] == c2 == r2["mem"], r2)

    # beforeunload 同步保存
    await pg.click("#cookieButton")
    await pg.wait_for_timeout(80)
    c3 = await pg.evaluate("gameState.cookies")
    r3 = await pg.evaluate("""() => {
        window.dispatchEvent(new Event('beforeunload'));
        return JSON.parse(decodeSavePayload(localStorage.getItem('cvz_save'))).cookies;
    }""")
    check("beforeunload 同步保存", r3 == c3, f"{c3} -> {r3}")

    # 直接调用 saveGame 仍可用（定时器路径）
    c4 = await pg.evaluate("gameState.cookies")
    await pg.evaluate("saveGame()")
    await pg.wait_for_timeout(100)
    check("saveGame() 定时保存正常", await pg.evaluate("JSON.parse(decodeSavePayload(localStorage.getItem('cvz_save'))).cookies") == c4)

    # 坏存档不崩、不覆盖默认状态（从无监听器的页面写入，避免 pagehide 覆盖）
    await pg.goto(CSS, wait_until="load")
    await pg.evaluate("localStorage.setItem('cvz_save', '{broken json')")
    await pg.goto(URL, wait_until="load")
    await pg.wait_for_timeout(400)
    ok_bad = await pg.evaluate("gameState.cookies === 500 && typeof gameState.activeBuffs === 'object'")
    check("损坏存档不导致页面报错，回退默认值", ok_bad and len(errs) == 0, f"cookies={await pg.evaluate('gameState.cookies')} errs={errs[:2]}")

    # 非对象 JSON（数组/null）不崩
    await pg.goto(CSS, wait_until="load")
    await pg.evaluate("localStorage.setItem('cvz_save', '[1,2,3]')")
    await pg.goto(URL, wait_until="load")
    await pg.wait_for_timeout(400)
    check("非对象存档（数组）被忽略", await pg.evaluate("gameState.cookies") == 500 and len(errs) == 0, errs[:2])
    await ctx.close()


async def native_tests(b):
    ctx = await b.new_context(viewport={"width": 1280, "height": 900})
    await ctx.add_init_script(NATIVE_INIT)
    pg = await ctx.new_page()
    errs = []
    pg.on("pageerror", lambda e: errs.append(str(e)))

    await pg.goto(CSS, wait_until="load")
    await pg.evaluate("localStorage.clear(); sessionStorage.clear();")
    await pg.goto(URL, wait_until="load")
    await pg.wait_for_timeout(400)
    check("原生端识别 Capacitor Preferences", await pg.evaluate("!!NativePreferences") is True)
    ev = await pg.evaluate("Object.fromEntries(Object.entries(window.__native.listeners).map(([k,v])=>[k,v.length]))")
    check("注册 App 生命周期监听（pause / appStateChange）", ev.get("pause") == 1 and ev.get("appStateChange") == 1, ev)

    # 点一下，然后模拟 App pause：同步写 localStorage + 异步写 Preferences
    await pg.click("#cookieButton")
    await pg.wait_for_timeout(80)
    c1 = await pg.evaluate("gameState.cookies")
    await pg.evaluate("window.__native.listeners['pause'][0]()")
    local_now = await pg.evaluate("JSON.parse(decodeSavePayload(localStorage.getItem('cvz_save'))).cookies")
    await pg.wait_for_timeout(120)
    calls = await pg.evaluate("window.__native.setCalls")
    native_val = await pg.evaluate("JSON.parse(decodeSavePayload(window.__native.prefs['cvz_save'])).cookies")
    check("pause 时 localStorage 同步写入", local_now == c1, f"{c1} -> {local_now}")
    check("pause 时原生 Preferences 异步写入", calls >= 1 and native_val == c1, f"calls={calls} native={native_val}")

    # appStateChange(isActive=false) 也保存
    await pg.click("#cookieButton")
    await pg.wait_for_timeout(80)
    c2 = await pg.evaluate("gameState.cookies")
    await pg.evaluate("window.__native.listeners['appStateChange'][0]({isActive:false})")
    await pg.wait_for_timeout(120)
    check("appStateChange(false) 触发保存", await pg.evaluate("JSON.parse(decodeSavePayload(window.__native.prefs['cvz_save'])).cookies") == c2, c2)

    # 仅原生有旧存档（无 savedAt、无本地副本）时能读出来
    await pg.goto(CSS, wait_until="load")
    now = await pg.evaluate("Date.now()")
    await pg.evaluate("s => sessionStorage.setItem('__native_seed', JSON.stringify(s))", save(cookies=321, lastUpdate=now))
    await pg.evaluate("localStorage.removeItem('cvz_save')")
    await pg.goto(URL, wait_until="load")
    await pg.wait_for_timeout(450)
    check("原生旧存档（无 savedAt、无本地副本）可读取", await pg.evaluate("gameState.cookies") == 321, await pg.evaluate("gameState.cookies"))

    # 两份都有：取 savedAt 新的（本地更新）
    await pg.goto(CSS, wait_until="load")
    now = await pg.evaluate("Date.now()")
    await pg.evaluate("s => sessionStorage.setItem('__native_seed', JSON.stringify(s))", save(cookies=100, savedAt=now - 5000, lastUpdate=now))
    await pg.evaluate("s => localStorage.setItem('cvz_save', JSON.stringify(s))", save(cookies=200, savedAt=now - 1000, lastUpdate=now))
    await pg.goto(URL, wait_until="load")
    await pg.wait_for_timeout(450)
    check("两侧存档取较新的（本地更新→本地）", await pg.evaluate("gameState.cookies") == 200, await pg.evaluate("gameState.cookies"))

    # 两份都有：原生更新
    await pg.goto(CSS, wait_until="load")
    now = await pg.evaluate("Date.now()")
    await pg.evaluate("s => sessionStorage.setItem('__native_seed', JSON.stringify(s))", save(cookies=300, savedAt=now - 1000, lastUpdate=now))
    await pg.evaluate("s => localStorage.setItem('cvz_save', JSON.stringify(s))", save(cookies=400, savedAt=now - 5000, lastUpdate=now))
    await pg.goto(URL, wait_until="load")
    await pg.wait_for_timeout(450)
    check("两侧存档取较新的（原生更新→原生）", await pg.evaluate("gameState.cookies") == 300, await pg.evaluate("gameState.cookies"))

    # Preferences.get 抛错 → 回退本地，不崩
    await pg.goto(CSS, wait_until="load")
    await pg.evaluate("localStorage.clear(); sessionStorage.clear();")
    ck = save(cookies=654, savedAt=12345, lastUpdate=await pg.evaluate("Date.now()"))
    await pg.evaluate("s => localStorage.setItem('cvz_save', JSON.stringify(s))", ck)
    await pg.goto(URL, wait_until="load")
    await pg.wait_for_timeout(300)
    await pg.evaluate("window.__native.failGet = true")
    await pg.reload(wait_until="load")
    await pg.wait_for_timeout(450)
    check("原生读取失败时回退 localStorage（不丢档）", await pg.evaluate("gameState.cookies") == 654 and len(errs) == 0,
          f"cookies={await pg.evaluate('gameState.cookies')} errs={errs[:2]}")
    await ctx.close()


async def main():
    async with async_playwright() as p:
        b = await p.chromium.launch()
        await web_tests(b)
        await native_tests(b)
        await b.close()
    fails = [r for r in RESULTS if not r[1]]
    print(f"\n==== {len(RESULTS) - len(fails)}/{len(RESULTS)} passed ====")
    sys.exit(1 if fails else 0)

asyncio.run(main())
