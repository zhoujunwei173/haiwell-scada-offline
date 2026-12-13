'use strict';
/* Design view for the Haiwell import bridge.
   Every edit is sent to /api/model as a validated patch set and the server
   returns the applied model, so the canvas always matches what the next native
   copy will carry. Nothing here is written into a .hwdev project.

   Two things are deliberately kept apart:
   - edits (validated, persisted per page, they DO enter the payload)
   - demo values (local only, never sent to the server, never in the payload) */

const $ = (s) => document.querySelector(s);
const esc = (s) => String(s == null ? '' : s).replace(/[&<>"']/g, (c) => ({
  '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;'
}[c]));
let SCALE = 0.62;
const canvasDims = () => ({
  w: (MODEL && Number(MODEL.width)) || (CFG && CFG.canvas && Number(CFG.canvas.width)) || 1024,
  h: (MODEL && Number(MODEL.height)) || (CFG && CFG.canvas && Number(CFG.canvas.height)) || 600
});
const clone = (v) => JSON.parse(JSON.stringify(v));

/* Chinese names of the 15 native types, for the type picker. */
const TYPE_LABELS = {
  TxtBlock: '文本块', FunBtn: '功能按钮', WinOpBtn: '画面操作按钮', Shape: '图形',
  BitLamp: '位指示灯', BitSw: '位设定', WordLamp: '字显示', WordSw: '字设定',
  MutiSw: '多状态切换', NumShowIput: '数值显示输入', TxtShowIput: '文本显示输入',
  DataShowIput: '实时数据显示输入', MoveShape: '移动图形', RotateShape: '旋转图形',
  HWBoard4: '图片面板'
};
const isNumeric = (t) => ['NumShowIput', 'TxtShowIput', 'DataShowIput'].includes(t);
const isBit = (t) => ['BitLamp', 'BitSw', 'WordLamp', 'WordSw', 'MutiSw'].includes(t);
/* Which variable flavour a type usually needs. Only a default for the form. */
const varKindFor = (t) => (['NumShowIput', 'DataShowIput'].includes(t) ? 'num'
  : (t === 'TxtShowIput' ? 'str' : 'bit'));

let CFG = null;
let PAGE = null;      // current catalog page
let BASE = null;      // untouched model of the current page
let MODEL = null;     // model after the current patch set
let SELECTED = null;
let PATCHES = [];
let HISTORY = [[]];
let HINDEX = 0;
let EDIT_DIRTY = false;   // form has unapplied input
let BUSY = false;
const PAGE_CACHE = Object.create(null);
const PAGE_META = { names: {}, selected: [] };
const DEMO = { on: false, values: Object.create(null) };
let FLOW_DATA = { pages: {} };
let FLOW_ON = true;
let QUEUE = null;         // {pages, index} for step-by-step batch copy
let PALETTE_TOKEN = 0;

/* ---------------------------------------------------------------- plumbing */

function setStatus(text, kind) {
  const el = $('#status');
  el.textContent = text;
  el.className = 'status' + (kind === true || kind === 'bad' ? ' bad' : (kind === 'ok' ? ' ok' : ''));
}
function showResult(value) {
  $('#result').textContent = typeof value === 'string' ? value
    : JSON.stringify(value, null, 2);
}

async function api(path, body) {
  const response = await fetch(path, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json', 'X-Local-Token': CFG.token },
    body: JSON.stringify(body)
  });
  const result = await response.json().catch(() => ({}));
  if (!response.ok || result.ok === false) {
    throw new Error(result.error || ('HTTP ' + response.status));
  }
  return result;
}

const sequence = async () => (await (await fetch('/api/status')).json()).sequence;

function refreshButtons() {
  const ready = !!(CFG && CFG.native_ready);
  $('#undo').disabled = BUSY || HINDEX === 0;
  $('#redo').disabled = BUSY || HINDEX === HISTORY.length - 1;
  $('#apply').disabled = BUSY;
  $('#revert-one').disabled = BUSY || !SELECTED;
  $('#copy-page').disabled = BUSY || !ready;
  $('#copy-controls').disabled = BUSY || !ready;
  $('#copy-board').disabled = BUSY || !ready;
  $('#copy-selected').disabled = BUSY || !ready || !SELECTED;
  $('#check').disabled = BUSY;
  $('#export-draft').disabled = BUSY;
  $('#import-draft').disabled = BUSY;
  $('#discard').disabled = BUSY || !PATCHES.length;
  $('#demo-mode').disabled = BUSY;
  $('#demo-reset').disabled = BUSY || !DEMO.on;
  $('#select-all-pages').disabled = BUSY;
  $('#select-no-pages').disabled = BUSY;
  $('#page-alias').disabled = BUSY;
  $('#check-pages').disabled = BUSY;
  $('#copy-pages').disabled = BUSY || !ready;
  $('#next-page').disabled = BUSY || !QUEUE || QUEUE.index >= QUEUE.pages.length - 1;
}

/* ------------------------------------------------------------------ drafts */

const draftKeyFor = (revision) => 'haiwell-editor:' + revision;
const draftKey = () => draftKeyFor(BASE ? BASE.revision : 'none');

function saveDraft(override) {
  const label = $('#draft-state');
  try {
    if (PATCHES.length) {
      localStorage.setItem(draftKey(), JSON.stringify({
        revision: BASE.revision, page_id: PAGE.id, alias: PAGE_META.names[PAGE.id] || '',
        patches: PATCHES
      }));
      label.textContent = PATCHES.length + ' 个控件有修改 · 草稿已存本地';
    } else {
      localStorage.removeItem(draftKey());
      label.textContent = '尚无修改';
    }
  } catch (error) {
    label.textContent = '浏览器未允许保存草稿，请导出备份';
  }
  if (override) label.textContent = override;
}

function readDraft() {
  try {
    const raw = localStorage.getItem(draftKey());
    if (!raw) return null;
    const draft = JSON.parse(raw);
    if (draft.revision !== BASE.revision || !Array.isArray(draft.patches)) return null;
    return draft.patches;
  } catch (error) {
    return null;
  }
}

/* -------------------------------------------------------------- page meta */

function loadMeta() {
  let saved = null;
  try { saved = JSON.parse(localStorage.getItem('haiwell-pages:' + CFG.catalog.revision) || 'null'); } catch (e) { saved = null; }
  PAGE_META.names = (saved && saved.names) || {};
  const ids = CFG.catalog.pages.map((p) => p.id);
  const wanted = (saved && Array.isArray(saved.selected) ? saved.selected : ids).filter((id) => ids.includes(id));
  PAGE_META.selected = wanted.length ? wanted : ids.slice();
}
function saveMeta() {
  try {
    localStorage.setItem('haiwell-pages:' + CFG.catalog.revision,
      JSON.stringify({ names: PAGE_META.names, selected: PAGE_META.selected }));
  } catch (e) { /* selection is a convenience, never a requirement */ }
}
const pageName = (p) => PAGE_META.names[p.id] || p.name;
const selectedPages = () => CFG.catalog.pages.filter((p) => PAGE_META.selected.includes(p.id));

/* ------------------------------------------------------------------- apply */

async function commit(next, record) {
  if (BUSY) return;
  BUSY = true;
  refreshButtons();
  try {
    const result = await api('/api/model', {
      revision: BASE.revision, page_id: PAGE.id, patches: next
    });
    MODEL = result.model;
    PATCHES = clone(next);
    EDIT_DIRTY = false;
    if (record !== false) {
      HISTORY = HISTORY.slice(0, HINDEX + 1);
      HISTORY.push(clone(PATCHES));
      HINDEX = HISTORY.length - 1;
    }
    $('#p-error').textContent = '';
    saveDraft();
    renderCanvas();
    renderLayers();
    renderPageCards();
    fillProps();
    setStatus(PATCHES.length
      ? '已应用 ' + PATCHES.length + ' 个控件的修改，下一次复制将使用该结果。'
      : '本页已回到构建时的原始模型。', 'ok');
  } catch (error) {
    setStatus('修改未应用：' + error.message, 'bad');
    $('#p-error').textContent = error.message;
  } finally {
    BUSY = false;
    refreshButtons();
  }
}

async function undo() {
  if (EDIT_DIRTY) { setStatus('请先应用当前属性，再撤销。', 'bad'); return; }
  if (HINDEX === 0) return;
  const target = HINDEX - 1;
  await commit(HISTORY[target], false);
  HINDEX = target;
  refreshButtons();
}

async function redo() {
  if (EDIT_DIRTY) { setStatus('请先应用当前属性，再重做。', 'bad'); return; }
  if (HINDEX === HISTORY.length - 1) return;
  const target = HINDEX + 1;
  await commit(HISTORY[target], false);
  HINDEX = target;
  refreshButtons();
}

/* -------------------------------------------------------------------- demo */

function ensureDemo() {
  MODEL.components.forEach((c) => {
    if (DEMO.values[c.id] !== undefined) return;
    if (isNumeric(c.type)) {
      const n = parseFloat(c.text);
      DEMO.values[c.id] = Number.isFinite(n) ? n : (c.text || '');
    } else if (isBit(c.type)) {
      DEMO.values[c.id] = 0;
    }
  });
}

function renderDemoState() {
  const line = $('#demo-state');
  if (!DEMO.on) { line.hidden = true; line.textContent = ''; return; }
  const pairs = MODEL.components
    .filter((c) => DEMO.values[c.id] !== undefined)
    .map((c) => c.id + '=' + DEMO.values[c.id]);
  line.hidden = false;
  line.textContent = '演示值（仅网页）：' + (pairs.length ? pairs.join('，') : '无');
}

function toggleDemo(on) {
  DEMO.on = on;
  $('#demo-note').hidden = !on;
  if (on) { ensureDemo(); renderCanvas(); renderDemoState(); }
  else { showResult('演示值已隐藏；它们从未进入载荷，也未发送到服务端。'); renderCanvas(); renderDemoState(); }
  refreshButtons();
}

/* --------------------------------------------------------------- rendering */

function selectNode(c) {
  if (BUSY) return;
  if (EDIT_DIRTY) { setStatus('请先应用当前属性，或点「还原此控件」后再切换。', 'bad'); return; }
  SELECTED = c.id;
  renderCanvas(); renderLayers(); fillProps(); refreshButtons();
}

/* One control, one click. The server slices the model by id, so the payload
   carries exactly this control and nothing else — no board, no neighbours. */
function copyOne(id) {
  if (BUSY) return;
  if (EDIT_DIRTY) { setStatus('请先应用当前属性，再复制这个控件。', 'bad'); return; }
  run('/api/copy', '复制 ' + id, [id]);
}

/* Whole page as one payload: base picture + every control. Convenient, but the
   union selection covers the whole canvas right after the paste, which is
   easily read as "one flat image" - hence the two split actions below. */
function copyControlsOnly() {
  if (BUSY) return;
  if (EDIT_DIRTY) { setStatus('请先应用当前属性，再复制控件。', 'bad'); return; }
  run('/api/copy', '复制本页控件（不含底图）', null, { include_board: false });
}

function copyBoardOnly() {
  if (BUSY) return;
  const board = (PAGE.model.components || []).find((c) => c.picture && !c.is_part);
  if (!board) { setStatus('这一页没有底图控件（模型里没有 picture 字段）。', 'bad'); return; }
  run('/api/copy', '复制底图 ' + board.id, [board.id]);
}

function copyBadge(c) {
  const b = document.createElement('button');
  b.type = 'button';
  b.className = 'copy-badge';
  b.textContent = '复制';
  b.title = '只复制「' + c.id + '」这一个控件（载荷只有它，不含底图）';
  b.onclick = (event) => { event.stopPropagation(); selectNode(c); copyOne(c.id); };
  return b;
}

/* A lamp's picture box is the disc plus a small halo margin, centred in the
   slot. control_factory shrinks the symbol to exactly that when it builds the
   payload, so the design view has to shrink the same way - otherwise the
   selection frame stays 48x38 around a 27px lamp, which is the "矩形框太大"
   the operator saw on 2026-11-12. */
function lampBox(c) {
  const f = (c && c.image_face) || null;
  if (!f || f.shape !== 'lamp') return null;
  const w = c.rect[2] - c.rect[0];
  const h = c.rect[3] - c.rect[1];
  const disc = Math.min(w, h) * Number(f.scale === undefined ? 0.70 : f.scale);
  const margin = Number(f.glow_pad === undefined ? 3 : f.glow_pad);
  const side = Math.max(6, Math.round(disc + 2 * margin));
  return { side: side, disc: disc,
           x: c.rect[0] + (w - side) / 2, y: c.rect[1] + (h - side) / 2 };
}

function place(d, c) {
  const lb = lampBox(c);
  if (lb) {
    d.style.left = (lb.x * SCALE) + 'px';
    d.style.top = (lb.y * SCALE) + 'px';
    d.style.width = (lb.side * SCALE) + 'px';
    d.style.height = (lb.side * SCALE) + 'px';
    return d;
  }
  d.style.left = (c.rect[0] * SCALE) + 'px';
  d.style.top = (c.rect[1] * SCALE) + 'px';
  d.style.width = ((c.rect[2] - c.rect[0]) * SCALE) + 'px';
  d.style.height = ((c.rect[3] - c.rect[1]) * SCALE) + 'px';
  return d;
}

/* The look the paste will actually have. Values come from the same captured
   template the payload is built from, so the design view stops showing a blue
   chip where Haiwell will show a green square. Colour replacements that are
   already pending are honoured, otherwise the preview would lag the payload. */
function nativeLook(c) {
  const table = CFG && CFG.native_styles;
  if (!table) return null;
  let look = table.by_template[c.template] || table.by_type[c.type];
  if (!look) return null;
  look = Object.assign({}, look);
  /* A text control carries its own typography. Without this every TxtBlock
     would be drawn at the template's 16px/black and a 9px caption would look
     like a headline - the design view has to match what the payload stores. */
  if (c.font_size) look.fontSize = String(c.font_size);
  if (c.text_color) look.textColor = c.text_color;
  if (c.bold) look.bold = true;
  if (c.align) look.align = c.align;
  const swaps = c.colors || {};
  if (look.fill && swaps[look.fill]) look.fill = swaps[look.fill];
  if (look.textColor && swaps[look.textColor]) look.textColor = swaps[look.textColor];
  /* A framed control gets a real border from the payload (two nested rects,
     see control_factory._apply_frame). The preview has to draw the same thing
     or the design view would keep lying about the pasted result. */
  if (c.frame) look.frame = c.frame;
  /* An input face is painted by a *property*, not by the svg: Haiwell stores one
     background per symbol state in symdata (HWBackColor) and repaints the face
     from it at runtime. Without this line the design view falls back to the
     template's captured fill - the green #5E8579 of a DataShowIput - while the
     paste shows the declared colour: the operator sees two different panels
     (2026-11-12 field report). State 0 is the resting face. */
  if (c.hw_backcolor && c.hw_backcolor['0']) look.fill = c.hw_backcolor['0'];
  /* A face that is a picture: the payload carries a PNG (md5-addressed, see
     image_symbol.py) and the runtime blits it. The design view must draw the
     same fill/border or the operator reviews one shape and pastes another. */
  if (c.image_face) look.face = c.image_face;
  return look;
}

/* Blend two #RRGGBB colours the way image_symbol._mix does, so the design view
   and the rendered PNG agree on the gradient stops. */
function mixHex(a, b, t) {
  const pa = String(a || '#000000').replace('#', '');
  const pb = String(b || '#000000').replace('#', '');
  if (pa.length !== 6 || pb.length !== 6) return a || '#000000';
  const out = [0, 2, 4].map(function (i) {
    const x = parseInt(pa.substr(i, 2), 16);
    const y = parseInt(pb.substr(i, 2), 16);
    const v = Math.round(x + (y - x) * t);
    return ('0' + Math.max(0, Math.min(255, v)).toString(16)).slice(-2);
  });
  return '#' + out.join('').toUpperCase();
}

/* Same colour, different alpha - the lamp halo has to fade out, and a hex
   literal cannot carry alpha. */
function rgbaHex(hex, alpha) {
  const h = String(hex || '#000000').replace('#', '');
  if (h.length !== 6) return 'rgba(0,0,0,' + alpha + ')';
  const n = [0, 2, 4].map(function (i) { return parseInt(h.substr(i, 2), 16); });
  return 'rgba(' + n.join(',') + ',' + alpha + ')';
}

function paintNative(d, look, c) {
  if (!look) return;
  d.classList.add('native');
  /* The editor chrome carries a 4px radius and 3px padding so controls are easy
     to click; a captured native fragment has neither. Leaving the chrome values
     on made every review promise rounded, inset text while the payload pastes a
     square rect whose caption is centred in the slot - the operator then reports
     "这不是原生控件啊" about a table that is in fact 36 native cells. Start from
     the payload's geometry and let an image face / frame opt back in. */
  d.style.borderRadius = '0';
  d.style.padding = '0';
  if (look.fill) d.style.background = look.fill;
  if (look.radius) d.style.borderRadius = (look.radius * SCALE) + 'px';
  /* An image face is a picture in the payload: fill + border + radius are baked
     into the PNG, so the design view draws exactly those. A lamp and a switch are
     the same mechanism with a different geometry (image_symbol.render_lamp /
     render_switch), and the payload's drawing layer holds state 0 - so the view
     shows states[0], which is what a paste actually lands. */
  if (look.face) {
    const f = look.face;
    const states = Array.isArray(f.states) ? f.states : [];
    const si = Math.min(Math.max(0, Number(f.design_state) || 0), Math.max(0, states.length - 1));
    const st = states[si] || {};
    const fill = st.fill || f.fill || '#888888';
    const rim = st.border || f.border || fill;
    d.style.boxSizing = 'border-box';
    /* The picture is not always the whole slot: the PNG a lamp gets is a circle of
       min(w,h) centred in the box, and a switch is a 1.5:1 pill centred in the box.
       Painting the element itself would stretch both (a 48x38 lamp slot became an
       ellipse). So the slot stays bare and a child carries the real geometry. */
    if (f.shape === 'lamp' || f.shape === 'switch') {
      d.style.background = 'transparent';
      d.style.border = '0';
      const face = document.createElement('div');
      face.style.position = 'absolute';
      face.style.boxSizing = 'border-box';
      face.style.pointerEvents = 'none';
      if (f.shape === 'lamp') {
        /* Flat disc + halo. The disc takes ``scale`` of the short side so the
           rest of the slot is free for the light, and the halo is a
           radial-gradient on the square holder - no pixel radius, so it scales
           with whatever slot the layout hands it. ``state`` wins over the top
           level, because "off" declares glow:0 while "on" declares the halo. */
        const lb = c ? lampBox(c) : null;
        const sc = lb
          ? Math.max(0.3, Math.min(1, lb.disc / lb.side))
          : Math.max(0.3, Math.min(1, Number(
              st.scale !== undefined ? st.scale : (f.scale !== undefined ? f.scale : 0.70))));
        const gl = Math.max(0, Math.min(1, Number(
          st.glow !== undefined ? st.glow : (f.glow !== undefined ? f.glow : 0.55))));
        face.style.left = '50%';
        face.style.top = '0';
        face.style.height = '100%';
        face.style.aspectRatio = '1';
        face.style.maxWidth = '100%';
        face.style.transform = 'translateX(-50%)';
        face.style.borderRadius = '50%';
        face.style.background = gl > 0.01
          ? 'radial-gradient(circle closest-side, ' + rgbaHex(fill, 0.42 * gl) + ' 0%, '
            + rgbaHex(fill, 0.22 * gl) + ' ' + Math.round(sc * 100) + '%, '
            + rgbaHex(fill, 0) + ' 100%)'
          : 'transparent';
        const core = document.createElement('div');
        core.style.position = 'absolute';
        core.style.left = '50%';
        core.style.top = '50%';
        core.style.transform = 'translate(-50%,-50%)';
        core.style.width = (sc * 100) + '%';
        core.style.aspectRatio = '1';
        core.style.borderRadius = '50%';
        core.style.background = fill;
        core.style.border = '1px solid ' + rim;
        face.appendChild(core);
      } else {
        const knob = st.knob || mixHex(fill, '#FFFFFF', 0.86);
        const arc = (st.arc === undefined) ? 0 : Number(st.arc);
        face.style.left = '0';
        face.style.right = '0';
        face.style.top = '50%';
        face.style.height = '66.6%';
        face.style.transform = 'translateY(-50%)';
        face.style.borderRadius = '999px';
        face.style.background = fill;
        face.style.border = '1px solid ' + rim;
        const cork = document.createElement('div');
        cork.style.position = 'absolute';
        cork.style.top = '50%';
        cork.style.height = '62%';
        cork.style.aspectRatio = '1';
        cork.style.transform = 'translateY(-50%)';
        cork.style.borderRadius = '26%';
        cork.style.background = knob;
        cork.style[arc >= 0.5 ? 'right' : 'left'] = '6%';
        face.appendChild(cork);
      }
      d.appendChild(face);
      return;
    }
    if (f.shape === 'segment') {
      const arc = (st.arc === undefined) ? (si >= 1 ? 1 : 0) : Number(st.arc);
      const leftOn = arc < 0.5;
      const mutedBg = st.knob || '#E3EAF1';
      const rPx = Math.round((Number(f.radius) || 6) * SCALE);
      const bw = Math.max(1, Math.round((Number(st.border_width !== undefined ? st.border_width : (f.border_width || 1))) * SCALE));
      d.style.background = 'transparent';
      d.style.borderRadius = rPx + 'px';
      d.style.border = bw + 'px solid ' + rim;
      d.style.overflow = 'hidden';
      const seg = document.createElement('div');
      Object.assign(seg.style, {
        position: 'absolute', inset: '0', display: 'flex', pointerEvents: 'none',
      });
      [['手动', leftOn], ['自动', !leftOn]].forEach(([lbl, active], idx) => {
        const cell = document.createElement('div');
        cell.textContent = lbl;
        Object.assign(cell.style, {
          flex: '1', display: 'flex', alignItems: 'center', justifyContent: 'center',
          background: active ? fill : mutedBg,
          color: active ? '#FFFFFF' : '#596D85',
          fontWeight: '700',
          fontSize: Math.max(10, Math.round(13 * SCALE)) + 'px',
          borderRight: idx === 0 ? (bw + 'px solid ' + rim) : 'none',
          lineHeight: '1',
        });
        seg.appendChild(cell);
      });
      d.appendChild(seg);
      return;
    }
    if (f.shape === 'nav') {
      const rPx = Math.round((Number(f.radius) || 0) * SCALE);
      d.style.background = fill;
      d.style.border = '0';
      d.style.borderRadius = rPx + 'px';
      d.style.position = 'absolute';
      if (f.bar) {
        const bar = document.createElement('div');
        Object.assign(bar.style, {
          position: 'absolute', left: Math.round(8 * SCALE) + 'px',
          top: Math.round(18 * SCALE) + 'px', width: Math.max(2, Math.round(4 * SCALE)) + 'px',
          height: Math.round(50 * SCALE) + 'px', borderRadius: Math.round(2 * SCALE) + 'px',
          background: f.bar, pointerEvents: 'none',
        });
        d.appendChild(bar);
      }
      if (f.icon !== undefined && f.icon !== null) {
        const ic = f.icon_color || '#FFFFFF';
        const paths = {
          0: '<rect x="3" y="3" width="7" height="7" rx="1"/><rect x="14" y="3" width="7" height="7" rx="1"/><rect x="3" y="14" width="7" height="7" rx="1"/><rect x="14" y="14" width="7" height="7" rx="1"/>',
          1: '<path d="M18 11V6a2 2 0 0 0-4 0v4M14 10V4a2 2 0 0 0-4 0v6M10 10V6a2 2 0 0 0-4 0v8l-1.5-1.5a2 2 0 0 0-2.8 2.8l4.8 5.2A5 5 0 0 0 10.2 22H15a5 5 0 0 0 5-5v-6a2 2 0 0 0-2 0z"/>',
          2: '<line x1="4" y1="6" x2="20" y2="6"/><circle cx="9" cy="6" r="2"/><line x1="4" y1="12" x2="20" y2="12"/><circle cx="15" cy="12" r="2"/><line x1="4" y1="18" x2="20" y2="18"/><circle cx="10" cy="18" r="2"/>',
          3: '<rect x="7" y="7" width="10" height="10" rx="1"/><path d="M9 3v4M15 3v4M9 17v4M15 17v4M3 9h4M3 15h4M17 9h4M17 15h4"/>',
          4: '<path d="M14.7 6.3a4 4 0 0 0-5.4 5.4l-5 5a1.5 1.5 0 0 0 2.1 2.1l5-5a4 4 0 0 0 5.4-5.4l-2.2 2.2-2.1-2.1 2.2-2.2z"/>',
        };
        const holder = document.createElement('div');
        Object.assign(holder.style, {
          position: 'absolute', left: '0', right: '0', top: Math.round(14 * SCALE) + 'px',
          display: 'flex', justifyContent: 'center', pointerEvents: 'none',
        });
        const sz = Math.max(14, Math.round(24 * SCALE));
        holder.innerHTML = '<svg width="' + sz + '" height="' + sz + '" viewBox="0 0 24 24" fill="none" stroke="' + ic + '" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round">' + (paths[Number(f.icon)] || paths[0]) + '</svg>';
        d.appendChild(holder);
      }
      if (Array.isArray(f.text_box) && f.text_box.length === 4) {
        d.style.alignItems = 'flex-end';
        d.style.paddingBottom = Math.round(16 * SCALE) + 'px';
      }
      return;
    }
    /* The PNG carries a vertical ramp: image_symbol._render_rounded paints
       top = mix(fill, white, shade) fading into bottom = mix(fill, black,
       shade). Drawing a flat fill here made the design view promise a dead
       slab while the pasted panel showed a raised face - the two must be the
       same picture, so the same two stops are reproduced. */
    const shade = Math.max(0, Math.min(1, Number(
      st.shade !== undefined ? st.shade : (f.shade !== undefined ? f.shade : 0))));
    if (shade > 0.001) {
      d.style.background = 'linear-gradient(to bottom, '
        + mixHex(fill, '#FFFFFF', shade) + ' 0%, '
        + fill + ' 50%, '
        + mixHex(fill, '#000000', shade) + ' 100%)';
    } else {
      d.style.background = fill;
    }
    d.style.borderRadius = ((Number(f.radius) || 0) * SCALE) + 'px';
    d.style.border = Math.max(1, Math.round((Number(
      st.border_width !== undefined ? st.border_width : (f.border_width || 1))) * SCALE))
      + 'px solid ' + rim;
    return;
  }
  if (look.frame) {
    const f = look.frame;
    const px = Math.max(1, Math.round((Number(f.width) || 1) * SCALE));
    d.style.boxSizing = 'border-box';
    d.style.background = f.inner || '#FFFFFF';
    d.style.border = px + 'px solid ' + (f.color || '#D8E2EF');
    if (Number(f.radius)) d.style.borderRadius = (Number(f.radius) * SCALE) + 'px';
    return;
  }
  /* The payload draws every unframed native fragment with stroke="none": a
     white value box sits on a white card and only the number shows. The
     default .ctrl border made the design view promise a framed square that
     Haiwell would never paint, so when a template declares no stroke the
     border takes the fill colour instead - the preview stays a likeness, not
     an embellishment. */
  d.style.borderColor = look.stroke || look.fill || 'transparent';
}

function styleCaption(txt, look, c) {
  if (!look) return;
  if (look.textColor) txt.style.color = look.textColor;
  const size = parseFloat(look.fontSize);
  /* Native font size is in artboard units; SCALE maps it to screen px. Text
     controls need the true size (their whole point is being checkable by eye),
     other types keep a legible floor so a 9px caption is still readable. */
  const floor = (c && c.type === 'TxtBlock') ? 6 : 9;
  txt.style.fontSize = (Number.isFinite(size) ? Math.max(floor, Math.round(size * SCALE)) : 11) + 'px';
  if (look.bold) txt.style.fontWeight = '700';
  if (look.align) txt.style.textAlign = look.align;
  if (c && c.type === 'TxtBlock') {
    txt.style.width = '100%';
    txt.style.lineHeight = '1.05';
  }
}

/* A native table is ONE control, not a grid of text boxes. The design view has
   to say so: tab strip, header band, rows and scroll bars are all drawn inside
   a single selectable object, and every colour comes from the control's own
   HwTableStyle property. Drawing it as loose <div>s was exactly the mistake
   that produced "这不是原生控件啊，这是你自己生成的" (2026-11-21). */
const NATIVE_TABLE_COLUMNS = [
  ['报警时间', 11], ['数值', 7], ['报警内容', 20],
  ['类型', 12], ['变量名', 15], ['确认时间', 10],
];
/* The widths the payload actually uses live in HWAlarmContent, keyed by the
   control's own names. Read them so the design view and the paste agree. */
const NATIVE_TABLE_KEYS = [
  'AlarmTime', 'AlarmValue', 'AlarmText',
  'AlarmType', 'VarFullName', 'ConfirmTime',
];

function nativeTableNode(c) {
  const s = c.table_style || {};
  const pick = (k, dflt) => s[k] || dflt;
  const border = pick('BorderColorHexStr', '#000000');
  const fill = pick('FillColorHexStr', '#FFFFFF');
  const line = pick('LineColorHexStr', '#000000');
  const headBg = pick('HeaderColorHexStr', '#66C0FF');
  const headFg = pick('HeaderTxtColorHexStr', '#000000');
  const bodyFg = pick('TxtColorHexStr', '#000000');
  const tabBg = pick('TitleBackColorHexStr', '#FFFF80');
  const tabFg = pick('TitleTxtColorHexStr', '#000000');
  const tabEdge = pick('TitleBorderColorHexStr', '#C9C9C9');
  const alarmFg = pick('HwAlarmingColor', '#FF0000');
  const ackFg = pick('HwAlarmConfirmColor', '#FF9900');
  const hfs = Math.max(8, Math.round((Number(s.HeaderFontSize) || 14) * SCALE));
  const ifs = Math.max(7, Math.round((Number(s.InnerFontSize) || 12) * SCALE));
  const columns = NATIVE_TABLE_COLUMNS.map(([label, fallback], i) => {
    const declared = Number((c.columns || {})[NATIVE_TABLE_KEYS[i]]);
    return [label, Number.isFinite(declared) && declared > 0 ? declared : fallback];
  });

  const d = document.createElement('div');
  d.className = 'ctrl native-table' + (SELECTED === c.id ? ' sel' : '');
  Object.assign(d.style, {
    display: 'flex', flexDirection: 'column', boxSizing: 'border-box',
    background: fill, border: '1px solid ' + border, overflow: 'hidden',
  });

  /* Tab strip. Only the first tab is "selected", which is what the captured
     symbol draws: one yellow tab and three bare captions. */
  const tabBar = document.createElement('div');
  Object.assign(tabBar.style, {
    display: 'flex', alignItems: 'stretch', flex: '0 0 auto',
    borderBottom: '1px solid ' + line,
  });
  [['实时报警', 1], ['未确认', 0], ['已确认', 0], ['历史', 0]].forEach(([label, on]) => {
    const t = document.createElement('span');
    t.textContent = label;
    Object.assign(t.style, {
      padding: '1px ' + Math.max(3, Math.round(8 * SCALE)) + 'px',
      display: 'flex', alignItems: 'center', whiteSpace: 'nowrap',
      fontSize: ifs + 'px',
      background: on ? tabBg : 'transparent',
      color: on ? tabFg : bodyFg,
      border: on ? '1px solid ' + tabEdge : '1px solid transparent',
      borderBottom: on ? 'none' : '1px solid transparent',
      marginBottom: on ? '-1px' : '0',
    });
    tabBar.appendChild(t);
  });
  d.appendChild(tabBar);

  const grid = document.createElement('div');
  Object.assign(grid.style, {
    display: 'flex', flexDirection: 'column', flex: '1 1 auto', minHeight: '0',
  });

  const head = document.createElement('div');
  Object.assign(head.style, {
    display: 'flex', flex: '0 0 auto', background: headBg, color: headFg,
    fontSize: hfs + 'px', fontWeight: '700', borderBottom: '1px solid ' + line,
  });
  columns.forEach(([label, weight], i) => {
    const cell = document.createElement('span');
    cell.textContent = label;
    Object.assign(cell.style, {
      flex: String(weight), padding: '1px 5px', overflow: 'hidden',
      whiteSpace: 'nowrap', textOverflow: 'ellipsis',
      borderRight: i < columns.length - 1 ? '1px solid ' + line : 'none',
    });
    head.appendChild(cell);
  });
  grid.appendChild(head);

  /* Two sample rows in the real alarm colours, then empty rows - exactly how
     the symbol's own design-time snapshot looks. */
  const rows = [
    ['2026-11-21 10:24:05', '2', '1#加药泵过载', '报警', 'Alarm_Pump1', '', alarmFg],
    ['2026-11-21 10:19:32', '3', '2#搅拌机变频故障', '已确认', 'Alarm_Mix2', '10:21', ackFg],
  ];
  const rowCount = Math.max(3, Math.floor((c.rect[3] - c.rect[1] - 40) / 26));
  for (let r = 0; r < rowCount; r += 1) {
    const data = rows[r];
    const row = document.createElement('div');
    Object.assign(row.style, {
      display: 'flex', flex: '1 1 0', minHeight: '0',
      borderBottom: r < rowCount - 1 ? '1px solid ' + line : 'none',
      color: data ? data[6] : bodyFg, fontSize: ifs + 'px',
    });
    columns.forEach(([, weight], i) => {
      const cell = document.createElement('span');
      cell.textContent = data ? (data[i] || '') : '';
      Object.assign(cell.style, {
        flex: String(weight), padding: '1px 5px', overflow: 'hidden',
        whiteSpace: 'nowrap', textOverflow: 'ellipsis',
        borderRight: i < columns.length - 1 ? '1px solid ' + line : 'none',
      });
      row.appendChild(cell);
    });
    grid.appendChild(row);
  }
  d.appendChild(grid);

  /* Scroll bars are part of the control (ScrollBars default 0 = both shown). */
  const bar = Math.max(3, Math.round(6 * SCALE));
  const vBar = document.createElement('div');
  Object.assign(vBar.style, {
    position: 'absolute', top: '0', right: '0', bottom: bar + 'px',
    width: bar + 'px', background: line, opacity: '0.35',
  });
  const hBar = document.createElement('div');
  Object.assign(hBar.style, {
    position: 'absolute', left: '0', right: bar + 'px', bottom: '0',
    height: bar + 'px', background: line, opacity: '0.35',
  });
  d.append(vBar, hBar);

  d.appendChild(copyBadge(c));
  d.onclick = (event) => { event.stopPropagation(); selectNode(c); };
  return place(d, c);
}

function plainNode(c) {
  if (c.type === 'HWAlarmTableControlNew') return nativeTableNode(c);
  const d = document.createElement('div');
  d.className = 'ctrl' + (SELECTED === c.id ? ' sel' : '');
  /* A TxtBlock is bare text in the artboard; drawing a box around it would
     hide exactly the alignment a caption needs to be checked for. */
  if (c.type === 'TxtBlock') d.classList.add('text-only');
  /* A bit lamp is a round lens in Haiwell. Without this it reads as an empty
     box with the control id inside, which looks like a broken paste. */
  if (c.type === 'BitLamp' || c.type === 'WordLamp') d.classList.add('lamp');
  const look = nativeLook(c);
  const kind = document.createElement('span');
  kind.className = 'kind';
  kind.textContent = c.type;
  d.appendChild(kind);
  paintNative(d, look, c);

  /* Demo mode keeps the design view readable while allowing local play:
     a numeric control becomes an input, a bit control becomes a toggle.
     Neither value is ever sent anywhere. */
  if (DEMO.on && isNumeric(c.type)) {
    d.classList.add('demo');
    const input = document.createElement('input');
    input.className = 'demo-input';
    input.value = String(DEMO.values[c.id] ?? c.text ?? '');
    input.onclick = (event) => event.stopPropagation();
    input.onchange = () => {
      const raw = input.value.trim();
      const num = parseFloat(raw);
      DEMO.values[c.id] = Number.isFinite(num) ? num : raw;
      renderDemoState();
      setStatus('演示值 ' + c.id + ' = ' + DEMO.values[c.id] + '（仅网页，未写入载荷）。', 'ok');
    };
    input.onkeydown = (event) => {
      if (event.key === 'Enter') { event.preventDefault(); input.blur(); }
    };
    d.appendChild(input);
    d.appendChild(copyBadge(c));
    return place(d, c);
  }
  if (DEMO.on && isBit(c.type)) {
    const value = Number(DEMO.values[c.id]) ? 1 : 0;
    d.classList.add('demo', 'bit');
    d.classList.toggle('on', !!value);
    const txt = document.createElement('span');
    txt.className = 'txt';
    txt.textContent = c.text || c.id;
    styleCaption(txt, look, c);
    const chip = document.createElement('span');
    chip.className = 'demo-chip';
    chip.textContent = String(value);
    d.append(txt, chip, copyBadge(c));
    d.onclick = (event) => {
      event.stopPropagation();
      DEMO.values[c.id] = value ? 0 : 1;
      renderCanvas(); renderDemoState();
    };
    return place(d, c);
  }

  const txt = document.createElement('span');
  txt.className = 'txt';
  /* Fall back to the id only where the id is the useful label. Writing it
     inside a lamp lens or a blank button would fake text the payload lacks. */
  txt.textContent = c.text || (c.type === 'TxtBlock' ? c.id : '');
  styleCaption(txt, look, c);
  d.appendChild(txt);
  if (c.variable && c.variable.name) {
    const v = document.createElement('span');
    v.className = 'kind';
    v.textContent = '· ' + c.variable.name;
    d.appendChild(v);
  }
  d.appendChild(copyBadge(c));
  d.onclick = (event) => {
    event.stopPropagation();
    if (DRAG_JUST_ENDED) return;
    selectNode(c);
  };
  d.ondblclick = (event) => {
    event.stopPropagation();
    if (DEMO.on) return;
    selectNode(c);
    const inp = $('#p-text');
    if (inp && !$('#p-text-row').hidden) { inp.focus(); inp.select(); }
  };
  enableDrag(d, c);
  return place(d, c);
}

/* Direct mouse drag-to-move for every non-board control (devices, pipes, text, buttons, lamps). */
let DRAG_JUST_ENDED = false;

function enableDrag(d, c) {
  if (isBoardNode(c)) return;
  d.classList.add('draggable');
  d.onmousedown = (event) => {
    if (event.button !== 0 || DEMO.on || BUSY) return;
    if (event.target && event.target.closest && event.target.closest('.copy-badge')) return;
    event.preventDefault();
    event.stopPropagation();
    const dims = canvasDims();
    const [x0, y0, x1, y1] = c.rect;
    const w = x1 - x0, h = y1 - y0;
    const startX = event.clientX, startY = event.clientY;
    const lb = c.image_face && c.image_face.shape === 'lamp' ? lampBox(c) : null;
    const offX = lb ? (lb.x - x0) : 0;
    const offY = lb ? (lb.y - y0) : 0;
    let moved = false;
    let curX = x0, curY = y0;

    const onMove = (ev) => {
      const dxPx = ev.clientX - startX;
      const dyPx = ev.clientY - startY;
      if (!moved && Math.hypot(dxPx, dyPx) < 3) return;
      if (!moved) {
        moved = true;
        d.classList.add('dragging');
      }
      curX = Math.max(0, Math.min(dims.w - w, Math.round(x0 + dxPx / SCALE)));
      curY = Math.max(0, Math.min(dims.h - h, Math.round(y0 + dyPx / SCALE)));
      d.style.left = ((curX + offX) * SCALE) + 'px';
      d.style.top = ((curY + offY) * SCALE) + 'px';
      if (SELECTED === c.id) {
        if ($('#p-x')) $('#p-x').value = curX;
        if ($('#p-y')) $('#p-y').value = curY;
      }
    };

    const onUp = () => {
      window.removeEventListener('mousemove', onMove);
      window.removeEventListener('mouseup', onUp);
      d.classList.remove('dragging');
      if (!moved) return;
      DRAG_JUST_ENDED = true;
      setTimeout(() => { DRAG_JUST_ENDED = false; }, 60);
      if (curX === x0 && curY === y0) return;
      SELECTED = c.id;
      const newRect = [curX, curY, curX + w, curY + h];
      const next = clone(PATCHES);
      const existing = next.find((p) => p.id === c.id);
      if (existing) existing.set.rect = newRect;
      else next.push({ id: c.id, set: { rect: newRect } });
      commit(next);
    };

    window.addEventListener('mousemove', onMove);
    window.addEventListener('mouseup', onUp);
  };
}

/* The board is the static layer, so the design view must show it: without the
   artwork the slot frames cannot be checked by eye. A missing file says so.
   `is_part` marks a cut-out device graphic (tank / pump / valve / pipe) that
   keeps its own picture but is an ordinary draggable Shape, not the board. */
function boardNode(c) {
  const part = !!c.is_part;
  const d = document.createElement('div');
  d.className = 'ctrl board' + (part ? ' part' : '') + (SELECTED === c.id ? ' sel' : '');
  const img = document.createElement('img');
  img.className = 'board-img';
  img.alt = '';
  img.draggable = false;
  img.src = '/asset/' + String(c.picture).split('/').map(encodeURIComponent).join('/');
  const tag = document.createElement('span');
  tag.className = 'board-tag';
  tag.textContent = (part ? '图形 ' : '底图 ') + c.picture;
  img.onerror = () => {
    d.classList.add('missing');
    tag.textContent = (part ? '图形不可用 ' : '底图不可用 ') + c.picture
      + '（检查 session 的 asset_root）';
  };
  d.appendChild(img);
  d.appendChild(tag);
  d.appendChild(copyBadge(c));
  d.onclick = (event) => {
    event.stopPropagation();
    if (DRAG_JUST_ENDED) return;
    selectNode(c);
  };
  if (part) enableDrag(d, c);
  return place(d, c);
}

/* Only the full-page board sinks behind everything else; parts keep model order
   so a tank still sits above its pipes. */
function isBoardNode(c) { return !!c.picture && !c.is_part; }

/* Animated SVG pipe flow preview layer (design view only; never enters svgdata). */
function syncFlowToggle() {
  let wrap = $('#flow-toggle-wrap');
  const host = $('#outlines') && $('#outlines').closest('.edit-group');
  if (!wrap && host) {
    wrap = document.createElement('label');
    wrap.id = 'flow-toggle-wrap';
    wrap.className = 'inline';
    wrap.hidden = true;
    const cb = document.createElement('input');
    cb.id = 'flow-toggle';
    cb.type = 'checkbox';
    cb.checked = FLOW_ON;
    cb.onchange = () => { FLOW_ON = cb.checked; renderCanvas(); };
    wrap.append(cb, document.createTextNode(' 管道流动'));
    host.insertBefore(wrap, host.firstChild);
  }
  const paths = (FLOW_DATA && FLOW_DATA.pages && PAGE) ? FLOW_DATA.pages[PAGE.id] : null;
  if (wrap) wrap.hidden = !(Array.isArray(paths) && paths.length > 0);
}

function buildFlowOverlay(pageId) {
  if (!FLOW_ON) return null;
  const items = FLOW_DATA && FLOW_DATA.pages && FLOW_DATA.pages[pageId];
  if (!Array.isArray(items) || !items.length) return null;
  const NS = 'http://www.w3.org/2000/svg';
  const dims = canvasDims();
  const svg = document.createElementNS(NS, 'svg');
  svg.setAttribute('class', 'flow-overlay');
  svg.setAttribute('viewBox', '0 0 ' + dims.w + ' ' + dims.h);
  svg.setAttribute('aria-hidden', 'true');
  for (const item of items) {
    if (!Array.isArray(item.points) || item.points.length < 2) continue;
    const pts = item.points.map((p) => Number(p[0]) + ',' + Number(p[1])).join(' ');
    const w = Math.max(1.8, Number(item.width) || 3);
    const dur = Math.max(0.45, Number(item.speed) || 1.3) + 's';
    const color = /^#[0-9A-Fa-f]{6}$/.test(item.color || '') ? item.color : '#38E0FF';
    const glow = /^#[0-9A-Fa-f]{6}$/.test(item.glow || '') ? item.glow : color;

    const pGlow = document.createElementNS(NS, 'polyline');
    pGlow.setAttribute('class', 'flow-glow');
    pGlow.setAttribute('points', pts);
    pGlow.setAttribute('stroke', glow);
    pGlow.setAttribute('stroke-width', String((w + 3.6).toFixed(1)));
    svg.appendChild(pGlow);

    const pBeam = document.createElementNS(NS, 'polyline');
    pBeam.setAttribute('class', 'flow-beam');
    pBeam.setAttribute('points', pts);
    pBeam.setAttribute('stroke', color);
    pBeam.setAttribute('stroke-width', String(w.toFixed(1)));
    pBeam.style.setProperty('--flow-dur', dur);
    svg.appendChild(pBeam);

    const pCore = document.createElementNS(NS, 'polyline');
    pCore.setAttribute('class', 'flow-core');
    pCore.setAttribute('points', pts);
    pCore.setAttribute('stroke-width', String(Math.max(1.1, w * 0.42).toFixed(2)));
    pCore.style.setProperty('--flow-dur', dur);
    svg.appendChild(pCore);

    // Directional flow chevrons along straight segments longer than 44px.
    for (let i = 0; i < item.points.length - 1; i++) {
      const x1 = Number(item.points[i][0]), y1 = Number(item.points[i][1]);
      const x2 = Number(item.points[i + 1][0]), y2 = Number(item.points[i + 1][1]);
      const dx = x2 - x1, dy = y2 - y1;
      const len = Math.hypot(dx, dy);
      if (len < 44) continue;
      const ux = dx / len, uy = dy / len;
      const nx = -uy, ny = ux;
      const count = Math.max(1, Math.min(4, Math.floor(len / 88)));
      for (let k = 1; k <= count; k++) {
        const t = k / (count + 1);
        const cx = x1 + dx * t, cy = y1 + dy * t;
        const tipX = cx + ux * 4.2, tipY = cy + uy * 4.2;
        const backX = cx - ux * 2.6, backY = cy - uy * 2.6;
        const p1x = backX + nx * 3.3, p1y = backY + ny * 3.3;
        const p2x = backX - nx * 3.3, p2y = backY - ny * 3.3;
        const tri = document.createElementNS(NS, 'polygon');
        tri.setAttribute('class', 'flow-arrow');
        tri.setAttribute('points',
          tipX.toFixed(1) + ',' + tipY.toFixed(1) + ' ' +
          p1x.toFixed(1) + ',' + p1y.toFixed(1) + ' ' +
          p2x.toFixed(1) + ',' + p2y.toFixed(1));
        tri.setAttribute('fill', '#FFFFFF');
        tri.setAttribute('stroke', glow);
        tri.setAttribute('stroke-width', '0.9');
        tri.style.setProperty('--flow-dur', dur);
        svg.appendChild(tri);
      }
    }
  }
  return svg;
}

function renderCanvas() {
  const dims = canvasDims();
  SCALE = Math.min(0.62, 720 / dims.w);
  const h1Small = document.querySelector('h1 small');
  if (h1Small) h1Small.textContent = dims.w + ' × ' + dims.h;
  document.title = '海为 svgdata 画面导入 · ' + dims.w + '×' + dims.h;
  const box = $('#canvas');
  box.innerHTML = '';
  box.style.width = Math.round(dims.w * SCALE) + 'px';
  box.style.height = Math.round(dims.h * SCALE) + 'px';
  box.classList.toggle('outlines', $('#outlines').checked);
  box.classList.toggle('demo-on', DEMO.on);
  syncFlowToggle();
  const ordered = MODEL.components.slice()
    .sort((a, b) => (isBoardNode(b) ? 1 : 0) - (isBoardNode(a) ? 1 : 0));
  const flowSvg = PAGE ? buildFlowOverlay(PAGE.id) : null;
  const lastPicIdx = ordered.reduce((acc, c, i) => (c.picture ? i : acc), -1);
  ordered.forEach((c, i) => {
    box.appendChild(c.picture ? boardNode(c) : plainNode(c));
    if (flowSvg && i === lastPicIdx) box.appendChild(flowSvg);
  });
  if (flowSvg && lastPicIdx < 0) box.appendChild(flowSvg);
  const types = new Set(MODEL.components.map((c) => c.type));
  $('#counts').textContent = MODEL.components.length + ' 个控件 / ' + types.size + ' 种原生类型';
}

function renderLayers() {
  const box = $('#layer-list');
  const filter = $('#filter').value;
  box.innerHTML = '';
  MODEL.components.forEach((c) => {
    if (filter !== 'all' && c.type !== filter) return;
    const row = document.createElement('div');
    row.className = 'layer-row';

    const b = document.createElement('button');
    b.type = 'button';
    b.className = 'layer-pick' + (SELECTED === c.id ? ' active' : '');
    const head = document.createElement('span');
    head.textContent = c.id + ' · ' + (TYPE_LABELS[c.type] || c.type) +
      (PATCHES.some((p) => p.id === c.id) ? ' ✎' : '');
    b.appendChild(head);
    if (c.variable && c.variable.name) {
      const v = document.createElement('span');
      v.className = 'layer-var';
      v.textContent = '变量 ' + c.variable.name;
      b.appendChild(v);
    }
    b.onclick = () => selectNode(c);

    const copy = document.createElement('button');
    copy.type = 'button';
    copy.className = 'layer-copy';
    copy.textContent = '复制';
    copy.title = '只复制「' + c.id + '」这一个控件（载荷只有它）';
    copy.onclick = () => { selectNode(c); copyOne(c.id); };

    row.append(b, copy);
    box.appendChild(row);
  });
}

function refreshFilter() {
  const sel = $('#filter');
  const currentValue = sel.value;
  const types = [...new Set(MODEL.components.map((c) => c.type))].sort();
  const options = [['all', '全部类型']].concat(types.map((t) => [t, (TYPE_LABELS[t] || t)]));
  sel.replaceChildren(...options.map(([value, label]) => {
    const o = document.createElement('option');
    o.value = value; o.textContent = label;
    return o;
  }));
  sel.value = types.includes(currentValue) ? currentValue : 'all';
}

/* ---------------------------------------------------------------- property */

const current = () => MODEL.components.find((c) => c.id === SELECTED);
const patchOf = (id) => PATCHES.find((p) => p.id === id);

function colorRow(from, to) {
  const row = document.createElement('div');
  row.className = 'color-row';
  const a = document.createElement('input');
  a.type = 'text'; a.className = 'c-from'; a.placeholder = '#C7E1F0';
  a.value = from || ''; a.maxLength = 7;
  const arrow = document.createElement('span');
  arrow.textContent = '→';
  const b = document.createElement('input');
  b.type = 'color'; b.className = 'c-to';
  b.value = /^#[0-9A-Fa-f]{6}$/.test(to || '') ? to : '#2E68AA';
  const del = document.createElement('button');
  del.type = 'button'; del.className = 'mini'; del.textContent = '删除';
  del.onclick = () => { row.remove(); markDirty(); };
  for (const el of [a, b]) el.addEventListener('input', markDirty);
  row.append(a, arrow, b, del);
  return row;
}

function fillTemplateOptions(type, template) {
  const available = (CFG.templates_by_type || {})[type] || [];
  const sel = $('#p-template');
  sel.replaceChildren(...['auto'].concat(available).map((value) => {
    const o = document.createElement('option');
    o.value = value;
    o.textContent = value === 'auto' ? 'auto（默认模板）' : value;
    return o;
  }));
  sel.value = (value => (available.includes(value) || value === 'auto') ? value : 'auto')(template);
}

async function loadPalette(c) {
  const token = ++PALETTE_TOKEN;
  const box = $('#p-palette');
  box.replaceChildren();
  $('#p-palette-state').textContent = '读取模板配色…';
  try {
    const qs = new URLSearchParams({ template: c.template || 'auto', type: c.type });
    const response = await fetch('/api/palette?' + qs.toString());
    const data = await response.json();
    if (token !== PALETTE_TOKEN) return;
    if (!response.ok) throw new Error(data.error || 'palette failed');
    $('#p-palette-state').textContent = data.colors.length + ' 色 · ' + data.template;
    data.colors.forEach(({ hex, count }) => {
      const b = document.createElement('button');
      b.type = 'button';
      b.className = 'swatch';
      b.style.background = hex;
      b.title = hex + ' 出现 ' + count + ' 次（点击填入替换行）';
      b.onclick = () => {
        $('#p-colors').append(colorRow(hex, '#2E68AA'));
        markDirty();
      };
      box.appendChild(b);
    });
  } catch (error) {
    if (token === PALETTE_TOKEN) $('#p-palette-state').textContent = '配色不可用：' + error.message;
  }
}

function fillProps() {
  const c = current();
  $('#props').hidden = !c;
  if (!c) return;
  $('#p-id').textContent = c.id;
  $('#p-type').textContent = '原生类型 ' + (TYPE_LABELS[c.type] || c.type) +
    ' · 模板 ' + (c.template || 'auto');

  const tsel = $('#p-type-select');
  tsel.replaceChildren(...(CFG.native_types || []).map((t) => {
    const o = document.createElement('option');
    o.value = t;
    o.textContent = (TYPE_LABELS[t] || t) + ' · ' + t;
    return o;
  }));
  tsel.value = c.type;
  fillTemplateOptions(c.type, c.template);

  $('#p-text-row').hidden = c.type === 'HWBoard4';
  $('#p-text').value = c.text || '';

  /* Typography is a real payload field for TxtBlock (font-size / text-color /
     text-anchor / font-weight all live on the same <textBlock> node), so it is
     editable here instead of being frozen into a picture. */
  const styleRow = $('#p-txtstyle-row');
  styleRow.hidden = c.type !== 'TxtBlock';
  if (!styleRow.hidden) {
    $('#p-font').value = c.font_size || 12;
    $('#p-fontcolor').value = (c.text_color || '#243b58').toLowerCase();
    $('#p-align').value = c.align || 'left';
    $('#p-bold').value = c.bold ? '1' : '0';
  }

  $('#p-picture-row').hidden = !(c.type === 'HWBoard4' || 'picture' in c);
  $('#p-picture').value = c.picture || '';

  $('#p-x').value = c.rect[0];
  $('#p-y').value = c.rect[1];
  $('#p-w').value = c.rect[2] - c.rect[0];
  $('#p-h').value = c.rect[3] - c.rect[1];

  const patch = patchOf(c.id);
  const colors = (patch && patch.set && patch.set.colors) || c.colors || {};
  const box = $('#p-colors');
  box.replaceChildren(...Object.entries(colors).map(([from, to]) => colorRow(from, to)));

  const variable = c.variable || {};
  $('#p-var-name').value = variable.name || '';
  $('#p-var-kind').value = variable.kind || varKindFor(c.type);

  $('#p-keys').value = (c.unbound_variable_keys || []).join(', ') || '（该类型无候选变量键）';
  $('#p-error').textContent = '';
  EDIT_DIRTY = false;
  loadPalette(c);
}

function markDirty() {
  EDIT_DIRTY = true;
  $('#p-error').textContent = '有未应用的修改';
  $('#draft-state').textContent = '当前属性尚未应用';
}

function collectColors() {
  const out = {};
  for (const row of document.querySelectorAll('#p-colors .color-row')) {
    const raw = row.querySelector('.c-from').value.trim();
    if (!raw) continue;
    const from = raw.toUpperCase();
    const to = row.querySelector('.c-to').value.toUpperCase();
    if (!HWPreview.hex(from)) throw new Error('原色须写成 #RRGGBB：' + raw);
    out[from] = to;
  }
  return out;
}

function snapshot() {
  const c = current();
  if (!c) throw new Error('请先在画布或清单中点选一个控件。');
  const num = (id, label) => {
    const raw = $('#' + id).value.trim();
    if (!raw) throw new Error(label + ' 不能为空。');
    return Number(raw);
  };
  const dims = canvasDims();
  const rect = HWPreview.rect(num('p-x', 'X'), num('p-y', 'Y'),
    num('p-w', '宽度'), num('p-h', '高度'), dims.w, dims.h);
  const set = { rect };
  const type = $('#p-type-select').value;
  if (type && type !== c.type) set.type = type;
  const template = $('#p-template').value;
  if (template) set.template = template;
  if (!$('#p-text-row').hidden) set.text = $('#p-text').value;
  if (!$('#p-picture-row').hidden) set.picture = $('#p-picture').value.trim();
  if (!$('#p-txtstyle-row').hidden) {
    const size = Number($('#p-font').value);
    if (!Number.isFinite(size) || size < 6 || size > 72) {
      throw new Error('字号须在 6～72 之间。');
    }
    set.font_size = Math.round(size);
    set.text_color = $('#p-fontcolor').value.toUpperCase();
    set.align = $('#p-align').value;
    set.bold = $('#p-bold').value === '1';
  }

  const colors = collectColors();
  if (Object.keys(colors).length || Object.keys(c.colors || {}).length) {
    set.colors = colors;
  }
  const varName = $('#p-var-name').value.trim();
  set.variable = varName ? { name: varName, kind: $('#p-var-kind').value } : null;
  return { id: c.id, set };
}

async function applyEdits() {
  try {
    const patch = snapshot();
    const next = PATCHES.filter((p) => p.id !== patch.id).concat([patch]);
    await commit(next);
  } catch (error) {
    $('#p-error').textContent = error.message;
    setStatus(error.message, 'bad');
  }
}

/* ------------------------------------------------------------------- pages */

function renderPageCards() {
  const box = $('#page-cards');
  box.innerHTML = '';
  CFG.catalog.pages.forEach((p) => {
    const card = document.createElement('div');
    card.className = 'page-card' + (PAGE && p.id === PAGE.id ? ' active' : '');

    const check = document.createElement('input');
    check.type = 'checkbox';
    check.checked = PAGE_META.selected.includes(p.id);
    check.disabled = BUSY;
    check.setAttribute('aria-label', '批量处理 ' + pageName(p));
    check.onchange = () => {
      PAGE_META.selected = check.checked
        ? [...new Set(PAGE_META.selected.concat([p.id]))]
        : PAGE_META.selected.filter((id) => id !== p.id);
      saveMeta();
      renderPageCards();
    };

    const button = document.createElement('button');
    button.type = 'button';
    button.textContent = pageName(p);
    button.disabled = BUSY;
    button.dataset.pageId = p.id;
    button.onclick = () => switchPage(p.id).catch((e) => setStatus(e.message, 'bad'));

    const badge = document.createElement('span');
    badge.className = 'page-badge';
    const modifications = PAGE && p.id === PAGE.id ? PATCHES.length
      : (PAGE_CACHE[p.id] ? PAGE_CACHE[p.id].patches.length : 0);
    badge.textContent = modifications ? '✎' + modifications : '';

    card.append(check, button, badge);
    box.appendChild(card);
  });
  $('#page-selection-count').textContent =
    '已选 ' + PAGE_META.selected.length + ' / ' + CFG.catalog.pages.length + ' 页';
  $('#page-alias').value = PAGE ? (PAGE_META.names[PAGE.id] || '') : '';
}

async function switchPage(pageId, first) {
  if (!first) {
    if (EDIT_DIRTY) { setStatus('请先应用当前修改，再切换页面。', 'bad'); return; }
    if (BUSY) return;
    PAGE_CACHE[PAGE.id] = {
      patches: clone(PATCHES), history: clone(HISTORY), hindex: HINDEX, selected: SELECTED
    };
  }
  PAGE = CFG.catalog.pages.find((p) => p.id === pageId) || CFG.catalog.pages[0];
  BASE = clone(PAGE.model);
  MODEL = clone(PAGE.model);
  SELECTED = null;
  PATCHES = [];
  HISTORY = [[]];
  HINDEX = 0;
  EDIT_DIRTY = false;
  $('#props').hidden = true;
  if (DEMO.on) { DEMO.values = Object.create(null); ensureDemo(); }
  renderPageCards();
  refreshFilter();
  renderCanvas();
  renderLayers();

  const cached = PAGE_CACHE[PAGE.id];
  if (cached) {
    SELECTED = cached.selected;
    await commit(cached.patches, false);
    HISTORY = cached.history;
    HINDEX = cached.hindex;
  } else {
    const saved = readDraft();
    if (saved && saved.length) {
      await commit(saved, false);
      setStatus('已恢复「' + pageName(PAGE) + '」的本地草稿，共 ' + saved.length + ' 个控件。', 'ok');
    } else {
      saveDraft();
      setStatus('页面「' + pageName(PAGE) + '」已载入；修订 ' + MODEL.revision, 'ok');
    }
  }
  renderDemoState();
  refreshButtons();
}

/* -------------------------------------------------------------------- copy */

async function run(path, label, selection, options) {
  if (EDIT_DIRTY) {
    setStatus('请先应用当前属性修改，再复制。', 'bad');
    return;
  }
  setStatus(label + '…');
  try {
    const body = {
      revision: BASE.revision, page_id: PAGE.id,
      patches: PATCHES, sequence: await sequence()
    };
    if (selection) body.selection = selection;
    if (options && options.include_board === false) body.include_board = false;
    const result = await api(path, body);
    showResult(result.report || result);
    if (result.receipt) {
      setStatus('已写入剪贴板：svgdata / ' + result.receipt.bytes +
        ' B / 全字节回读一致 / SHA ' + result.receipt.sha256.slice(0, 16) +
        '…。请到海为画布按 Ctrl+V（原厂验收未验证）。', 'ok');
    } else {
      setStatus('结构检查完成，未写剪贴板：' +
        (result.report ? result.report.control_count + ' 控件 / ' +
          result.report.payload_bytes + ' B' : 'ok') + '。原厂验收未验证。', 'ok');
    }
  } catch (error) {
    showResult({ error: String(error.message || error) });
    setStatus(label + '失败：' + error.message, 'bad');
  }
}

/* ------------------------------------------------------------ batch output */

async function patchesFor(page) {
  if (PAGE && page.id === PAGE.id) return clone(PATCHES);
  const cached = PAGE_CACHE[page.id];
  if (cached) return clone(cached.patches);
  try {
    const raw = localStorage.getItem(draftKeyFor(page.model.revision));
    if (!raw) return [];
    const draft = JSON.parse(raw);
    return Array.isArray(draft.patches) ? draft.patches : [];
  } catch (error) {
    return [];
  }
}

async function checkSelectedPages() {
  if (EDIT_DIRTY) { setStatus('请先应用当前属性修改，再批量检查。', 'bad'); return; }
  const pages = selectedPages();
  if (!pages.length) { setStatus('请先勾选至少一个页面。', 'bad'); return; }
  BUSY = true; refreshButtons();
  const rows = [];
  try {
    const seq = await sequence();
    for (const p of pages) {
      setStatus('检查 ' + pageName(p) + ' …');
      const patches = await patchesFor(p);
      try {
        const result = await api('/api/check', {
          revision: p.model.revision, page_id: p.id, patches, sequence: seq
        });
        rows.push({ page: pageName(p), id: p.id, patches: patches.length,
          controls: result.report.control_count, bytes: result.report.payload_bytes,
          types: result.report.native_types.length, status: 'ok' });
      } catch (error) {
        rows.push({ page: pageName(p), id: p.id, patches: patches.length, status: '失败：' + error.message });
      }
    }
    showResult({ mode: '批量检查（未写剪贴板）', pages: rows, native_acceptance: 'unverified' });
    const ok = rows.filter((r) => r.status === 'ok').length;
    setStatus('批量检查完成：' + ok + '/' + rows.length + ' 页通过。原厂验收未验证。', ok === rows.length ? 'ok' : 'bad');
  } catch (error) {
    setStatus('批量检查失败：' + error.message, 'bad');
  } finally {
    BUSY = false; refreshButtons();
  }
}

async function copySelectedPages() {
  if (EDIT_DIRTY) { setStatus('请先应用当前属性修改，再批量复制。', 'bad'); return; }
  const pages = selectedPages();
  if (!pages.length) { setStatus('请先勾选至少一个页面。', 'bad'); return; }
  QUEUE = { pages, index: 0 };
  $('#batch-note').textContent = '批量队列已建立：' + pages.length + ' 页。';
  await copyQueueStep();
}

async function copyQueueStep() {
  if (!QUEUE) return;
  const page = QUEUE.pages[QUEUE.index];
  BUSY = true; refreshButtons();
  try {
    setStatus('生成第 ' + (QUEUE.index + 1) + '/' + QUEUE.pages.length + ' 张：' + pageName(page) + ' …');
    const body = {
      revision: page.model.revision, page_id: page.id,
      patches: await patchesFor(page), sequence: await sequence()
    };
    const result = await api('/api/copy', body);
    showResult(result.report || result);
    const last = QUEUE.index === QUEUE.pages.length - 1;
    $('#batch-note').textContent = last
      ? '最后一张（' + (QUEUE.index + 1) + '/' + QUEUE.pages.length + '，' + pageName(page) +
        '）已写入剪贴板；粘贴后本次批量结束。'
      : '第 ' + (QUEUE.index + 1) + '/' + QUEUE.pages.length + ' 张（' + pageName(page) +
        '）已写入剪贴板。请先在海为画布 Ctrl+V 粘贴，再点「下一张」。';
    setStatus('第 ' + (QUEUE.index + 1) + '/' + QUEUE.pages.length + ' 张已写入剪贴板：' +
      result.receipt.bytes + ' B（' + pageName(page) + '）。粘贴后点「下一张」。', 'ok');
    if (last) QUEUE = null;
  } catch (error) {
    setStatus('批量复制失败：' + error.message, 'bad');
    QUEUE = null;
  } finally {
    BUSY = false; refreshButtons();
  }
}

/* -------------------------------------------------------------------- boot */

function bind() {
  $('#prop-form').onsubmit = (event) => {
    event.preventDefault();
    applyEdits();
  };
  $('#p-type-select').onchange = () => {
    const value = $('#p-type-select').value;
    fillTemplateOptions(value, 'auto');
    markDirty();
  };
  $('#p-add-color').onclick = () => {
    $('#p-colors').append(colorRow('', '#2E68AA'));
    markDirty();
  };
  $('#revert-one').onclick = () => {
    if (!SELECTED) return;
    commit(PATCHES.filter((p) => p.id !== SELECTED));
  };
  $('#discard').onclick = () => commit([]);
  $('#undo').onclick = undo;
  $('#redo').onclick = redo;
  $('#outlines').onchange = () => $('#canvas').classList.toggle('outlines', $('#outlines').checked);
  $('#filter').onchange = renderLayers;
  $('#demo-mode').onchange = (event) => toggleDemo(event.target.checked);
  $('#demo-reset').onclick = () => {
    DEMO.values = Object.create(null);
    ensureDemo();
    renderCanvas();
    renderDemoState();
    showResult('演示值已恢复到构建设计值（仅网页，不涉及模型与载荷）。');
  };

  $('#page-alias').oninput = () => {
    if (!PAGE) return;
    const value = $('#page-alias').value.trim();
    if (value) PAGE_META.names[PAGE.id] = value;
    else delete PAGE_META.names[PAGE.id];
    saveMeta();
    renderPageCards();
  };
  $('#select-all-pages').onclick = () => {
    PAGE_META.selected = CFG.catalog.pages.map((p) => p.id);
    saveMeta(); renderPageCards();
  };
  $('#select-no-pages').onclick = () => {
    PAGE_META.selected = [];
    saveMeta(); renderPageCards();
  };
  $('#check-pages').onclick = checkSelectedPages;
  $('#copy-pages').onclick = copySelectedPages;
  $('#next-page').onclick = () => {
    if (!QUEUE) return;
    QUEUE.index += 1;
    if (QUEUE.index >= QUEUE.pages.length) { QUEUE = null; refreshButtons(); return; }
    copyQueueStep();
  };

  $('#export-draft').onclick = () => {
    if (EDIT_DIRTY) { setStatus('请先应用属性，再导出草稿。', 'bad'); return; }
    const blob = new Blob([JSON.stringify({
      schema: 'haiwell-editor-draft/1.0',
      revision: BASE.revision, page_id: PAGE.id,
      alias: PAGE_META.names[PAGE.id] || '', patches: PATCHES
    }, null, 2)], { type: 'application/json' });
    const url = URL.createObjectURL(blob);
    const a = document.createElement('a');
    a.href = url;
    a.download = '海为-' + pageName(PAGE) + '-局部修改草稿.json';
    a.click();
    setTimeout(() => URL.revokeObjectURL(url), 1000);
    setStatus('已导出当前页草稿（' + PATCHES.length + ' 个控件）。', 'ok');
  };
  $('#import-draft').onclick = () => {
    if (EDIT_DIRTY) { setStatus('请先应用当前修改，再导入草稿。', 'bad'); return; }
    $('#draft-file').click();
  };
  $('#draft-file').onchange = async () => {
    const file = $('#draft-file').files[0];
    if (!file) return;
    try {
      if (file.size > 512000) throw new Error('草稿文件超过 500KB。');
      const draft = JSON.parse(await file.text());
      if (draft.revision !== BASE.revision) throw new Error('草稿版本与本页不匹配。');
      if (!Array.isArray(draft.patches)) throw new Error('草稿缺少 patches。');
      await commit(draft.patches);
      setStatus('草稿已导入并应用（' + draft.patches.length + ' 个控件）。', 'ok');
    } catch (error) {
      setStatus('草稿未导入：' + error.message, 'bad');
    } finally {
      $('#draft-file').value = '';
    }
  };

  $('#check').onclick = () => run('/api/check', '检查结构');
  $('#copy-page').onclick = () => run('/api/copy', '复制整页（底图＋控件）');
  $('#copy-controls').onclick = copyControlsOnly;
  $('#copy-board').onclick = copyBoardOnly;
  $('#copy-selected').onclick = () => {
    if (!SELECTED) { setStatus('请先在画布或清单中点选一个控件。', 'bad'); return; }
    run('/api/copy', '复制选中控件', [SELECTED]);
  };
  $('#prop-form').addEventListener('input', markDirty);
  $('#prop-form').addEventListener('change', markDirty);
  window.addEventListener('keydown', (event) => {
    if (!(event.ctrlKey || event.metaKey)) return;
    if (event.key === 'z' && !event.shiftKey) { event.preventDefault(); undo(); }
    if (event.key === 'y' || (event.key === 'z' && event.shiftKey)) {
      event.preventDefault(); redo();
    }
  });
}

async function boot() {
  bind();
  try {
    const response = await fetch('/api/config');
    CFG = await response.json();
    if (!response.ok) throw new Error(CFG.error || 'config failed');
    FLOW_DATA = await fetch('/api/flow').then((r) => (r.ok ? r.json() : { pages: {} }))
      .catch(() => ({ pages: {} }));
    loadMeta();
    const query = new URLSearchParams(location.search);
    await switchPage(query.get('page') || CFG.pageId, true);
    if (query.get('demo') === '1') {
      $('#demo-mode').checked = true;
      SELECTED = null;
      $('#props').hidden = true;
      toggleDemo(true);
    }
    const wanted = query.get('select');
    if (wanted && MODEL.components.some((c) => c.id === wanted)) {
      SELECTED = wanted;
      renderCanvas(); renderLayers(); fillProps();
    }
    refreshButtons();
    setStatus(CFG.status + ' · 格式 ' + CFG.format + ' · 模板 ' + CFG.template_count +
      ' 份 · 原生类型 ' + CFG.native_types.length + ' 类 · 原厂验收：未验证', 'ok');
  } catch (error) {
    setStatus('连接失败：' + error.message, 'bad');
  }
}

boot();
