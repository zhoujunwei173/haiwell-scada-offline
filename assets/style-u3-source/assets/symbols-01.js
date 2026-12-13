/* Water-treatment equipment glyphs e01–e32. SVG inner markup, viewBox 0 0 160 110. */
(() => {
  'use strict';
  const S = 'var(--equip-stroke,#7895a3)';
  const A = 'var(--accent,#37b7bd)';
  const W = 'var(--water,#47a9c0)';
  const I = 'var(--ink,#cbdce4)';
  const M = 'var(--muted,#8ca4ae)';
  const B = 'var(--panel,#203543)';
  const R = (x,y,w,h,fill,rx=0,extra='') => `<rect x="${x}" y="${y}" width="${w}" height="${h}" rx="${rx}" fill="${fill}" ${extra}/>`;
  const P = (d,fill='none',extra='') => `<path d="${d}" fill="${fill}" ${extra}/>`;
  const E = (x,y,rx,ry,fill,extra='') => `<ellipse cx="${x}" cy="${y}" rx="${rx}" ry="${ry}" fill="${fill}" ${extra}/>`;
  const C = (x,y,r,fill,extra='') => `<circle cx="${x}" cy="${y}" r="${r}" fill="${fill}" ${extra}/>`;
  const L = (x1,y1,x2,y2,extra='') => `<line x1="${x1}" y1="${y1}" x2="${x2}" y2="${y2}" ${extra}/>`;
  const pipe = (d) => P(d,'none',`stroke="${S}" stroke-width="7" stroke-linecap="square"`)+P(d,'none','stroke="var(--steel-b,#738f9d)" stroke-width="4" stroke-linecap="square"');
  const ribs = (x,y,n,step,h) => Array.from({length:n},(_,j)=>L(x+j*step,y,x+j*step,y+h,'opacity=".56"')).join('');
  const gauge = (x,y,active) => C(x,y,7,B)+P(`M${x} ${y+3}v-3l${active?3:0} -3`,'none',`stroke="${active?A:M}" stroke-width="1.5"`);
  const dots = (positions,fill=A) => positions.map(([x,y,r=2])=>C(x,y,r,fill,'stroke="none"')).join('');
  const motor = (x,y,w,h,g,active) => R(x,y,w,h,g,4)+ribs(x+7,y+5,Math.max(2,Math.floor((w-10)/6)),6,h-10)+R(x+w-4,y+4,8,h-8,B,2)+C(x+w/2,y+h/2,3,active?A:M,'stroke="none"');
  const feet = (x1,x2,y) => P(`M${x1} ${y}v7h-5M${x2} ${y}v7h5`);
  const valve = (x,y,active) => P(`M${x-7} ${y-5}l14 10v-10l-14 10Z`,active?A:B)+L(x,y-5,x,y-13)+R(x-6,y-18,12,5,B,1);
  function draw(key,o,body) {
    o=o||{};
    const uid=String(o.uid||key).replace(/[^a-zA-Z0-9_-]/g,'_');
    const id=`hmi-eq-${key}-${uid}`;
    const d={id,g:`url(#${id}-metal)`,v:`url(#${id}-vertical)`,w:`url(#${id}-water)`,active:o.active!==false,level:Math.max(0,Math.min(100,Number.isFinite(Number(o.level))?Number(o.level):60))};
    const defs=`<defs><linearGradient id="${id}-metal" x1="0" x2="1"><stop stop-color="var(--steel-a,#3a596b)"/><stop offset=".42" stop-color="var(--steel-b,#96aeb8)"/><stop offset="1" stop-color="var(--steel-c,#4d7080)"/></linearGradient><linearGradient id="${id}-vertical" x1="0" x2="0" y1="0" y2="1"><stop stop-color="var(--steel-b,#96aeb8)"/><stop offset="1" stop-color="var(--steel-a,#3a596b)"/></linearGradient><linearGradient id="${id}-water" x1="0" x2="0" y1="0" y2="1"><stop stop-color="${W}" stop-opacity=".55"/><stop offset="1" stop-color="${W}" stop-opacity=".9"/></linearGradient></defs>`;
    return defs+`<g stroke="${S}" stroke-width="1.6" stroke-linecap="round" stroke-linejoin="round">`+E(80,103,54,3,I,'opacity=".07" stroke="none"')+body(d)+'</g>';
  }
  const drawers={
    // Centrifugal pump: separate volute, motor, coupling and foundation.
    e01:o=>draw('e01',o,d=>pipe('M8 69h25M58 42V29h21M121 69h31')+R(26,92,110,6,d.v,2)+motor(78,51,48,34,d.g,d.active)+R(66,65,13,10,B,1)+C(51,68,25,d.g)+C(51,68,15,B)+P('M43 57h12l9 11-8 10H43l-5-10Z',d.active?A:M)+feet(35,116,85)+R(15,63,7,12,d.v,1)+R(144,63,7,12,d.v,1)),
    // Vertical multistage pump: tall stage stack and top-mounted motor.
    e02:o=>draw('e02',o,d=>pipe('M10 87h43M106 87h44')+R(50,92,59,7,d.v,2)+R(61,47,37,41,d.g,5)+[53,61,69,77,85].map(y=>L(62,y,97,y)).join('')+R(58,37,43,12,d.v,2)+motor(60,9,40,29,d.g,d.active)+L(56,44,56,91)+L(104,44,104,91)+R(43,82,18,10,d.g,2)+R(98,82,18,10,d.g,2)+R(17,81,7,12,d.v,1)+R(137,81,7,12,d.v,1)),
    // Submersible sewage pump: immersed wet well, cable and discharge elbow.
    e03:o=>draw('e03',o,d=>P('M22 31v66h116V31','none','stroke-width="2"')+R(24,54,112,41,d.w,0,'stroke="none"')+P('M25 54q14-5 28 0t28 0t28 0t26 0','none',`stroke="${W}"`)+R(56,36,43,46,d.g,9)+P('M63 36V25h29v11')+P('M81 25V10h43')+R(50,75,56,12,d.v,3)+P('M59 87v7m38-7v7M52 87h52')+pipe('M103 69h17V28h28')+R(63,44,29,4,B,1)+C(77,62,7,d.active?A:M)+L(61,91,95,91)),
    // Progressing-cavity sludge pump: elongated stator and offset hopper.
    e04:o=>draw('e04',o,d=>R(12,91,138,6,d.v,2)+motor(16,53,38,29,d.g,d.active)+R(54,63,15,10,B,1)+R(68,53,62,28,d.g,6)+P('M73 63q6-12 12 0t12 0t12 0t12 0','none',`stroke="${A}" stroke-width="2"`)+P('M83 53V35l-9-15h43l-10 15v18Z',d.v)+L(80,30,111,30)+pipe('M130 67h22')+R(139,60,7,14,d.v,1)+feet(27,117,83)),
    // Blower: twin-lobe body, intake silencer and independent drive motor.
    e05:o=>draw('e05',o,d=>R(12,93,137,6,d.v,2)+motor(91,58,45,30,d.g,d.active)+R(77,69,15,10,B,1)+P('M27 83V51q0-13 15-13h20q16 0 16 13v32Z',d.g)+C(43,62,13,B)+C(61,62,13,B)+P('M36 54q15 7 0 16m31-16q-15 7 0 16','none',`stroke="${d.active?A:M}" stroke-width="3"`)+R(37,10,24,26,d.g,5)+L(40,16,58,16)+L(40,23,58,23)+pipe('M61 36h24V22h39')+R(113,13,29,18,d.v,5)+feet(33,126,86)),
    // Motorized butterfly valve: disc body with electric actuator.
    e06:o=>draw('e06',o,d=>pipe('M9 72h43M108 72h43')+R(43,56,9,32,d.v,1)+R(108,56,9,32,d.v,1)+E(80,72,28,25,d.g)+E(80,72,12,22,d.active?A:B,'opacity=".8"')+L(80,49,80,31,'stroke-width="4"')+R(57,12,47,22,d.g,3)+R(63,17,20,11,B,2)+L(66,22,79,22,`stroke="${d.active?A:M}" stroke-width="2"`)+R(88,17,10,11,d.v,1)+dots([[60,54],[100,54],[60,90],[100,90]],M)),
    // Modulating globe valve: diaphragm head, exposed stem and globe body.
    e07:o=>draw('e07',o,d=>pipe('M8 80h40M112 80h40')+R(40,68,8,24,d.v,1)+R(112,68,8,24,d.v,1)+P('M48 70h17q15-20 30 0h17v21H95q-15 14-30 0H48Z',d.g)+L(80,68,80,33,'stroke-width="4"')+P('M60 65V39h40v26')+P('M53 29q2-18 27-18t27 18Z',d.g)+R(53,29,54,9,d.v,2)+L(80,38,80,52,`stroke="${d.active?A:M}" stroke-width="3"`)+R(100,44,10,18,B,2)+L(103,49,107,49)+L(103,55,107,55)),
    // Inclined mechanical screen with rake and debris chute.
    e08:o=>draw('e08',o,d=>P('M13 78v20h133V78',B)+R(15,84,128,12,d.w,0,'stroke="none"')+P('M42 93 94 16h22L64 93Z',d.g)+[0,1,2,3,4].map(j=>L(46+j*4,91,98+j*4,20,'opacity=".65"')).join('')+P('M38 91 91 12h29L67 96','none',`stroke="${d.active?A:S}" stroke-width="2.5"`)+[0,1,2].map(j=>L(53+j*13,70-j*18,69+j*13,70-j*18)).join('')+R(94,9,28,15,d.v,3)+C(117,17,3,B)+P('M116 29h22l9 24h-17Z',d.v)+P('M127 65h26v31h-26Z',B)+P('M134 55l6 9',M)+L(23,99,142,99)),

    // Pressure-media filter: shaped vessel and visible layered media.
    e09:o=>draw('e09',o,d=>pipe('M9 57h35M115 57h36')+R(45,18,69,72,d.g,24)+E(80,23,29,8,d.v)+P('M49 47h61v19H49Z',M,'opacity=".42"')+P('M49 66h61v15H49Z',A,'opacity=".4"')+[53,61,70,79,88,98,106].map((x,j)=>C(x,55+(j%2)*5,1.4,B,'stroke="none"')).join('')+L(50,45,109,45)+L(51,81,108,81)+feet(57,103,90)+gauge(80,11,d.active)+pipe('M111 78h24v14')+valve(135,83,d.active)),
    // Ion-exchange column with resin bed and brine regeneration branch.
    e10:o=>draw('e10',o,d=>pipe('M8 57h36M99 57h24')+R(44,16,55,76,d.g,21)+E(71.5,22,23,7,d.v)+R(48,46,47,37,A,5,'opacity=".35" stroke="none"')+L(72,28,72,82,'stroke-width="3"')+[53,63,73,83,91].map((x,j)=>C(x,61+(j%2)*7,1.8,M)).join('')+feet(54,89,92)+P('M110 59h32v35h-32Z',d.v)+E(126,59,16,5,d.g)+R(114,72,24,17,W,0,'opacity=".4" stroke="none"')+P('M116 58V39H88','none',`stroke="${A}" stroke-width="2"`)+valve(103,39,d.active)+gauge(72,10,d.active)),
    // Cartridge guard filter: narrow housing and removable filter bundle.
    e11:o=>draw('e11',o,d=>pipe('M9 55h39M112 55h39')+R(48,24,64,66,d.g,10)+R(43,18,74,12,d.v,4)+R(64,10,32,8,B,3)+R(55,34,50,47,B,5)+[61,72,83,94].map(x=>R(x,39,6,37,d.v,2)).join('')+P('M59 86h42M60 91v8m40-8v8')+gauge(122,27,d.active)+L(113,30,119,30)+L(50,100,110,100)),
    // Automatic backwash filter: horizontal cylinder and bottom purge branch.
    e12:o=>draw('e12',o,d=>pipe('M8 58h25M126 58h26')+R(33,34,93,48,d.g,16)+R(39,40,80,35,B,9)+[49,61,73,85,97,109].map(x=>L(x,43,x,72,'opacity=".8"')).join('')+P('M43 58h72','none',`stroke="${d.active?A:M}" stroke-width="3"`)+R(114,50,18,16,d.v,3)+motor(71,8,30,20,d.g,d.active)+L(86,28,86,45,'stroke-width="3"')+pipe('M72 83v16h37')+valve(91,99,d.active)+R(22,43,7,30,d.v,1)+R(132,43,7,30,d.v,1)),
    // UF skid: vertical fiber modules, headers and separate backwash interface.
    e13:o=>draw('e13',o,d=>P('M25 98V12h111v86M21 99h122','none','stroke-width="3"')+pipe('M12 90h132M12 19h132')+[37,62,87,112].map(x=>R(x,25,15,57,d.g,6)+L(x+5,32,x+5,75,'opacity=".45"')+L(x+10,32,x+10,75,'opacity=".45"')+R(x+3,20,9,7,d.v,1)+R(x+3,81,9,8,d.v,1)).join('')+P('M135 50h16M135 19v71','none',`stroke="${A}" stroke-width="3"`)+valve(144,50,d.active)),
    // RO rack: horizontal pressure vessels, end caps and permeate manifold.
    e14:o=>draw('e14',o,d=>P('M20 100V13h120v87M17 100h127','none','stroke-width="3"')+[27,51,75].map(y=>R(30,y,99,17,d.g,8)+R(25,y+3,8,11,B,2)+R(126,y+3,8,11,B,2)+L(42,y+1,42,y+16)+L(117,y+1,117,y+16)).join('')+pipe('M10 35h15M25 35v49M134 35h16M134 35v49')+P('M91 44v7m0 17v7M91 92v8h61','none',`stroke="${A}" stroke-width="2.5"`)+gauge(15,17,d.active)+L(15,24,15,33)),
    // EDI stack: multiple membrane plates and separate electrical terminals.
    e15:o=>draw('e15',o,d=>P('M31 95V32l19-13h69v63l-17 13Z',d.g)+P('M31 32h71v63M102 32l17-13')+Array.from({length:10},(_,j)=>L(37+j*6,33,37+j*6,92,'opacity=".65"')).join('')+R(25,34,8,54,d.v,2)+R(101,32,8,61,d.v,2)+P('M44 19V8h17m44 11V8H88','none','stroke-width="2"')+C(63,8,3,d.active?A:M)+C(85,8,3,M)+pipe('M10 51h15M110 51h40M10 78h15M110 78h40')+dots([[113,25],[108,88]],M)),
    // Submerged MBR cassette: membrane sheets inside a wet tank with aeration.
    e16:o=>draw('e16',o,d=>P('M18 29v68h125V29',B)+R(20,42,121,53,d.w,0,'stroke="none"')+P('M38 86V31h82v55Z',d.g)+Array.from({length:10},(_,j)=>R(44+j*7,37,3,44,B,1)).join('')+pipe('M49 30h61v-17h37')+P('M27 91h104M30 91v-20','none',`stroke="${A}" stroke-width="2.8"`)+dots([[47,89,1.7],[62,89,1.7],[78,89,1.7],[94,89,1.7],[111,89,1.7]],A)+(d.active?dots([[48,73,2],[61,63,1.5],[80,71,2],[95,56,1.5],[109,70,2]],W):'')),

    // Atmospheric tank with real level-controlled water and an external gauge.
    e17:o=>draw('e17',o,d=>{
      const y=91-d.level*.64;
      return `<defs><clipPath id="${d.id}-tankclip">${R(42,26,76,66,'white',12)}</clipPath></defs>`+pipe('M10 72h31M118 83h32')+R(42,26,76,66,d.g,12)+`<g clip-path="url(#${d.id}-tankclip)" stroke="none">${R(43,y,74,93-y,d.w)}${E(80,y,36,4,W,'opacity=".55"')}</g>`+E(80,27,38,10,d.v)+P('M63 21v-9h34v9M80 12V6h12')+E(80,91,37,5,'none')+R(105,39,6,43,B,2)+R(106,81-d.level*.39,4,d.level*.39,W,1,'stroke="none"')+feet(53,107,94);
    }),
    // Open equalization basin with level-bound face and concrete rim.
    e18:o=>draw('e18',o,d=>{
      const h=d.level*.48;
      return P('M19 32 44 18h103v66l-25 15H19Z',d.g)+P('M19 32h103l25-14M122 32v67')+R(24,40,92,54,B,0)+R(25,93-h,90,h,d.w,0,'stroke="none"')+L(26,93-h,114,93-h,`stroke="${W}"`)+pipe('M7 53h17M148 70h7')+P('M135 32v52m-6-46h12m-12 12h12m-12 12h12m-12 12h12')+L(26,27,120,27)+R(32,46,5,41,B,1)+R(33,86-d.level*.37,3,d.level*.37,A,0,'stroke="none"');
    }),
    // Top-entry mechanical agitator with identifiable submerged impellers.
    e19:o=>draw('e19',o,d=>R(39,29,83,7,d.v,1)+motor(62,8,38,22,d.g,d.active)+L(81,36,81,91,'stroke-width="4"')+P('M36 48v48h90V48','none','opacity=".65"')+R(38,61,86,33,d.w,0,'stroke="none" opacity=".65"')+P('M81 68q-23-16-30-3 14 14 30 3M81 68q23 16 30 3-14-14-30-3Z',d.active?A:M)+P('M81 87q-16-11-21-2 9 9 21 2M81 87q16 11 21 2-9-9-21-2Z',d.g)+L(32,99,129,99)),
    // Aeration basin: air grid and individually expressed bubbles.
    e20:o=>draw('e20',o,d=>P('M16 31v66h131V31',d.g)+R(20,45,123,48,d.w,0,'stroke="none"')+P('M20 45q15-5 30 0t30 0t30 0t33 0','none',`stroke="${W}"`)+P('M32 84h98M32 84V59M130 84V19h21','none',`stroke="${A}" stroke-width="3"`)+[43,64,86,108].map(x=>R(x-8,81,16,5,d.v,2)).join('')+(d.active?dots([[39,73,2],[47,64,1.5],[61,70,2],[69,54,1.8],[84,64,2],[90,74,1.5],[107,59,2],[115,72,1.5]],W):'')+P('M15 29h134')+L(17,100,148,100)),
    // UASB/IC-style reactor tower with explicit three-phase and gas region.
    e21:o=>draw('e21',o,d=>P('M51 25q29-24 58 0v67H51Z',d.g)+E(80,92,29,6,d.v)+R(55,55,50,30,M,0,'opacity=".25" stroke="none"')+P('M55 37h50M55 52h50M60 48l10-13 10 13 10-13 10 13',B)+P('M80 14V5h49','none',`stroke="${A}" stroke-width="3"`)+pipe('M10 83h41M109 39h43')+P('M53 82h51M64 82v-9m16 9v-9m16 9v-9')+L(44,27,44,98)+[36,48,60,72,84,96].map(y=>L(40,y,48,y)).join('')+feet(61,99,98)),
    // Cooling tower with fan deck, fill packs, louvres and collection basin.
    e22:o=>draw('e22',o,d=>P('M46 18h68l9 70H37Z',d.g)+E(80,16,24,8,B)+C(80,16,4,d.active?A:M)+P('M80 16q-16-10-19-1 7 6 19 1M80 16q16 10 19 1-7-6-19-1M80 16q6-12 11-8-1 8-11 8Z',d.active?A:M,'stroke-width="1"')+R(47,41,66,32,B,1)+[47,55,63,71].map(y=>L(48,y,112,y)).join('')+R(32,87,96,11,d.v,2)+R(38,91,84,4,W,0,'stroke="none"')+pipe('M10 38h28v-8h17M128 92h23')+P('M54 31h52m-45 1v6m13-6v6m13-6v6m13-6v6')+feet(44,116,98)),
    // Plate heat exchanger with tie rods and four independent process ports.
    e23:o=>draw('e23',o,d=>P('M48 15h50l27 16v64H48Z',d.g)+R(36,17,14,78,d.v,3)+R(98,15,15,78,d.v,3)+Array.from({length:10},(_,j)=>L(52+j*4,21,52+j*4,90,'opacity=".6"')).join('')+L(30,26,126,26,'stroke-width="3"')+L(30,85,126,85,'stroke-width="3"')+pipe('M8 39h28M8 74h28M113 39h39M113 74h39')+[39,74].map(y=>R(18,y-7,6,14,B,1)+R(136,y-7,6,14,B,1)).join('')+feet(42,108,96)+P('M120 45v23','none',`stroke="${W}" stroke-width="2"`)),
    // Deaerator: horizontal storage tank plus vertical tower, steam and vent.
    e24:o=>draw('e24',o,d=>R(25,58,111,33,d.g,16)+E(29,74,5,13,d.v)+R(66,16,29,43,d.g,9)+E(80.5,19,14,5,d.v)+[30,39,48].map(y=>L(70,y,91,y)).join('')+P('M81 14V5h22')+pipe('M10 75h14M137 75h15M97 34h34')+P('M97 47h40v37h15','none',`stroke="${A}" stroke-width="2.5"`)+valve(122,47,d.active)+gauge(48,52,d.active)+L(48,59,48,58)+feet(44,117,92)),

    // Chemical mixing vessel: agitator, level tube and drain connection.
    e25:o=>draw('e25',o,d=>P('M45 29h71v52l-14 14H59L45 81Z',d.g)+E(80.5,29,35.5,8,d.v)+motor(65,8,31,17,d.g,d.active)+L(81,26,81,77,'stroke-width="3"')+P('M81 67q-18-13-22-3 9 10 22 3M81 67q18 13 22 3-9-10-22-3Z',d.active?A:M)+R(48,53,65,27,d.w,0,'stroke="none" opacity=".46"')+R(104,40,6,37,B,2)+R(105,76-d.level*.33,4,d.level*.33,W,1,'stroke="none"')+pipe('M116 81h31')+feet(55,108,96)+P('M55 22V13H39')),
    // Powder make-down system: hopper, screw feeder and three mixing bays.
    e26:o=>draw('e26',o,d=>R(15,59,129,36,d.g,3)+L(57,60,57,94)+L(100,60,100,94)+R(18,75,122,16,d.w,1,'stroke="none" opacity=".7"')+P('M24 10h37v17L50 44H35L24 27Z',d.v)+R(33,44,39,9,B,3)+P('M37 48h30','none',`stroke="${d.active?A:M}" stroke-width="2"`)+motor(78,35,20,16,d.g,d.active)+motor(119,35,20,16,d.g,d.active)+P('M88 51v36m41-36v36M80 82h16m25 0h16')+P('M72 49v14h-8')+pipe('M145 82h9')+feet(27,132,96)),
    // Diaphragm metering pump: motor, drive housing, wet head and fine tubing.
    e27:o=>draw('e27',o,d=>R(24,94,112,6,d.v,2)+motor(28,49,45,33,d.g,d.active)+R(74,56,27,27,d.v,5)+C(111,69,17,d.g)+C(111,69,9,B)+C(111,69,3,d.active?A:M,'stroke="none"')+P('M111 52V28h22M111 86v14h-10','none',`stroke="${A}" stroke-width="3"`)+R(105,37,12,8,d.v,1)+R(105,91,12,6,d.v,1)+P('M24 56V26h26v16','none',`stroke="${M}" stroke-width="2"`)+R(18,17,32,14,B,3)+L(23,24,44,24,`stroke="${A}"`)+feet(40,89,84)),
    // Passive static mixer: exposed helical elements; deliberately no motor.
    e28:o=>draw('e28',o,d=>pipe('M8 60h23M130 60h22')+R(31,35,99,49,d.g,4)+R(25,30,7,59,d.v,1)+R(129,30,7,59,d.v,1)+R(36,40,89,39,B,2)+P('M39 43q17 2 20 17T79 77M59 43q17 2 20 17T99 77M79 43q17 2 20 17t20 17',d.active?A:M,'opacity=".55"')+P('M39 77q17-2 20-17T79 43M59 77q17-2 20-17T99 43M79 77q17-2 20-17t20-17','none',`stroke="${I}" stroke-width="1.2" opacity=".8"`)+[36,83].map(y=>dots([[28.5,y],[132.5,y]],M)).join('')),
    // Sodium hypochlorite generation assembly: electrolyzer and DC supply.
    e29:o=>draw('e29',o,d=>R(13,22,45,73,d.g,4)+R(20,30,31,17,B,2)+L(24,38,47,38,`stroke="${d.active?A:M}" stroke-width="2"`)+R(20,57,31,31,B,2)+ribs(25,63,4,7,19)+R(75,39,63,32,d.g,10)+R(83,45,47,19,B,5)+[89,98,107,116,125].map(x=>L(x,47,x,62,`stroke="${A}" opacity=".7"`)).join('')+P('M58 57h11V27h36v11M58 73h9v8h36V71','none',`stroke="${A}" stroke-width="2"`)+pipe('M137 55h15M76 55H64')+P('M113 39V14h31')+R(72,84,71,11,d.v,2)+feet(24,130,96)),
    // Chlorine-dioxide generation assembly: reaction column and two feed lines.
    e30:o=>draw('e30',o,d=>R(16,92,131,7,d.v,2)+R(20,49,22,41,d.g,4)+R(51,49,22,41,d.g,4)+R(23,55,16,24,d.w,2)+R(54,55,16,24,A,2,'opacity=".3"')+R(96,20,31,69,d.g,10)+R(103,31,17,43,B,4)+P('M111 31v43','none',`stroke="${d.active?A:M}" stroke-width="3"`)+P('M31 49V31h65M62 49V42h34','none',`stroke="${A}" stroke-width="2"`)+C(49,31,5,d.v)+C(80,42,5,d.v)+pipe('M127 58h24')+P('M112 19V8h30')+gauge(137,36,d.active)),
    // Ozone generation/contact assembly with distinct cabinet and contactor.
    e31:o=>draw('e31',o,d=>R(14,25,52,69,d.g,4)+R(21,33,38,17,B,2)+dots([[28,41,2],[36,41,2],[44,41,2]],d.active?A:M)+[59,66,73,80,87].map(y=>L(23,y,57,y,'opacity=".65"')).join('')+R(102,16,34,79,d.g,14)+R(107,39,24,47,d.w,4,'stroke="none" opacity=".6"')+P('M66 72h22v12h15','none',`stroke="${A}" stroke-width="2.5"`)+P('M104 82h30')+(d.active?dots([[111,72,2],[121,60,1.5],[116,47,2],[126,80,1.5]],W):'')+pipe('M136 65h16')+P('M119 16V7h27')+feet(25,128,96)),
    // UV reactor with actual lamp sleeves and an independent power enclosure.
    e32:o=>draw('e32',o,d=>pipe('M7 67h24M129 67h24')+R(31,43,98,48,d.g,17)+R(26,48,8,38,d.v,2)+R(126,48,8,38,d.v,2)+R(40,51,79,31,B,8)+[57,66,75].map(y=>L(46,y,113,y,`stroke="${d.active?A:M}" stroke-width="3"`)+C(46,y,2.5,d.v)+C(113,y,2.5,d.v)).join('')+R(59,10,47,22,d.g,3)+R(65,15,22,11,B,2)+C(96,20,3,d.active?A:M,'stroke="none"')+P('M69 32v10m17-10v10m14-10v10','none',`stroke="${M}"`)+feet(46,113,92))
  };
  window.HmiSymbolDrawers=window.HmiSymbolDrawers||{};
  Object.assign(window.HmiSymbolDrawers,drawers);
})();
