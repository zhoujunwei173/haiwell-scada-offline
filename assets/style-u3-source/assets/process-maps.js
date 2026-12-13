/* Display topology for the approved p2 preview scope. All equipment states are
 * local demonstration values, not PLC commands, interlocks or engineering limits.
 * Indices refer to the eight main_flow entries in process-catalog.json.
 * null -> node is an external supply; node -> null is an external destination.
 * A self-loop passes through the named external circuit and returns to the node.
 * kind "air" means a gas line; its label distinguishes air, ozone and biogas.
 * Non-active phase lines are alternate/optional paths, not concurrent operation.
 */
window.HmiProcessMaps = {
  p01: {
    node_symbols: ['e18','e19','e19','e33','e09','e32','e18','e01'],
    node_tags: ['IN-0101','MX-0101','FL-0101','ST-0101','F-0101','UV-0101','TK-0101','P-0101'],
    node_states: ['来水','混凝','絮凝','沉淀','过滤','点亮','储水','运行'],
    fault_node: 7,
    branches: [
      {from:null,to:1,label:'混凝剂投加',target:'混凝剂箱及计量泵',kind:'chemical',phase:'active'},
      {from:6,to:4,label:'清水反洗',kind:'backwash',phase:'backwash'},
      {from:4,to:null,label:'反洗排水',target:'反洗废水池',kind:'backwash',phase:'backwash'},
      {from:3,to:null,label:'沉淀排泥',target:'污泥处理',kind:'waste',phase:'active'}
    ],
    extras: [{symbol:'e27',tag:'DP-0101',label:'混凝计量泵',anchor:1,state:'投加',relation:'external-source'}],
    note: '主线为混凝—沉淀—砂滤—UV消毒；反洗为替代阶段，不能与该滤器过滤同时表现为执行中。'
  },
  p02: {
    node_symbols: ['e18','e20','e18','e09','e09','e32','e18','e01'],
    node_tags: ['IN-0201','AE-0201','CT-0201','F-0201','F-0202','UV-0201','TK-0201','P-0201'],
    node_states: ['来水','曝气','氧化接触','除铁过滤','除锰过滤','点亮','储水','运行'],
    fault_node: 7,
    branches: [
      {from:null,to:1,label:'鼓风曝气',target:'鼓风机BL-0201',kind:'air',phase:'active'},
      {from:null,to:2,label:'氧化剂投加',target:'氧化剂计量单元',kind:'chemical',phase:'optional'},
      {from:6,to:3,label:'滤池反洗',kind:'backwash',phase:'backwash'},
      {from:3,to:null,label:'反洗排水',target:'反洗废水池',kind:'backwash',phase:'backwash'}
    ],
    extras: [{symbol:'e05',tag:'BL-0201',label:'曝气鼓风机',anchor:1,state:'运行',relation:'external-source'}],
    note: '除铁和除锰为两个过滤节点；概览画出除铁滤器的反洗，除锰反洗及择一操作在详情表达。'
  },
  p03: {
    node_symbols: ['e17','e01','e19','e12','e13','e32','e18','e01'],
    node_tags: ['TK-0301','P-0301','MX-0301','SF-0301','UF-0301','UV-0301','TK-0302','P-0302'],
    node_states: ['储水','运行','混凝','过滤','过滤','点亮','储水','运行'],
    fault_node: 1,
    branches: [
      {from:6,to:4,label:'UF反洗供水',kind:'backwash',phase:'backwash'},
      {from:4,to:null,label:'UF反洗排水',target:'反洗废水池',kind:'backwash',phase:'backwash'},
      {from:null,to:4,label:'CIP清洗供液',target:'CIP-0301清洗装置',kind:'chemical',phase:'cip'},
      {from:4,to:null,label:'CIP清洗回液',target:'CIP-0301清洗装置',kind:'chemical',phase:'cip'}
    ],
    extras: [{symbol:'e60',tag:'BW-0301',label:'膜反洗装置',anchor:4,state:'待机',relation:'alternate-circuit'},{symbol:'e61',tag:'CIP-0301',label:'CIP清洗装置',anchor:4,state:'待机',relation:'alternate-circuit'}],
    note: 'UF仅一个主膜组；过滤、反洗、CIP为不同阶段。过滤排浓口至废水池在设备详情补充。'
  },
  p04: {
    node_symbols: ['e18','e33','e09','e31','e09','e32','e18','e01'],
    node_tags: ['IN-0401','ST-0401','F-0401','OZ-0401','BAC-0401','UV-0401','TK-0401','P-0401'],
    node_states: ['来水','混凝沉淀','过滤','臭氧接触','生物炭过滤','点亮','储水','运行'],
    fault_node: 3,
    branches: [
      {from:null,to:3,label:'臭氧供气',target:'臭氧发生单元',kind:'air',phase:'active'},
      {from:3,to:null,label:'臭氧尾气',target:'尾气破坏装置',kind:'air',phase:'active'},
      {from:6,to:4,label:'生物炭反洗',kind:'backwash',phase:'backwash'},
      {from:1,to:null,label:'沉淀排泥',target:'污泥处理',kind:'waste',phase:'active'}
    ],
    extras: [],
    note: '臭氧接触与后续消毒分别成节点；生物炭反洗排水和常规砂滤反洗在详情展开。'
  },
  p05: {
    node_symbols: ['e17','e01','e09','e10','e17','e01','e41','e06'],
    node_tags: ['TK-0501','P-0501','F-0501','SF-0501 A/B','TK-0502','P-0502','FT-0501','XV-0501'],
    node_states: ['储水','运行','过滤','A制水/B待机','储水','运行','有效','已开'],
    fault_node: 1,
    branches: [
      {from:null,to:3,label:'盐水再生',target:'盐箱及再生阀组',kind:'chemical',phase:'regeneration'},
      {from:3,to:null,label:'再生废水',target:'再生废水池',kind:'waste',phase:'regeneration'},
      {from:4,to:2,label:'过滤器反洗',kind:'backwash',phase:'backwash'},
      {from:2,to:null,label:'反洗排水',target:'废水池',kind:'backwash',phase:'backwash'}
    ],
    extras: [{symbol:'e10',tag:'SF-0501B',label:'B柱（与A并联）',anchor:3,state:'待机',relation:'parallel'},{symbol:'e25',tag:'BT-0501',label:'再生盐箱',anchor:3,state:'备液',relation:'external-source'}],
    note: '软化柱A/B为并联择一投用，不是串联两级。默认A制水、B待机；再生仅指向被选中且退出制水的柱。'
  },
  p06: {
    node_symbols: ['e17','e01','e09','e09','e11','e02','e14','e17'],
    node_tags: ['TK-101','P-101','F-101','F-102','F-103','P-102','RO-101','TK-102'],
    node_states: ['储水','运行','砂滤投用','碳滤投用','投用','运行','制水','储水'],
    fault_node: 5,
    branches: [
      {from:6,to:null,label:'浓水排放',target:'浓水收集',kind:'waste',phase:'active'},
      {from:7,to:2,label:'砂滤反洗',kind:'backwash',phase:'backwash'},
      {from:null,to:6,label:'RO清洗供液',target:'CIP-0601清洗装置',kind:'chemical',phase:'cip'},
      {from:6,to:null,label:'RO清洗回液',target:'CIP-0601清洗装置',kind:'chemical',phase:'cip'}
    ],
    extras: [{symbol:'e61',tag:'CIP-0601',label:'RO清洗装置',anchor:6,state:'待机',relation:'alternate-circuit'}],
    note: '保留已有RO工艺及位号；浓水与产水独立。砂滤/碳滤反洗排水及碳滤反洗在详情补充。'
  },
  p07: {
    node_symbols: ['e17','e09','e14','e17','e15','e17','e32','e41'],
    node_tags: ['TK-0701','F-0701','RO-0701','TK-0702','EDI-0701','TK-0703','UV-0701','FT-0701'],
    node_states: ['储水','过滤','制水','缓冲储水','运行','储水','点亮','循环供水'],
    fault_node: 4,
    branches: [
      {from:2,to:null,label:'RO浓水',target:'浓水收集',kind:'waste',phase:'active'},
      {from:4,to:4,label:'EDI浓水循环',target:'浓水循环箱及循环泵',kind:'recycle',phase:'active'},
      {from:7,to:5,label:'供水回流',kind:'recycle',phase:'active'},
      {from:null,to:2,label:'RO清洗',target:'CIP清洗回路（详情）',kind:'chemical',phase:'cip'}
    ],
    extras: [{symbol:'e11',tag:'F-0702',label:'终端过滤器',anchor:6,state:'投用',relation:'within-node'},{symbol:'e01',tag:'P-0701',label:'供水循环泵',anchor:7,state:'运行',relation:'within-node'}],
    note: '节点6组合UV与终端过滤；EDI浓水为独立外部循环，不回入纯水箱；循环供水回到节点5。'
  },
  p08: {
    node_symbols: ['e17','e09','e10','e24','e10','e10','e17','e01'],
    node_tags: ['TK-0801','F-0801','EX-0801','DG-0801','EX-0802','MB-0801','TK-0802','P-0801'],
    node_states: ['储水','过滤','阳床制水','除碳','阴床制水','混床精处理','储水','运行'],
    fault_node: 7,
    node_variants: {3:'decarbonation-tower'},
    branches: [
      {from:null,to:2,label:'阳床酸再生',target:'酸储罐及计量泵',kind:'chemical',phase:'regeneration'},
      {from:null,to:4,label:'阴床碱再生',target:'碱储罐及计量泵',kind:'chemical',phase:'regeneration'},
      {from:2,to:null,label:'阳床再生废液',target:'中和池',kind:'waste',phase:'regeneration'},
      {from:4,to:null,label:'阴床再生废液',target:'中和池',kind:'waste',phase:'regeneration'}
    ],
    extras: [],
    note: '交换柱按阳、阴、混床标记；节点3使用除碳塔变体，不赋予除氧器控制语义；混床再生在详情展开。'
  },
  p09: {
    node_symbols: ['e08','e03','e18','e18','e20','e35','e32','e41'],
    node_tags: ['GS-0901','P-0901','AN-0901','AX-0901','AE-0901','ST-0901','UV-0901','FT-0901'],
    node_states: ['运行','运行','厌氧反应','缺氧反应','曝气','沉淀刮泥','点亮','有效'],
    fault_node: 1,
    branches: [
      {from:4,to:3,label:'混合液回流',kind:'recycle',phase:'active'},
      {from:5,to:2,label:'污泥回流',kind:'recycle',phase:'active'},
      {from:5,to:null,label:'剩余污泥',target:'污泥处理',kind:'waste',phase:'active'},
      {from:null,to:4,label:'鼓风曝气',target:'鼓风机BL-0901',kind:'air',phase:'active'}
    ],
    extras: [{symbol:'e05',tag:'BL-0901',label:'好氧鼓风机',anchor:4,state:'运行',relation:'external-source'}],
    note: '混合液从好氧回缺氧，污泥从二沉回厌氧前端，两种回流分别连接，不能合成一条无端点回流线。'
  },
  p10: {
    node_symbols: ['e08','e18','e03','e20','e63','e32','e18','e41'],
    node_tags: ['GS-1001','TK-1001','P-1001','SBR-1001','DC-1001','UV-1001','TK-1002','FT-1001'],
    node_states: ['运行','缓冲储水','停止','反应曝气','停靠','待机','储水','无出水'],
    fault_node: 3,
    phase_based: true,
    phase_node: 3,
    default_phase: '反应',
    phases: ['进水','反应','沉淀','滗水','闲置'],
    branches: [
      {from:null,to:3,label:'反应曝气',target:'鼓风机BL-1001',kind:'air',phase:'reaction'},
      {from:3,to:null,label:'剩余污泥',target:'污泥池',kind:'waste',phase:'wasting'}
    ],
    extras: [{symbol:'e05',tag:'BL-1001',label:'反应阶段鼓风机',anchor:3,state:'运行',relation:'phase-source'}],
    note: '只设一个SBR池；五阶段是该池时序。默认反应：进水泵停、滗水器停靠、下游无当期出水；滗水仅在滗水阶段。'
  },
  p11: {
    node_symbols: ['e08','e03','e18','e20','e18','e35','e32','e41'],
    node_tags: ['GS-1101','P-1101','OD-1101A','OD-1101B','WE-1101','ST-1101','UV-1101','FT-1101'],
    node_states: ['运行','运行','沟道进水','推流曝气','出水集流','沉淀刮泥','点亮','有效'],
    fault_node: 1,
    node_variants: {2:'oxidation-ditch-inlet',3:'oxidation-ditch-loop',4:'outlet-weir'},
    branches: [
      {from:3,to:2,label:'沟道循环',kind:'recycle',phase:'active'},
      {from:5,to:2,label:'污泥回流',kind:'recycle',phase:'active'},
      {from:5,to:null,label:'剩余污泥',target:'污泥处理',kind:'waste',phase:'active'}
    ],
    extras: [],
    note: '节点2、3为同一闭合沟道，循环从3回2；采用转碟就地曝气，不虚构鼓风管线。节点4是出水堰，不是SBR滗水器。'
  },
  p12: {
    node_symbols: ['e08','e18','e19','e21','e20','e35','e09','e18'],
    node_tags: ['GS-1201','TK-1201','MX-1201','UASB-1201','AE-1201','ST-1201','F-1201','TK-1202'],
    node_states: ['运行','缓冲储水','调节','厌氧运行','曝气','沉淀刮泥','过滤','集水'],
    fault_node: 0,
    branches: [
      {from:3,to:null,label:'沼气回收',target:'气液分离、净化及储气',kind:'air',phase:'active'},
      {from:3,to:3,label:'UASB循环',target:'反应器循环泵',kind:'recycle',phase:'active'},
      {from:5,to:4,label:'污泥回流',kind:'recycle',phase:'active'},
      {from:null,to:4,label:'好氧曝气',target:'鼓风机',kind:'air',phase:'active'}
    ],
    extras: [{symbol:'e53',tag:'GH-1201',label:'净化后储气柜',anchor:3,state:'储气',relation:'external-destination'}],
    note: '沼气不是鼓风空气；UASB循环返回同一反应器，二沉污泥回到好氧池；剩余污泥在详情标明去向。'
  },
  p13: {
    node_symbols: ['e08','e18','e18','e20','e16','e01','e32','e18'],
    node_tags: ['GS-1301','TK-1301','AX-1301','AE-1301','MBR-1301','P-1301','UV-1301','TK-1302'],
    node_states: ['运行','缓冲储水','缺氧反应','曝气','产水','运行','点亮','储水'],
    fault_node: 5,
    branches: [
      {from:null,to:4,label:'膜池曝气',target:'鼓风机BL-1301',kind:'air',phase:'active'},
      {from:7,to:4,label:'膜反洗供水',kind:'backwash',phase:'backwash'},
      {from:null,to:4,label:'CIP供液',target:'CIP-1301清洗箱',kind:'chemical',phase:'cip'},
      {from:4,to:null,label:'CIP回液',target:'CIP-1301清洗箱',kind:'chemical',phase:'cip'}
    ],
    extras: [{symbol:'e05',tag:'BL-1301',label:'膜擦洗鼓风机',anchor:4,state:'运行',relation:'external-source'},{symbol:'e60',tag:'BW-1301',label:'反洗装置',anchor:4,state:'待机',relation:'alternate-circuit'},{symbol:'e61',tag:'CIP-1301',label:'CIP清洗装置',anchor:4,state:'待机',relation:'alternate-circuit'}],
    note: '膜池产水、反洗和CIP为不同阶段；好氧池曝气、混合液回流与剩余污泥在详情展开，反洗排水不回入回用池。'
  },
  p14: {
    node_symbols: ['e08','e18','e03','e64','e64','e35','e32','e18'],
    node_tags: ['GS-1401','TK-1401','P-1401','AX-1401','MBBR-1401','ST-1401','UV-1401','TK-1402'],
    node_states: ['运行','缓冲储水','运行','缺氧生物膜','好氧生物膜','沉淀分离','点亮','储水'],
    fault_node: 2,
    node_variants: {3:'anoxic-carrier-tank',4:'aerobic-carrier-tank'},
    branches: [
      {from:null,to:4,label:'鼓风曝气',target:'鼓风机BL-1401',kind:'air',phase:'active'},
      {from:4,to:3,label:'混合液回流',kind:'recycle',phase:'active'},
      {from:5,to:null,label:'脱落膜及污泥',target:'污泥池',kind:'waste',phase:'active'}
    ],
    extras: [{symbol:'e05',tag:'BL-1401',label:'好氧鼓风机',anchor:4,state:'运行',relation:'external-source'}],
    note: 'MBBR为悬浮载体和拦截筛，不使用MBR膜片图标；缺氧载体池不画作正在鼓风曝气。'
  },
  p15: {
    node_symbols: ['e18','e18','e01','e06','e20','e18','e32','e18'],
    node_tags: ['IN-1501','TK-1501','P-1501','XV-1501','BAF-1501','CT-1501','UV-1501','TK-1502'],
    node_states: ['来水','缓冲储水','运行','布水投用','曝气过滤','集水','点亮','储水'],
    fault_node: 2,
    node_variants: {3:'water-distributor',4:'baf-filter-bed',5:'collection-channel'},
    branches: [
      {from:null,to:4,label:'滤池曝气',target:'鼓风机BL-1501',kind:'air',phase:'active'},
      {from:7,to:4,label:'滤池反洗',kind:'backwash',phase:'backwash'},
      {from:4,to:null,label:'反洗废水',target:'反洗池→前端处理',kind:'backwash',phase:'backwash'}
    ],
    extras: [{symbol:'e05',tag:'BL-1501',label:'生物滤池鼓风机',anchor:4,state:'运行',relation:'external-source'}],
    note: 'BAF节点须画出滤料床、布水和曝气，不能只画普通曝气空池；过滤与反洗按阶段区分。'
  },
  p16: {
    node_symbols: ['e18','e18','e19','e20','e21','e33','e09','e18'],
    node_tags: ['IN-1601','TK-1601','MX-1601','PN-1601','ANX-1601','ST-1601','F-1601','TK-1602'],
    node_states: ['预处理来水','缓冲储水','碱度调节','短程硝化','厌氧氨氧化','固液分离','后处理','集水'],
    fault_node: 3,
    node_variants: {4:'anammox-reactor'},
    branches: [
      {from:null,to:3,label:'短程硝化曝气',target:'鼓风单元',kind:'air',phase:'active'},
      {from:5,to:4,label:'生物量回流',kind:'recycle',phase:'active'},
      {from:5,to:null,label:'剩余生物量',target:'污泥处理',kind:'waste',phase:'active'},
      {from:null,to:2,label:'碱度补充',target:'碱度投加单元',kind:'chemical',phase:'active'}
    ],
    extras: [],
    note: '空气只接短程硝化节点，不接厌氧氨氧化节点；后者不赋予UASB产沼气语义。'
  },
  p17: {
    node_symbols: ['e18','e18','e19','e19','e19','e33','e09','e18'],
    node_tags: ['TK-1701','TK-1702','MX-1701','MX-1702','FL-1701','ST-1701','F-1701','TK-1703'],
    node_states: ['分类收集','缓冲储水','中和搅拌','混凝','絮凝','沉淀','过滤','集水待后续'],
    fault_node: 2,
    branches: [
      {from:null,to:2,label:'酸碱调节',target:'酸碱计量单元',kind:'chemical',phase:'active'},
      {from:null,to:3,label:'混凝剂投加',target:'混凝剂计量单元',kind:'chemical',phase:'active'},
      {from:null,to:4,label:'助凝剂投加',target:'助凝剂计量单元',kind:'chemical',phase:'active'},
      {from:5,to:null,label:'沉淀污泥',target:'污泥池及脱水',kind:'waste',phase:'active'}
    ],
    extras: [],
    note: '药剂分别接指定反应节点；酸碱两路仅表示可用调节来源，不表示二者同时投加。'
  },
  p18: {
    node_symbols: ['e18','e18','e18','e19','e19','e19','e34','e18'],
    node_tags: ['TK-1801','OS-1801','TK-1802','MX-1801','MX-1802','FL-1801','DAF-1801','TK-1803'],
    node_states: ['收集','隔油','缓冲储水','pH调节','混凝','絮凝','气浮刮渣','待后续处理'],
    fault_node: 6,
    node_variants: {1:'oil-separator'},
    branches: [
      {from:1,to:null,label:'浮油收集',target:'废油收集单元',kind:'waste',phase:'active'},
      {from:6,to:6,label:'溶气回流',target:'回流泵及溶气罐',kind:'recycle',phase:'active'},
      {from:null,to:6,label:'溶气供气',target:'空压机→溶气罐',kind:'air',phase:'active'},
      {from:6,to:null,label:'浮渣外排',target:'浮渣池及污泥处理',kind:'waste',phase:'active'}
    ],
    extras: [],
    note: '气浮回流取自气浮出水并经外部溶气回路返回释放器；药剂细支路在反应节点详情说明。'
  },
  p19: {
    node_symbols: ['e18','e18','e19','e19','e19','e33','e09','e18'],
    node_tags: ['TK-1901','TK-1902','MX-1901','RX-1901','MX-1902','ST-1901','F-1901','TK-1903'],
    node_states: ['含铬分类收集','缓冲储水','酸化搅拌','还原反应','沉淀反应','絮凝沉淀','过滤','待后续处理'],
    fault_node: 3,
    branches: [
      {from:null,to:2,label:'酸化投加',target:'酸计量单元',kind:'chemical',phase:'active'},
      {from:null,to:3,label:'还原剂投加',target:'还原剂计量单元',kind:'chemical',phase:'active'},
      {from:null,to:4,label:'pH调节',target:'碱计量单元',kind:'chemical',phase:'active'},
      {from:5,to:null,label:'含铬污泥',target:'专用污泥收集处置',kind:'waste',phase:'active'}
    ],
    extras: [],
    note: '还原与沉淀为独立节点，测点随对象区分；不由图中模拟pH或ORP推定反应终点。'
  },
  p20: {
    node_symbols: ['e18','e19','e19','e19','e19','e33','e09','e18'],
    node_tags: ['TK-2001','MX-2001','RX-2001','MX-2002','FL-2001','ST-2001','F-2001','TK-2002'],
    node_states: ['缓冲储水','酸化搅拌','氧化反应','中和搅拌','絮凝','沉淀','过滤','待后续处理'],
    fault_node: 2,
    branches: [
      {from:null,to:1,label:'酸化投加',target:'酸计量单元',kind:'chemical',phase:'active'},
      {from:null,to:2,label:'氧化及催化剂',target:'独立药剂计量单元',kind:'chemical',phase:'active'},
      {from:null,to:3,label:'中和投加',target:'碱计量单元',kind:'chemical',phase:'active'},
      {from:5,to:null,label:'反应污泥',target:'污泥处理',kind:'waste',phase:'active'}
    ],
    extras: [],
    note: '氧化剂、催化剂为分别计量来源，概览合并到同一反应对象；不提供投加配方或操作阈值。'
  },
  p21: {
    node_symbols: ['e18','e18','e19','e09','e09','e18','e18','e01'],
    node_tags: ['IN-2101','TK-2101','MX-2101','F-2101','AC-2101','CT-2101','TK-2102','P-2101'],
    node_states: ['二级出水来水','缓冲储水','混凝','过滤','活性炭过滤','接触消毒','储水','运行'],
    fault_node: 7,
    node_variants: {5:'disinfection-contact-tank'},
    branches: [
      {from:null,to:2,label:'混凝剂投加',target:'混凝计量单元',kind:'chemical',phase:'active'},
      {from:null,to:5,label:'消毒剂投加',target:'次氯酸钠计量单元',kind:'chemical',phase:'active'},
      {from:6,to:3,label:'清水反洗',kind:'backwash',phase:'backwash'},
      {from:3,to:null,label:'反洗废水',target:'废水池→前端处理',kind:'backwash',phase:'backwash'}
    ],
    extras: [{symbol:'e27',tag:'DP-2101',label:'消毒剂计量泵',anchor:5,state:'投加',relation:'external-source'}],
    note: '节点5为加氯接触池，与余氯测量一致；活性炭反洗和回用水池溢流在详情说明。'
  },
  p22: {
    node_symbols: ['e18','e18','e09','e13','e14','e32','e17','e01'],
    node_tags: ['IN-2201','TK-2201','F-2201','UF-2201','RO-2201','UV-2201','TK-2202','P-2201'],
    node_states: ['二级出水来水','缓冲储水','过滤','过滤','制水','点亮','储水','运行'],
    fault_node: 7,
    branches: [
      {from:4,to:null,label:'RO浓水',target:'浓水收集及后续处理',kind:'waste',phase:'active'},
      {from:6,to:3,label:'UF反洗供水',kind:'backwash',phase:'backwash'},
      {from:null,to:4,label:'RO清洗供液',target:'CIP-2201清洗装置',kind:'chemical',phase:'cip'},
      {from:4,to:null,label:'RO清洗回液',target:'CIP-2201清洗装置',kind:'chemical',phase:'cip'}
    ],
    extras: [{symbol:'e02',tag:'HP-2201',label:'RO高压泵',anchor:4,state:'运行',relation:'upstream-pump'},{symbol:'e60',tag:'BW-2201',label:'UF反洗装置',anchor:3,state:'待机',relation:'alternate-circuit'},{symbol:'e61',tag:'CIP-2201',label:'RO清洗装置',anchor:4,state:'待机',relation:'alternate-circuit'}],
    note: 'RO模块含上游高压泵；UF反洗排水及UF清洗在详情标明，不能回入回用水箱。'
  },
  p23: {
    node_symbols: ['e06','e18','e01','e41','e23','e41','e22','e06'],
    node_tags: ['XV-2301','TK-2301','P-2301','FT-2301','HX-2301','FT-2302','CT-2301','XV-2302'],
    node_states: ['补水调节','储水','运行','供水测量','换热','回水测量','运行','回池接入'],
    fault_node: 2,
    branches: [
      {from:7,to:1,label:'循环回池',kind:'recycle',phase:'active'},
      {from:1,to:1,label:'旁滤循环',target:'旁滤泵及PF-2301',kind:'recycle',phase:'active'},
      {from:null,to:3,label:'循环水加药',target:'循环水计量单元',kind:'chemical',phase:'active'},
      {from:5,to:null,label:'循环排污',target:'排污水收集',kind:'waste',phase:'active'}
    ],
    extras: [{symbol:'e12',tag:'PF-2301',label:'旁滤器',anchor:1,state:'过滤',relation:'side-stream'}],
    note: '节点7是返回节点1同一循环池的接口，不是第二个水池；旁滤独立取水并返回循环池。'
  },
  p24: {
    node_symbols: ['e18','e17','e01','e11','e09','e23','e28','e06'],
    node_tags: ['POOL-2401','TK-2401','P-2401','BS-2401','F-2401','HX-2401','MX-2401','XV-2401'],
    node_states: ['泳池回水','均衡储水','运行','拦截毛发','过滤','换热','消毒及调节','回池接入'],
    fault_node: 2,
    node_variants: {0:'swimming-pool',3:'basket-strainer'},
    branches: [
      {from:7,to:0,label:'返回泳池',kind:'recycle',phase:'active'},
      {from:null,to:1,label:'均衡补水',target:'补水单元',kind:'recycle',phase:'active'},
      {from:null,to:6,label:'消毒及pH投加',target:'独立消毒及pH计量单元',kind:'chemical',phase:'active'},
      {from:1,to:4,label:'砂滤反洗',kind:'backwash',phase:'backwash'}
    ],
    extras: [],
    note: '泳池回水为闭合循环；毛发聚集器用篮式滤器变体。砂滤反洗排水独立收集，不返回泳池。'
  },
  p25: {
    node_symbols: ['e18','e09','e13','e11','e02','e14','e28','e17'],
    node_tags: ['IN-2501','F-2501','UF-2501','F-2502','HP-2501','SWRO-2501','MX-2501','TK-2501'],
    node_states: ['海水来水','过滤','过滤','投用','运行','制水','后处理','储水'],
    fault_node: 4,
    branches: [
      {from:5,to:null,label:'浓水能量回收',target:'ER-2501→低压浓水排放',kind:'waste',phase:'active'},
      {from:null,to:5,label:'回收增压进水',target:'ER-2501高压海水出口',kind:'recycle',phase:'active'},
      {from:7,to:2,label:'UF反洗',kind:'backwash',phase:'backwash'},
      {from:null,to:5,label:'SWRO清洗',target:'CIP闭合供回液回路（详情）',kind:'chemical',phase:'cip'}
    ],
    extras: [{symbol:'e62',tag:'ER-2501',label:'能量回收器',anchor:5,state:'投用',relation:'pressure-recovery'},{symbol:'e61',tag:'CIP-2501',label:'SWRO清洗装置',anchor:5,state:'待机',relation:'alternate-circuit'}],
    note: '回收器高压海水合流于进膜总管，不接回原水池；回收器低压海水入口、清洗回液及UF排水在详情说明。'
  },
  p26: {
    node_symbols: ['e17','e09','e11','e58','e19','e32','e17','e01'],
    node_tags: ['TK-2601','F-2601','F-2602','EDR-2601','MX-2601','UV-2601','TK-2602','P-2601'],
    node_states: ['储水','过滤','投用','脱盐运行','pH调节','点亮','储水','运行'],
    fault_node: 3,
    branches: [
      {from:3,to:3,label:'浓水循环',target:'浓水箱及循环泵',kind:'recycle',phase:'active'},
      {from:3,to:3,label:'电极液循环',target:'独立电极液箱及回路',kind:'chemical',phase:'active'},
      {from:3,to:null,label:'浓水排放',target:'浓水处理',kind:'waste',phase:'active'},
      {from:null,to:4,label:'pH调节投加',target:'pH计量单元',kind:'chemical',phase:'active'}
    ],
    extras: [],
    note: '淡水主线、浓水循环和电极液为三个隔离回路；倒极为设备阶段，不等于把产水、浓水物理混接。'
  },
  p27: {
    node_symbols: ['e17','e09','e11','e02','e57','e28','e17','e01'],
    node_tags: ['TK-2701','F-2701','F-2702','HP-2701','NF-2701','MX-2701','TK-2702','P-2701'],
    node_states: ['储水','过滤','投用','运行','过滤','后处理','储水','运行'],
    fault_node: 3,
    branches: [
      {from:4,to:null,label:'NF浓水',target:'浓水收集',kind:'waste',phase:'active'},
      {from:null,to:4,label:'NF清洗供液',target:'CIP-2701清洗装置',kind:'chemical',phase:'cip'},
      {from:4,to:null,label:'NF清洗回液',target:'CIP-2701清洗装置',kind:'chemical',phase:'cip'},
      {from:6,to:1,label:'预处理反洗',kind:'backwash',phase:'backwash'}
    ],
    extras: [{symbol:'e61',tag:'CIP-2701',label:'NF清洗装置',anchor:4,state:'待机',relation:'alternate-circuit'}],
    note: '膜架明确标NF，选择性分离与硬度指标区别于RO；预处理反洗废水在详情标为独立收集。'
  },
  p28: {
    node_symbols: ['e18','e09','e24','e59','e23','e17','e28','e17'],
    node_tags: ['IN-2801','F-2801','DG-2801','MED-2801','CD-2801','TK-2801','MX-2801','TK-2802'],
    node_states: ['海水来水','预处理','预热脱气','多效蒸馏','二次蒸汽冷凝','淡水收集','后处理','储水'],
    fault_node: 3,
    node_variants: {2:'thermal-degasser',4:'surface-condenser'},
    branches: [
      {from:null,to:3,label:'首效加热蒸汽',target:'外部蒸汽系统',kind:'steam',phase:'active'},
      {from:3,to:3,label:'二次蒸汽逐效',target:'各效加热管束',kind:'steam',phase:'active'},
      {from:3,to:null,label:'加热凝结水',target:'蒸汽系统凝结水回收',kind:'recycle',phase:'active'},
      {from:3,to:null,label:'末效浓盐水',target:'浓盐水收集排放',kind:'waste',phase:'active'}
    ],
    extras: [],
    note: '主线冷凝器收集二次蒸汽淡水；外供加热蒸汽凝结水独立回收，不与淡水产物流混同。真空及不凝气在详情展开。'
  },
  p29: {
    node_symbols: ['e18','e18','e36','e25','e49','e50','e17','e51'],
    node_tags: ['IN-2901','TK-2901','TH-2901','MX-2901','DW-2901','DR-2901','BIN-2901','SC-2901'],
    node_states: ['进泥','污泥暂存','浓缩','调理搅拌','脱水','干化','干泥暂存','输送'],
    fault_node: 4,
    node_variants: {3:'sludge-conditioning-tank',6:'dry-silo'},
    branches: [
      {from:null,to:3,label:'调理药剂',target:'PAM制备及投加单元',kind:'chemical',phase:'active'},
      {from:2,to:null,label:'浓缩上清液',target:'前端水处理',kind:'waste',phase:'active'},
      {from:4,to:null,label:'脱水滤液',target:'前端水处理',kind:'waste',phase:'active'},
      {from:5,to:null,label:'干化尾气',target:'除臭及冷凝处理',kind:'air',phase:'active'}
    ],
    extras: [{symbol:'e26',tag:'PAM-2901',label:'PAM制备装置',anchor:3,state:'配药',relation:'external-source'}],
    note: '节点6为干泥料仓，不画液位水面；含固率与含水率独立标名，干化冷凝液去废水收集的支路在详情补充。'
  },
  p30: {
    node_symbols: ['e18','e36','e04','e23','e52','e18','e39','e51'],
    node_tags: ['TK-3001','TH-3001','P-3001','HX-3001','DG-3001','TK-3002','DW-3001','SC-3001'],
    node_states: ['进泥暂存','浓缩','运行','换热','消化运行','消化泥暂存','分离','输送'],
    fault_node: 2,
    branches: [
      {from:4,to:null,label:'沼气回收',target:'净化→GH-3001储气及后续利用',kind:'air',phase:'active'},
      {from:3,to:3,label:'热水换热循环',target:'热水供回水系统',kind:'recycle',phase:'active'},
      {from:4,to:4,label:'消化泥循环',target:'消化污泥循环泵',kind:'recycle',phase:'active'},
      {from:6,to:null,label:'脱水滤液',target:'前端水处理',kind:'waste',phase:'active'}
    ],
    extras: [{symbol:'e53',tag:'GH-3001',label:'净化后储气柜',anchor:4,state:'储气',relation:'external-destination'},{symbol:'e54',tag:'FL-3001',label:'沼气火炬',anchor:4,state:'待机',relation:'optional-destination'}],
    note: '换热器热水回路与污泥物料隔离；沼气净化储气后按实际项目去利用或火炬，待机火炬不画燃烧反馈。'
  },
  p31: {
    node_symbols: ['e17','e19','e11','e23','e40','e55','e56','e17'],
    node_tags: ['TK-3101','MX-3101','F-3101','HX-3101','MVR-3101','CR-3101','CF-3101','BIN-3101'],
    node_states: ['浓盐水储存','软化反应','过滤','预热','蒸发','结晶运行','分离','干盐暂存'],
    fault_node: 4,
    node_variants: {7:'dry-salt-silo'},
    branches: [
      {from:4,to:4,label:'二次蒸汽再压缩',target:'MVR内置蒸汽压缩机及加热侧',kind:'steam',phase:'active'},
      {from:4,to:null,label:'冷凝水回收',target:'回收水箱',kind:'recycle',phase:'active'},
      {from:6,to:5,label:'母液回流',target:'母液箱及循环泵',kind:'recycle',phase:'active'},
      {from:1,to:null,label:'预处理污泥',target:'污泥处理',kind:'waste',phase:'active'}
    ],
    extras: [{symbol:'e51',tag:'SC-3101',label:'盐输送机',anchor:7,state:'输送',relation:'downstream-conveyor'}],
    note: '蒸汽循环、冷凝产水、离心母液三路分开；节点7为干盐料仓，不画水面，不据此承诺整站零排放。'
  },
  p32: {
    node_symbols: ['e18','e18','e19','e19','e19','e33','e09','e18'],
    node_tags: ['TK-3201','TK-3202','RX-3201','MX-3201','FL-3201','ST-3201','F-3201','TK-3203'],
    node_states: ['含氟分类收集','缓冲储水','钙盐反应','pH及混凝调节','絮凝','沉淀','深度处理','待后续处理'],
    fault_node: 2,
    branches: [
      {from:null,to:2,label:'钙盐投加',target:'钙盐投加单元',kind:'chemical',phase:'active'},
      {from:null,to:3,label:'pH及混凝投加',target:'独立pH及混凝计量单元',kind:'chemical',phase:'active'},
      {from:5,to:null,label:'含氟污泥',target:'专用污泥收集及脱水',kind:'waste',phase:'active'},
      {from:6,to:null,label:'反洗再生废液',target:'独立废液收集',kind:'waste',phase:'optional'}
    ],
    extras: [],
    note: '沉淀除氟与精滤/吸附深度处理分开；深度处理实际介质与再生方式待工程核实，不以模拟氟浓度给出合格结论。'
  }
};
