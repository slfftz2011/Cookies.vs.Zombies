// [模块 7] 入口启动、存档与事件绑定

// 1. 聊天发送拦截（安全判断 dev.js 是否存在）
function sendMsg() { 
    let txt = chatInput.value.trim(); 
    if(!txt) return; 
    
    if(txt.startsWith('/')) {
        // 只要有 commands.js，就交给它处理；里面会自己判断 isDev 有没有开启
        if (typeof handleCommand === 'function') {
            handleCommand(txt);
        } else {
            addChatMessage("系统", "指令系统未安装", System);
        }
    } else {
        addChatMessage("👤 玩家", txt, Player); 
    }
    chatInput.value = ''; 
}
sendBtn.addEventListener('click', sendMsg); 
chatInput.addEventListener('keypress', (e) => e.key === 'Enter' && sendMsg());
upgradeBtn.addEventListener('click', upgradeClick); 
repBtn.addEventListener('click', upgradeReputation);

// 2. 大曲奇点击支持
let cookieClickHandled = false;
cookieBtn.addEventListener('touchstart', function(e) {
    e.preventDefault();
    if (!cookieClickHandled) {
        cookieClickHandled = true; playSfx('click'); gainCookies(gameState.clickValue + gameState.totalItemBonus, e);
        setTimeout(() => { cookieClickHandled = false; }, 100);
    }
});
cookieBtn.addEventListener('click', function(e) {
    if (!cookieClickHandled) { playSfx('click'); gainCookies(gameState.clickValue + gameState.totalItemBonus, e); }
});

// 音效 / 背景音乐开关（随存档持久化；音乐受浏览器自动播放策略限制，首次交互后才会真正出声）
function updateAudioButtons() {
    const sBtn = document.getElementById('soundToggleBtn');
    const mBtn = document.getElementById('musicToggleBtn');
    if (sBtn) {
        const icon = sBtn.querySelector('i');
        if (icon) icon.className = 'fa ' + (gameState.soundOn ? 'fa-volume-up' : 'fa-volume-off') + ' mr-1';
        sBtn.classList.toggle('audio-off', !gameState.soundOn);
    }
    if (mBtn) {
        const icon = mBtn.querySelector('i');
        if (icon) icon.className = 'fa fa-music mr-1';
        mBtn.classList.toggle('audio-off', !gameState.musicOn);
    }
}
window.updateAudioButtons = updateAudioButtons;

// 3. 移动端 FAB 逻辑
const mqCoarse = window.matchMedia('(hover: none) and (pointer: coarse)');
const uaMobileRe = /Android|iPhone|iPad|iPod|Mobile|HarmonyOS/i;
const isCapacitorNative = () => !!(window.Capacitor && window.Capacitor.isNativePlatform && window.Capacitor.isNativePlatform());
const isMobileDevice = () => isCapacitorNative() || mqCoarse.matches || uaMobileRe.test(navigator.userAgent);

let chatFabEl, chatFabBadgeEl, mobileToastBoxEl, chatPanelEl;
let mobileChatOpen = false, mobileUnread = 0, mobileSelfSendGuard = 0;

function showMobileChatToast(text) {
    if (!mobileToastBoxEl) return;
    const el = document.createElement('div'); el.className = 'mobile-toast';
    el.textContent = text.length > 60 ? text.slice(0, 60) + '…' : text;
    mobileToastBoxEl.appendChild(el);
    while (mobileToastBoxEl.children.length > 3) mobileToastBoxEl.firstChild.remove();
    setTimeout(() => { el.classList.add('out'); setTimeout(() => el.remove(), 260); }, 2400);
}

function setupMobileChat() {
    if (chatFabEl) return;
    chatFabEl = document.getElementById('chatFab');
    chatFabBadgeEl = document.getElementById('chatFabBadge');
    mobileToastBoxEl = document.getElementById('mobileToastBox');
    chatPanelEl = document.getElementById('chatPanel');
    if (!chatFabEl || !chatPanelEl) return;

    chatFabEl.addEventListener('click', () => {
        mobileChatOpen = !mobileChatOpen;
        chatPanelEl.classList.toggle('open', mobileChatOpen);
        if (mobileChatOpen) { mobileUnread = 0; chatFabBadgeEl.hidden = true; chatFabBadgeEl.textContent = '0'; chatDiv.scrollTop = chatDiv.scrollHeight; }
    });

    sendBtn.addEventListener('click', () => { mobileSelfSendGuard = Date.now() + 400; }, true);
    chatInput.addEventListener('keypress', (e) => { if (e.key === 'Enter') mobileSelfSendGuard = Date.now() + 400; }, true);

    new MutationObserver((muts) => {
        if (Date.now() < mobileSelfSendGuard || mobileChatOpen) return;
        muts.forEach(m => m.addedNodes.forEach(n => {
            if (n.nodeType !== 1) return;
            const txt = (n.textContent || '').trim(); if (txt) showMobileChatToast(txt);
        }));
        mobileUnread++; chatFabBadgeEl.textContent = mobileUnread > 99 ? '99+' : mobileUnread; chatFabBadgeEl.hidden = false;
    }).observe(chatDiv, { childList: true });
}

function applyMobileMode() {
    const mobile = isMobileDevice();
    document.body.classList.toggle('is-mobile', mobile);
    if (mobile) setupMobileChat();
    else {
        if (chatPanelEl) chatPanelEl.classList.remove('open');
        if (mobileToastBoxEl) mobileToastBoxEl.replaceChildren();
        if (chatFabBadgeEl) chatFabBadgeEl.hidden = true;
        mobileChatOpen = false; mobileUnread = 0;
    }
}
applyMobileMode();
(mqCoarse.addEventListener || mqCoarse.addListener).call(mqCoarse, 'change', applyMobileMode);
window.addEventListener('orientationchange', () => setTimeout(applyMobileMode, 200));

// 4. 移动端 Tooltip 重写：点按查看详情；document 级“点外部关闭”只绑定一次
let mobileTooltipDismissBound = false;
function ensureMobileTooltipDismiss() {
    if (mobileTooltipDismissBound) return;
    mobileTooltipDismissBound = true;
    document.addEventListener('click', function(e) {
        if (activeTooltip && !activeTooltip.contains(e.target)) hideGlobalTooltip();
    });
}
bindTooltip = function(el, title, desc, bonus, priceInfo, stackInfo, opts) {
    const tooltipContent = buildTooltipContent(title, desc, bonus, priceInfo, stackInfo);
    if (isMobileDevice()) { 
        ensureMobileTooltipDismiss();
        el.addEventListener('click', function(e) {
            e.stopPropagation();
            if (activeTooltip && activeTooltip._triggerEl === el) { hideGlobalTooltip(); return; }
            showGlobalTooltip(tooltipContent, e.clientX, e.clientY);
            if (!activeTooltip) return;
            activeTooltip._triggerEl = el;
            // 需要用户确认的操作（如购买）放在弹层里，点按商品本身不再直接扣款
            if (opts) {
                activeTooltip.classList.add('interactive');
                const btn = document.createElement('button');
                btn.type = 'button';
                btn.className = 'tooltip-action-btn';
                btn.textContent = opts.actionLabel || '确定';
                if (opts.disabled) btn.disabled = true;
                btn.addEventListener('click', function(ev) {
                    ev.stopPropagation();
                    hideGlobalTooltip();
                    if (!opts.disabled && typeof opts.onAction === 'function') opts.onAction();
                });
                activeTooltip.appendChild(btn);
                positionGlobalTooltip(e.clientX, e.clientY);
            }
        });
    } else {
        el.addEventListener('mouseenter', (e) => showGlobalTooltip(tooltipContent, e.clientX, e.clientY));
        el.addEventListener('mousemove', (e) => positionGlobalTooltip(e.clientX, e.clientY));
        el.addEventListener('mouseleave', hideGlobalTooltip);
    }
};

// 5. 存档读写
const CapacitorPlugins = window.Capacitor?.Plugins || {};
const NativePreferences = CapacitorPlugins.Preferences || null;
const App = window.Capacitor?.Plugins?.App || null;
const SAVE_KEY = 'cvz_save';

// 每次保存同时写两处：
// - localStorage：同步写入，页面被隐藏、切后台、被杀进程时也不会丢
// - Capacitor Preferences：原生端额外一份（兼容旧版本只存在原生里的存档）
function buildSavePayload() {
    pruneExpiredBuffs();
    // 锁定期间普通模式存档始终写入 eventEnabled:true，避免控制台篡改的状态被持久化
    enforceEventPolicy({ silent: true });
    gameState.savedAt = Date.now();
    return encodeSavePayload(JSON.stringify(gameState));
}
function persistLocalSave(payload) {
    try { localStorage.setItem(SAVE_KEY, payload); return true; }
    catch (e) { console.warn('本地存档写入失败', e); return false; }
}
async function persistNativeSave(payload) {
    if (!NativePreferences) return;
    try { await NativePreferences.set({ key: SAVE_KEY, value: payload }); }
    catch (e) { console.warn('原生存档写入失败', e); }
}
function parseSave(raw) {
    if (typeof raw !== 'string' || !raw) return null;
    const decoded = decodeSavePayload(raw);
    if (typeof decoded !== 'string' || !decoded) return null;
    try { const data = JSON.parse(decoded); return data && typeof data === 'object' && !Array.isArray(data) ? data : null; }
    catch (e) { return null; }
}
// 两份存档都有时取 savedAt 较新的一份；旧存档没有 savedAt 时按 0 处理，原生优先
function pickNewestSave(nativeData, localData) {
    if (!nativeData) return localData;
    if (!localData) return nativeData;
    return (Number(localData.savedAt) || 0) >= (Number(nativeData.savedAt) || 0) ? localData : nativeData;
}

async function loadGame() {
    let nativeRaw = null;
    if (NativePreferences) {
        try { const res = await NativePreferences.get({ key: SAVE_KEY }); nativeRaw = res && res.value ? res.value : null; }
        catch (e) { console.warn('原生存档读取失败', e); }
    }
    let localRaw = null;
    try { localRaw = localStorage.getItem(SAVE_KEY); } catch (e) { console.warn('本地存档读取失败', e); }
    const data = pickNewestSave(parseSave(nativeRaw), parseSave(localRaw));
    if (!data) return false;
    try {
        // 统一走白名单校验与写回（敏感字段走 setState，非法/过期数据被过滤）
        applySaveData(data, { preserveLastUpdate: true });
    } catch (e) { 
        console.warn('存档读取失败', e); 
    }
    return true;
}

// 同步保存：pagehide / visibilitychange / beforeunload 里浏览器不会等 async 完成
function saveGameSync() {
    const payload = buildSavePayload();
    persistLocalSave(payload);      // 同步落盘，保证不丢
    persistNativeSave(payload);     // 原生端异步补写，不阻塞
}
async function saveGame() {
    const payload = buildSavePayload();
    persistLocalSave(payload);
    await persistNativeSave(payload);
}

// 切后台 / 关页 / 原生暂停时立刻存档，把最多丢 15 秒压到最多丢一次操作
function bindSaveLifecycle() {
    document.addEventListener('visibilitychange', () => { if (document.visibilityState === 'hidden') saveGameSync(); });
    window.addEventListener('pagehide', saveGameSync);
    window.addEventListener('beforeunload', saveGameSync);
    if (App && typeof App.addListener === 'function') {
        try {
            App.addListener('appStateChange', (state) => { if (state && state.isActive === false) saveGameSync(); });
            App.addListener('pause', saveGameSync);
        } catch (e) { console.warn('App 生命周期监听注册失败', e); }
    }
}

// 6. 统一初始化与 UI 绑定
window.addEventListener('load', async () => {
    const hadSave = await loadGame();
    // 事件锁定策略：普通模式下旧存档若为关闭状态，读档后立即恢复开启
    enforceEventPolicy();
    calculateTotalBonus(); updateUI();
    if (!hadSave) {
        addChatMessage("🍪 新手指引", "点击大曲奇收集曲奇，用曲奇升级点击和声望；10 级解锁商店与背包。随机事件固定开启，多留意聊天区的事件播报。", System);
    }
    
    shopContainer    = document.getElementById('shopItemsContainer');
    invGridContainer = document.getElementById('inventoryGridContainer');
    shopModal        = document.getElementById('shopModal');
    invModal         = document.getElementById('inventoryModal');
    const shopBtn    = document.getElementById('shopButton'), invBtn = document.getElementById('inventoryButton');
    const closeShop  = document.getElementById('closeShopButton'), closeInv = document.getElementById('closeInventoryButton');

    renderShop(); updateInventoryDisplay();

    if (shopBtn && shopModal) shopBtn.addEventListener('click', () => { if (!gameState.shopUnlocked) return showToast("商店尚未解锁", true); renderShop(); shopModal.classList.remove('hidden'); });
    if (invBtn && invModal) invBtn.addEventListener('click', () => { if (!gameState.inventoryUnlocked) return showToast("背包尚未解锁", true); updateInventoryDisplay(); invModal.classList.remove('hidden'); });
    if (closeShop && shopModal) closeShop.addEventListener('click', () => shopModal.classList.add('hidden'));
    if (closeInv && invModal) closeInv.addEventListener('click', () => invModal.classList.add('hidden'));
    [shopModal, invModal].forEach(modal => { if (modal) modal.addEventListener('click', (e) => { if (e.target === modal) modal.classList.add('hidden'); }); });

    const eventToggle = document.getElementById('eventToggleBadge');
    if (eventToggle) eventToggle.addEventListener('click', () => {
        if (!canControlEvents()) return; // 普通玩家没有关闭事件的入口
        setEventEnabled(!isEventEnabled());
    });
    updateEventBadge();
    startEventLoop();
    bindSaveLifecycle();
    setInterval(saveGame, 15000);

    // 音效 / 背景音乐开关
    const soundToggleBtn = document.getElementById('soundToggleBtn');
    const musicToggleBtn = document.getElementById('musicToggleBtn');
    if (soundToggleBtn) soundToggleBtn.addEventListener('click', () => {
        setState('soundOn', !gameState.soundOn, 'system');
        updateAudioButtons();
        if (gameState.soundOn) { ensureAudioContext(); playSfx('click'); }
    });
    if (musicToggleBtn) musicToggleBtn.addEventListener('click', () => {
        setState('musicOn', !gameState.musicOn, 'system');
        updateAudioButtons();
        setMusicOn(gameState.musicOn);
    });
    updateAudioButtons();
    // 浏览器自动播放策略：首次交互后才创建/恢复 AudioContext；旧档音乐若开启则随后恢复
    const resumeAudio = () => {
        ensureAudioContext();
        if (gameState.musicOn) setMusicOn(true);
    };
    document.addEventListener('pointerdown', resumeAudio, { once: true });
    document.addEventListener('keydown', resumeAudio, { once: true });
});