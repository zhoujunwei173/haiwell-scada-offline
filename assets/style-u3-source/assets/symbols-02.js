(function () {
  'use strict';

  // Native SVG parts only. Equipment names, values and state captions belong to
  // the surrounding HMI. Every returned symbol uses a 160 × 110 design space.
  function level(o) {
    var n = Number(o && o.level);
    if (!Number.isFinite(n)) return 0.64;
    if (n > 1) n /= 100;
    return Math.max(0, Math.min(1, n));
  }
  function uid(o) { return String(o && o.uid || 'hmi-symbol').replace(/[^a-zA-Z0-9_-]/g, '_'); }
  function scene(o, content) {
    var u = uid(o);
    return ('<defs>' +
      '<linearGradient id="' + u + '-metal" x1="0" x2="1"><stop stop-color="var(--steel-c)"/><stop offset=".28" stop-color="var(--steel-a)"/><stop offset=".52" stop-color="var(--steel-b)"/><stop offset="1" stop-color="var(--steel-c)"/></linearGradient>' +
      '<linearGradient id="' + u + '-flat" x1="0" y1="0" x2="0" y2="1"><stop stop-color="var(--steel-a)"/><stop offset="1" stop-color="var(--steel-c)"/></linearGradient>' +
      '<linearGradient id="' + u + '-liquid" x1="0" y1="0" x2="0" y2="1"><stop stop-color="var(--water)" stop-opacity=".72"/><stop offset="1" stop-color="var(--water)" stop-opacity=".28"/></linearGradient>' +
      '</defs><g stroke="var(--equip-stroke)" stroke-width="1.6" stroke-linecap="round" stroke-linejoin="round">' + content + '</g>')
      .replaceAll('@uid@', u).replaceAll('@metal@', 'url(#' + u + '-metal)').replaceAll('@flat@', 'url(#' + u + '-flat)').replaceAll('@liquid@', 'url(#' + u + '-liquid)');
  }
  function pipe(d, color, width) {
    return '<path d="' + d + '" fill="none" stroke="var(--equip-stroke)" stroke-width="' + (width || 5) + '"/><path d="' + d + '" fill="none" stroke="' + (color || 'var(--water)') + '" stroke-width="' + ((width || 5) - 2.4) + '"/>';
  }
  function arrow(x, y, direction, color) {
    var rotations = {right:0, down:90, left:180, up:270};
    return '<path d="M-4-3 2 0-4 3" transform="translate(' + x + ' ' + y + ') rotate(' + (rotations[direction] || 0) + ')" fill="none" stroke="' + (color || 'var(--accent)') + '" stroke-width="1.8"/>';
  }
  function motor(x, y, w, h, o) {
    var ribs = '';
    for (var i=1; i<5; i++) ribs += '<path d="M' + (x+w*i/6) + ' ' + (y+3) + 'v' + (h-6) + '" opacity=".6"/>';
    return '<rect x="' + x + '" y="' + y + '" width="' + w + '" height="' + h + '" rx="3" fill="@flat@"/>' + ribs + '<circle cx="' + (x+w-4) + '" cy="' + (y+4) + '" r="1.7" stroke="none" fill="' + (o && o.active ? 'var(--accent)' : 'var(--muted)') + '"/>';
  }
  function pump(x, y, r, o) {
    return '<circle cx="' + x + '" cy="' + y + '" r="' + r + '" fill="@flat@"/><circle cx="' + x + '" cy="' + y + '" r="' + (r*.58) + '" fill="var(--panel)"/><path d="M' + (x-r*.35) + ' ' + (y-r*.35) + 'h' + (r*.56) + 'l' + (r*.19) + ' ' + (r*.35) + '-' + (r*.35) + ' ' + (r*.35) + 'h-' + (r*.4) + 'Z" fill="' + (o && o.active ? 'var(--accent)' : 'var(--steel-a)') + '" stroke="none"/>';
  }
  function base(x, y, w) { return '<path d="M' + x + ' ' + y + 'h' + w + 'v5H' + x + 'Z" fill="@flat@"/>'; }
  function tank(o, x, y, w, h) {
    var sy = y+h*(1-level(o));
    var id = '@uid@-tank-' + x + '-' + y;
    return '<defs><clipPath id="' + id + '"><path d="M' + x + ' ' + (y+6) + 'q' + w/2 + '-12 ' + w + ' 0v' + (h-12) + 'q-' + w/2 + ' 12-' + w + ' 0Z"/></clipPath></defs>' +
      '<path d="M' + x + ' ' + (y+6) + 'q' + w/2 + '-12 ' + w + ' 0v' + (h-12) + 'q-' + w/2 + ' 12-' + w + ' 0Z" fill="@metal@"/>' +
      '<rect data-role="liquid" x="' + x + '" y="' + sy.toFixed(2) + '" width="' + w + '" height="' + (y+h-sy).toFixed(2) + '" clip-path="url(#' + id + ')" fill="@liquid@" stroke="none"/>' +
      '<ellipse cx="' + (x+w/2) + '" cy="' + (y+6) + '" rx="' + w/2 + '" ry="6" fill="@flat@"/><path d="M' + (x+8) + ' ' + (y+h-2) + 'v7M' + (x+w-8) + ' ' + (y+h-2) + 'v7"/>';
  }
  function dial(cx, cy, r, value) {
    var marks='';
    for (var a=-140; a<=140; a+=35) {
      var q=a*Math.PI/180, x1=cx+Math.sin(q)*r*.76, y1=cy-Math.cos(q)*r*.76, x2=cx+Math.sin(q)*r*.9, y2=cy-Math.cos(q)*r*.9;
      marks += '<path d="M'+x1.toFixed(2)+' '+y1.toFixed(2)+' '+x2.toFixed(2)+' '+y2.toFixed(2)+'"/>';
    }
    return '<circle cx="'+cx+'" cy="'+cy+'" r="'+r+'" fill="@metal@"/><circle cx="'+cx+'" cy="'+cy+'" r="'+(r-3)+'" fill="var(--panel)"/>'+marks+'<g data-role="needle" transform="rotate('+(-140+280*value).toFixed(2)+' '+cx+' '+cy+')"><path d="M'+cx+' '+(cy+4)+'V'+(cy-r*.65)+'" stroke="var(--accent)" stroke-width="2.2"/></g><circle cx="'+cx+'" cy="'+cy+'" r="2.5" fill="var(--equip-stroke)"/>';
  }
  function transmitter(x,y,w,h) {
    return '<rect x="'+x+'" y="'+y+'" width="'+w+'" height="'+h+'" rx="4" fill="@flat@"/><rect x="'+(x+5)+'" y="'+(y+5)+'" width="'+(w-10)+'" height="'+(h-13)+'" rx="1.5" fill="var(--panel)"/><path d="M'+(x+6)+' '+(y+h-4)+'h'+(w-12)+'" stroke="var(--muted)"/><circle cx="'+(x+w-7)+'" cy="'+(y+h-4)+'" r="1" fill="var(--accent)" stroke="none"/>';
  }

  var drawers = {
    // Lamella clarifier: inclined plate pack above a separate sludge hopper.
    e33: function(o) {
      var plates='';for(var x=28;x<115;x+=12)plates+='<path d="M'+x+' 68l20-34" stroke="var(--steel-a)" stroke-width="4"/><path d="M'+(x+2)+' 67l20-34" stroke-width="1"/>';
      return scene(o, pipe('M4 46h14M142 43h14')+'<path d="M18 27h124v47l-47 25H65L18 74Z" fill="@flat@"/><path d="M22 33h116v40H22Z" fill="@liquid@" stroke="none"/>'+plates+'<path d="M18 74h124M22 31h116M66 99v7M94 99v7"/><path d="M78 100v7h14" fill="none" stroke="var(--accent)" stroke-width="3"/><path d="M26 78l44 17h22l42-17" fill="var(--steel-c)" opacity=".45"/>'+arrow(8,46,'right')+arrow(151,43,'right'));
    },
    // Dissolved-air flotation: surface scum, travelling scraper, recycle loop.
    e34: function(o) {
      var bubbles='';[[40,61],[51,70],[68,62],[80,73],[92,61],[106,70]].forEach(function(p){bubbles+='<circle cx="'+p[0]+'" cy="'+p[1]+'" r="2" fill="none" stroke="var(--water)"/>';});
      return scene(o,pipe('M19 70V97h124V68','var(--water)',4)+pump(71,97,8,o)+'<path d="M17 37h124v45H17Z" fill="@flat@"/><path d="M21 43h116v35H21Z" fill="@liquid@" stroke="none"/><path d="M21 43h94l8-7h17v17h-15l-9-6H21Z" fill="var(--accent)" fill-opacity=".42"/>'+bubbles+'<path d="M28 31h99M31 26h92" fill="none"/><circle cx="31" cy="29" r="5" fill="@metal@"/><circle cx="123" cy="29" r="5" fill="@metal@"/><path d="M60 31v12l9 3M92 31v12l9 3" fill="none"/>'+motor(6,19,20,15,o)+pipe('M3 57h14M141 61h16','var(--water)',4)+arrow(111,97,'left')+arrow(96,29,'right','var(--accent)')+'<path d="M127 54l14 5 12-6v16h-26Z" fill="var(--steel-c)"/>');
    },
    // Radial secondary clarifier: circular basin, centre well and bridge.
    e35: function(o) {
      var weir='';for(var a=0;a<360;a+=20){var r=a*Math.PI/180;weir+='<path d="M'+(80+60*Math.cos(r)).toFixed(1)+' '+(57+23*Math.sin(r)).toFixed(1)+'v5" stroke-width="1.2"/>';}
      return scene(o,'<path d="M15 57v23c0 16 130 16 130 0V57" fill="@metal@"/><ellipse cx="80" cy="57" rx="65" ry="28" fill="@liquid@"/><ellipse cx="80" cy="57" rx="61" ry="24" fill="none"/>'+weir+'<path d="M22 47l114 29v-5L24 42Z" fill="@flat@"/><path d="M23 39l113 29M28 41v6M46 46v6M65 51v6M101 60v6M121 65v6" fill="none"/><ellipse cx="80" cy="54" rx="10" ry="5" fill="var(--panel)"/><path d="M70 54v20q10 8 20 0V54" fill="@metal@"/><ellipse cx="80" cy="54" rx="10" ry="5" fill="@flat@"/><path d="M80 59v25M80 79l-39-2M80 79l37 9M41 77v5M52 78v5M103 85v5" fill="none"/>'+motor(72,30,18,17,o)+pipe('M80 30V11h-20M145 76h12M80 94v13','var(--water)',4));
    },
    // Sludge thickener: deeper conical bottom and slow-speed rake mechanism.
    e36: function(o) {
      return scene(o,'<path d="M34 38h92v34L86 99H74L34 72Z" fill="@metal@"/><path d="M39 42h82v27l-37 22h-8L39 69Z" fill="@liquid@" stroke="none"/><ellipse cx="80" cy="38" rx="46" ry="10" fill="@flat@"/><path d="M39 38h82M80 27v55M80 76l-33-7M80 76l33-7M54 70v7M65 73v7M96 72v7M107 70v7" fill="none"/>'+motor(68,8,25,20,o)+'<path d="M44 81v22M116 81v22" stroke-width="3"/>'+pipe('M3 52h31M126 47h28M80 99v9','var(--water)',4)+'<path d="M67 19h27M76 6h10"/>'+arrow(10,52,'right'));
    },
    // Belt press: two visibly separate belts and successive compression rollers.
    e37: function(o) {
      var rolls='';[[43,48,12],[67,63,11],[92,48,10],[116,61,9],[138,48,8]].forEach(function(p){rolls+='<circle cx="'+p[0]+'" cy="'+p[1]+'" r="'+p[2]+'" fill="@metal@"/><circle cx="'+p[0]+'" cy="'+p[1]+'" r="3" fill="var(--panel)"/>';});
      return scene(o,'<path d="M25 88V36h121v52M31 84h108M35 88v13M133 88v13" fill="none" stroke-width="3"/><path d="M28 38h23l21 16 21-16 24 14 26-13v8l-26 14-24-13-21 17-21-17H28Z" fill="var(--steel-c)"/><path d="M32 67h19l20-14 21 15 24-15 29 16v7l-28-15-25 17-21-15-20 14H32Z" fill="var(--steel-c)"/>'+rolls+'<path d="M29 79h117l-11 12H40Z" fill="@flat@"/><path d="M138 52l16 9v13l-17-10Z" fill="var(--accent)" fill-opacity=".5"/>'+motor(5,34,20,23,o)+pipe('M9 15h34v20M87 91v14','var(--water)',4)+arrow(143,65,'right'));
    },
    // Plate-and-frame press: plate stack, tie bars, hydraulic closure and cake bay.
    e38: function(o) {
      var plates='';for(var x=35;x<=106;x+=7)plates+='<path d="M'+x+' 29h4v48h-4Z" fill="@metal@"/><path d="M'+(x+1)+' 33v39" stroke="var(--water)" opacity=".5"/>';
      return scene(o,'<path d="M20 26h101v7H20Zm0 43h101v5H20Z" fill="@flat@"/>'+plates+'<rect x="20" y="22" width="13" height="59" rx="2" fill="@flat@"/><rect x="112" y="22" width="13" height="59" rx="2" fill="@flat@"/><path d="M125 45h25v14h-25Z" fill="@metal@"/><path d="M138 43v18M148 42v20"/><path d="M26 81v22M119 81v22M19 101h108" fill="none" stroke-width="3"/><path d="M37 84h69l-8 11H45Z" fill="@flat@"/><path d="M47 76l5 10 5-10M69 76l5 10 5-10M92 76l5 10 5-10" fill="var(--accent)" fill-opacity=".4" stroke-width="1.2"/>'+pipe('M4 49h16M76 95v12','var(--water)',4));
    },
    // Decanter: horizontal rotating bowl, conical beach and separate outlets.
    e39: function(o) {
      var helix='';for(var x=52;x<120;x+=10)helix+='<path d="M'+x+' 40l8 28" stroke="var(--equip-stroke)" opacity=".45"/>';
      return scene(o,base(16,94,129)+'<path d="M46 35h74l24 15v12l-24 15H46Q33 56 46 35Z" fill="@metal@"/>'+helix+'<ellipse cx="47" cy="56" rx="9" ry="21" fill="@flat@"/><path d="M53 56h79" opacity=".5"/><path d="M120 35v42M47 78v16M128 73v21" fill="none" stroke-width="3"/>'+motor(7,42,29,28,o)+'<path d="M36 52h9v8h-9Z" fill="@metal@"/>'+pipe('M63 15v20M53 78v23h-12M136 68v25h15','var(--water)',4)+'<path d="M138 83l9 5" stroke="var(--accent)" stroke-width="4"/>'+arrow(144,93,'right','var(--accent)'));
    },
    // MVR: separator -> mechanical vapour compressor -> heat exchanger loop.
    e40: function(o) {
      return scene(o,pipe('M121 34V12H86M67 22H47v23','var(--accent)',4)+pipe('M124 86v15H41V88M59 54h47','var(--water)',4)+'<rect x="23" y="44" width="37" height="45" rx="6" fill="@metal@"/><path d="M30 51v31M37 51v31M44 51v31M51 51v31"/><path d="M106 42q17-14 34 0v36q-17 17-34 0Z" fill="@metal@"/><ellipse cx="123" cy="42" rx="17" ry="7" fill="@flat@"/><path d="M109 61h28v16q-14 12-28 0Z" fill="@liquid@" stroke="none"/>'+pump(76,21,12,o)+motor(87,12,24,18,o)+pump(78,101,7,o)+'<path d="M17 92h129M30 90v8M135 88v10" fill="none"/>'+arrow(97,12,'left','var(--accent)')+arrow(47,35,'down','var(--accent)')+arrow(91,101,'left')+pipe('M7 64h16M140 72h13','var(--water)',4));
    },
    // Electromagnetic meter: inline flanged spool and a separate transmitter.
    e41: function(o) {
      return scene(o,pipe('M3 70h154','var(--water)',11)+'<rect x="42" y="47" width="76" height="45" rx="8" fill="@metal@"/><path d="M39 45h9v50h-9ZM112 45h9v50h-9Z" fill="@flat@"/><path d="M45 53v4M45 84v4M115 53v4M115 84v4" stroke-width="3"/><path d="M58 49v41M101 49v41" opacity=".5"/><path d="M75 47V31h10v16" fill="@metal@"/>'+transmitter(58,5,44,28)+'<path d="M70 63h20v12H70Z" fill="var(--panel)" opacity=".6"/>'+arrow(83,70,'right'));
    },
    // Pressure gauge: independently addressable needle, no baked scale values.
    e42: function(o) {
      return scene(o,pipe('M80 85v19','var(--steel-a)',8)+'<path d="M66 101h28v6H66Z" fill="@metal@"/>'+dial(80,47,37,level(o))+'<path d="M68 82v7h24v-7" fill="@flat@"/><path d="M73 89v9h14v-9" fill="@metal@"/>');
    },
    // Radar / guided-wave continuous level instrument, separate gauge column.
    e43: function(o) {
      var ly=88-48*level(o);
      return scene(o,'<path d="M22 36q43-13 86 0v59H22Z" fill="@flat@"/><path data-role="liquid" d="M26 '+ly.toFixed(1)+'h78v'+(91-ly).toFixed(1)+'H26Z" fill="@liquid@" stroke="none" clip-path="url(#@uid@-levelclip)"/><defs><clipPath id="@uid@-levelclip"><path d="M26 39h78v52H26Z"/></clipPath></defs><ellipse cx="65" cy="36" rx="43" ry="10" fill="@metal@"/><path d="M64 34v53" stroke-width="3"/>'+transmitter(48,3,34,24)+'<path d="M57 26v8h14v-8" fill="@flat@"/><path d="M53 53q11 8 22 0M50 62q14 10 28 0" fill="none" stroke="var(--accent)" stroke-dasharray="2 3"/><rect x="127" y="26" width="16" height="69" rx="3" fill="var(--panel)"/><path d="M131 '+ly.toFixed(1)+'h8v'+(91-ly).toFixed(1)+'h-8Z" fill="var(--water)" stroke="none"/><path d="M123 37h-15M123 88h-15M146 35h5M146 47h5M146 59h5M146 71h5M146 83h5"/>'+pipe('M8 62h14','var(--water)',4));
    },
    // pH / ORP glass electrode with its own guard and wired transmitter.
    e44: function(o) {
      return scene(o,'<path d="M16 67h78v33H16Z" fill="var(--panel)"/><path d="M19 72h72v24H19Z" fill="@liquid@" stroke="none"/>'+transmitter(105,9,41,35)+'<path d="M105 27H59q-8 0-8 8v12" fill="none" stroke="var(--muted)" stroke-width="2.2"/><rect x="44" y="43" width="14" height="43" rx="4" fill="@metal@"/><path d="M48 55v32q3 10 6 0V55" fill="var(--water)" fill-opacity=".4"/><path d="M42 73v21q9 10 18 0V73M45 78v12M57 78v12" fill="none"/><path d="M40 45h22v7H40Z" fill="@flat@"/><circle cx="51" cy="91" r="3" fill="var(--water)" stroke-width="1.2"/><path d="M90 69v31" stroke="var(--equip-stroke)"/>');
    },
    // Conductivity / resistivity probe in an inline flow-through measuring cell.
    e45: function(o) {
      return scene(o,pipe('M5 78h37M100 78h54','var(--water)',7)+'<rect x="41" y="56" width="60" height="42" rx="7" fill="@metal@"/><rect x="48" y="62" width="46" height="30" rx="3" fill="@liquid@"/><path d="M65 54v29M78 54v29" stroke="var(--equip-stroke)" stroke-width="4"/><path d="M61 35h21v22H61Z" fill="@metal@"/><path d="M58 46h27v9H58Z" fill="@flat@"/>'+transmitter(105,7,42,32)+'<path d="M105 23H79q-8 0-8 12" fill="none" stroke="var(--muted)" stroke-width="2.2"/><path d="M35 66v24M107 66v24" stroke-width="3"/>'+arrow(20,78,'right')+arrow(131,78,'right'));
    },
    // Optical turbidimeter with side-stream sample chamber and optical windows.
    e46: function(o) {
      return scene(o,pipe('M7 29h49v14M81 94v11h61','var(--water)',4)+'<rect x="53" y="32" width="54" height="61" rx="7" fill="@metal@"/><rect x="60" y="40" width="40" height="44" rx="3" fill="var(--panel)"/><path d="M64 43h32v38H64Z" fill="@liquid@" stroke="none"/><rect x="31" y="52" width="22" height="21" rx="3" fill="@flat@"/><rect x="107" y="52" width="23" height="21" rx="3" fill="@flat@"/><path d="M53 62h54" stroke="var(--accent)" stroke-dasharray="3 3"/><path d="M80 62v20" stroke="var(--accent)" stroke-dasharray="2 3"/><rect x="73" y="83" width="16" height="13" rx="2" fill="@flat@"/><circle cx="80" cy="61" r="3" fill="var(--water)" stroke="none"/>'+transmitter(64,3,35,23)+'<path d="M73 26v6h17v-6" fill="@flat@"/>'+arrow(29,29,'right')+arrow(123,105,'right'));
    },
    // DO sensor hangs from an installation bracket into an open water basin.
    e47: function(o) {
      return scene(o,'<path d="M11 63h88v39H11Z" fill="var(--panel)"/><path d="M14 69h82v29H14Z" fill="@liquid@" stroke="none"/><path d="M19 65V17h67M15 17h73" fill="none" stroke-width="3"/><path d="M81 18 61 47" fill="none" stroke="var(--muted)" stroke-width="2.2"/>'+transmitter(108,7,41,33)+'<path d="M109 24H89q-8 0-12 10L65 53" fill="none" stroke="var(--muted)" stroke-width="2.2"/><g transform="rotate(24 57 70)"><rect x="51" y="42" width="13" height="47" rx="4" fill="@metal@"/><rect x="49" y="77" width="17" height="15" rx="5" fill="var(--water)"/><path d="M52 86h11" stroke="var(--accent)"/></g><circle cx="30" cy="84" r="2.5" fill="none" stroke="var(--water)"/><circle cx="79" cy="91" r="2" fill="none" stroke="var(--water)"/><circle cx="37" cy="74" r="1.5" fill="none" stroke="var(--water)"/>');
    },
    // Serviceable analyser cabinet: sample tubing, reaction unit and reagents.
    e48: function(o) {
      return scene(o,'<rect x="29" y="7" width="103" height="95" rx="4" fill="@flat@"/><rect x="35" y="13" width="91" height="82" rx="2" fill="var(--panel)"/><rect x="41" y="18" width="35" height="25" rx="2" fill="@metal@"/><rect x="46" y="23" width="25" height="13" fill="var(--panel)"/><path d="M83 18h35v43H83Z" fill="@metal@"/><circle cx="100" cy="36" r="10" fill="@liquid@"/><path d="M89 55h22"/><path d="M42 52h26v12H42Z" fill="@flat@"/><path d="M45 49V35M70 52h12v-7M109 46v24" fill="none" stroke="var(--water)" stroke-width="2"/><path d="M43 74h14v17H43Zm23 0h14v17H66Zm23 0h14v17H89Z" fill="@liquid@"/><path d="M47 69h6v6h-6Zm23 0h6v6h-6Zm23 0h6v6h-6Z" fill="@metal@"/><path d="M50 69V60h45v9M73 69v-9" fill="none" stroke="var(--muted)"/><path d="M120 48v18M38 99v7M123 99v7" stroke-width="3"/>'+pipe('M5 42h24M29 83H14v21M132 84h18','var(--water)',4));
    },
    // Multi-disc screw press with a separate flocculation chamber.
    e49: function(o) {
      var discs='';for(var x=59;x<126;x+=5)discs+='<path d="M'+x+' 62l5-24v29l-5 2Z" fill="@metal@"/>';
      return scene(o,'<path d="M10 48h39v38H10Z" fill="@flat@"/><path d="M14 55h31v26H14Z" fill="@liquid@" stroke="none"/><path d="M30 37v37M21 68l18 8M21 76l18-8" fill="none"/>'+motor(20,22,20,17,o)+'<path d="M52 66 132 33v33L52 82Z" fill="@flat@"/>'+discs+'<path d="m55 67 77-24" fill="none" stroke="var(--steel-a)" stroke-width="3"/>'+motor(126,20,25,23,o)+'<path d="M131 63l19 9v15l-22-11Z" fill="var(--accent)" fill-opacity=".4"/><path d="M49 86h89l-8 10H57Z" fill="@flat@"/><path d="M17 88v14M57 94v8M131 94v8" stroke-width="3"/>'+pipe('M3 54h7M92 96v11','var(--water)',4)+arrow(143,76,'right'));
    },
    // Enclosed sludge dryer with feed, dry-solid conveyor and exhaust treatment.
    e50: function(o) {
      return scene(o,'<rect x="26" y="33" width="102" height="51" rx="6" fill="@metal@"/><path d="M60 35v46M94 35v46" opacity=".6"/><rect x="34" y="44" width="19" height="26" rx="2" fill="var(--panel)"/><rect x="69" y="44" width="18" height="26" rx="2" fill="var(--panel)"/><path d="M39 49v16M45 49v16M74 49v16M80 49v16" stroke="var(--accent)" stroke-width="1.5"/><path d="M31 33 23 14h31l-7 19" fill="@flat@"/><path d="M118 80v13h32v9h-42V80" fill="@flat@"/><path d="M114 96h30" stroke="var(--accent)"/><path d="M37 85v17M113 85v17" stroke-width="3"/>'+pipe('M28 69H10V49h16','var(--accent)',4)+pipe('M103 33V12h31v13','var(--muted)',4)+'<rect x="127" y="26" width="23" height="43" rx="7" fill="@metal@"/><path d="M132 35h13M132 44h13M132 53h13"/><path d="M138 69v18h16" fill="none"/>'+arrow(143,96,'right','var(--accent)'));
    },
    // Inclined screw conveyor: helical shaft is visible through its U-trough.
    e51: function(o) {
      var screw='';for(var x=39;x<=124;x+=12)screw+='<path d="M'+x+' 55q8 8 0 16" fill="none" stroke="var(--steel-a)" stroke-width="3"/>';
      return scene(o,'<g transform="translate(7 -4) rotate(-20 80 63)"><path d="M27 54h108v20H27Z" fill="@flat@"/><path d="M30 56h102v15H30Z" fill="var(--panel)"/>'+screw+'<path d="M24 63h115" stroke="var(--steel-a)" stroke-width="2"/>'+motor(5,51,23,24,o)+'<path d="M108 55 99 32h33l-8 23Z" fill="@metal@"/><path d="M132 69h13v17h-13Z" fill="@metal@"/></g><path d="M47 80v22M110 60v42M41 102h77" fill="none" stroke-width="3"/>'+arrow(82,62,'right','var(--accent)'));
    },
    // Anaerobic digester: sealed dome, gas headspace and exterior sludge loop.
    e52: function(o) {
      return scene(o,pipe('M43 49H21v46h43M117 72h24v30h-29','var(--water)',4)+'<path d="M40 38q0-24 40-24t40 24v45q-40 27-80 0Z" fill="@metal@"/><path d="M45 48h70v31q-35 24-70 0Z" fill="@liquid@" stroke="none"/><path d="M46 36q34-26 68 0" fill="none" stroke="var(--accent)" stroke-dasharray="3 4"/><path d="M80 31v47M65 63l30 11M65 75l30-11" fill="none"/>'+motor(69,5,23,18,o)+pump(21,75,9,o)+pipe('M101 18V5h41','var(--accent)',4)+'<path d="M46 87v15M113 87v15" stroke-width="3"/>'+arrow(125,5,'right','var(--accent)'));
    },
    // Double-membrane gas holder: outer envelope and a distinct movable inner skin.
    e53: function(o) {
      var top=74-50*level(o);
      return scene(o,'<path d="M16 91C16-15 144-15 144 91Z" fill="@flat@"/><path data-role="inner-membrane" d="M23 91C29 '+top.toFixed(1)+' 131 '+top.toFixed(1)+' 137 91Z" fill="var(--water)" fill-opacity=".32" stroke="var(--accent)" stroke-dasharray="4 3"/><path d="M18 91h124v8H18Z" fill="@metal@"/><path d="M30 85C31 17 127 17 130 85" fill="none" stroke="var(--steel-a)" opacity=".4"/><path d="M24 99v7M136 99v7" stroke-width="3"/>'+pipe('M5 103h44v-9M112 94v10h43','var(--accent)',4)+arrow(23,103,'right','var(--accent)')+arrow(139,104,'right','var(--accent)'));
    },
    // Biogas flare: separate flame feedback layer, ignition box and gas valve train.
    e54: function(o) {
      var flame=o&&o.active?'<path data-role="flame" d="M80 4c9 12 0 13 7 19 5-4 5-7 5-10 12 17 7 27-10 27-20-1-23-13-9-26-1 10 2 10 5 13 4-7-1-12 2-23Z" fill="var(--accent)" stroke="none"/><path d="M81 20c8 7 11 14 2 17-10-2-9-7-2-17Z" fill="var(--steel-a)" stroke="none"/>':'<path data-role="flame-inactive" d="M80 7c9 13 1 16 7 21 5-3 5-7 5-10 8 12 4 20-10 20-15 0-19-10-9-20" fill="none" stroke="var(--muted)" stroke-dasharray="3 3"/>';
      return scene(o,flame+'<path d="M66 39h29v58H66Z" fill="@metal@"/><path d="M63 38h35v7H63Z" fill="@flat@"/><path d="M65 97l-11 10M95 97l11 10M102 48v54M113 48v54M102 54h11M102 64h11M102 74h11M102 84h11M102 94h11" fill="none"/><rect x="118" y="76" width="23" height="24" rx="2" fill="@flat@"/><path d="M118 86h-17" stroke="var(--accent)"/>'+pipe('M4 94h62','var(--accent)',5)+'<path d="m26 88 11 6-11 6Zm22 0-11 6 11 6Z" fill="@flat@"/><path d="M37 88v-8h10" fill="none"/>'+arrow(15,94,'right','var(--accent)'));
    },
    // Crystallizer: conical crystal chamber, agitation and mother-liquor circulation.
    e55: function(o) {
      return scene(o,pipe('M53 52H19v44h54M117 42h34M83 99v9','var(--water)',4)+'<path d="M51 31q33-13 66 0v40L89 98H77L51 71Z" fill="@metal@"/><path d="M56 43h56v26L87 92h-8L56 69Z" fill="@liquid@" stroke="none"/><ellipse cx="84" cy="31" rx="33" ry="8" fill="@flat@"/><path d="M84 23v52M69 57l30 9M69 67l30-10" fill="none"/>'+motor(73,4,23,19,o)+pump(19,77,9,o)+'<g fill="var(--accent)" fill-opacity=".6" stroke="var(--accent)" stroke-width="1"><path d="m75 77 4 5-4 5-4-5ZM91 74l4 5-4 5-4-5ZM84 85l3 4-3 4-3-4Z"/></g><path d="M52 80v24M115 80v24" stroke-width="3"/>'+pipe('M112 26h28V10','var(--accent)',4));
    },
    // Basket centrifuge: upright perforated basket, top feed and two discharge paths.
    e56: function(o) {
      var holes='';for(var x=56;x<=109;x+=9)for(var y=47;y<=70;y+=9)holes+='<circle cx="'+x+'" cy="'+y+'" r="1.2" fill="var(--equip-stroke)" stroke="none"/>';
      return scene(o,'<path d="M39 34h86v43q-43 25-86 0Z" fill="@metal@"/><ellipse cx="82" cy="34" rx="43" ry="12" fill="@flat@"/><path d="M50 40h64v33q-32 16-64 0Z" fill="var(--panel)"/><ellipse cx="82" cy="41" rx="32" ry="7" fill="@liquid@"/>'+holes+'<path d="M74 79v15h17V79" fill="@metal@"/>'+motor(65,92,35,15,o)+pipe('M82 10v23M43 77v22H10M120 71h25v22','var(--water)',4)+'<path d="M127 77h15v19h-15Z" fill="var(--accent)" fill-opacity=".45"/><path d="M42 83v24M122 83v24" stroke-width="3"/>'+arrow(19,99,'left')+arrow(145,88,'down','var(--accent)'));
    },
    // NF shares the pressure-vessel family but includes its explicit module badge.
    e57: function(o) {
      var rows='';[28,49,70].forEach(function(y){rows+='<rect x="28" y="'+y+'" width="99" height="16" rx="8" fill="@metal@"/><path d="M38 '+y+'v16M117 '+y+'v16"/><path d="M19 '+(y+8)+'h9M127 '+(y+8)+'h14"/>';});
      return scene(o,'<path d="M20 18v81M140 18v81M17 98h126M21 20h118" fill="none" stroke-width="3"/>'+rows+pipe('M7 14h12v64M141 21v70h13M62 86v19H9','var(--water)',4)+'<rect data-role="module-mark" x="67" y="49" width="24" height="16" rx="2" fill="var(--panel)"/><text x="79" y="61" font-size="12" font-family="sans-serif" text-anchor="middle" fill="var(--ink)" stroke="none">NF</text>'+arrow(19,21,'down')+arrow(144,91,'right')+arrow(28,105,'left'));
    },
    // EDR: clamped membrane stack with electrodes, polarity and several manifolds.
    e58: function(o) {
      var stack='';for(var x=43;x<=113;x+=7)stack+='<path d="M'+x+' 30h5v53h-5Z" fill="'+(x%2?'var(--steel-a)':'var(--steel-b)')+'"/><path d="M'+(x+2)+' 34v45" stroke="'+(x%2?'var(--water)':'var(--accent)')+'" stroke-width="1" opacity=".7"/>';
      return scene(o,pipe('M50 30V12H7M78 30V7h28M108 30V15h45M50 83v19H7M84 83v24h25M111 83v18h42','var(--water)',4)+'<path d="M32 25h11v63H32ZM120 25h11v63h-11Z" fill="@flat@"/>'+stack+'<path d="M27 29h109M27 84h109M28 25v10M136 25v10M28 79v10M136 79v10" fill="none" stroke-width="2"/><circle cx="23" cy="54" r="9" fill="var(--panel)"/><path d="M19 54h8M23 50v8" stroke="var(--accent)"/><circle cx="140" cy="54" r="9" fill="var(--panel)"/><path d="M136 54h8" stroke="var(--accent)"/>'+arrow(17,12,'right')+arrow(145,101,'right'));
    },
    // MED: serial effects carry vapour onwards; condensate and brine are separate.
    e59: function(o) {
      var effects='';[18,62,106].forEach(function(x,i){var y=29+i*7;effects+='<rect x="'+x+'" y="'+y+'" width="29" height="47" rx="9" fill="@metal@"/><path d="M'+(x+6)+' '+(y+10)+'v25M'+(x+14)+' '+(y+10)+'v25M'+(x+22)+' '+(y+10)+'v25"/><path d="M'+(x+5)+' '+(y+35)+'h19v8h-19Z" fill="@liquid@" stroke="none"/>'+pipe('M'+(x+14)+' '+(y+47)+'v'+(102-y-47),'var(--water)',3.5);});
      return scene(o,pipe('M4 18h28v11M47 36h8V17h21v19M91 43h8V24h21v19M135 51h18v37','var(--accent)',4)+effects+pipe('M7 102h145','var(--water)',3.5)+pipe('M47 70h8v19h36v6h45v-8h16M91 77v18M135 84v11','var(--muted)',3.5)+'<path d="M19 78v14M46 78v14M63 85v10M90 85v10M107 92v7M134 92v7" fill="none"/>'+arrow(65,17,'right','var(--accent)')+arrow(109,24,'right','var(--accent)')+arrow(140,102,'right')+'<path d="M145 87h13v10h-13Z" fill="@flat@"/>');
    },
    // Backwash set: tank, pump, switching valve and a separate membrane target.
    e60: function(o) {
      return scene(o,tank(o,12,22,39,55)+pipe('M32 77v20h42V79h42V31h14M130 79v20h24','var(--water)',4)+pump(74,80,12,o)+motor(54,68,12,19,o)+'<path d="M94 58l10-6v12Zm20-6-10 6 10 6Z" fill="@flat@"/><path d="M104 51v-8h8" fill="none"/><rect x="125" y="22" width="21" height="59" rx="7" fill="@metal@"/><path d="M131 29v44M137 29v44M143 29v44" stroke-width="1"/><path d="M121 22h29M121 81h29M51 80v22M148 83v19" fill="none"/>'+arrow(54,97,'right')+arrow(116,39,'up')+arrow(146,99,'right'));
    },
    // CIP: chemical tank -> circulation pump -> filter -> target -> tank return.
    e61: function(o) {
      return scene(o,pipe('M30 86v16h43V85h24V52h30M149 38V13H30v18','var(--water)',4)+tank(o,10,30,40,56)+pump(73,85,12,o)+motor(53,73,12,19,o)+'<rect x="90" y="48" width="15" height="30" rx="4" fill="@metal@"/><path d="M94 54v18M100 54v18M87 47h21"/><rect x="124" y="28" width="27" height="43" rx="5" fill="var(--panel)" stroke-dasharray="4 3"/><path d="M130 37h15M130 45h15M130 53h15M130 61h15" stroke="var(--steel-a)"/><path d="M20 60q8-8 15 0t8 0" fill="none" stroke="var(--accent)"/><path d="M20 28v-8h14v8" fill="@flat@"/>'+arrow(48,102,'right')+arrow(97,59,'up')+arrow(111,13,'left')+arrow(30,23,'down'));
    },
    // Pressure exchanger / ERD: four segregated ports and the central rotor.
    e62: function(o) {
      return scene(o,pipe('M5 22h25l23 18M107 40l23-18h25','var(--accent)',6)+pipe('M5 90h25l23-21M107 69l23 21h25','var(--water)',6)+'<rect x="53" y="28" width="54" height="54" rx="17" fill="@metal@"/><ellipse cx="80" cy="55" rx="19" ry="23" fill="var(--panel)"/><path d="M71 36v38M80 33v44M89 36v38" stroke="var(--steel-a)" stroke-width="3"/><path d="M56 39h8M96 39h8M56 70h8M96 70h8" stroke-width="3"/><path d="M57 85v14h46V85" fill="none" stroke-width="3"/>'+arrow(25,22,'right','var(--accent)')+arrow(139,22,'right','var(--accent)')+arrow(25,90,'right','var(--water)')+arrow(139,90,'right','var(--water)')+'<path d="M12 16v12M146 16v12M12 84v12M146 84v12" stroke-width="2"/>');
    },
    // SBR decanter: floating intake, hinged arm, fixed pivot and independent outlet.
    e63: function(o) {
      var fy=58+(1-level(o))*17;
      return scene(o,'<path d="M10 39v61h140V39" fill="var(--panel)"/><path d="M14 '+(fy+6).toFixed(1)+'h132v'+(95-fy-6).toFixed(1)+'H14Z" fill="@liquid@" stroke="none"/><path d="M25 39V12h72v28" fill="none" stroke-width="3"/><path d="M90 15 '+(fy>62?'70':'64')+' '+(fy-5).toFixed(1)+'" fill="none" stroke="var(--muted)" stroke-dasharray="2 3"/><g data-role="floating-intake"><path d="M45 '+fy.toFixed(1)+'h40v10H45Z" fill="@metal@"/><ellipse cx="43" cy="'+(fy+6).toFixed(1)+'" rx="10" ry="5" fill="@flat@"/><ellipse cx="88" cy="'+(fy+6).toFixed(1)+'" rx="10" ry="5" fill="@flat@"/><path d="M51 '+(fy+3).toFixed(1)+'h27" stroke="var(--water)" stroke-width="3"/></g>'+pipe('M86 '+(fy+5).toFixed(1)+' 128 76v22h26','var(--water)',6)+'<circle data-role="pivot" cx="128" cy="76" r="7" fill="@metal@"/><circle cx="128" cy="76" r="2.5" fill="var(--panel)"/><path d="M118 88h20v12h-20Z" fill="@flat@"/>'+arrow(147,98,'right'));
    },
    // MBBR media and outlet retention screen are distinct sublayers.
    e64: function(o) {
      var media='';[[32,48],[53,60],[76,46],[96,61],[36,79],[63,84],[87,81]].forEach(function(p){media+='<g data-role="carrier"><circle cx="'+p[0]+'" cy="'+p[1]+'" r="7" fill="var(--panel)"/><circle cx="'+p[0]+'" cy="'+p[1]+'" r="3.5" fill="none" stroke="var(--water)"/><path d="M'+(p[0]-5)+' '+(p[1]-5)+'l10 10M'+(p[0]+5)+' '+(p[1]-5)+'l-10 10" stroke-width="1"/></g>';});
      var screen='';for(var y=36;y<=85;y+=7)screen+='<path d="M114 '+y+'h13"/>';for(var x=116;x<=126;x+=4)screen+='<path d="M'+x+' 35v52"/>';
      return scene(o,'<path d="M13 26v74h132V26" fill="@flat@"/><path d="M17 36h124v60H17Z" fill="@liquid@" stroke="none"/>'+media+'<g data-role="retention-screen"><rect x="113" y="33" width="15" height="56" rx="2" fill="var(--panel)"/>'+screen+'</g>'+pipe('M4 46h9M129 58h25','var(--water)',5)+'<path d="M24 91h79M31 91v-4M51 91v-4M71 91v-4M91 91v-4" fill="none" stroke="var(--steel-a)"/><circle cx="26" cy="68" r="1.5" fill="none" stroke="var(--water)"/><circle cx="75" cy="66" r="2" fill="none" stroke="var(--water)"/>'+arrow(140,58,'right'));
    }
  };

  window.HmiSymbolDrawers = window.HmiSymbolDrawers || {};
  Object.assign(window.HmiSymbolDrawers, drawers);
}());
