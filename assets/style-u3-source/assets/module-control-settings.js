/* Device control and local settings business modules. No hardware connection. */
(() => {
  'use strict';
  const modules=window.HmiModules=window.HmiModules||{};
  const settingsMemory=new Map();
  const fallbackEscape=value=>String(value??'').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
  const escapeFor=ctx=>value=>typeof ctx.esc==='function'?ctx.esc(String(value??'')):fallbackEscape(value);
  const button=(label,attrs='',className='')=>`<button type="button" data-state="s0" class="${className}" ${attrs}>${label}</button>`;
  const valueText=value=>typeof value==='boolean'?(value?'ON':'OFF'):value==null?'—':String(value);
  const qualityText=value=>({normal:'模拟有效',good:'模拟有效',valid:'模拟有效',simulated:'模拟有效',offline:'离线 · 非实时',stale:'数据陈旧',unknown:'质量未知',invalid:'数据无效'}[String(value)]||String(value||'模拟有效'));
  function writeReason(ctx,device){
    if(ctx.settings?.role==='viewer')return '当前为只读角色，不能发送模拟写入。';
    if(ctx.scenario==='offline')return '通信中断，数据非实时，模拟写入已禁用。';
    if(ctx.scenario==='stale')return '数据陈旧，请核对设备状态；模拟写入已禁用。';
    if(/offline|stale|unknown|invalid|离线|陈旧|未知|无效/i.test(String(device?.quality||'')))return '当前设备数据质量不可用，模拟写入已禁用。';
    return '';
  }
  function commandView(command){
    if(!command)return {pending:false,tone:'quiet',label:'尚未发送模拟命令'};
    const status=String(command.status||'');
    if(/^(sent|pending|waiting|awaiting|已发送|等待回执)$/.test(status))return {pending:true,tone:'pending',label:'模拟命令已发送 · 等待回执'};
    if(/^(success|succeeded|执行成功)$/.test(status))return {pending:false,tone:'success',label:'模拟成功回执 · 已收到执行反馈'};
    if(/^(rejected|拒绝|已拒绝)$/.test(status))return {pending:false,tone:'alert',label:'模拟命令被拒绝 · 未按该请求执行'};
    if(/^(timeout|超时)$/.test(status))return {pending:false,tone:'alert',label:'模拟回执超时 · 执行结果未知'};
    return {pending:false,tone:'quiet',label:command.label||'模拟命令状态：'+status};
  }
  function symbolMarkup(ctx,device,uid){
    if(typeof ctx.renderSymbol!=='function')return '';
    const markup=String(ctx.renderSymbol(device.symbol||device.id,uid)||'');
    return /^\s*<svg[\s>]/i.test(markup)?markup:`<svg viewBox="0 0 160 110" aria-hidden="true">${markup}</svg>`;
  }
  modules.control=(container,ctx)=>{
    const esc=escapeFor(ctx),devices=Array.isArray(ctx.devices)?ctx.devices:[];
    const selected=devices.find(d=>d.index===ctx.selectedDevice||d.id===ctx.selectedDevice)||devices[Number(ctx.selectedDevice)]||devices[0];
    if(!selected){container.innerHTML='<section class="ctrl-root"><div class="ctrl-empty">当前主题没有设备对象。</div></section>';return;}
    const index=selected.index??devices.indexOf(selected),reason=writeReason(ctx,selected),command=commandView(selected.command);
    const blocked=!!reason||command.pending;
    const actions=Array.isArray(selected.actions)?selected.actions:[];
    const state=valueText(selected.state),mode=selected.mode||'自动',forced=selected.forced===true?true:selected.forced===false?false:null;
    const auto=selected.autoState??selected.auto;
    const effective=selected.effectiveState??selected.effective??selected.state;
    const readOnly=!selected.canCommand&&!selected.canForce;
    const writeLabel=reason||(command.pending?'等待模拟回执，避免重复发送。':readOnly?'被动单元或仪表：仅查看反馈。':'当前为本地模拟操作，未连接真实设备。');
    const stateClass=/故障|异常|未知|陈旧|离线/.test(state)?'ctrl-state-alert':'ctrl-state-normal';
    const rows=devices.map((device,i)=>{
      const isSelected=device===selected,number=device.index??i;
      return button(`<span class="ctrl-row-number">${String(i+1).padStart(2,'0')}</span><span class="ctrl-row-object"><strong>${esc(device.name)}</strong><small>${esc(device.id)}</small></span><span class="ctrl-row-state">${esc(valueText(device.state))}</span>`,`data-select-device="${esc(number)}" aria-pressed="${isSelected}"`,'ctrl-device-row');
    }).join('');
    const actionButtons=selected.canCommand&&actions.length?actions.map(action=>button(esc(action.label),`data-command-action="${esc(action.id)}" ${blocked?'disabled':''}`,'ctrl-button')).join(''):'<span class="ctrl-readonly-label">此对象无启停命令</span>';
    const forcePanel=selected.canForce?`<section class="ctrl-force-panel"><div class="ctrl-force-values"><div><span>自动值</span><strong>${esc(auto==null?'未提供':valueText(auto))}</strong></div><div><span>本地强制</span><strong>${forced===null?'未强制':forced?'ON':'OFF'}</strong></div><div><span>有效输出</span><strong>${esc(valueText(effective))}</strong></div></div><div class="ctrl-force-buttons">${button('强制 ON',`data-force="on" aria-pressed="${forced===true}" ${blocked?'disabled':''}`,'ctrl-button')}${button('强制 OFF',`data-force="off" aria-pressed="${forced===false}" ${blocked?'disabled':''}`,'ctrl-button')}${button('解除强制',`data-force="release" ${blocked||forced===null?'disabled':''}`,'ctrl-button ctrl-button-muted')}</div></section>`:`<div class="ctrl-passive-note">${readOnly?'只读对象：不提供模式写入、启停或输出强制。':'此对象没有可强制的二值输出。'}</div>`;
    const receiptButtons=command.pending?`<div class="ctrl-receipt-buttons">${button('模拟成功回执','data-receipt="success"','ctrl-button ctrl-button-success')}${button('模拟拒绝','data-receipt="rejected"','ctrl-button')}${button('模拟超时','data-receipt="timeout"','ctrl-button ctrl-button-muted')}</div>`:'';
    container.innerHTML=`<section class="ctrl-root"><header class="ctrl-heading"><h2>设备控制</h2><span>本地模拟 · ${devices.length} 个对象</span></header><div class="ctrl-columns"><section class="ctrl-list-panel"><div class="ctrl-list-header"><span>对象 / 位号</span><span>反馈状态</span></div><div class="ctrl-device-list">${rows}</div><div class="ctrl-list-foot">点选设备查看详情及允许的操作</div></section><section class="ctrl-detail-panel"><div class="ctrl-detail-title"><h3>${esc(selected.name)}</h3><span>${esc(selected.id)}</span><b class="${stateClass}">${esc(state)}</b></div><div class="ctrl-detail-overview"><div class="ctrl-symbol">${symbolMarkup(ctx,selected,`control-${ctx.topic?.id||'topic'}-${index}`)}</div><dl><div><dt>数据质量</dt><dd>${esc(qualityText(selected.quality))}</dd></div><div><dt>运行模式</dt><dd>${esc(mode)}</dd></div><div><dt>作用对象</dt><dd>当前选中设备</dd></div></dl></div><div class="ctrl-mode-row"><span>模式选择</span><div>${button('自动',`data-mode="自动" aria-pressed="${mode==='自动'}" ${blocked||readOnly?'disabled':''}`,'ctrl-button')}${button('手动',`data-mode="手动" aria-pressed="${mode==='手动'}" ${blocked||readOnly?'disabled':''}`,'ctrl-button')}</div></div><div class="ctrl-command-row"><span>模拟命令</span><div class="ctrl-command-buttons">${actionButtons}</div></div>${forcePanel}<div class="ctrl-command-feedback ctrl-feedback-${command.tone}"><span>${esc(command.label)}</span>${selected.command?.label?`<small>状态说明：${esc(selected.command.label)}</small>`:''}${receiptButtons}</div><div class="ctrl-write-note ${reason?'ctrl-note-blocked':''}">${esc(writeLabel)}</div></section></div></section>`;
    container.querySelectorAll('[data-select-device]').forEach(el=>el.addEventListener('click',()=>ctx.selectDevice(Number(el.dataset.selectDevice))));
    container.querySelectorAll('[data-command-action]').forEach(el=>el.addEventListener('click',()=>{if(!blocked&&selected.canCommand)ctx.requestCommand(index,el.dataset.commandAction);}));
    container.querySelectorAll('[data-mode]').forEach(el=>el.addEventListener('click',()=>{if(!blocked&&!readOnly)ctx.setMode(index,el.dataset.mode);}));
    container.querySelectorAll('[data-force]').forEach(el=>el.addEventListener('click',()=>{if(!blocked&&selected.canForce)ctx.setForce(index,el.dataset.force==='release'?null:el.dataset.force==='on');}));
    container.querySelectorAll('[data-receipt]').forEach(el=>el.addEventListener('click',()=>ctx.resolveCommand(index,el.dataset.receipt)));
  };

  function memoryFor(ctx){
    const key=ctx.topic?.id||'shared';
    let memory=settingsMemory.get(key);
    if(!memory){memory={draft:{...ctx.settings},dirty:false,saving:false,message:'设置仅用于本地预览，尚未修改。',tone:'quiet'};settingsMemory.set(key,memory);}
    if(!memory.dirty&&!memory.saving)memory.draft={...ctx.settings};
    return memory;
  }
  const options=(values,current,labelFn)=>values.map(v=>`<option value="${fallbackEscape(v)}" ${String(v)===String(current)?'selected':''}>${fallbackEscape(labelFn?labelFn(v):v)}</option>`).join('');
  modules.settings=(container,ctx)=>{
    const esc=escapeFor(ctx),memory=memoryFor(ctx),draft=memory.draft,stored=ctx.settings||{};
    const roles={viewer:'只读查看',operator:'本地操作员',engineer:'本地工程师'};
    const savedStation=String(stored.stationName||ctx.topic?.name||'水处理监控站');
    const station=String(draft.stationName??savedStation);
    const refresh=Number(draft.refreshSeconds)||2,trend=Number(draft.trendMinutes)||30,brightness=Number(draft.brightness)||100,role=roles[draft.role]?draft.role:'viewer';
    container.innerHTML=`<section class="settings-root"><header class="settings-heading"><h2>系统设置</h2><span>本地配置 · 演示环境</span></header><div class="settings-columns"><section class="settings-form-panel"><div class="settings-panel-title">显示与采样</div><div class="settings-fields"><label class="settings-row settings-station-row"><span>站点名称<small>最多 24 个字符</small></span><input type="text" id="settings-station-name" data-setting="stationName" value="${esc(station)}" maxlength="24" autocomplete="off" aria-label="站点名称"></label><label class="settings-row"><span>采样周期</span><select data-setting="refreshSeconds" aria-label="采样周期">${options([1,2,5],refresh,v=>v+' 秒')}</select></label><label class="settings-row"><span>趋势时间窗</span><select data-setting="trendMinutes" aria-label="趋势时间窗">${options([15,30,60],trend,v=>v+' 分钟')}</select></label><div class="settings-row"><span>预览亮度</span>${button(`<strong>${brightness}</strong><span>%</span><small>点按修改</small>`,'data-edit-brightness aria-label="修改预览亮度"','settings-number-button')}</div><label class="settings-row"><span>本地角色<small>不代表实际身份认证</small></span><select data-setting="role" aria-label="本地角色">${options(['viewer','operator','engineer'],role,v=>roles[v])}</select></label></div><div class="settings-save-row">${button('保存本地设置','data-save-settings','settings-button settings-primary')}<span class="settings-save-feedback settings-feedback-${memory.tone}" id="settings-save-feedback" role="status">${esc(memory.message)}</span></div></section><aside class="settings-summary-panel"><div class="settings-panel-title">当前已生效</div><dl class="settings-saved-values"><div><dt>站点名称</dt><dd>${esc(savedStation)}</dd></div><div><dt>采样周期</dt><dd>${esc(stored.refreshSeconds??2)} 秒</dd></div><div><dt>趋势时间窗</dt><dd>${esc(stored.trendMinutes??30)} 分钟</dd></div><div><dt>预览亮度</dt><dd>${esc(stored.brightness??100)} %</dd></div><div><dt>当前角色</dt><dd>${esc(roles[stored.role]||roles.viewer)}</dd></div></dl><div class="settings-local-note"><strong>仅影响本地模拟</strong><p>角色用于演示权限。亮度只改变预览显示，不控制面板背光。采样和趋势设置用于本地数据展示。</p></div><div class="settings-restore-row">${button(typeof ctx.resetSetting==='function'?'恢复设置默认':'重置整站模拟','data-restore-settings','settings-button')}<small>${typeof ctx.resetSetting==='function'?'恢复本地显示与采样设置。':'同时恢复整站设备与演示数据。'}</small></div></aside></div></section>`;
    function markDirty(name,value){
      memory.draft[name]=value;memory.dirty=true;memory.message='有未保存修改。';memory.tone='pending';
      const status=container.querySelector('#settings-save-feedback');if(status){status.textContent=memory.message;status.className='settings-save-feedback settings-feedback-pending';}
    }
    container.querySelectorAll('[data-setting]').forEach(el=>el.addEventListener(el.tagName==='INPUT'?'input':'change',()=>markDirty(el.dataset.setting,['refreshSeconds','trendMinutes'].includes(el.dataset.setting)?Number(el.value):el.value)));
    container.querySelector('[data-edit-brightness]').addEventListener('click',()=>ctx.openNumber({title:'预览亮度',value:Number(memory.draft.brightness)||100,unit:'%',min:70,max:100,step:1,onConfirm:value=>{markDirty('brightness',Number(value));ctx.refresh();}}));
    container.querySelector('[data-save-settings]').addEventListener('click',()=>{
      const stationName=container.querySelector('[data-setting=stationName]').value.trim();
      const refreshSeconds=Number(container.querySelector('[data-setting=refreshSeconds]').value);
      const trendMinutes=Number(container.querySelector('[data-setting=trendMinutes]').value);
      const nextRole=container.querySelector('[data-setting=role]').value;
      const nextBrightness=Number(memory.draft.brightness??brightness);
      if(!stationName||stationName.length>24){ctx.showInfo('站点名称无效','请输入 1–24 个字符的站点名称。');return;}
      if(![1,2,5].includes(refreshSeconds)||![15,30,60].includes(trendMinutes)||!roles[nextRole]||!Number.isInteger(nextBrightness)||nextBrightness<70||nextBrightness>100){ctx.showInfo('设置未保存','请检查采样周期、趋势时间窗、亮度和本地角色。');return;}
      const values={stationName,refreshSeconds,trendMinutes,brightness:nextBrightness,role:nextRole};
      memory.draft={...values};memory.dirty=false;memory.saving=true;memory.message='已保存到本地模拟。';memory.tone='success';
      try{Object.entries(values).forEach(([name,value])=>ctx.setSetting(name,value));}finally{memory.saving=false;}
      ctx.refresh();
    });
    container.querySelector('[data-restore-settings]').addEventListener('click',()=>{
      memory.dirty=false;memory.saving=false;memory.tone='success';
      if(typeof ctx.resetSetting==='function'){memory.message='已恢复本地默认设置。';ctx.resetSetting();}
      else{memory.message='已重置整站本地模拟状态。';ctx.reset();}
      ctx.refresh();
    });
  };
})();
