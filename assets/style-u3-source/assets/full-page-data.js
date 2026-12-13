/* Shared local demonstration data. min/max are UI simulation ranges only;
 * they are not process limits, alarm thresholds, permissions or PLC mappings. */
(() => {
  'use strict';
  const processExtras = {
    p01:[['沉淀池液位','m',3.2],['送水流量','m³/h',118],['混凝计量泵频率','Hz',32],['砂滤压差','MPa',0.035],['UV灯组电流','A',2.4]],
    p02:[['供水流量','m³/h',44],['过滤后铁浓度','mg/L',0.1],['过滤后锰浓度','mg/L',0.05],['曝气风量','Nm³/h',60],['清水池液位','%',65]],
    p03:[['UF产水流量','m³/h',38],['反洗箱液位','%',70],['UF进膜压力','MPa',0.15],['产水电导率','μS/cm',620],['进水温度','°C',22]],
    p04:[['UV灯组电流','A',2.2],['清水池液位','%',66],['臭氧接触池ORP','mV',650],['生物炭池溶解氧','mg/L',2],['原水温度','°C',24]],
    p05:[['软水箱液位','%',66],['软化柱压差','MPa',0.04],['供水压力','MPa',0.35],['供水泵电流','A',6.8],['软水温度','°C',22]],
    p06:[['浓水流量','m³/h',3],['RO回收率','%',75],['原水电导率','μS/cm',650],['原水箱液位','%',68],['产水箱液位','%',55]],
    p07:[['EDI产水流量','m³/h',8.1],['EDI浓水排放流量','m³/h',0.9],['纯水箱液位','%',55],['回水电导率','μS/cm',0.067],['UV灯组电流','A',2]],
    p08:[['阳床进水pH','pH',7],['阴床出水电导率','μS/cm',2],['混床出水电阻率','MΩ·cm',1.25],['供水压力','MPa',0.25],['再生碱罐液位','%',48]],
    p09:[['缺氧池ORP','mV',-80],['好氧池液位','m',4.5],['进水氨氮','mg/L',25],['出水氨氮','mg/L',3],['混合液回流流量','m³/h',240]],
    p10:[['反应池ORP','mV',120],['反应阶段曝气风量','Nm³/h',120],['混合液污泥浓度','g/L',3.5],['进水瞬时流量','m³/h',0],['滗水瞬时流量','m³/h',0]],
    p11:[['混合液污泥浓度','g/L',3.5],['二沉池泥位','m',1.1],['出水浊度','NTU',4],['污泥回流流量','m³/h',70],['曝气转碟转速','r/min',55]],
    p12:[['好氧池溶解氧','mg/L',2],['后续出水COD','mg/L',120],['UASB液位','m',6],['反应器循环流量','m³/h',40],['好氧池污泥浓度','g/L',3.5]],
    p13:[['膜池液位','m',3.8],['膜擦洗风量','Nm³/h',180],['反洗箱液位','%',65],['产水压力','MPa',0.08],['缺氧池ORP','mV',-80]],
    p14:[['MBBR池液位','m',4],['曝气流量','Nm³/h',120],['载体拦截筛压差','MPa',0.012],['进水氨氮','mg/L',28],['出水浊度','NTU',4]],
    p15:[['滤后浊度','NTU',0.8],['滤后氨氮','mg/L',2],['清水池液位','%',65],['反洗箱液位','%',70],['滤池进水压力','MPa',0.12]],
    p16:[['进水碱度','mg/L（以CaCO₃计）',1200],['短程硝化出水亚硝态氮','mg/L',130],['厌氧氨氧化出水氨氮','mg/L',35],['后处理出水总氮','mg/L',48],['反应池pH','pH',7.8]],
    p17:[['反应池液位','%',60],['混凝计量泵电流','A',1.2],['沉淀上清液浊度','NTU',8],['过滤后pH','pH',7.1],['滤器压差','MPa',0.035]],
    p18:[['调节池pH','pH',7.2],['气浮出水浊度','NTU',12],['进水含油浓度','mg/L',100],['浮渣泵电流','A',2.5],['废水收集池液位','%',62]],
    p19:[['沉淀出水浊度','NTU',6],['含铬收集池液位','%',65],['沉淀池泥位','m',0.8],['还原搅拌机电流','A',2.2],['过滤器压差','MPa',0.03]],
    p20:[['过滤后COD','mg/L',150],['污泥池液位','%',50],['氧化反应温度','°C',28],['氧化搅拌机电流','A',3],['滤器压差','MPa',0.03]],
    p21:[['回用供水流量','m³/h',78],['回用水pH','pH',7.2],['砂滤压差','MPa',0.04],['消毒计量泵频率','Hz',30],['回用水温度','°C',23]],
    p22:[['RO浓水流量','m³/h',10],['UF跨膜压差','MPa',0.06],['回用水箱液位','%',62],['RO回收率','%',75],['RO进水温度','°C',23.5]],
    p23:[['循环补水流量','m³/h',3],['循环排污流量','m³/h',1],['循环水池液位','%',65],['循环泵电流','A',18],['换热器水侧压差','MPa',0.08]],
    p24:[['均衡水箱液位','%',55],['泳池水温度','°C',28],['砂滤压差','MPa',0.04],['消毒计量泵频率','Hz',28],['循环供水压力','MPa',0.25]],
    p25:[['SWRO浓水流量','m³/h',55],['SWRO回收率','%',45],['海水电导率','μS/cm',52000],['淡水箱液位','%',60],['能量回收器低压入口压力','MPa',0.25]],
    p26:[['浓水排放流量','m³/h',4],['EDR膜堆电流','A',12],['淡水箱液位','%',65],['循环浓水电导率','μS/cm',5500],['原水温度','°C',22]],
    p27:[['NF浓水流量','m³/h',6],['NF回收率','%',85],['NF进水电导率','μS/cm',1200],['NF产水电导率','μS/cm',650],['产水箱液位','%',60]],
    p28:[['浓盐水流量','m³/h',30],['末效温度','°C',35],['末效真空表压','MPa',-0.075],['淡水电导率','μS/cm',10],['淡水箱液位','%',60]],
    p29:[['脱水机电流','A',12],['干化机温度','°C',65],['滤液流量','m³/h',8.9],['干泥输送量','t/h',0.32],['干泥料仓料位','%',55]],
    p30:[['消化池pH','pH',7.2],['储气柜容积占比','%',55],['进料含固率','%',4.5],['换热热水温度','°C',55],['脱水泥饼含水率','%',78]],
    p31:[['结晶母液回流流量','m³/h',3],['结晶温度','°C',80],['盐浆离心机电流','A',25],['浓盐水电导率','μS/cm',80000],['干盐输送量','t/h',1.2]],
    p32:[['含氟污泥含固率','%',3],['沉淀上清液浊度','NTU',5],['钙盐投加泵流量','L/h',20],['深度过滤压差','MPa',0.04],['处理水温度','°C',23]]
  };
  const groupChannels = {
    1:[['进水泵流量','m³/h',20,'离心泵'],['泵出口压力','MPa',0.35,'泵出口'],['泵电流','A',6.8,'泵电机'],['阀门开度','%',65,'阀门'],['格栅前后液位差','m',0.15,'机械格栅'],['鼓风出口压力','MPa',0.06,'鼓风机'],['污泥泵流量','m³/h',4,'螺杆泵'],['鼓风流量','Nm³/h',100,'鼓风机']],
    2:[['过滤流量','m³/h',12,'介质过滤器'],['介质滤器压差','MPa',0.035,'介质过滤器'],['保安滤器压差','MPa',0.02,'保安过滤器'],['UF跨膜压差','MPa',0.06,'UF膜组'],['RO入口压力','MPa',1.15,'RO膜架'],['RO产水电导率','μS/cm',8,'RO产水'],['EDI电阻率','MΩ·cm',15,'EDI产水'],['MBR膜池液位','m',3.8,'MBR膜池']],
    3:[['储水罐液位','%',68,'储水罐'],['调节池液位','m',3.2,'调节池'],['曝气池溶解氧','mg/L',2,'曝气池'],['反应器pH','pH',7.1,'反应器'],['冷却供水温度','°C',30,'冷却供水'],['冷却回水温度','°C',35,'冷却回水'],['换热器压差','MPa',0.05,'换热器'],['除氧器温度','°C',104,'除氧器']],
    4:[['药箱液位','%',60,'药剂箱'],['计量泵流量','L/h',20,'计量泵'],['投加泵频率','Hz',30,'计量泵'],['混合前pH','pH',7,'混合器上游'],['混合后pH','pH',7.2,'混合器下游'],['消毒后余氯','mg/L',0.5,'加氯消毒'],['臭氧投加浓度','mg/L',1.2,'臭氧单元'],['UV灯组电流','A',2.4,'UV单元']],
    5:[['沉淀进水流量','m³/h',80,'沉淀池'],['二沉池泥位','m',1.2,'二沉池'],['溶气罐压力','MPa',0.45,'气浮机'],['浓缩污泥含固率','%',3,'浓缩机'],['压滤进料压力','MPa',0.6,'压滤机'],['卧螺转速','r/min',2800,'卧螺离心机'],['MVR蒸发温度','°C',85,'MVR'],['MVR冷凝水流量','m³/h',9,'MVR']],
    6:[['流量测量示范','m³/h',12,'e41流量计'],['压力测量示范','MPa',0.35,'e42压力仪表'],['液位测量示范','%',68,'e43液位仪表'],['pH测量示范','pH',7.2,'e44电极仪表'],['电导测量示范','μS/cm',650,'e45电导仪表'],['浊度测量示范','NTU',0.8,'e46浊度仪'],['溶氧测量示范','mg/L',2,'e47溶氧仪'],['氨氮分析示范','mg/L',3,'e48分析柜']],
    7:[['叠螺进泥流量','m³/h',10,'叠螺机'],['干化产物含水率','%',20,'干化机'],['输送机电流','A',4,'螺旋输送机'],['消化池温度','°C',35,'消化池'],['气柜容积占比','%',55,'储气柜'],['沼气总管压力','kPa',2.5,'火炬入口气管'],['结晶温度','°C',80,'结晶器'],['盐浆离心机电流','A',25,'盐浆离心机']],
    8:[['NF入口压力','MPa',0.8,'NF膜架'],['EDR膜堆电压','V',80,'EDR膜堆'],['MED首效温度','°C',65,'MED'],['反洗泵流量','m³/h',20,'反洗装置'],['CIP药箱温度','°C',35,'CIP装置'],['回收器高压侧压力','MPa',5.8,'SWRO能量回收器'],['SBR池液位','m',4.2,'SBR滗水单元'],['MBBR载体填充率','%',50,'MBBR载体单元']]
  };
  const numeric = n => typeof n === 'number' && Number.isFinite(n);
  function niceUpper(n) {
    if (!(n > 0)) return 10;
    const power = 10 ** Math.floor(Math.log10(n)), ratio = n / power;
    return [1,2,5,10].find(x => x >= ratio) * power;
  }
  function rangeFor(name,unit,value) {
    const decimals = Math.min(3,(String(value).split('.')[1]||'').length);
    let precision = decimals, min = 0, max = niceUpper(Math.max(Math.abs(value)*2,1));
    if (unit === '%') { max = 100; precision = Math.max(1,decimals); }
    else if (unit === 'pH') { max = 14; precision = Math.max(1,decimals); }
    else if (unit === 'mV') { min = -1000; max = 1000; precision = decimals; }
    else if (unit === 'MPa') { min = value < 0 ? -0.1 : 0; max = value < 0 ? 0 : value < 0.1 ? 0.2 : value <= 2 ? 3 : 10; precision = Math.max(value < 0 ? 3 : 2,decimals); }
    else if (unit === 'MΩ·cm') { max = Math.max(20,niceUpper(value)); precision = Math.max(1,decimals); }
    else if (unit === '°C') { min = value < 0 ? -20 : 0; max = 150; precision = Math.max(1,decimals); }
    else if (unit === 'Hz') { max = 60; precision = Math.max(1,decimals); }
    else if (unit === 'r/min') { max = Math.max(6000,niceUpper(value*2)); precision = decimals; }
    else if (unit === 'min') { max = Math.max(120,niceUpper(value*2)); precision = decimals; }
    else if (unit === 'μS/cm') { max = niceUpper(Math.max(value*2,1)); precision = value < 10 ? Math.max(1,decimals) : decimals; }
    else { precision = Math.max(1,decimals); if (/m³\/h|t\/h|L\/h/.test(unit) && value === 0) max = 100; }
    if (value < min) min = -niceUpper(Math.abs(value)*2);
    if (value > max) max = niceUpper(value*2);
    return {min,max,precision,step:10 ** -precision};
  }
  function makeChannels({page={},isEquipment=false,groupNo=0,catalog,map}={}) {
    let rows=[];
    if (isEquipment) {
      rows=(groupChannels[Number(groupNo)]||groupChannels[1]).map(r=>({name:r[0],unit:r[1],value:r[2],source:'本地模拟·'+r[3]+'测点示范（非配置）'}));
    } else {
      const match=String(page.id||'').match(/p\d{2}/), id=match?match[0]:'';
      rows=(page.metrics||[]).filter(m=>numeric(m.demo_value)).slice(0,4).map(m=>({name:m.name,unit:m.unit||'',value:m.demo_value,source:'本地模拟·工艺汇总（演示量程）'}));
      const pool=processExtras[id]||processExtras.p06;
      rows.push(...pool.map(r=>({name:r[0],unit:r[1],value:r[2],source:'本地模拟·'+(r[3]||'本主题过程量')+'（演示量程）'})));
    }
    const seen=new Set();rows=rows.filter(r=>{const key=r.name+'|'+r.unit;if(seen.has(key))return false;seen.add(key);return true;});
    if (rows.length<8) throw new Error('Missing numeric channels for '+(page.id||'equipment-'+groupNo));
    return rows.slice(0,8).map((r,i)=>({id:'q'+String(i+1).padStart(2,'0'),name:r.name,unit:r.unit,demoValue:r.value,...rangeFor(r.name,r.unit,r.value),sourceLabel:r.source}));
  }
  function pair(a,b,canForce=true) { return {canCommand:true,canForce,defaultMode:'自动',actions:[a,b]}; }
  function startStop(on='运行',off='停止',canForce=true,startLabel='模拟启动',stopLabel='模拟停止') {
    return pair({id:'start',label:startLabel,result:on},{id:'stop',label:stopLabel,result:off},canForce);
  }
  function enableDisable(on,off='待机',onLabel='模拟投入',offLabel='模拟退出') {
    return pair({id:'enable',label:onLabel,result:on},{id:'disable',label:offLabel,result:off},false);
  }
  function devicePolicy(symbolId) {
    const id=String(symbolId||'').toLowerCase();let p;
    if (['e01','e02','e03','e05'].includes(id)) p=startStop();
    else if (id==='e04') p=startStop('运行','停止',true,'模拟进泥启动','模拟进泥停止');
    else if (id==='e06') p=pair({id:'open',label:'模拟开阀',result:'已开'},{id:'close',label:'模拟关阀',result:'已关'});
    else if (id==='e07') p=pair({id:'open',label:'模拟全开',result:'开度100%'},{id:'close',label:'模拟全关',result:'开度0%'});
    else if (id==='e08') p=startStop('运行','停止',true,'模拟格栅启动','模拟格栅停止');
    else if (id==='e12') p=enableDisable('过滤','待机','模拟投入过滤','模拟退出自动');
    else if (id==='e13') p=enableDisable('过滤','待机','模拟投入膜组','模拟退出膜组');
    else if (id==='e14') p=enableDisable('制水','停机','模拟投入制水','模拟停止制水');
    else if (id==='e15') p=enableDisable('运行','待机','模拟投入EDI','模拟退出EDI');
    else if (id==='e19') p=startStop('搅拌','停止',true,'模拟搅拌启动','模拟搅拌停止');
    else if (id==='e22') p=startStop('运行','待机',true,'模拟风机启动','模拟风机停止');
    else if (id==='e25') p=startStop('搅拌','停止',true,'模拟搅拌启动','模拟搅拌停止');
    else if (id==='e26') p=enableDisable('配药','待机','模拟投入配药','模拟退出配药');
    else if (id==='e27') p=startStop('投加','停止',true,'模拟投加启动','模拟投加停止');
    else if (['e29','e30'].includes(id)) p=enableDisable('制备','待机','模拟投入制备','模拟退出制备');
    else if (id==='e31') p=enableDisable('投加','停止','模拟投入臭氧','模拟退出臭氧');
    else if (id==='e32') p=pair({id:'enable',label:'模拟点亮灯组',result:'点亮'},{id:'disable',label:'模拟关闭灯组',result:'关闭'},true);
    else if (id==='e34') p=enableDisable('运行','待机','模拟投入气浮','模拟退出气浮');
    else if (id==='e35') p=startStop('运行','停止',true,'模拟刮泥启动','模拟刮泥停止');
    else if (id==='e36') p=startStop('浓缩','停止',true,'模拟浓缩启动','模拟浓缩停止');
    else if (id==='e37') p=enableDisable('脱水','待机','模拟投入脱水','模拟退出脱水');
    else if (id==='e38') p=enableDisable('进料','待机','模拟投入压滤','模拟退出压滤');
    else if (id==='e39') p=startStop('分离','停止',false,'模拟分离启动','模拟分离停止');
    else if (id==='e40') p=enableDisable('蒸发','待机','模拟投入蒸发','模拟退出蒸发');
    else if (id==='e49') p=enableDisable('脱水','待机','模拟投入叠螺','模拟退出叠螺');
    else if (id==='e50') p=enableDisable('干化','待机','模拟投入干化','模拟退出干化');
    else if (id==='e51') p=startStop('输送','停止',true,'模拟输送启动','模拟输送停止');
    else if (id==='e54') p=enableDisable('燃烧反馈','待机','模拟燃烧反馈','模拟待机反馈');
    else if (id==='e55') p=enableDisable('结晶运行','待机','模拟投入结晶','模拟退出结晶');
    else if (id==='e56') p=startStop('分离','停止',false,'模拟分离启动','模拟分离停止');
    else if (id==='e57') p=enableDisable('过滤','停机','模拟投入NF','模拟退出NF');
    else if (id==='e58') p=enableDisable('脱盐运行','待机','模拟投入EDR','模拟退出EDR');
    else if (id==='e59') p=enableDisable('蒸馏运行','待机','模拟投入MED','模拟退出MED');
    else if (id==='e60') p=enableDisable('反洗','待机','模拟反洗阶段','模拟反洗待机');
    else if (id==='e61') p=enableDisable('循环清洗','待机','模拟清洗阶段','模拟清洗待机');
    else if (id==='e63') p=enableDisable('滗水','停靠','模拟滗水阶段','模拟停靠阶段');
    else p={canCommand:false,canForce:false,actions:[],defaultMode:'自动'};
    return {...p,actions:p.actions.map(a=>({...a}))};
  }
  function seedHistory({pageId='topic',name='当前主题',devices=[]}={}) {
    const first=devices[0],object=typeof first==='string'?first:first?String(first.name||first.label||first.id||'演示单元')+(first.tag?' '+first.tag:''):name;
    const prefix=String(pageId).replace(/[^a-zA-Z0-9_-]/g,'-');
    return [
      {id:prefix+'-history-01',object,message:'历史模拟故障反馈',time:'2026-10-29 13:10:12',kind:'fault',active:false,acknowledged:true,recoveredAt:'2026-10-29 13:14:30'},
      {id:prefix+'-history-02',object:name+'数据源',message:'历史模拟通信中断',time:'2026-10-29 13:25:10',kind:'communication',active:false,acknowledged:true,recoveredAt:'2026-10-29 13:27:00'},
      {id:prefix+'-history-03',object:name,message:'进入本地演示模式',time:'2026-10-29 14:00:00',kind:'event',active:false,acknowledged:true,recoveredAt:null},
      {id:prefix+'-history-04',object:name,message:'模拟参数恢复为初始值',time:'2026-10-29 14:10:00',kind:'event',active:false,acknowledged:true,recoveredAt:null}
    ];
  }
  window.HmiFullData={makeChannels,devicePolicy,seedHistory};
})();
