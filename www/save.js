// [模块 9] 存档管理：校验导入数据、导出/复制存档文本、重置存档
// 普通玩家可用（不涉及作弊权限）；所有远端/文件内容只用 textContent 渲染。

// ---- 数值校验小工具 ----
function _saveNumber(value, spec) {
    const n = (typeof value === 'number') ? value : Number(value);
    if (!isFinite(n)) return null;
    const min = spec && spec.min !== undefined ? spec.min : -Infinity;
    const max = spec && spec.max !== undefined ? spec.max : Infinity;
    if (n < min || n > max) return null;
    return (spec && spec.int) ? Math.floor(n) : n;
}

// ---- 存档清洗：白名单字段 + 类型/范围校验 ----
// 返回一个完整的、可直接写回状态的对象；无法识别时返回 null。
function sanitizeSaveData(input) {
    if (!input || typeof input !== 'object' || Array.isArray(input)) return null;
    const base = createDefaultState();
    base.lastUpdate = Date.now();

    // 声望等级上限来自存档自身配置，先校验上限值
    const repCap = _saveNumber(input.maxReputationWithoutNewCurrency, { min: 1, max: 100, int: true });
    if (repCap !== null) base.maxReputationWithoutNewCurrency = repCap;

    // 数值字段：非法值直接回退到默认值
    const numericSpec = {
        cookies: { min: 0 },
        clickValue: { min: 0, max: 1e18 },
        autoValue: { min: 0, max: 1e18 },
        upgradeLevel: { min: 0, max: 1000000, int: true },
        reputationLevel: { min: 0, max: base.maxReputationWithoutNewCurrency, int: true },
        totalItemBonus: { min: 0, max: 1e18 },
        baseUpgradeCost: { min: 0, max: 1e9 },
        upgradeCostMultiplier: { min: 1, max: 100 },
        upgradeValueIncrease: { min: 0, max: 1e9 },
        maxReputationWithoutNewCurrency: { min: 1, max: 100, int: true },
        baseReputationCost: { min: 0, max: 1e15 },
        reputationCostMultiplier: { min: 1, max: 100 },
        reputationAutoGainIncrease: { min: 0, max: 1e9 },
        shopRowsUnlocked: { min: 1, max: shopItemsData.length, int: true },
        itemsPerRow: { min: 0, max: 32, int: true },
        maxInventorySlots: { min: 4, max: 1000, int: true },
        slotUnlockLevel: { min: 0, max: 1000, int: true },
        slotUnlockInterval: { min: 1, max: 1000, int: true },
        lastNegativeEventAt: { min: 0 }
    };
    Object.keys(numericSpec).forEach(function (key) {
        const v = _saveNumber(input[key], numericSpec[key]);
        if (v !== null) base[key] = v;
    });

    // 背包格数上限依赖 maxInventorySlots，单独处理后校验
    const slots = _saveNumber(input.inventorySlots, { min: 4, max: base.maxInventorySlots, int: true });
    if (slots !== null) base.inventorySlots = slots;

    // 布尔字段：只认严格的 true，其余一律 false
    base.shopUnlocked = input.shopUnlocked === true;
    base.inventoryUnlocked = input.inventoryUnlocked === true;
    // 事件开关：是否锁定开启由事件策略层（enforceEventPolicy）决定，这里只保留原值
    if (typeof input.eventEnabled === 'boolean') base.eventEnabled = input.eventEnabled;
    // 音效/音乐开关：普通偏好字段，非敏感
    if (typeof input.soundOn === 'boolean') base.soundOn = input.soundOn;
    if (typeof input.musicOn === 'boolean') base.musicOn = input.musicOn;
    // 作弊标记永不从存档恢复
    base.cheatFlag = false;

    // 背包：商品必须存在、数量为 1~maxStack 的整数、同一商品只保留一条
    const maxStackById = {};
    allShopItems.forEach(function (it) { maxStackById[it.id] = it.maxStack; });
    const inventory = [];
    if (Array.isArray(input.inventory)) {
        const seen = {};
        for (const raw of input.inventory) {
            if (!raw || typeof raw !== 'object') continue;
            const id = _saveNumber(raw.id, { min: 0, int: true });
            if (id === null || !Object.prototype.hasOwnProperty.call(maxStackById, id)) continue;
            if (seen[id]) continue;
            const rawCount = _saveNumber(raw.count, { min: 1, int: true });
            if (rawCount === null) continue;
            // 超过叠加上限的数量收敛到 maxStack，而不是整组丢弃
            const count = Math.min(rawCount, maxStackById[id]);
            seen[id] = true;
            inventory.push({ id: id, count: count });
            if (inventory.length >= base.maxInventorySlots) break;
        }
    }
    base.inventory = inventory;
    if (inventory.length > base.inventorySlots) {
        base.inventorySlots = Math.min(inventory.length, base.maxInventorySlots);
    }

    // 限时/永久 buff：逐项校验类型与到期时间，过期或字段不合法的直接丢弃
    const now = Date.now();
    const buffs = [];
    if (Array.isArray(input.activeBuffs)) {
        const seenBuffs = {};
        for (const raw of input.activeBuffs) {
            if (!raw || typeof raw !== 'object') continue;
            let id = null;
            if (typeof raw.id === 'string' && raw.id.length > 0 && raw.id.length <= 64) id = raw.id;
            else if (typeof raw.id === 'number' && isFinite(raw.id)) id = raw.id;
            if (id === null) continue;
            const idKey = (typeof id) + ':' + id;
            if (seenBuffs[idKey]) continue;
            const target = (raw.target === 'click' || raw.target === 'auto' || raw.target === 'both') ? raw.target : null;
            const value = _saveNumber(raw.value, { min: -1e12, max: 1e12 });
            if (!target || value === null) continue;
            const permanent = raw.permanent === true;
            const buff = {
                id: id, target: target, value: value,
                isMultiplier: raw.isMultiplier === true, permanent: permanent
            };
            if (typeof raw.label === 'string' && raw.label) buff.label = raw.label.slice(0, 40);
            if (!permanent) {
                const expireTime = _saveNumber(raw.expireTime, { min: 0 });
                if (expireTime === null || expireTime <= now) continue; // 过期/缺到期时间的限时效果不再恢复
                buff.expireTime = expireTime;
            }
            seenBuffs[idKey] = true;
            buffs.push(buff);
            if (buffs.length >= 100) break;
        }
    }
    base.activeBuffs = buffs;
    return base;
}

// ---- 应用存档到当前状态 ----
// preserveLastUpdate=true 用于读档（保留离线时长结算离线收益）；导入外部存档时重置为当前时间
function applySaveData(data, opts) {
    const options = opts || {};
    const clean = sanitizeSaveData(data);
    if (!clean) return false;
    const now = Date.now();
    if (!options.preserveLastUpdate) clean.lastUpdate = now;
    clean.savedAt = _saveNumber(data.savedAt, { min: 0 }) || now;

    // 敏感字段必须走 setState（来源 system）；其余字段为普通属性
    const sensitive = ['cookies', 'clickValue', 'autoValue', 'upgradeLevel', 'reputationLevel', 'totalItemBonus', 'inventory', 'activeBuffs'];
    sensitive.forEach(function (key) { setState(key, clean[key], 'system'); });
    Object.keys(clean).forEach(function (key) {
        if (sensitive.indexOf(key) === -1) gameState[key] = clean[key];
    });
    return true;
}

// 刷新依赖数值的界面（导入/重置后调用；此时全局容器已由 load 事件初始化）
function refreshAfterSaveChange() {
    enforceEventPolicy({ silent: true });
    calculateTotalBonus();
    updateUI();
    if (typeof renderShop === 'function' && typeof shopContainer !== 'undefined' && shopContainer) renderShop();
    if (typeof updateInventoryDisplay === 'function' && typeof invGridContainer !== 'undefined' && invGridContainer) updateInventoryDisplay();
    if (typeof updateEventBadge === 'function') updateEventBadge();
    if (typeof startEventLoop === 'function') startEventLoop();
}

// ---- 导出 ----
function exportSaveText() {
    return buildSavePayload();
}

function downloadSaveFile() {
    const text = exportSaveText();
    const blob = new Blob([text], { type: 'application/json' });
    const url = URL.createObjectURL(blob);
    const d = new Date();
    const pad = function (n) { return String(n).padStart(2, '0'); };
    const stamp = '' + d.getFullYear() + pad(d.getMonth() + 1) + pad(d.getDate()) + '-' + pad(d.getHours()) + pad(d.getMinutes()) + pad(d.getSeconds());
    const fileName = 'cookies-vs-zombies-save-' + stamp + '.cvzsave';
    const a = document.createElement('a');
    a.href = url;
    a.download = fileName;
    a.rel = 'noopener';
    a.style.display = 'none';
    document.body.appendChild(a);
    a.click();
    a.remove();
    setTimeout(function () { URL.revokeObjectURL(url); }, 2000);
    return fileName;
}

async function copySaveToClipboard() {
    const text = exportSaveText();
    try {
        if (navigator.clipboard && typeof navigator.clipboard.writeText === 'function') {
            await navigator.clipboard.writeText(text);
            return true;
        }
    } catch (e) { /* 回退到 execCommand */ }
    try {
        const ta = document.createElement('textarea');
        ta.value = text;
        ta.setAttribute('readonly', '');
        ta.style.position = 'fixed';
        ta.style.left = '-9999px';
        ta.style.opacity = '0';
        document.body.appendChild(ta);
        ta.select();
        const ok = document.execCommand('copy');
        ta.remove();
        return !!ok;
    } catch (e) { return false; }
}

// ---- 导入 ----
function importSaveText(text) {
    if (typeof text !== 'string' || !text.trim()) return { ok: false, error: '存档内容为空' };
    if (text.length > 512 * 1024) return { ok: false, error: '存档内容过大（超过 512KB）' };
    const parsed = parseSave(text);
    if (!parsed) return { ok: false, error: '文件不是有效的存档（支持新版编码格式与旧版明文格式）' };
    const recognized = ['cookies', 'clickValue', 'autoValue', 'upgradeLevel', 'reputationLevel', 'inventory', 'activeBuffs', 'savedAt'];
    if (!recognized.some(function (key) { return Object.prototype.hasOwnProperty.call(parsed, key); })) {
        return { ok: false, error: '文件里没有找到游戏存档字段' };
    }
    if (!applySaveData(parsed, { preserveLastUpdate: false })) return { ok: false, error: '存档内容无法识别' };
    refreshAfterSaveChange();
    saveGameSync();
    if (typeof updateSaveSummary === 'function') updateSaveSummary();
    return { ok: true };
}

// ---- 重置 ----
function resetGameSave() {
    try { localStorage.removeItem(SAVE_KEY); } catch (e) { console.warn('本地存档清除失败', e); }
    if (typeof NativePreferences !== 'undefined' && NativePreferences && typeof NativePreferences.remove === 'function') {
        try {
            const p = NativePreferences.remove({ key: SAVE_KEY });
            if (p && typeof p.catch === 'function') p.catch(function (e) { console.warn('原生存档清除失败', e); });
        } catch (e) { console.warn('原生存档清除失败', e); }
    }
    resetInternalState();
    refreshAfterSaveChange();
    saveGameSync(); // 立即写入一份初始存档，避免刷新时读回旧档
}

// ---- 界面：存档管理弹窗 ----
function updateSaveSummary() {
    const el = document.getElementById('saveSummary');
    if (!el) return;
    const savedAt = Number(gameState.savedAt) || 0;
    let timeText = '尚未保存';
    if (savedAt > 0) {
        const d = new Date(savedAt);
        const pad = function (n) { return String(n).padStart(2, '0'); };
        timeText = d.getFullYear() + '-' + pad(d.getMonth() + 1) + '-' + pad(d.getDate()) + ' ' + pad(d.getHours()) + ':' + pad(d.getMinutes());
    }
    const rows = [
        ['曲奇', formatNumber(Math.floor(gameState.cookies))],
        ['点击等级', 'Lv ' + gameState.upgradeLevel],
        ['声望等级', 'Lv ' + gameState.reputationLevel],
        ['背包', gameState.inventory.length + '/' + gameState.inventorySlots + ' 格'],
        ['上次保存', timeText]
    ];
    el.replaceChildren();
    rows.forEach(function (row) {
        const item = document.createElement('span');
        item.className = 'save-summary-item';
        item.textContent = row[0] + '：' + row[1];
        el.appendChild(item);
    });
}

function setSaveResult(kind, text) {
    const box = document.getElementById('saveResult');
    if (!box) return;
    box.className = 'about-result' + (kind ? ' ' + kind : '');
    box.textContent = text;
}

(function initSaveManager() {
    let resetArmed = false;
    let resetTimer = null;

    function disarmReset() {
        resetArmed = false;
        if (resetTimer) { clearTimeout(resetTimer); resetTimer = null; }
        const btn = document.getElementById('resetSaveBtn');
        if (btn) {
            btn.textContent = '重置存档';
            btn.classList.remove('confirm');
            btn.setAttribute('aria-pressed', 'false');
        }
    }

    function openSaveModal() {
        const modal = document.getElementById('saveModal');
        if (!modal) return;
        modal.classList.remove('hidden');
        disarmReset();
        setSaveResult('', '存档包含当前进度，可下载或复制备份，也可以从备份文件恢复。');
        updateSaveSummary();
        const closeBtn = document.getElementById('closeSaveButton');
        if (closeBtn && typeof closeBtn.focus === 'function') closeBtn.focus();
    }

    function closeSaveModal() {
        const modal = document.getElementById('saveModal');
        if (modal) modal.classList.add('hidden');
        disarmReset();
        const trigger = document.getElementById('saveManageButton');
        if (trigger && typeof trigger.focus === 'function') trigger.focus();
    }

    function init() {
        const trigger = document.getElementById('saveManageButton');
        if (trigger) trigger.addEventListener('click', openSaveModal);
        const closeBtn = document.getElementById('closeSaveButton');
        if (closeBtn) closeBtn.addEventListener('click', closeSaveModal);
        const modal = document.getElementById('saveModal');
        if (modal) modal.addEventListener('click', function (e) { if (e.target === modal) closeSaveModal(); });
        document.addEventListener('keydown', function (e) {
            if (e.key !== 'Escape') return;
            const m = document.getElementById('saveModal');
            if (m && !m.classList.contains('hidden')) closeSaveModal();
        });

        const exportBtn = document.getElementById('exportSaveBtn');
        if (exportBtn) exportBtn.addEventListener('click', function () {
            const name = downloadSaveFile();
            updateSaveSummary();
            setSaveResult('ok', '已导出存档文件：' + name);
        });

        const copyBtn = document.getElementById('copySaveBtn');
        if (copyBtn) copyBtn.addEventListener('click', async function () {
            const ok = await copySaveToClipboard();
            updateSaveSummary();
            if (ok) setSaveResult('ok', '已复制存档文本到剪贴板，可粘贴保存为 .json 文件。');
            else setSaveResult('err', '复制失败，请改用“下载存档文件”。');
        });

        const importInput = document.getElementById('importSaveInput');
        const importBtn = document.getElementById('importSaveBtn');
        if (importBtn && importInput) {
            importBtn.addEventListener('click', function () { importInput.click(); });
            importInput.addEventListener('change', function () {
                const file = importInput.files && importInput.files[0];
                if (!file) return;
                if (file.size > 512 * 1024) {
                    setSaveResult('err', '存档文件过大（超过 512KB）。');
                    importInput.value = '';
                    return;
                }
                const reader = new FileReader();
                reader.onload = function () {
                    const res = importSaveText(String(reader.result || ''));
                    if (res.ok) setSaveResult('ok', '存档已导入并保存。');
                    else setSaveResult('err', '导入失败：' + res.error);
                    importInput.value = '';
                };
                reader.onerror = function () {
                    setSaveResult('err', '读取文件失败，请重试。');
                    importInput.value = '';
                };
                reader.readAsText(file);
            });
        }

        const resetBtn = document.getElementById('resetSaveBtn');
        if (resetBtn) resetBtn.addEventListener('click', function () {
            if (!resetArmed) {
                resetArmed = true;
                resetBtn.textContent = '再次点击确认重置';
                resetBtn.classList.add('confirm');
                resetBtn.setAttribute('aria-pressed', 'true');
                setSaveResult('', '再次点击将在 4 秒内清空当前存档并回到初始状态。');
                if (resetTimer) clearTimeout(resetTimer);
                resetTimer = setTimeout(disarmReset, 4000);
                return;
            }
            disarmReset();
            resetGameSave();
            setSaveResult('ok', '存档已重置并保存，已回到初始状态（500 曲奇）。');
            updateSaveSummary();
        });
    }

    window.openSaveModal = openSaveModal;
    window.closeSaveModal = closeSaveModal;

    if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', init);
    else init();
})();

// 供测试与 main.js 调用（均不涉及作弊权限）
window.sanitizeSaveData = sanitizeSaveData;
window.applySaveData = applySaveData;
window.exportSaveText = exportSaveText;
window.downloadSaveFile = downloadSaveFile;
window.copySaveToClipboard = copySaveToClipboard;
window.importSaveText = importSaveText;
window.resetGameSave = resetGameSave;
window.updateSaveSummary = updateSaveSummary;
