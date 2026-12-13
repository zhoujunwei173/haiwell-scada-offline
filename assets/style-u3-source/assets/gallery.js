(() => {
  'use strict';
  const $=id=>document.getElementById(id);
  const index=window.HmiViewIndex;
  const catalog=window.HmiCatalog||{};
  const pages=Array.isArray(index?.pages)?index.pages:[];
  if(!pages.length){$('data-error').hidden=false;$('current-title').textContent='目录尚未载入';return;}
  const processRoot=catalog.processes||{};
  const equipmentRoot=catalog.equipment||{};
  const processItems=Array.isArray(processRoot.processes)?processRoot.processes:[];
  const equipmentItems=Array.isArray(equipmentRoot.equipment_families)?equipmentRoot.equipment_families:[];
  const byId=new Map(pages.map(p=>[p.id,p]));
  const processById=new Map(processItems.map(p=>[p.id,p]));
  const variantInfo={A:{name:'深蓝青蓝',caption:'方案 A · 底部六项导航'},B:{name:'浅灰青绿',caption:'方案 B · 左侧六项导航'},C:{name:'石墨灰橙',caption:'方案 C · 顶部六项导航'}};
  const scenarioInfo={normal:'正常',offline:'通信中断',stale:'数据陈旧',alarm:'设备故障'};
  const moduleNames={overview:'工艺总览',control:'设备控制',quality:'水质监测',trends:'运行趋势',alarms:'报警记录',settings:'系统设置'};
  const frame=$('preview-frame');
  const params=new URLSearchParams(location.search);
  let current=byId.get(params.get('page'))||pages[0];
  let variant=variantInfo[params.get('variant')]?params.get('variant'):'A';
  let moduleKey=moduleNames[params.get('module')]?params.get('module'):'overview',waitingModuleSync=true;
  let kind=current.kind,group='all',query='',scenario='normal',load=100,mode='fit';
  let filtered=[],lastSource='',pressed=null;
  const lastByKind={process:pages.find(p=>p.kind==='process')?.id,equipment:pages.find(p=>p.kind==='equipment')?.id};
  lastByKind[current.kind]=current.id;
  const normalize=s=>String(s||'').normalize('NFKC').toLocaleLowerCase().replace(/\s+/g,'');
  function equipmentFor(p){return equipmentItems.filter(e=>String(e.family_group)===String(p.group));}
  function searchable(p){
    const process=processById.get(p.id);
    return normalize([p.name,p.group_name,p.id,...(process?.main_flow||[]),...(process?.branches||[]),...(p.kind==='equipment'?equipmentFor(p).map(e=>e.name):[])].join(' '));
  }
  const searchIndex=new Map(pages.map(p=>[p.id,searchable(p)]));
  function counts(){
    const proc=pages.filter(p=>p.kind==='process').length;
    const equip=pages.filter(p=>p.kind==='equipment').length;
    const viewCount=index.total_views||pages.reduce((sum,p)=>sum+Object.keys(p.views||{}).length,0)*6;
    $('process-count').textContent=proc;
    $('equipment-page-count').textContent=equip;
    $('equipment-count').textContent=equipmentItems.length;
    $('view-count').textContent=viewCount;
    $('kind-process-count').textContent=proc;
    $('kind-equipment-count').textContent=equip;
    $('directory-total').textContent=pages.length+' 个主题';
    $('footer-scope').textContent=proc+' 条工艺 / '+equipmentItems.length+' 类设备 / '+viewCount+' 个候选画面';
  }
  function updateURL(){
    const url=new URL(location.href);
    url.searchParams.set('page',current.id);url.searchParams.set('variant',variant);
    url.searchParams.set('module',moduleKey);
    try{history.replaceState(null,'',url);}catch(_){/* File viewers may restrict history updates. */}
  }
  function groupsForKind(){
    const map=new Map();
    pages.filter(p=>p.kind===kind).forEach(p=>map.set(String(p.group),p.group_name||'分组 '+p.group));
    return [...map].sort((a,b)=>Number(a[0])-Number(b[0])||a[0].localeCompare(b[0]));
  }
  function renderGroups(){
    const select=$('group-filter');select.replaceChildren(new Option('全部分组','all'));
    groupsForKind().forEach(([id,name],i)=>select.add(new Option(String(i+1).padStart(2,'0')+' · '+name,id)));
    select.value=group;
    select.previousElementSibling.textContent=kind==='process'?'工艺分组':'设备分组';
  }
  function filterPages(){
    const term=normalize(query);
    return pages.filter(p=>p.kind===kind&&(group==='all'||String(p.group)===group)&&(!term||searchIndex.get(p.id).includes(term)));
  }
  function renderList(){
    filtered=filterPages();
    const list=$('theme-list');list.replaceChildren();
    const fullKind=pages.filter(p=>p.kind===kind);
    filtered.forEach(p=>{
      const button=document.createElement('button');button.type='button';button.className='theme-item';button.dataset.page=p.id;button.dataset.state='s0';
      button.setAttribute('aria-current',p.id===current.id?'page':'false');
      const number=document.createElement('span');number.className='theme-number';number.textContent=String(fullKind.indexOf(p)+1).padStart(2,'0');
      const name=document.createElement('span');name.className='theme-name';name.textContent=p.name;
      const arrow=document.createElement('span');arrow.className='theme-arrow';arrow.textContent='›';arrow.setAttribute('aria-hidden','true');
      button.append(number,name,arrow);button.addEventListener('click',()=>selectPage(p.id,{closeDirectory:true}));list.append(button);
    });
    $('empty-results').hidden=filtered.length>0;
    list.hidden=filtered.length===0;
    const noun=kind==='process'?'条工艺':'张图鉴';
    $('result-count').textContent=(query||group!=='all'?'找到 ':'全部 ')+filtered.length+' '+noun;
    $('clear-search').hidden=!query;
    document.querySelectorAll('[data-kind]').forEach(b=>b.setAttribute('aria-pressed',String(b.dataset.kind===kind)));
    updateSequence();
  }
  function updateSequence(){
    const at=filtered.findIndex(p=>p.id===current.id);
    $('page-position').textContent=at>=0?(at+1)+' / '+filtered.length:'— / '+filtered.length;
    $('previous-page').disabled=filtered.length<2||at<=0;
    $('next-page').disabled=filtered.length<2||at===filtered.length-1;
  }
  function send(command,value){
    if(!frame.contentWindow)return;
    frame.contentWindow.postMessage({type:'hmi:command',command,value},'*');
  }
  function scale(){
    const viewport=$('viewport');const css=getComputedStyle(viewport);
    const available=viewport.clientWidth-parseFloat(css.paddingLeft)-parseFloat(css.paddingRight);
    const ratio=mode==='native'?1:Math.min(1,Math.max(.1,available/1024));
    $('frame-box').style.width=(1024*ratio)+'px';$('frame-box').style.height=(600*ratio)+'px';
    frame.style.transform='scale('+ratio+')';
  }
  function renderCurrent(){
    $('current-kind').textContent=current.kind==='process'?'工艺路线':'设备图鉴';
    $('current-group').textContent=current.group_name||'';
    $('current-title').textContent=current.name;
    const process=processById.get(current.id);
    $('current-description').textContent=current.kind==='process'?(process?.preview_task||'辨认主工艺、关键支路、设备状态与模拟数据。'):equipmentFor(current).length+' 类设备与仪表 · 点击图形查看用途、状态和关联数据。';
    $('mobile-current').textContent=current.name;
    $('variant-caption').textContent=variantInfo[variant].caption;
    frame.title=current.name+' · 方案 '+variant+' '+variantInfo[variant].name;
    document.querySelectorAll('[data-variant]').forEach(b=>{const selected=b.dataset.variant===variant;b.setAttribute('aria-selected',String(selected));b.tabIndex=selected?0:-1;});
    $('preview-stage').setAttribute('aria-labelledby','variant-'+variant.toLowerCase());
    const source=current.views?.[variant];
    if(typeof source!=='string'||!/^views\/[a-z0-9_-]+\.html$/i.test(source)){$('data-error').hidden=false;return;}
    $('data-error').hidden=true;$('standalone-link').href=source+'?module='+moduleKey;
    if(source!==lastSource){lastSource=source;waitingModuleSync=true;$('preview-status').textContent='正在载入本地预览';frame.src=source+'?module='+moduleKey;}
    renderModuleChoices();
    updateURL();updateSequence();scale();
  }
  function closeDirectory(){
    $('workspace').classList.remove('directory-open');$('directory-toggle').setAttribute('aria-expanded','false');
  }
  function selectPage(id,options={}){
    const next=byId.get(id);if(!next)return;
    if(next.kind!==kind){kind=next.kind;group='all';query='';$('search').value='';renderGroups();}
    current=next;lastByKind[kind]=id;renderList();renderCurrent();
    if(options.closeDirectory&&matchMedia('(max-width:1000px)').matches)closeDirectory();
  }
  function selectVariant(value){if(!variantInfo[value])return;variant=value;renderCurrent();}
  function renderModuleChoices(){document.querySelectorAll('[data-module-choice]').forEach(b=>b.setAttribute('aria-pressed',String(b.dataset.moduleChoice===moduleKey)));}
  function selectModule(value){if(!moduleNames[value])return;moduleKey=value;waitingModuleSync=true;send('setModule',value);renderModuleChoices();$('standalone-link').href=current.views[variant]+'?module='+moduleKey;updateURL();}
  function setKind(value){
    if(!['process','equipment'].includes(value))return;
    kind=value;group='all';query='';$('search').value='';renderGroups();
    current=byId.get(lastByKind[kind])||pages.find(p=>p.kind===kind)||current;
    renderList();renderCurrent();
  }
  function setScenario(value){
    if(!scenarioInfo[value])return;scenario=value;
    document.querySelectorAll('[data-scenario]').forEach(b=>b.setAttribute('aria-pressed',String(b.dataset.scenario===scenario)));
    send('setScenario',scenario);
  }
  function setLoad(value){const next=Number(value);if(!Number.isFinite(next)||next<70||next>130)return;load=next;$('load-range').value=String(load);$('load-output').value=load+'%';send('setLoad',load);}
  function setMode(value){mode=value==='native'?'native':'fit';$('fit-mode').setAttribute('aria-pressed',String(mode==='fit'));$('native-mode').setAttribute('aria-pressed',String(mode==='native'));scale();}
  function reset(){scenario='normal';load=100;send('reset');document.querySelectorAll('[data-scenario]').forEach(b=>b.setAttribute('aria-pressed',String(b.dataset.scenario==='normal')));$('load-range').value='100';$('load-output').value='100%';}
  document.querySelectorAll('[data-kind]').forEach(b=>b.addEventListener('click',()=>setKind(b.dataset.kind)));
  document.querySelectorAll('[data-module-choice]').forEach(b=>b.addEventListener('click',()=>selectModule(b.dataset.moduleChoice)));
  document.querySelectorAll('[data-variant]').forEach(b=>{
    b.addEventListener('click',()=>selectVariant(b.dataset.variant));
    b.addEventListener('keydown',event=>{if(!['ArrowLeft','ArrowRight','Home','End'].includes(event.key))return;event.preventDefault();const order=['A','B','C'];let i=order.indexOf(variant);i=event.key==='Home'?0:event.key==='End'?2:(i+(event.key==='ArrowRight'?1:2))%3;selectVariant(order[i]);$('variant-'+order[i].toLowerCase()).focus();});
  });
  document.querySelectorAll('[data-scenario]').forEach(b=>b.addEventListener('click',()=>setScenario(b.dataset.scenario)));
  $('search').addEventListener('input',event=>{query=event.target.value;renderList();});
  $('clear-search').addEventListener('click',()=>{query='';$('search').value='';renderList();$('search').focus();});
  $('group-filter').addEventListener('change',event=>{group=event.target.value;renderList();});
  $('clear-filters').addEventListener('click',()=>{query='';group='all';$('search').value='';$('group-filter').value='all';renderList();});
  $('previous-page').addEventListener('click',()=>{const at=filtered.findIndex(p=>p.id===current.id);if(at>0)selectPage(filtered[at-1].id);});
  $('next-page').addEventListener('click',()=>{const at=filtered.findIndex(p=>p.id===current.id);const next=at<0?filtered[0]:filtered[at+1];if(next)selectPage(next.id);});
  $('load-range').addEventListener('input',event=>setLoad(event.target.value));
  $('reset-preview').addEventListener('click',reset);$('fit-mode').addEventListener('click',()=>setMode('fit'));$('native-mode').addEventListener('click',()=>setMode('native'));
  $('directory-toggle').addEventListener('click',()=>{const open=$('workspace').classList.toggle('directory-open');$('directory-toggle').setAttribute('aria-expanded',String(open));});
  frame.addEventListener('load',()=>{send('setLoad',load);send('setScenario',scenario);send('setModule',moduleKey);send('getState');});
  frame.addEventListener('error',()=>{$('preview-status').textContent='预览未载入，请检查本地目录';});
  window.addEventListener('message',event=>{if(event.source!==frame.contentWindow||event.data?.type!=='hmi:state')return;const state=event.data.state||{};if(moduleNames[state.module]&&(!waitingModuleSync||state.module===moduleKey)){moduleKey=state.module;waitingModuleSync=false;renderModuleChoices();$('standalone-link').href=current.views[variant]+'?module='+moduleKey;updateURL();}if(scenarioInfo[state.scenario]){scenario=state.scenario;document.querySelectorAll('[data-scenario]').forEach(b=>b.setAttribute('aria-pressed',String(b.dataset.scenario===scenario)));}$('preview-status').textContent='本地模拟 · '+scenarioInfo[scenario]+' · '+moduleNames[moduleKey];});
  window.addEventListener('popstate',()=>{const p=new URLSearchParams(location.search);if(moduleNames[p.get('module')])moduleKey=p.get('module');const id=p.get('page');if(byId.has(id))selectPage(id);if(variantInfo[p.get('variant')])selectVariant(p.get('variant'));selectModule(moduleKey);});
  function release(){if(pressed){pressed.dataset.state='s0';pressed=null;}}
  document.addEventListener('pointerdown',event=>{const button=event.target.closest('button');if(button&&!button.disabled){release();button.dataset.state='s1';pressed=button;}});
  document.addEventListener('pointerup',release);document.addEventListener('pointercancel',release);
  document.addEventListener('focusout',event=>{if(event.target===pressed)release();});
  document.addEventListener('keydown',event=>{if(event.key==='Escape')closeDirectory();if([' ','Enter'].includes(event.key)&&event.target.matches('button')&&!event.target.disabled){release();event.target.dataset.state='s1';pressed=event.target;}});
  document.addEventListener('keyup',release);window.addEventListener('blur',release);document.addEventListener('visibilitychange',release);
  new ResizeObserver(scale).observe($('viewport'));
  counts();renderGroups();renderList();renderCurrent();
  window.gallery={selectPage,selectVariant,selectModule,setKind,setScenario,setLoad,reset,send,getState:()=>({page:current.id,variant,module:moduleKey,kind,group,query,scenario,load,mode,filtered_count:filtered.length,total_pages:pages.length,total_module_views:720})};
})();
