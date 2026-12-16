import { space } from './space.js';

const initial = { x: 0, y: 0, angle: 0, tint: '#ffffff' };
const same = (a, b) => Object.keys(initial).every((k) => a[k] === b[k]);
const summary = (v) => [v.x + ' mm', v.y + ' mm', v.angle + '°', v.tint === '#ffffff' ? '原色' : v.tint].join('  /  ');
function placement(row, values) {
  const m = structuredClone(row.placement);
  const r = values.angle * Math.PI / 180, c = Math.cos(r), s = Math.sin(r);
  for (let i = 0; i < 3; i++) {
    const a = m[0][i], b = m[1][i];
    m[0][i] = c*a-s*b;
    m[1][i] = s*a+c*b;
  }
  m[0][3] += values.x/1000;
  m[1][3] += values.y/1000;
  return m;
}
async function request(command) {
  const response = await fetch('furniture', command ? {
    method: 'POST', headers: {'Content-Type': 'application/json'}, body: JSON.stringify(command),
  } : { cache: 'no-store' });
  const result = await response.json().catch(() => ({}));
  if (!response.ok || (result && !result.head)) throw Error(result?.error || '无法核对版本，请检查文件后重开');
  return result;
}

export async function furnitureEditor(data, current) {
  const entry = document.getElementById('furniture');
  let state;
  try {
    state = await request();
  } catch {
    entry.hidden = false;
    entry.disabled = true;
    entry.textContent = '调整记录异常';
    return;
  }
  if (!state) return;
  const { ids } = state;
  const original = new Map(data.rows.map(r => [r.id, r]));
  entry.hidden = false;
  const dlg = document.createElement('dialog');
  dlg.className = 'furn';
  dlg.setAttribute('aria-label', '调整家具副本');
  dlg.innerHTML = `
    <div class="fn-head"><h2>调整家具</h2><span id="fn-source"></span>
      <div class="grow"></div><button id="fn-close">返回整屋 ×</button></div>
    <div class="fn-work">
      <div class="fn-view">
        <div id="fn-space"></div>
        <div class="glass fn-tools">
          <button id="fn-view">俯视</button><button id="fn-solo">单件</button>
          <button id="fn-focus">聚焦</button><button id="fn-compare">对照当前版</button>
        </div>
        <span id="fn-hint" class="glass">按住 Shift 拖动家具 · 普通拖动转动视角 · 滚轮缩放</span>
      </div>
      <div class="fn-panel">
        <div class="fn-line"><strong>调整对象</strong><small id="fn-count"></small></div>
        <select id="fn-item" aria-label="调整对象"></select>
        <div class="fn-line"><strong>相对原件</strong><button id="fn-zero">还原参数</button></div>
        <div class="fn-numbers">
          <label>X · 毫米<input type="number" min="-1000" max="1000" id="fn-x"></label>
          <label>Y · 毫米<input type="number" min="-1000" max="1000" id="fn-y"></label>
          <label>旋转 · 度<input type="number" min="-180" max="180" id="fn-angle"></label>
        </div>
        <div class="fn-line"><label>贴图色调<input type="color" id="fn-tint"></label>
          <button id="fn-natural">原色</button></div>
        <small>水平每轴 ±1000 毫米，绕竖轴 ±180°。色调与原贴图相乘。</small>
        <div class="fn-diff"><span>当前版</span><output id="fn-old"></output>
          <span>预览</span><output id="fn-new"></output></div>
        <p id="fn-status" role="status"></p>
        <div class="fn-actions">
          <button id="fn-reset">撤回预览</button><button id="fn-draft">保存草稿</button>
          <button id="fn-discard">撤销草稿</button><button id="fn-apply">应用到新副本</button>
        </div>
        <div class="fn-line"><strong>版本记录</strong><button id="fn-undo">撤销上次应用</button></div>
        <div id="fn-log"></div>
        <small>只调整所选单件。应用后重开验证，整屋首页仍显示原版。现场净空与视觉采用待确认。</small>
      </div>
    </div>`;
  document.body.append(dlg);
  const $ = k => dlg.querySelector('#fn-' + k);
  const inputs = Object.keys(initial);
  const camera = { mode:'perspective', objects:true, walls:true, cut:true, level:1.25, solo:false };
  let viewer, rows, id, saved, ready, pending, comparing, generation = 0, timer;
  for (const key of ids) $('item').add(new Option(original.get(key).label, key));
  $('count').textContent = ids.length + ' / ' + data.rows.length + ' 件可选';
  function message(text, warn = false) {
    $('status').textContent = text;
    $('status').classList.toggle('warn', warn);
  }
  function read() {
    return Object.fromEntries(inputs.map(k => [k, k === 'tint' ? $(k).value : $(k).valueAsNumber]));
  }
  function write(v) {
    for (const k of inputs) $(k).value = v[k];
  }
  const active = () => state.changes[id]?.values || initial;
  function update() {
    const disabled = !ready || pending || state.busy;
    const v = read();
    const invalid = inputs.some(k => !$(k).value || !$(k).validity.valid);
    const dirty = !same(saved, v);
    for (const k of [...inputs, 'zero', 'natural']) $(k).disabled = disabled || comparing;
    for (const k of ['focus','view','solo']) $(k).disabled = !ready;
    $('item').disabled = disabled || !!state.draft || dirty || comparing;
    $('reset').disabled = disabled || !dirty || comparing;
    $('compare').disabled = disabled || invalid || same(v, active());
    $('compare').textContent = comparing ? '回到预览' : '对照当前版';
    $('draft').disabled = disabled || comparing || invalid || !dirty || same(v, active());
    $('discard').disabled = disabled || comparing || !state.draft;
    $('apply').disabled = disabled || comparing || dirty || !state.draft;
    $('undo').disabled = disabled || comparing || dirty || !!state.draft || !state.current;
    $('old').textContent = summary(active());
    $('new').textContent = invalid ? '超出范围或非整数' : summary(v);
    if (disabled) return;
    if (!invalid) {
      const shown = comparing ? active() : v;
      viewer.pose(id, placement(original.get(id), shown), shown.tint);
    }
    message(invalid ? '请输入范围内的整数。' : comparing ? '正在查看当前版，点击回到预览继续。' :
      dirty ? '预览尚未保存，关闭将丢弃本次输入。' : state.draft ? '单件草稿已保存，可应用到新副本。' :
      state.changes[id] ? '已回载应用版本，可继续调整。' : '选中家具后可拖动或输入数值。', invalid);
  }
  function focus() {
    viewer.update(camera, [rows.get(id)], true);
  }
  function choose(key) {
    id = camera.id = $('item').value = key;
    camera.room = rows.get(id).room;
    saved = state.draft?.values || active();
    comparing = false;
    write(saved);
    update();
    focus();
  }
  $('item').onchange = () => choose($('item').value);
  for (const k of inputs) $(k).oninput = update;
  $('reset').onclick = () => { write(saved); update(); };
  $('natural').onclick = () => { $('tint').value = initial.tint; update(); };
  $('zero').onclick = () => { write(initial); update(); };
  $('compare').onclick = () => { comparing = !comparing; update(); };
  $('focus').onclick = focus;
  $('solo').onclick = () => {
    camera.solo = !camera.solo;
    $('solo').textContent = camera.solo ? '看周围' : '单件';
    focus();
  };
  $('view').onclick = () => {
    camera.mode = camera.mode === 'top' ? 'perspective' : 'top';
    $('view').textContent = camera.mode === 'top' ? '透视' : '俯视';
    focus();
  };
  function version() {
    $('source').textContent = '原件副本 ' + state.base.slice(0,8) +
      (state.current ? '  /  当前 ' + state.current.revision : '  /  未应用调整');
    $('log').replaceChildren();
    for (const event of state.history.slice().reverse()) {
      const line = document.createElement('p'), r = event.result;
      line.textContent = r ? original.get(r.id).label + ' · ' + r.revision + '\n' + summary(r.values) : '已撤销上次应用';
      $('log').append(line);
    }
    if (state.current) $('undo').title = '回到上版 · 撤销' + original.get(state.current.id).label;
  }

  function clear() {
    clearTimeout(timer);
    viewer?.dispose();
    $('space').replaceChildren();
    ready = false;
  }
  async function open(row) {
    const ticket = ++generation;
    clear();
    if (!dlg.open) dlg.showModal();
    message('正在读取副本记录…');
    for (const field of dlg.querySelectorAll('button:not(#fn-close), input, select')) field.disabled = true;
    try {
      const snapshot = await request();
      if (ticket !== generation) return;
      state = snapshot;
      version();
      if (pending || state.busy) {
        message('后台正在处理，请保持本地服务运行。完成后会自动回载。');
        timer = setTimeout(() => open(row), 3500);
        return;
      }
      const clone = { layout: data.layout, rows: structuredClone(data.rows) };
      rows = new Map(clone.rows.map(r => [r.id, r]));
      const models = {};
      for (const key of ids) {
        const item = rows.get(key), changed = state.changes[key];
        if (changed) Object.assign(item, {bounds:changed.bounds, placement:changed.placement});
        item.model = 'full-' + item.id;
        models[item.model] = changed?.sha || item.sha;
      }
      const key = state.draft?.id || (ids.includes(row?.id) ? row.id : state.current?.id || ids[0]);
      const fail = () => {
        if (ticket !== generation) return;
        ready = false;
        update();
        message('三维视图已中断，请重开核对。', true);
      };
      viewer = space($('space'), clone, item => {
        if (!$('item').disabled && ids.includes(item.id)) choose(item.id);
        else if (ready && item.id !== id) message('只能切换清单内的单件，请先处理当前预览或草稿。', true);
      }, () => {}, fail, () => {});
      choose(key);
      viewer.dragGround(() => {
        if ($('x').disabled || !Number.isFinite(read().x + read().y)) return;
        const start = read();
        const offset = n => Math.max(-1000, Math.min(1000, Math.round(n)));
        return (x, y) => {
          if ($('x').disabled) return;
          $('x').value = offset(start.x + x*1000);
          $('y').value = offset(start.y + y*1000);
          update();
        };
      });
      const bad = await viewer.load((n, total) => {
        if (ticket === generation) message('正在回载场景和单件贴图  ' + n + ' / ' + total);
      }, models);
      if (ticket !== generation) return;
      if (bad.length) throw Error('部分模型或外包未能核对，暂停调整。');
      ready = true;
      choose(key);
    } catch (e) {
      if (ticket === generation) message(e.message, true);
    }
  }
  async function save(action) {
    const ticket = generation;
    const command = {action, operation: crypto.randomUUID().replaceAll('-', ''), head:state.head};
    if (action === 'draft') Object.assign(command, {id, values: read()});
    pending = true;
    update();
    message(action === 'apply' ? '正在核对工程、另存并重开。大工程可能需要几分钟，请保持本地服务运行。' :
      action === 'undo' ? '核对当前版本和上版文件…' : '核对草稿…');
    try {
      const result = await request(command);
      if (ticket !== generation) return;
      pending = false;
      if (['apply','undo'].includes(action)) return open(original.get(id));
      state = result;
      saved = state.draft?.values || active();
      write(saved);
      update();
    } catch (e) {
      pending = false;
      if (ticket !== generation) return;
      update();
      message(e.message + '。如连接中断，请重开核对。', true);
    } finally {
      pending = false;
    }
  }
  for (const action of ['draft','discard','apply','undo']) $(action).onclick = () => save(action);
  $('close').onclick = () => dlg.close();
  dlg.onclose = () => { generation++; clear(); };
  entry.onclick = () => open(current());
  return { ids, open };
}
