// [模块 4] 随机事件与自动收益循环

let eventInterval=null;
// 新手保护：升级等级未到 10 级（商店/背包还没解锁）时只触发正面事件
const EVENT_NEWBIE_PROTECT_LEVEL = 10;
// 负面事件冷却：一次负面事件后 5 分钟内不再抽到负面事件
const EVENT_NEGATIVE_COOLDOWN_MS = 5 * 60 * 1000;

// 事件开关策略：当前版本锁定开启。普通玩家看不到开关，也不能用指令/控制台关闭；
// 仅作弊模式（isDev）保留调试开关。
// 后续“创建存档时可设置是否启用作弊与事件”接入后，把 EVENTS_LOCKED_ON 改为 false，
// 并让 canControlEvents / isEventEnabled 读取存档创建时的选项即可。
const EVENTS_LOCKED_ON = true;
function isEventsLockedOn(){ return EVENTS_LOCKED_ON === true; }
function canControlEvents(){
    if(!isEventsLockedOn()) return true;
    return typeof isDevMode === 'function' && isDevMode();
}
function isEventEnabled(){
    // 锁定期间普通模式始终视为开启，即使存档或控制台把 eventEnabled 写成了 false
    if(!canControlEvents()) return true;
    return gameState.eventEnabled !== false;
}
function stopEventLoop(){ if(eventInterval){ clearInterval(eventInterval); eventInterval = null; } }
function startEventLoop(){ stopEventLoop(); if(!isEventEnabled()) return; eventInterval=setInterval(()=>{ if(!isEventEnabled()) return; let r=Math.random(); if(r<0.38) triggerRandomEvent(); }, 43000); }

// 锁定期间纠正存档：普通模式读到 eventEnabled:false（旧版本关闭过，或改档）时强制恢复开启
function enforceEventPolicy(opts){
    const options = opts || {};
    if(canControlEvents()) return false;
    if(gameState.eventEnabled === true) return false;
    setState('eventEnabled', true, 'system');
    if(!options.silent) addChatMessage("🔒系统", "当前版本随机事件固定开启，已恢复为开启状态", System);
    return true;
}

function updateEventBadge(){
    const badge = document.getElementById('eventToggleBadge');
    if(!badge) return;
    const controllable = canControlEvents();
    const on = isEventEnabled();
    if(controllable){
        badge.hidden = false;
        badge.style.display = '';
        badge.tabIndex = 0;
        badge.setAttribute('aria-hidden', 'false');
        badge.title = on ? "调试开关：点击关闭随机事件" : "调试开关：点击开启随机事件";
    } else {
        // 普通玩家：事件固定开启，不提供任何可点击的关闭入口
        badge.hidden = true;
        badge.style.display = 'none';
        badge.tabIndex = -1;
        badge.setAttribute('aria-hidden', 'true');
    }
    badge.textContent = on ? "事件ON" : "事件OFF";
    badge.classList.toggle('is-off', !on);
    badge.setAttribute('aria-pressed', on ? 'true' : 'false');
}

function stopAllActiveEvents(){
    gameState.activeBuffs = gameState.activeBuffs.filter(b => b.permanent === true);
    addChatMessage("☂ 事件", "所有临时事件效果已清除", System);
}

// 关闭随机事件：停掉定时器，并清除正在进行中的临时事件效果（永久属性不动）
function stopAllActiveEventsAndDisable(){
    setEventEnabled(false);
}

// 统一的开/关入口：作弊调试按钮点击、/event stop|start 都走这里
// 普通模式（事件锁定开启）下任何关闭请求都会被忽略并提示
function setEventEnabled(enabled, opts){
    const options = opts || {};
    const was = isEventEnabled();
    let next = !!enabled;
    if(!canControlEvents()){
        const wantOff = !next;
        next = true;
        if(wantOff && !options.silent){
            addChatMessage("🔒系统", "随机事件当前为锁定开启状态，无法关闭", System);
        }
    }
    if(gameState.eventEnabled !== next) setState('eventEnabled', next, 'system');
    if(next){
        startEventLoop();
    } else {
        stopEventLoop();
        if(!options.keepBuffs) stopAllActiveEvents();
    }
    updateEventBadge();
    if(was !== next && !options.silent){
        addChatMessage(next ? "🌤️ 事件" : "⛔ 事件", next ? "随机事件已开启" : "随机事件已关闭，临时事件效果已清除", System);
        if(!next) updateUI();
    }
    return next;
}

const eventList=[
    {name:"🍀 曲奇雨", type:"positive", effect:(cb)=>{ let gain=Math.floor(gameState.clickValue*15+500); modifyState('cookies', gain, 'event'); addChatMessage("🌈事件","天降曲奇雨！ +"+formatNumber(gain)+"曲奇",event_Lucky); if(cb)cb(); } },
    {name:"📈 烘焙灵感", type:"positive", effect:()=>{ let buffId=Date.now()+Math.random(); gameState.activeBuffs.push({id:buffId,target:'click',value:0.4,isMultiplier:true,expireTime:Date.now()+60000,label:"烘焙灵感"}); addChatMessage("✨事件","点击收益+40%持续60秒！",event_Lucky); updateUI(); } },
    {name:"🔥 烤箱故障", type:"negative", effect:()=>{ let loss=Math.floor(gameState.cookies*0.12); loss=Math.min(loss,gameState.cookies*0.7); modifyState('cookies', -loss, 'event'); addChatMessage("💥事件","烤箱爆炸！损失 "+formatNumber(loss)+"曲奇",event_Negative); updateUI(); } },
    {name:"👻 小偷光顾", type:"negative", effect:()=>{
        // 优先从叠了 2 个以上的物品里偷 1 个，尽量不把玩家唯一的单件直接清零
        const stacks=gameState.inventory.filter(i=>i.count>0);
        if(stacks.length){
            const multi=stacks.filter(i=>i.count>=2);
            const pool=multi.length?multi:stacks;
            const rand=pool[Math.floor(Math.random()*pool.length)];
            let data=allShopItems.find(d=>d.id===rand.id);
            let stolenCount=Math.min(rand.count,1);
            rand.count-=stolenCount;
            if(rand.count<=0) gameState.inventory=gameState.inventory.filter(i=>i.id!==rand.id);
            calculateTotalBonus(); updateInventoryDisplay();
            addChatMessage("👾事件",`${data.name} 被偷走了1个！`,event_Negative);
        } else { addChatMessage("😌事件","小偷来了但背包空空",System); }
        updateUI();
    } },
    {name:"📉 酵母枯萎", type:"negative", effect:()=>{ let debuffId=Date.now()+Math.random(); gameState.activeBuffs.push({id:debuffId,target:'auto',value:-0.3,isMultiplier:true,expireTime:Date.now()+50000,label:"酵母枯萎"}); addChatMessage("🌧️事件","自动收益-30%持续50秒！",event_Negative); updateUI(); } }
];

function isNegativeEvent(ev){ return !!ev && ev.type === 'negative'; }

// 当前可抽取的事件池：新手保护期与负面冷却期内只保留正面事件
function getEligibleEvents(now){
    const t = (typeof now === 'number' && isFinite(now)) ? now : Date.now();
    const negativeAllowed = gameState.upgradeLevel >= EVENT_NEWBIE_PROTECT_LEVEL
        && (t - (Number(gameState.lastNegativeEventAt) || 0)) >= EVENT_NEGATIVE_COOLDOWN_MS;
    return negativeAllowed ? eventList : eventList.filter(ev => !isNegativeEvent(ev));
}
function pickRandomEvent(now, r){
    const pool = getEligibleEvents(now);
    if(!pool.length) return null;
    const rnd = (typeof r === 'number' && isFinite(r)) ? Math.min(Math.max(r, 0), 0.999999) : Math.random();
    return pool[Math.floor(rnd * pool.length)];
}
function triggerRandomEvent(now){
    const t = (typeof now === 'number' && isFinite(now)) ? now : Date.now();
    const ev = pickRandomEvent(t);
    if(!ev) return null;
    if(isNegativeEvent(ev)) gameState.lastNegativeEventAt = t;
    ev.effect();
    playSfx(isNegativeEvent(ev) ? 'eventBad' : 'eventGood');
    return ev;
}
function forceEventById(id){
    if(id>=0 && id<eventList.length){
        const ev = eventList[id];
        if(isNegativeEvent(ev)) gameState.lastNegativeEventAt = Date.now();
        ev.effect();
        playSfx(isNegativeEvent(ev) ? 'eventBad' : 'eventGood');
        return ev;
    }
    addChatMessage("系统","无效事件ID",System);
    return null;
}

// 自动收益循环（每秒检查）
setInterval(()=>{ 
    const now=Date.now();
    // 限时 buff 统一按绝对到期时间清理；读档、刷新、后台节流都不会再让过期效果残留
    const expired=gameState.activeBuffs.filter(b=>!isBuffActive(b, now));
    if(expired.length){
        pruneExpiredBuffs(now);
        addChatMessage("⏰提示", expired.map(b=>(b && b.label ? b.label+"已结束" : "限时效果已结束")).join("、"), System);
        updateUI();
    }
    let diff=(now-gameState.lastUpdate)/1000; 
    if(diff>=1){ 
        let add=Math.floor(diff*applyBuffValue(gameState.autoValue,'auto')); 
        if(add>0){ 
            modifyState('cookies', add, 'auto'); 
            updateUI(); 
        } 
        gameState.lastUpdate=now; 
    } 
},1000);
