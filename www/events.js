// [模块 4] 随机事件与自动收益循环

let eventInterval=null; let eventEnabled=true;
function stopAllActiveEventsAndDisable() {
    stopAllActiveEvents(); eventEnabled = false; document.getElementById('eventToggleBadge').innerText = "事件OFF";
    addChatMessage("⛔ 事件", "随机事件已停止", System); updateUI();
    if(eventInterval) clearInterval(eventInterval); eventInterval = null;
}
function stopAllActiveEvents() { gameState.activeBuffs = gameState.activeBuffs.filter(b => b.permanent === true); addChatMessage("☂ 事件", "所有临时事件效果已清除", System); }
function startEventLoop(){ if(eventInterval) clearInterval(eventInterval); if(!eventEnabled) return; eventInterval=setInterval(()=>{ if(!eventEnabled) return; let r=Math.random(); if(r<0.38) triggerRandomEvent(); }, 43000); }

const eventList=[
    {name:"🍀 曲奇雨", effect:(cb)=>{ let gain=Math.floor(gameState.clickValue*15+500); modifyState('cookies', gain, 'event'); addChatMessage("🌈事件","天降曲奇雨！ +"+formatNumber(gain)+"曲奇",event_Lucky); if(cb)cb(); } },
    {name:"📈 烘焙灵感", effect:()=>{ let buffId=Date.now()+Math.random(); gameState.activeBuffs.push({id:buffId,target:'click',value:0.4,isMultiplier:true,expireTime:Date.now()+60000,label:"烘焙灵感"}); addChatMessage("✨事件","点击收益+40%持续60秒！",event_Lucky); updateUI(); } },
    {name:"🔥 烤箱故障", effect:()=>{ let loss=Math.floor(gameState.cookies*0.12); loss=Math.min(loss,gameState.cookies*0.7); modifyState('cookies', -loss, 'event'); addChatMessage("💥事件","烤箱爆炸！损失 "+formatNumber(loss)+"曲奇",event_Negative); updateUI(); } },
    {name:"👻 小偷光顾", effect:()=>{ let hasItem=gameState.inventory.filter(i=>i.count>0); if(hasItem.length){ let rand=hasItem[Math.floor(Math.random()*hasItem.length)]; let data=allShopItems.find(d=>d.id===rand.id); let stolenCount=Math.min(rand.count,1); rand.count-=stolenCount; if(rand.count<=0) gameState.inventory=gameState.inventory.filter(i=>i.id!==rand.id); calculateTotalBonus(); updateInventoryDisplay(); addChatMessage("👾事件",`${data.name} 被偷走了1个！`,event_Negative); } else{ addChatMessage("😌事件","小偷来了但背包空空",System); } updateUI(); } },
    {name:"📉 酵母枯萎", effect:()=>{ let debuffId=Date.now()+Math.random(); gameState.activeBuffs.push({id:debuffId,target:'auto',value:-0.3,isMultiplier:true,expireTime:Date.now()+50000,label:"酵母枯萎"}); addChatMessage("🌧️事件","自动收益-30%持续50秒！",event_Negative); updateUI(); } }
];
function triggerRandomEvent(){ let ev=eventList[Math.floor(Math.random()*eventList.length)]; ev.effect(); }
function forceEventById(id){ if(id>=0 && id<eventList.length) eventList[id].effect(); else addChatMessage("系统","无效事件ID",System); }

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