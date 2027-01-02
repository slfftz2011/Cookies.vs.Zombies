// [模块 3] 核心玩法逻辑（点击、购买、升级）

// 解析点击坐标：桌面端取 MouseEvent 的 clientX/clientY，触摸端从 touches/changedTouches 取；
// 键盘触发或坐标缺失（0,0）时回退到按钮中心。返回值相对按钮左上角，供漂浮文字定位
function resolveClickPoint(event){
    let cx = null, cy = null;
    if (event) {
        const pt = (event.touches && event.touches[0]) || (event.changedTouches && event.changedTouches[0]) || event;
        if (pt && typeof pt.clientX === 'number' && typeof pt.clientY === 'number'
            && isFinite(pt.clientX) && isFinite(pt.clientY) && (pt.clientX !== 0 || pt.clientY !== 0)) {
            cx = pt.clientX; cy = pt.clientY;
        }
    }
    const rect = cookieBtn.getBoundingClientRect();
    if (cx === null || cy === null) {
        cx = rect.left + rect.width / 2;
        cy = rect.top + rect.height / 2;
    }
    return {
        x: Math.max(0, Math.min(rect.width, cx - rect.left - cookieBtn.clientLeft)),
        y: Math.max(0, Math.min(rect.height, cy - rect.top - cookieBtn.clientTop))
    };
}

function spawnFloatingText(amount, event){
    const pt = resolveClickPoint(event);
    const fl = document.createElement('div');
    fl.className = 'floating';
    fl.textContent = `+${formatNumber(Math.floor(amount))}`;
    fl.style.left = `${pt.x}px`;
    fl.style.top = `${pt.y}px`;
    cookieBtn.appendChild(fl);
    setTimeout(() => fl.remove(), 850);
}

function gainCookies(amount, event, isSilent=false){ 
    let finalAmount = isSilent ? amount : applyBuffValue(amount, 'click'); 
    modifyState('cookies', finalAmount, 'click');
    
    if(!isSilent && event) spawnFloatingText(finalAmount, event);
    updateUI(); 
}

function spend(amount){ 
    if(gameState.cookies>=amount){ 
        
        modifyState('cookies', -amount, 'shop'); 
        updateUI(); 
        return true; 
    } 
    return false; 
}

function calculateTotalBonus(){ 
    let total=0; 
    for(let it of gameState.inventory){ 
        let data=allShopItems.find(d=>d.id===it.id); 
        if(data) total+=data.bonus*it.count; 
    } 
    setState('totalItemBonus', total, 'system'); 
}

function buyItem(item){
    let existingStack=gameState.inventory.find(i=>i.id===item.id);
    if(existingStack && existingStack.count>=item.maxStack){ showToast(`已达最大数量 ${item.name}`,true); return; }
    if(!existingStack && gameState.inventory.length>=gameState.inventorySlots){ showToast("背包格子不足",true); return; }
    
    if(gameState.cookies>=item.price){
        
        modifyState('cookies', -item.price, 'shop');
        
        if(existingStack) existingStack.count++; 
        else pushInventory({id:item.id,count:1}, 'shop'); 
        
        calculateTotalBonus();
        let rowIdx=shopItemsData.findIndex(row=>row.some(i=>i.id===item.id));
        let isLast=shopItemsData[rowIdx][shopItemsData[rowIdx].length-1].id===item.id;
        
        if(isLast && gameState.shopRowsUnlocked<shopItemsData.length && rowIdx+1===gameState.shopRowsUnlocked){
            // shopRowsUnlocked 未在敏感列表中，可以直接++
            gameState.shopRowsUnlocked++; 
            showToast(`✨ 解锁第${gameState.shopRowsUnlocked}排新商品！`);
        }
        renderShop(); updateInventoryDisplay(); updateUI(); showToast(`购买 ${item.name}`); playSfx('buy');
        addChatMessage("🍪系统", `购买了【${item.name}】, 点击收益+${item.bonus}`, System);
    } else { showToast("曲奇不够啦!",true); playSfx('error'); }
}

function decomposeItem(itemId){ 
    let idx=gameState.inventory.findIndex(i=>i.id===itemId); if(idx===-1) return; 
    let itemData=allShopItems.find(d=>d.id===itemId), priceBack=Math.floor(itemData.price*0.6); 
    
    
    modifyState('cookies', priceBack, 'decompose'); 
    
    gameState.inventory[idx].count--; 
    if(gameState.inventory[idx].count<=0) gameState.inventory.splice(idx,1); 
    calculateTotalBonus(); updateInventoryDisplay(); updateUI(); 
    playSfx('buy'); showToast(`分解返还 ${formatNumber(priceBack)} 曲奇`); 
    addChatMessage("♻️ 回收", `分解了 ${itemData.name} 获得 ${formatNumber(priceBack)}曲奇`, System); 
}

function checkUnlockSlotByLevel(){ 
    let newSlotCount=4+ Math.floor((gameState.upgradeLevel- gameState.slotUnlockLevel)/gameState.slotUnlockInterval); 
    if(newSlotCount<4) newSlotCount=4; if(newSlotCount>gameState.maxInventorySlots) newSlotCount=gameState.maxInventorySlots; 
    if(newSlotCount>gameState.inventorySlots){ 
        gameState.inventorySlots=newSlotCount; 
        updateInventoryDisplay(); 
        showToast(`🎒 背包扩充至 ${gameState.inventorySlots} !`); 
    } 
}

function upgradeClick(){ 
    let cost=calcUpgradeCost(gameState.upgradeLevel); 
    if(spend(cost)){ 
        
        modifyState('upgradeLevel', 1, 'upgrade');
        modifyState('clickValue', gameState.upgradeValueIncrease, 'upgrade');
        
        checkUnlockSlotByLevel(); updateUI(); playSfx('levelup'); 
        addChatMessage("⚡升级","点击等级提升！",Level); 
        cookieBtn.classList.add('level-up-animation'); setTimeout(()=>cookieBtn.classList.remove('level-up-animation'),300); 
    } 
}

function upgradeReputation(){ 
    if(gameState.reputationLevel>=30) return; 
    let cost=calcRepCost(gameState.reputationLevel); 
    if(spend(cost)){ 
        
        modifyState('reputationLevel', 1, 'upgrade');
        modifyState('autoValue', gameState.reputationAutoGainIncrease, 'upgrade');
        
        updateUI(); playSfx('levelup'); addChatMessage("🌟 声望", `声望提升至 ${gameState.reputationLevel}`, Level); 
    } 
}