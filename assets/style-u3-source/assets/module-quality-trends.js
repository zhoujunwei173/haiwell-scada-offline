(function () {
  'use strict';
  var pausedSeries = new Map();
  function esc(value) { return String(value == null ? '' : value).replace(/[&<>"']/g, function (c) { return {'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]; }); }
  function text(ctx, value) { return typeof ctx.esc === 'function' ? ctx.esc(value == null ? '' : String(value)) : esc(value); }
  function finite(value) { return value !== null && value !== undefined && value !== '' && Number.isFinite(Number(value)); }
  function precision(channel) { return Number.isInteger(channel.precision) ? Math.max(0, Math.min(5, channel.precision)) : 1; }
  function format(channel, value) { return finite(value) ? Number(value).toFixed(precision(channel)) : '—'; }
  function quality(ctx, channel) { return ctx.scenario === 'offline' ? 'offline' : ctx.scenario === 'stale' ? 'stale' : channel.quality === 'offline' ? 'offline' : channel.quality === 'stale' ? 'stale' : finite(channel.value) ? 'good' : 'unknown'; }
  function qualityName(q) { return {good:'模拟有效',offline:'离线 · 最后有效',stale:'陈旧 · 最后有效',unknown:'无有效读数'}[q]; }
  function qualityShort(q) { return {good:'模拟有效',offline:'离线',stale:'陈旧',unknown:'无数据'}[q]; }
  function source(channel) { return channel.sourceLabel || '本地模拟测点 · ' + channel.id; }
  function sourceSummary(channel) {
    var label=source(channel);
    if(/工艺汇总/.test(label))return '来源：工艺汇总';
    if(/测点示范|设备图鉴/.test(label))return '来源：设备示范';
    if(/本主题过程量/.test(label))return '来源：过程测点';
    return '来源：本地模拟';
  }
  function timestamp(channel) { return channel.timestamp || '14:32:08'; }
  function channels(ctx) { return (Array.isArray(ctx.channels) ? ctx.channels : []).slice(0, 8); }
  function selected(ctx) { var list = channels(ctx); return list.find(function (c) { return c.id === ctx.selectedChannel; }) || list[0] || {id:'none',name:'无可用测点',unit:'',value:null,quality:'unknown',sourceLabel:'尚未提供模拟测点'}; }
  function mutate(ctx, name, value) { if (typeof ctx[name] === 'function') ctx[name](value); if (typeof ctx.refresh === 'function') ctx.refresh(); }
  function changeTrend(ctx, name, value) { if (typeof ctx.setTrend === 'function') ctx.setTrend(name, value); if (typeof ctx.refresh === 'function') ctx.refresh(); }
  function seconds(clock) { var a = String(clock).match(/(\d{1,2}):(\d{2}):(\d{2})/); return a ? Number(a[1])*3600+Number(a[2])*60+Number(a[3]) : 14*3600+32*60+8; }
  function clock(sec) { var n = ((Math.round(sec)%86400)+86400)%86400; return [Math.floor(n/3600),Math.floor(n/60)%60,n%60].map(function(v){return String(v).padStart(2,'0');}).join(':'); }
  function hash(s) { var n=2166136261; for(var i=0;i<s.length;i++){n^=s.charCodeAt(i);n=Math.imul(n,16777619);}return n>>>0; }
  function wave(channel, topicId, relativeMinutes) {
    if(!finite(channel.value))return null;
    var seed=hash(String(topicId)+'|'+channel.id), phase=(seed%628)/100;
    var magnitude=Math.max(Math.abs(Number(channel.value))*.025,Math.pow(10,-precision(channel))*2);
    if(finite(channel.min)&&finite(channel.max))magnitude=Math.max(magnitude,(Number(channel.max)-Number(channel.min))*.009);
    var oscillation=function(t){return Math.sin(t*.39+phase)*.6+Math.sin(t*1.13+phase*.7)*.28+Math.sin(t*2.17+phase*.3)*.12;};
    var value=Number(channel.value)+(oscillation(relativeMinutes)-oscillation(0))*magnitude;
    if(finite(channel.min))value=Math.max(Number(channel.min),value);
    if(finite(channel.max))value=Math.min(Number(channel.max),value);
    return value;
  }
  function edit(ctx, channel) {
    var q=quality(ctx,channel);
    if(ctx.readOnly || q!=='good')return;
    if(typeof ctx.openNumber!=='function')return;
    ctx.openNumber({title:'编辑模拟值 · '+channel.name,value:Number(channel.value),unit:channel.unit||'',min:channel.min,max:channel.max,step:channel.step,onConfirm:function(value){
      // The host checks permission and range again before applying the value.
      if(ctx.readOnly || quality(ctx,channel)!=='good')return;
      if(typeof ctx.setChannelValue==='function')ctx.setChannelValue(channel.id,value);
      if(typeof ctx.refresh==='function')ctx.refresh();
    }});
  }

  function renderQuality(container, ctx) {
    var list=channels(ctx), channel=selected(ctx), q=quality(ctx,channel), canEdit=!ctx.readOnly&&q==='good';
    var span=finite(channel.min)&&finite(channel.max)&&Number(channel.max)>Number(channel.min), ratio=span&&finite(channel.value)?Math.max(0,Math.min(1,(Number(channel.value)-Number(channel.min))/(Number(channel.max)-Number(channel.min)))):null;
    var range=span?format(channel,channel.min)+'—'+format(channel,channel.max)+' '+(channel.unit||''):'按本地模拟测点配置';
    var explanation=ctx.readOnly?'当前为只读浏览，测点编辑不可用。':q==='offline'?'通信已断开，保留最后有效值；恢复有效质量后才可编辑。':q==='stale'?'读数已陈旧，保留最后有效值；不作为当前实时测量。':q==='unknown'?'没有有效读数，不能按 0 显示或写入。':'编辑只更新本地模拟变量，并联动总览与趋势。';
    var records=[-10,-5,0].map(function(delta){return {time:clock(seconds(timestamp(channel))+delta*60),value:wave(channel,ctx.topic.id,delta),quality:delta===0?q:'good'};});
    container.innerHTML='<section class="quality-root" aria-label="水质监测与本地模拟测点">'+
      '<div class="quality-main"><div class="quality-heading"><h2>水质与工艺测点</h2><span>'+list.length+' 通道 · 本地模拟</span>'+(ctx.readOnly?'<b class="quality-readonly">只读浏览</b>':'')+'</div>'+
      '<div class="quality-grid">'+list.map(function(c){var cq=quality(ctx,c);return '<button type="button" class="quality-channel" data-state="s0" data-quality-channel="'+text(ctx,c.id)+'" data-quality="'+cq+'" aria-pressed="'+(c.id===channel.id)+'" aria-label="查看测点 '+text(ctx,c.name)+'，'+text(ctx,qualityName(cq))+'"><span class="quality-channel-top"><span class="quality-channel-id">'+text(ctx,c.id)+'</span><span class="quality-channel-status" title="'+text(ctx,qualityName(cq))+'"><i></i>'+text(ctx,qualityShort(cq))+'</span></span><span class="quality-channel-name" title="'+text(ctx,c.name)+'">'+text(ctx,c.name)+'</span><span class="quality-reading"><strong>'+text(ctx,format(c,c.value))+'</strong><span>'+text(ctx,c.unit||'无量纲')+'</span></span><span class="quality-source" title="'+text(ctx,source(c))+'">'+text(ctx,sourceSummary(c))+'</span></button>';}).join('')+'</div>'+
      '<section class="quality-records" aria-label="当前测点示例采样记录"><div class="quality-records-title"><h3>本地采样记录</h3><span>当前测点 · 模拟序列</span></div><table><thead><tr><th>采样时间</th><th>测点</th><th>读数 / 单位</th><th>数据质量</th></tr></thead><tbody>'+records.map(function(r){return '<tr><td>'+r.time+'</td><td title="'+text(ctx,channel.name)+'">'+text(ctx,channel.name)+'</td><td>'+text(ctx,format(channel,r.value))+' <small>'+text(ctx,channel.unit||'无量纲')+'</small></td><td data-quality="'+r.quality+'">'+text(ctx,qualityName(r.quality))+'</td></tr>';}).join('')+'</tbody></table></section></div>'+
      '<aside class="quality-detail" aria-label="当前选中测点详情"><div class="quality-detail-eyebrow">当前选中通道 <span>'+text(ctx,channel.id)+'</span></div><h3>'+text(ctx,channel.name)+'</h3><div class="quality-detail-value">'+text(ctx,format(channel,channel.value))+'<span>'+text(ctx,channel.unit||'无量纲')+'</span></div><div class="quality-detail-badge" data-quality="'+q+'"><i></i>'+text(ctx,qualityName(q))+'</div><dl><div><dt>测点来源</dt><dd>'+text(ctx,source(channel))+'</dd></div><div><dt>最后有效时间</dt><dd>'+text(ctx,timestamp(channel))+'</dd></div><div><dt>演示输入范围</dt><dd>'+text(ctx,range)+'</dd></div></dl><div class="quality-range" aria-hidden="true">'+(ratio===null?'<span class="quality-range-unknown"></span>':'<span style="width:'+(ratio*100).toFixed(2)+'%"></span>')+'</div><p class="quality-detail-note">范围仅供模拟输入，不代表工艺限值或水质合格判断。</p><button type="button" class="quality-edit" data-state="s0" '+(canEdit?'':'disabled')+' aria-label="编辑 '+text(ctx,channel.name)+' 的本地模拟值">编辑模拟值</button><p class="quality-permission">'+text(ctx,explanation)+'</p></aside></section>';
    container.querySelectorAll('[data-quality-channel]').forEach(function(b){b.addEventListener('click',function(){mutate(ctx,'selectChannel',b.dataset.qualityChannel);});});
    container.querySelector('.quality-edit').addEventListener('click',function(){edit(ctx,channel);});
  }

  function trendSource(ctx, channel) {
    var key=ctx.topic.id+'|'+channel.id, paused=!!ctx.trend.paused, memory=pausedSeries.get(key);
    if(!paused||!memory||!memory.paused){memory={value:channel.value,timestamp:timestamp(channel),paused:paused};pausedSeries.set(key,memory);}
    return Object.assign({},channel,{value:memory.value,timestamp:memory.timestamp});
  }
  function sequence(ctx, channel, minutes, q) {
    var end=seconds(timestamp(channel)), gap=q==='offline'||q==='stale'?90:0, count=minutes*2+1;
    return Array.from({length:count},function(_,i){var time=end+gap-minutes*60+i*30,relative=(time-end)/60;return {time:time,value:relative>0||q==='unknown'?null:wave(channel,ctx.topic.id,relative),quality:relative>0?q:q==='unknown'?'unknown':'good'};});
  }
  function compactNumber(value, p) {
    if(!Number.isFinite(value))return '—';
    if(Math.abs(value)>=100000)return (value/1000).toFixed(0)+'k';
    return value.toFixed(Math.min(4,Math.max(0,p))).replace(/(\.\d*?[1-9])0+$|\.0+$/,'$1');
  }
  function renderPlot(plot, ctx, channel, samples, q, selectedIndex) {
    var W=Math.max(560,Math.round(plot.clientWidth||984)),H=Math.max(210,Math.round(plot.clientHeight||286));
    var L=67,R=22,T=32,B=39,PW=W-L-R,PH=H-T-B;
    var valid=samples.filter(function(s){return finite(s.value);}).map(function(s){return Number(s.value);});
    var minimum=valid.length?Math.min.apply(null,valid):0,maximum=valid.length?Math.max.apply(null,valid):1;
    var pad=Math.max((maximum-minimum)*.18,Math.abs(maximum)*.006,Math.pow(10,-precision(channel))*2);
    var low=minimum-pad,high=maximum+pad;
    if(low>=high)high=low+1;
    var x=function(i){return L+i/(samples.length-1)*PW;},y=function(v){return T+(high-v)/(high-low)*PH;};
    var grid='',axes='',curve='',segment=false;
    for(var j=0;j<=4;j++){var yy=T+PH*j/4,value=high-(high-low)*j/4;grid+='<path d="M'+L+' '+yy.toFixed(2)+'h'+PW+'"/>';axes+='<text x="'+(L-10)+'" y="'+(yy+4).toFixed(2)+'" text-anchor="end">'+esc(compactNumber(value,precision(channel)+1))+'</text>';}
    for(var t=0;t<=4;t++){var xx=L+PW*t/4,tt=samples[0].time+(samples[samples.length-1].time-samples[0].time)*t/4;grid+='<path d="M'+xx.toFixed(2)+' '+T+'v'+PH+'"/>';axes+='<text x="'+xx.toFixed(2)+'" y="'+(H-14)+'" text-anchor="'+(t===0?'start':t===4?'end':'middle')+'">'+clock(tt)+'</text>';}
    samples.forEach(function(s,i){if(!finite(s.value)){segment=false;return;}curve+=(segment?' L':'M')+x(i).toFixed(2)+' '+y(Number(s.value)).toFixed(2);segment=true;});
    var firstGap=samples.findIndex(function(s){return s.value===null;}),gap='';
    if(firstGap>=0){var gx=x(Math.max(0,firstGap-1));gap='<rect class="trend-gap-area" x="'+gx.toFixed(2)+'" y="'+T+'" width="'+(W-R-gx).toFixed(2)+'" height="'+PH+'"/><path class="trend-gap-edge" d="M'+gx.toFixed(2)+' '+T+'v'+PH+'"/>';}
    var selectedSample=samples[selectedIndex],cursor='<path class="trend-cursor" d="M'+x(selectedIndex).toFixed(2)+' '+T+'v'+PH+'"/>';
    if(finite(selectedSample.value))cursor+='<circle class="trend-cursor-dot" cx="'+x(selectedIndex).toFixed(2)+'" cy="'+y(Number(selectedSample.value)).toFixed(2)+'" r="4"/>';
    plot.innerHTML='<svg class="trend-svg" viewBox="0 0 '+W+' '+H+'" role="img" aria-label="'+text(ctx,channel.name)+'，'+text(ctx,channel.unit||'无量纲')+'，'+ctx.trend.minutes+' 分钟本地模拟趋势。点选曲线查看样本。"><g class="trend-grid">'+grid+'</g>'+gap+'<g class="trend-axis">'+axes+'<text x="'+L+'" y="18">'+text(ctx,channel.unit||'无量纲')+'</text><text x="'+(W-R)+'" y="18" text-anchor="end">'+text(ctx,ctx.trend.paused?'已暂停 · '+timestamp(channel):q==='good'?'本地模拟序列':q==='unknown'?'无有效读数':'最后有效 '+timestamp(channel)+' · 尾部无新数据')+'</text></g><path class="trend-curve" d="'+curve+'"/>'+cursor+(!valid.length?'<text class="trend-empty" x="'+(L+PW/2)+'" y="'+(T+PH/2)+'" text-anchor="middle">无有效读数</text>':'')+'<rect class="trend-plot-hit" x="'+L+'" y="'+T+'" width="'+PW+'" height="'+PH+'" fill="transparent"/></svg>';
    plot.querySelector('.trend-plot-hit').addEventListener('click',function(event){var rect=plot.querySelector('svg').getBoundingClientRect(),relative=(event.clientX-rect.left)/rect.width*W,index=Math.round((relative-L)/PW*(samples.length-1));changeTrend(ctx,'selectedSample',Math.max(0,Math.min(samples.length-1,index)));});
  }

  function renderTrends(container, ctx) {
    var list=channels(ctx), selectedChannel=ctx.trend.channelId||ctx.selectedChannel, channel=list.find(function(c){return c.id===selectedChannel;})||selected(ctx);
    var q=quality(ctx,channel), minutes=[15,30,60].includes(Number(ctx.trend.minutes))?Number(ctx.trend.minutes):30;
    var frozen=trendSource(ctx,channel),samples=sequence(ctx,frozen,minutes,q),index=Math.max(0,Math.min(samples.length-1,Number(ctx.trend.selectedSample)||0)),sample=samples[index];
    var sampleQuality=sample.value===null?qualityName(q):'模拟有效';
    container.innerHTML='<section class="trend-root" aria-label="单通道运行趋势"><div class="trend-toolbar"><label class="trend-selector"><span>测点</span><select data-trend-channel aria-label="选择趋势测点">'+list.map(function(c){return '<option value="'+text(ctx,c.id)+'" '+(c.id===channel.id?'selected':'')+'>'+text(ctx,c.name)+' / '+text(ctx,c.unit||'无量纲')+'</option>';}).join('')+'</select></label><div class="trend-windows" aria-label="趋势时间范围">'+[15,30,60].map(function(m){return '<button type="button" data-state="s0" data-trend-minutes="'+m+'" aria-pressed="'+(minutes===m)+'">'+m+' 分钟</button>';}).join('')+'</div><button type="button" class="trend-pause" data-state="s0" aria-pressed="'+!!ctx.trend.paused+'">'+(ctx.trend.paused?'继续趋势':'暂停趋势')+'</button><span class="trend-quality" data-quality="'+q+'"><i></i>'+text(ctx,qualityName(q))+'</span></div><div class="trend-chart" aria-label="趋势曲线和坐标轴"></div><section class="trend-inspect" aria-label="选中样本读数"><div class="trend-sample-time"><span>选中样本 / '+(index+1)+' · '+samples.length+'</span><strong>'+clock(sample.time)+'</strong></div><div class="trend-sample-reading"><span>'+text(ctx,channel.name)+'</span><strong>'+text(ctx,format(channel,sample.value))+' <small>'+text(ctx,channel.unit||'无量纲')+'</small></strong></div><div class="trend-sample-quality"><span>'+text(ctx,sampleQuality)+'</span><small>'+text(ctx,ctx.trend.paused?'已暂停于 '+timestamp(frozen):'来源：'+source(channel))+'</small></div><div class="trend-sample-actions"><button type="button" data-state="s0" data-trend-step="-1" '+(index===0?'disabled':'')+' aria-label="前一个样本">‹</button><button type="button" data-state="s0" data-trend-step="1" '+(index===samples.length-1?'disabled':'')+' aria-label="后一个样本">›</button></div></section><div class="trend-description">单通道 / 单单位 · 30 秒示例采样 · '+text(ctx,q==='offline'||q==='stale'?'最后有效时间之后显示数据缺口，不补造新读数。':'本地确定性模拟序列，测点编辑后联动；不代表现场历史。')+'</div></section>';
    renderPlot(container.querySelector('.trend-chart'),ctx,frozen,samples,q,index);
    container.querySelector('[data-trend-channel]').addEventListener('change',function(event){if(typeof ctx.selectChannel==='function')ctx.selectChannel(event.target.value);if(typeof ctx.setTrend==='function'){ctx.setTrend('channelId',event.target.value);ctx.setTrend('selectedSample',0);}if(typeof ctx.refresh==='function')ctx.refresh();});
    container.querySelectorAll('[data-trend-minutes]').forEach(function(b){b.addEventListener('click',function(){changeTrend(ctx,'minutes',Number(b.dataset.trendMinutes));});});
    container.querySelector('.trend-pause').addEventListener('click',function(){changeTrend(ctx,'paused',!ctx.trend.paused);});
    container.querySelectorAll('[data-trend-step]').forEach(function(b){b.addEventListener('click',function(){changeTrend(ctx,'selectedSample',Math.max(0,Math.min(samples.length-1,index+Number(b.dataset.trendStep))));});});
  }

  window.HmiModules=window.HmiModules||{};
  window.HmiModules.quality=renderQuality;
  window.HmiModules.trends=renderTrends;
}());
