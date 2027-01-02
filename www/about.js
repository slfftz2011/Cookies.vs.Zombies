// [模块 8] 关于页、版本信息与更新检查
// 当前版本号来自 config.js 的 APP_VERSION（发布时需与 package.json、tag 保持一致）。
(function () {
    const CURRENT_VERSION = (typeof APP_VERSION !== 'undefined') ? APP_VERSION : '1.1.3';
    const REPO = (typeof APP_REPO !== 'undefined') ? APP_REPO : 'slfftz2011/Cookies.vs.Zombies';
    const REPO_URL = (typeof APP_REPO_URL !== 'undefined') ? APP_REPO_URL : `https://github.com/${REPO}`;
    const ISSUES_URL = (typeof APP_ISSUES_URL !== 'undefined') ? APP_ISSUES_URL : `${REPO_URL}/issues`;
    const RELEASES_LATEST = (typeof APP_RELEASES_URL !== 'undefined') ? APP_RELEASES_URL : `${REPO_URL}/releases/latest`;
    const API_LATEST = `https://api.github.com/repos/${REPO}/releases/latest`;
    const FETCH_TIMEOUT_MS = 10000;

    let checkSeq = 0;

    // ---- 纯函数：版本解析、比较、Release 资源识别 ----
    function parseVersionTag(tag) {
        if (tag === undefined || tag === null) return null;
        const m = String(tag).trim().match(/^v?(\d+)\.(\d+)\.(\d+)(?:-([0-9A-Za-z.-]+))?$/);
        if (!m) return null;
        return { major: Number(m[1]), minor: Number(m[2]), patch: Number(m[3]), pre: m[4] || '' };
    }

    // 返回 1（a 新于 b）、-1（a 旧于 b）、0（相同）；无法解析时返回 null
    function compareVersions(a, b) {
        const pa = parseVersionTag(a), pb = parseVersionTag(b);
        if (!pa || !pb) return null;
        for (const key of ['major', 'minor', 'patch']) {
            if (pa[key] !== pb[key]) return pa[key] > pb[key] ? 1 : -1;
        }
        if (pa.pre === pb.pre) return 0;
        if (!pa.pre) return 1;   // 正式版高于同版本预发布
        if (!pb.pre) return -1;
        return pa.pre > pb.pre ? 1 : -1;   // 预发布后缀按字典序简化比较
    }

    function isSafeGithubUrl(url) {
        return typeof url === 'string' && url.startsWith(`https://github.com/${REPO}/`);
    }

    function pickReleaseAssets(assets) {
        const list = Array.isArray(assets) ? assets : [];
        const out = { android: null, win7: null, windows: null };
        for (const a of list) {
            if (!a || !isSafeGithubUrl(a.browser_download_url)) continue;
            const name = String(a.name || '');
            if (/\.apk$/i.test(name)) {
                if (!out.android) out.android = a;
            } else if (/\.msi$/i.test(name)) {
                if (/win(?:dows)?[\s._-]*7/i.test(name)) {
                    if (!out.win7) out.win7 = a;
                } else if (!out.windows) {
                    out.windows = a;
                }
            }
        }
        return out;
    }

    function formatReleaseDate(iso) {
        if (!iso) return '';
        const d = new Date(iso);
        if (isNaN(d.getTime())) return '';
        return d.toISOString().slice(0, 10);
    }

    function formatBytes(bytes) {
        if (typeof bytes !== 'number' || !isFinite(bytes) || bytes <= 0) return '';
        const mb = bytes / 1048576;
        return mb >= 1 ? mb.toFixed(2) + ' MB' : Math.max(1, Math.round(bytes / 1024)) + ' KB';
    }

    function releaseSummary(body) {
        const text = String(body || '').replace(/\r/g, '').trim();
        if (!text) return '';
        const short = text.length > 300 ? text.slice(0, 300) + '…' : text;
        return '更新说明：' + short.replace(/\n+/g, ' ');
    }

    // ---- DOM 与渲染 ----
    function $(id) { return document.getElementById(id); }
    function setText(el, text) { if (el) el.textContent = text; }

    function setResult(kind, text, lines) {
        const box = $('updateResult');
        if (!box) return;
        box.className = 'about-result' + (kind ? ' ' + kind : '');
        box.replaceChildren();
        const main = document.createElement('div');
        main.textContent = text;
        box.appendChild(main);
        (lines || []).forEach(function (line) {
            if (!line) return;
            const p = document.createElement('div');
            p.className = 'about-result-sub';
            p.textContent = line;
            box.appendChild(p);
        });
    }

    // 外链：网页/桌面走浏览器新窗口；Android 原生端通过 Capacitor Browser 打开系统浏览器
    function openNativeExternal(url) {
        if (!isSafeGithubUrl(url)) return false;
        const cap = window.Capacitor;
        if (!cap || typeof cap.isNativePlatform !== 'function' || !cap.isNativePlatform()) return false;
        const browser = cap.Plugins && cap.Plugins.Browser;
        if (!browser || typeof browser.open !== 'function') return false;
        try {
            const p = browser.open({ url: url });
            if (p && typeof p.catch === 'function') {
                p.catch(function () { window.open(url, '_blank', 'noopener,noreferrer'); });
            }
            return true;
        } catch (e) {
            return false;
        }
    }

    function bindExternalLink(a) {
        if (!a) return;
        a.addEventListener('click', function (e) {
            if (openNativeExternal(a.href)) e.preventDefault();
        });
    }

    function renderAssets(release) {
        const wrap = $('updateAssets');
        if (!wrap) return;
        wrap.replaceChildren();
        if (!release) return;
        const picked = pickReleaseAssets(release.assets);
        const defs = [
            ['android', 'Android APK', picked.android],
            ['win7', 'Windows 7 安装包', picked.win7],
            ['windows', 'Windows 安装包', picked.windows]
        ];
        defs.forEach(function (def) {
            const asset = def[2];
            if (!asset) return;
            const a = document.createElement('a');
            a.className = 'about-btn about-asset';
            a.dataset.asset = def[0];
            a.href = asset.browser_download_url;
            a.target = '_blank';
            a.rel = 'noopener noreferrer';
            const size = formatBytes(asset.size);
            a.textContent = def[1] + (size ? ' · ' + size : '');
            bindExternalLink(a);
            wrap.appendChild(a);
        });
    }

    async function checkForUpdates() {
        const seq = ++checkSeq;
        const btn = $('checkUpdateBtn');
        if (btn) { btn.disabled = true; btn.textContent = '检查中…'; }
        setResult('', '正在检查更新…');
        const wrap = $('updateAssets');
        if (wrap) wrap.replaceChildren();

        const controller = new AbortController();
        const timer = setTimeout(function () { controller.abort(); }, FETCH_TIMEOUT_MS);
        try {
            const res = await fetch(API_LATEST, {
                method: 'GET',
                headers: { 'Accept': 'application/vnd.github+json' },
                cache: 'no-store',
                signal: controller.signal
            });
            if (!res.ok) throw new Error('HTTP ' + res.status);
            const data = await res.json();
            if (!data || typeof data.tag_name !== 'string') throw new Error('bad release payload');
            if (seq !== checkSeq) return;

            const latestTag = data.tag_name;
            const link = $('getLatestLink');
            if (link && isSafeGithubUrl(data.html_url)) link.href = data.html_url;

            const dateText = formatReleaseDate(data.published_at);
            const cmp = compareVersions(CURRENT_VERSION, latestTag);
            if (cmp === null) {
                setResult('', '已获取最新版本信息 ' + latestTag + '（当前 v' + CURRENT_VERSION + '，版本号无法比较）',
                    [dateText ? '发布时间：' + dateText : '']);
                renderAssets(null);
            } else if (cmp < 0) {
                setResult('new', '发现新版本 ' + latestTag + '（当前 v' + CURRENT_VERSION + '）', [
                    dateText ? '发布时间：' + dateText : '',
                    releaseSummary(data.body),
                    '点击“获取最新版本”或直接下载：'
                ]);
                renderAssets(data);
            } else {
                setResult('ok', '已是最新版本（v' + CURRENT_VERSION + '）', [
                    dateText ? '最新版本发布于 ' + dateText : ''
                ]);
                renderAssets(null);
            }
        } catch (e) {
            if (seq !== checkSeq) return;
            setResult('err', '暂时无法检查更新（网络不可用或 GitHub 接口限流）。', [
                '仍可点击“获取最新版本”前往发布页查看。'
            ]);
            renderAssets(null);
        } finally {
            clearTimeout(timer);
            if (seq === checkSeq && btn) {
                btn.disabled = false;
                btn.textContent = '检查更新';
            }
        }
    }

    function openAboutModal() {
        const modal = $('aboutModal');
        if (!modal) return;
        modal.classList.remove('hidden');
        const closeBtn = $('closeAboutButton');
        if (closeBtn && typeof closeBtn.focus === 'function') closeBtn.focus();
        checkForUpdates();
    }

    function closeAboutModal() {
        const modal = $('aboutModal');
        if (modal) modal.classList.add('hidden');
        const trigger = $('aboutButton');
        if (trigger && typeof trigger.focus === 'function') trigger.focus();
    }

    function initAbout() {
        setText($('aboutVersion'), 'v' + CURRENT_VERSION);
        setText($('aboutButtonVersion'), 'v' + CURRENT_VERSION);

        const trigger = $('aboutButton');
        if (trigger) trigger.addEventListener('click', openAboutModal);
        const closeBtn = $('closeAboutButton');
        if (closeBtn) closeBtn.addEventListener('click', closeAboutModal);
        const modal = $('aboutModal');
        if (modal) modal.addEventListener('click', function (e) { if (e.target === modal) closeAboutModal(); });
        document.addEventListener('keydown', function (e) {
            if (e.key !== 'Escape') return;
            const m = $('aboutModal');
            if (m && !m.classList.contains('hidden')) closeAboutModal();
        });

        const checkBtn = $('checkUpdateBtn');
        if (checkBtn) checkBtn.addEventListener('click', function () { checkForUpdates(); });

        const map = { aboutRepoLink: REPO_URL, aboutIssuesLink: ISSUES_URL, getLatestLink: RELEASES_LATEST };
        Object.keys(map).forEach(function (id) {
            const a = $(id);
            if (!a) return;
            a.href = map[id];
            bindExternalLink(a);
        });
    }

    // 纯逻辑与入口供自动化测试调用（不涉及作弊权限）
    window.parseVersionTag = parseVersionTag;
    window.compareVersions = compareVersions;
    window.pickReleaseAssets = pickReleaseAssets;
    window.openAboutModal = openAboutModal;
    window.closeAboutModal = closeAboutModal;
    window.checkForUpdates = checkForUpdates;

    if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', initAbout);
    else initAbout();
})();
