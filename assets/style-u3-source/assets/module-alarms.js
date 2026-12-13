(() => {
  'use strict';
  window.HmiModules=window.HmiModules||{};
  const fallbackEsc=value=>String(value??'').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
  const filters=[['all','全部记录'],['active','活动报警'],['unacknowledged','未确认'],['recovered','已恢复']];
  function matches(a,filter) {
    if(filter==='active') return a.kind!=='event'&&!!a.active;
    if(filter==='unacknowledged') return a.kind!=='event'&&!a.acknowledged;
    if(filter==='recovered') return a.kind!=='event'&&!a.active&&!!a.recoveredAt;
    return true;
  }
  const kindName=a=>a.kind==='event'?'操作事件':a.kind==='communication'?'通信记录':'设备故障';
  const activity=a=>a.kind==='event'?'事件':a.active?'活动':'已恢复';
  const confirmation=a=>a.kind==='event'?'已记录':a.acknowledged?'已确认':'未确认';
  function feedback(root) {
    root.querySelectorAll('button').forEach(b=>{
      const up=()=>{b.dataset.state='s0';};
      b.addEventListener('pointerdown',()=>{if(!b.disabled)b.dataset.state='s1';});
      ['pointerup','pointercancel','pointerleave','lostpointercapture','blur'].forEach(name=>b.addEventListener(name,up));
      b.addEventListener('keydown',e=>{if(!b.disabled&&(e.key===' '||e.key==='Enter'))b.dataset.state='s1';});
      b.addEventListener('keyup',up);
    });
  }
  window.HmiModules.alarms=(container,ctx)=>{
    const esc=ctx.esc||fallbackEsc,alarms=Array.isArray(ctx.alarms)?ctx.alarms:[];
    const filter=filters.some(x=>x[0]===ctx.alarmFilter)?ctx.alarmFilter:'all';
    const visible=alarms.filter(a=>matches(a,filter));
    const selectedId=ctx.selectedAlarm&&typeof ctx.selectedAlarm==='object'?ctx.selectedAlarm.id:ctx.selectedAlarm;
    const selected=visible.find(a=>String(a.id)===String(selectedId))||visible[0]||null;
    const activeCount=alarms.filter(a=>a.kind!=='event'&&a.active).length;
    const unackCount=alarms.filter(a=>a.kind!=='event'&&!a.acknowledged).length;
    const recoveredCount=alarms.filter(a=>a.kind!=='event'&&!a.active&&a.recoveredAt).length;
    const rangeCount=visible.filter(a=>a.kind!=='event'&&!a.acknowledged).length;
    const call=(method,...args)=>{if(typeof ctx[method]==='function')ctx[method](...args);if(typeof ctx.refresh==='function')ctx.refresh();};
    const row=(label,value)=>'<div class="alarm-detail-row"><span>'+esc(label)+'</span><b>'+esc(value)+'</b></div>';
    function timeCell(value){const text=String(value||'—');return '<span class="alarm-time-date">'+esc(text.length>=10?text.slice(0,10):text)+'</span><span>'+esc(text.length>10?text.slice(11,19):'')+'</span>';}
    function recordRow(a){return '<button type="button" class="alarm-row" data-alarm-id="'+esc(a.id)+'" data-state="s0" aria-pressed="'+(selected&&String(selected.id)===String(a.id))+'" aria-label="'+esc(a.object+'，'+a.message+'，'+activity(a)+'，'+confirmation(a))+'"><span class="alarm-time">'+timeCell(a.time)+'</span><span class="alarm-object">'+esc(a.object)+'</span><span class="alarm-message">'+esc(a.message)+'</span><span class="alarm-state '+(a.kind==='event'?'alarm-event':a.active?'alarm-active':'alarm-recovered')+'">'+esc(activity(a))+'</span><span class="alarm-confirm '+(!a.acknowledged&&a.kind!=='event'?'alarm-unack':'')+'">'+esc(confirmation(a))+'</span></button>';}
    let detail='<div class="alarm-detail-empty"><span>暂无可选记录</span><small>切换筛选可查看其他记录。</small></div>';
    if(selected){
      const event=selected.kind==='event';
      detail='<div class="alarm-detail-body"><div class="alarm-detail-kind">'+esc(kindName(selected))+' · 本地模拟</div><h3>'+esc(selected.object)+'</h3><p class="alarm-detail-message">'+esc(selected.message)+'</p>'+row('发生时间',selected.time||'未记录')+row('活动状态',event?'事件记录':selected.active?'仍活动':'已恢复')+row('确认状态',confirmation(selected))+row('恢复时间',event?'不适用':selected.active?'尚未恢复':selected.recoveredAt||'未记录')+'<p class="alarm-detail-note">'+(event?'事件用于追溯本地演示操作。':'确认仅标记已阅，恢复是独立的本地模拟操作。')+'</p></div><div class="alarm-detail-actions"><button type="button" class="alarm-button alarm-primary" data-action="ack" data-state="s0" '+(event||selected.acknowledged?'disabled':'')+'>'+(event?'事件已记录':selected.acknowledged?'已确认':'确认此条')+'</button><button type="button" class="alarm-button" data-action="recover" data-state="s0" '+(event||!selected.active?'disabled':'')+'>模拟恢复此条</button></div>';
    }
    container.innerHTML='<section class="alarm-root" aria-label="报警与事件记录"><header class="alarm-head"><div><h2>报警与事件</h2><p>本地演示记录 · 活动与确认分别显示</p></div><div class="alarm-counts"><div><b class="alarm-count-active">'+activeCount+'</b><span>活动</span></div><div><b>'+unackCount+'</b><span>未确认</span></div><div><b>'+recoveredCount+'</b><span>已恢复</span></div></div></header><div class="alarm-toolbar"><div class="alarm-filters" aria-label="记录筛选">'+filters.map(([id,label])=>'<button type="button" class="alarm-filter" data-filter="'+id+'" data-state="s0" aria-pressed="'+(id===filter)+'">'+label+'</button>').join('')+'</div><button type="button" class="alarm-button alarm-range" data-action="ack-filtered" data-state="s0" '+(rangeCount?'':'disabled')+'>确认当前筛选（'+rangeCount+'）</button><button type="button" class="alarm-button" data-action="info" data-state="s0">记录说明</button></div><div class="alarm-workspace"><section class="alarm-list-panel" aria-label="报警记录列表"><div class="alarm-table-head" aria-hidden="true"><span>发生时间</span><span>对象</span><span>内容</span><span>活动状态</span><span>确认状态</span></div><div class="alarm-list">'+(visible.length?visible.map(recordRow).join(''):'<div class="alarm-empty"><strong>当前筛选没有记录</strong><span>无记录不代表其他筛选范围内没有历史记录。</span></div>')+'</div><div class="alarm-list-foot">当前筛选：'+esc(filters.find(x=>x[0]===filter)[1])+' · '+visible.length+' 条</div></section><aside class="alarm-detail" aria-label="所选记录详情"><div class="alarm-detail-title">记录详情</div>'+detail+'</aside></div><footer class="alarm-footnote">全部为本地模拟；确认不清除活动故障，恢复不自动确认记录。</footer></section>';
    const root=container.querySelector('.alarm-root');
    root.querySelectorAll('[data-filter]').forEach(b=>b.onclick=()=>call('setAlarmFilter',b.dataset.filter));
    root.querySelectorAll('[data-alarm-id]').forEach(b=>b.onclick=()=>{const a=alarms.find(x=>String(x.id)===b.dataset.alarmId);if(a)call('selectAlarm',a.id);});
    root.querySelector('[data-action="ack-filtered"]').onclick=()=>call('acknowledgeFiltered');
    root.querySelector('[data-action="info"]').onclick=()=>{if(typeof ctx.showInfo==='function')ctx.showInfo('报警与事件记录说明','<p>活动/已恢复与未确认/已确认是两个独立维度。</p><p>“确认当前筛选”只处理当前筛选范围的未确认报警；确认不解除故障。</p><p>“模拟恢复此条”仅改变本地演示的恢复状态，不替代现场检修或设备复位。</p><p>操作事件单独标为“事件”，不当作活动故障计数。</p>');};
    if(selected){const ack=root.querySelector('[data-action="ack"]'),recover=root.querySelector('[data-action="recover"]');if(ack)ack.onclick=()=>call('acknowledgeAlarm',selected.id);if(recover)recover.onclick=()=>call('simulateAlarmRecovery',selected.id);}
    feedback(root);
  };
})();
