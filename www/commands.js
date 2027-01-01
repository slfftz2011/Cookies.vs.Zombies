// [模块 6] 作弊指令代码
//
// 安全说明：普通玩家（公开构建）目前完全没有作弊功能。
// - 不定义全局 isDev 变量，也不提供任何运行时开关；控制台设置 window.isDev / window.isDevMode 无效。
// - 作弊模式只允许在页面加载时由本地开发文件 www/dev.js 通过一次性标记开启：
//     window.__CVZ_DEV__ = true;   // dev.js 必须在 commands.js 之前加载
//   标记在 commands.js 加载时读取一次并立刻从 window 删除；页面加载结束后无法再开启。
// - 暴露到 window 的 handleCommand / isDevMode 均为只读不可配置属性，控制台无法覆盖。
// 后续“创建存档时可设置是否启用作弊”接入时，也只能扩展此闭包内的状态，公开版默认保持关闭。
(function () {
    let devEnabled = false;
    try {
        devEnabled = window.__CVZ_DEV__ === true;
        delete window.__CVZ_DEV__;
    } catch (e) {
        devEnabled = false;
    }

    function syncLastUpdate() { setState('lastUpdate', Date.now(), 'command'); }
    function isDevMode() { return devEnabled; }

    function handleCommand(cmd) {
        const parts = cmd.trim().split(/\s+/);
        const main = parts[0];
        const dev = isDevMode();

        if (main === '/help') {
            const general = "通用：/help";
            const cheat = "作弊：/event stop|start|clear | /cookie set/add/remove <数量> | /shop lock/unlock <层数> | /level click/rep set/add/remove <数值> | /good give/clear <商品ID> <数量> | /event happen <0~4> | /attribute click/auto add/mul <数值> <UUID> | /attribute remove <UUID>";
            addChatMessage("指令表", dev ? general + " ｜ " + cheat : general + "（随机事件当前固定开启；作弊指令未开启）", System);
            return;
        }

        // 随机事件当前版本锁定开启：普通玩家输入关闭类指令时给出明确提示（不开放关闭权限）
        if (main === '/event' && ['stop', 'start', 'clear'].includes(parts[1]) && !dev) {
            addChatMessage("🔒锁定", "随机事件当前为锁定开启状态，无法关闭", System);
            return;
        }

        // 核心安全判断：未启用本地作弊模式时，其余指令直接拦截
        if (!dev) {
            addChatMessage("🔒系统", "作弊模式未开启", System);
            return;
        }
        // 事件调试开关（仅作弊模式）：复用 setEventEnabled / stopAllActiveEvents
        if (main === '/event' && parts[1]) {
            if (parts[1] === 'stop') { setEventEnabled(false); return; }
            if (parts[1] === 'start') {
                if (!isEventEnabled()) setEventEnabled(true);
                else addChatMessage("事件", "已在运行中", System);
                return;
            }
            if (parts[1] === 'clear') { stopAllActiveEvents(); updateUI(); return; }
            if (parts[1] === 'happen' && parts[2]) {
                const eid = parseInt(parts[2]);
                if (!isNaN(eid) && eid >= 0 && eid < eventList.length) forceEventById(eid);
                else addChatMessage("事件", "ID范围 0-4", System);
                return;
            }
            addChatMessage("错误", "用法错误", System);
            return;
        }
        if (main === '/cookie' && parts[1] && parts[2]) {
            const num = parseNumberWithSuffix(parts[2], true);
            if (isNaN(num)) { addChatMessage("错误", "数量格式有误", System); return; }

            if (parts[1] === 'add') {
                modifyState('cookies', num, 'command');
                addChatMessage("指令", `曲奇增加 ${formatNumber(num)}`, System);
            }
            else if (parts[1] === 'set') {
                setState('cookies', num, 'command');
                addChatMessage("指令", `曲奇设为 ${formatNumber(gameState.cookies)}`, System);
            }
            else if (parts[1] === 'remove') {
                setState('cookies', Math.max(0, gameState.cookies - num), 'command');
                addChatMessage("指令", `曲奇减少 ${formatNumber(num)}`, System);
            }
            else { addChatMessage("错误", "用法错误", System); return; }
            updateUI(); return;
        }
        if (main === '/shop' && parts[1] && parts[2]) {
            const level = parseInt(parts[2]);
            if (isNaN(level) || level < 1) { addChatMessage("错误", "层数必须正整数", System); return; }
            if (parts[1] === 'unlock') { gameState.shopRowsUnlocked = Math.min(level, shopItemsData.length); renderShop(); addChatMessage("指令", `解锁至第 ${gameState.shopRowsUnlocked} 排`, System); }
            else if (parts[1] === 'lock') { gameState.shopRowsUnlocked = Math.max(1, level - 1); renderShop(); addChatMessage("指令", `锁定至第 ${gameState.shopRowsUnlocked} 排`, System); }
            else { addChatMessage("错误", "用法错误", System); }
            return;
        }
        if (main === '/level' && parts[2] && parts[3]) {
            const val = parseNumberWithSuffix(parts[3], true);
            if (isNaN(val)) { addChatMessage("错误", "数值格式有误", System); return; }
            if (parts[1] === 'click') {
                if (parts[2] === 'set') setState('upgradeLevel', Math.max(0, val), 'command');
                else if (parts[2] === 'add') setState('upgradeLevel', gameState.upgradeLevel + val, 'command');
                else if (parts[2] === 'remove') setState('upgradeLevel', Math.max(0, gameState.upgradeLevel - val), 'command');
                else { addChatMessage("错误", "操作错误", System); return; }
                setState('clickValue', 5 + gameState.upgradeLevel * gameState.upgradeValueIncrease, 'command');
                checkUnlockSlotByLevel(); addChatMessage("指令", `点击等级调整为 ${gameState.upgradeLevel}`, System);
            } else if (parts[1] === 'rep') {
                if (parts[2] === 'set') setState('reputationLevel', Math.min(30, Math.max(0, val)), 'command');
                else if (parts[2] === 'add') setState('reputationLevel', Math.min(30, gameState.reputationLevel + val), 'command');
                else if (parts[2] === 'remove') setState('reputationLevel', Math.max(0, gameState.reputationLevel - val), 'command');
                else { addChatMessage("错误", "操作错误", System); return; }
                setState('autoValue', 1 + gameState.reputationLevel * gameState.reputationAutoGainIncrease, 'command');
                addChatMessage("指令", `声望等级调整为 ${gameState.reputationLevel}`, System);
            } else { addChatMessage("错误", "用法错误", System); return; }
            syncLastUpdate(); updateUI(); return;
        }
        if (main === '/good' && parts[1] && parts[2]) {
            const id = parseInt(parts[2]), item = allShopItems.find(i => i.id === id);
            if (!item) { addChatMessage("错误", `未找到商品`, System); return; }
            if (parts[1] === 'give') {
                let count = parts[3] ? parseInt(parts[3]) : 1, given = 0;
                for (let c = 0; c < count; c++) {
                    const exist = gameState.inventory.find(i => i.id === id);
                    if (exist && exist.count < item.maxStack) { exist.count++; given++; }
                    else if (!exist && gameState.inventory.length < gameState.inventorySlots) { gameState.inventory.push({ id: id, count: 1 }); given++; }
                    else break;
                }
                calculateTotalBonus(); updateInventoryDisplay(); syncLastUpdate(); updateUI(); addChatMessage("指令", `给予 ${item.name} x${given}`, System);
            } else if (parts[1] === 'clear') {
                setState('inventory', gameState.inventory.filter(i => i.id !== id), 'command');
                calculateTotalBonus(); updateInventoryDisplay(); syncLastUpdate(); updateUI(); addChatMessage("指令", `清除 ${item.name}`, System);
            } else { addChatMessage("错误", "用法错误", System); }
            return;
        }
        if (main === '/attribute' && parts[1]) {
            if (parts[1] === 'remove' && parts[2]) {
                const idx = gameState.activeBuffs.findIndex(b => b.id === parts[2]);
                if (idx !== -1) { gameState.activeBuffs.splice(idx, 1); updateUI(); addChatMessage("属性", `已移除 UUID: ${parts[2]}`, System); }
                else { addChatMessage("错误", "未找到该 UUID", System); }
                return;
            }
            if ((parts[1] === 'click' || parts[1] === 'auto') && (parts[2] === 'add' || parts[2] === 'mul') && parts[3] && parts[4]) {
                const numRaw = parseFloat(parts[3]);
                if (isNaN(numRaw)) { addChatMessage("错误", "数值无效", System); return; }
                if (gameState.activeBuffs.some(b => b.id === parts[4])) { addChatMessage("错误", "UUID 已存在", System); return; }
                gameState.activeBuffs.push({ id: parts[4], target: parts[1], value: numRaw, isMultiplier: (parts[2] === 'mul'), permanent: true });
                addChatMessage("属性", `添加永久收益 ${numRaw}`, System);
                updateUI(); return;
            }
            addChatMessage("错误", "格式错误", System); return;
        }
        addChatMessage("指令", "未知命令，输入 /help 查看", System);
    }

    // 只读暴露：控制台无法覆盖这两个入口，也无法触及闭包内的 devEnabled
    Object.defineProperty(window, 'isDevMode', {
        value: isDevMode, writable: false, configurable: false, enumerable: true
    });
    Object.defineProperty(window, 'handleCommand', {
        value: handleCommand, writable: false, configurable: false, enumerable: true
    });
})();
