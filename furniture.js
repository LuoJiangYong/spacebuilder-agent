import { requestPage as fetch } from './offline.js';
import { space } from './space.js';

const initial = { x: 0, y: 0, angle: 0, tint: '#ffffff' };
const same = (a, b) => a.asset === b.asset && Object.keys(initial).every((k) => a[k] === b[k]);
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
  const { ids, trials } = state;
  const original = new Map(data.rows.map(r => [r.id, r]));
  const items = new Map((data.library?.items || []).map(i => [i.key, i]));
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
        <section id="fn-trial" hidden>
          <label for="fn-asset">试摆模型</label>
          <select id="fn-asset"></select>
          <small id="fn-basis"></small>
        </section>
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
          <button id="fn-discard">撤销草稿</button><button id="fn-apply">应用到演示版</button>
        </div>
        <div class="fn-line"><strong>版本记录</strong><button id="fn-undo">撤销上次应用</button></div>
        <div id="fn-log"></div>
        <small>只调整所选单件。应用只保留在本页，整屋首页仍显示原版。现场净空与视觉采用待确认。</small>
      </div>
    </div>`;
  document.body.append(dlg);
  const $ = k => dlg.querySelector('#fn-' + k);
  const inputs = Object.keys(initial);
  const camera = { mode:'perspective', objects:true, walls:true, cut:true, level:1.25, solo:false };
  let viewer, rows, id, saved, ready, pending, comparing, generation = 0, timer, loading;
  const displayed = new Map();
  let blocked = Boolean(trials);
  if (trials) {
    entry.textContent = '家具调整与试摆';
    $('trial').hidden = false;
    dlg.querySelector('h2').textContent = '单件试摆';
    dlg.setAttribute('aria-label', '单件试摆');
    $('asset').onchange = () => update();
  }
  for (const key of ids) {
    const row = original.get(key);
    const members = items.get(row.asset)?.instances || [];
    const suffix = members.length > 1 ? ' · 实例 ' + (members.indexOf(key)+1) : '';
    $('item').add(new Option(row.label + suffix, key));
  }
  $('count').textContent = ids.length + ' / ' + data.rows.length + ' 件可选';
  function message(text, warn = false) {
    $('status').textContent = text;
    $('status').classList.toggle('warn', warn);
  }
  function read() {
    const v = Object.fromEntries(inputs.map(k => [k, k === 'tint' ? $(k).value : $(k).valueAsNumber]));
    if (trials) v.asset = $('asset').value;
    return v;
  }
  function write(v) {
    for (const k of inputs) $(k).value = v[k];
    if (trials) $('asset').value = v.asset;
  }
  const base = () => trials ? {...initial, asset:original.get(id).asset} : initial;
  const active = () => state.changes[id]?.values || base();
  const describe = v => (trials ? items.get(v.asset).label + ' · ' : '') + summary(v);
  const dimensions = row => row.bounds[1].map((x,i) => Math.round((x-row.bounds[0][i])*1000)).join(' × ');
  async function changeModel(shown) {
    const ticket = generation;
    const source = original.get(trials[id][shown.asset]);
    loading = true;
    update();
    message('核对模型、贴图及原始范围…');
    try {
      if (shown.asset === active().asset) viewer.restore(id);
      else if (!await viewer.compare(id, source.sha, source)) throw Error('版本已切换');
      if (ticket !== generation) return;
      Object.assign(rows.get(id), {normalization:source.normalization, fit:source.fit});
      displayed.set(id, shown.asset);
      loading = false;
      update();
    } catch (e) {
      if (ticket !== generation) return;
      ready = loading = false;
      update();
      message(e.message + '，请恢复来源并重开。', true);
    }
  }
  function update() {
    const disabled = !ready || pending || state.busy || loading;
    const v = read();
    const invalid = inputs.some(k => !$(k).value || !$(k).validity.valid);
    const dirty = !same(saved, v);
    for (const k of [...inputs, 'zero', 'natural']) $(k).disabled = disabled || comparing;
    for (const k of ['focus','view','solo']) $(k).disabled = !ready;
    $('item').disabled = disabled || !!state.draft || dirty || comparing || !!(trials && state.current);
    if (trials) $('asset').disabled = disabled || comparing || $('asset').length < 2;
    $('reset').disabled = disabled || !dirty || comparing;
    $('compare').disabled = disabled || invalid || same(v, active());
    $('compare').textContent = comparing ? '回到预览' : '对照当前版';
    $('draft').disabled = disabled || blocked || comparing || invalid || !dirty || same(v, active());
    $('discard').disabled = disabled || blocked || comparing || !state.draft;
    $('apply').disabled = disabled || blocked || comparing || dirty || !state.draft;
    $('undo').disabled = disabled || blocked || comparing || dirty || !!state.draft || !state.current;
    $('old').textContent = describe(active());
    $('new').textContent = invalid ? '超出范围或非整数' : describe(v);
    if (disabled) return;
    if (!invalid) {
      const shown = comparing ? active() : v;
      if (trials) {
        const dest = original.get(id), src = original.get(trials[id][shown.asset]);
        const info = items.get(shown.asset);
        $('basis').textContent = '底版 ' + dimensions(dest) + ' mm\n所选 ' + dimensions(src) +
          ' mm（暂估）\n' + info.kind + ' · ' + info.version + ' · ' + src.sha.slice(0,10) +
          ' · ' + (info.shape === 'passed' ? '来源外形已核' : '原外形待核') +
          '\n' + data.calibration.contacts[id].host + ' · 真实应用需重测支撑';
        if (displayed.get(id) !== shown.asset) return changeModel(shown);
      }
      viewer.pose(id, placement(original.get(id), shown), shown.tint);
    }
    message(blocked ? '来源核对中或异常，暂停写入。' : invalid ? '请输入范围内的整数。' : comparing ? '正在查看当前版，点击回到预览继续。' :
      dirty ? '预览尚未保存，关闭将丢弃本次输入。' : state.draft ? '单件草稿已保存，可应用到演示版。' :
      state.changes[id] ? '已回载应用版本，可继续调整。' : '选中家具后可拖动或输入数值。', invalid);
  }
  function focus() {
    viewer.update(camera, [rows.get(id)], true);
  }
  function choose(key, proposal) {
    id = camera.id = $('item').value = key;
    camera.room = rows.get(id).room;
    if (trials) {
      $('asset').replaceChildren();
      for (const asset of Object.keys(trials[id])) {
        const item = items.get(asset);
        $('asset').add(new Option((asset === original.get(id).asset ? '底版' : '候选') + ' · ' + item.label, asset));
      }
    }
    saved = state.draft?.values || active();
    comparing = false;
    write(proposal && !state.draft && trials?.[id]?.[proposal] ? {...saved,asset:proposal} : saved);
    update();
    focus();
  }
  $('item').onchange = () => choose($('item').value);
  for (const k of inputs) $(k).oninput = update;
  $('reset').onclick = () => { write(saved); update(); };
  $('natural').onclick = () => { $('tint').value = initial.tint; update(); };
  $('zero').onclick = () => { write(base()); update(); };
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
      line.textContent = r ? original.get(r.id).label + ' · ' + r.revision + '\n' + describe(r.values) : '已撤销上次应用';
      if (trials && r) line.textContent += '\n' + r.id + ' · ' + r.points.length + ' 个实测点 · 仅演示';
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
  async function open(row, proposal) {
    const ticket = ++generation;
    clear();
    displayed.clear();
    loading = false;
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
        if (changed) item.bounds=original.get(changed.source).bounds;
        if (trials) {
          const asset = changed?.values.asset || item.asset;
          const src = original.get(trials[key][asset]);
          Object.assign(item, {normalization:src.normalization, fit:src.fit, placement:src.placement});
          displayed.set(key, asset);
        }
        item.model = 'full-' + (trials ? changed?.sha || item.sha : item.id);
        models[item.model] = changed?.sha || item.sha;
      }
      const key = state.draft?.id || (trials && state.current?.id) || (ids.includes(row?.id) ? row.id : state.current?.id || ids[0]);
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
      for (const [key,r] of Object.entries(state.changes)) {
        viewer.pose(key,placement(original.get(key), r.values),r.values.tint);
      }
      ready = true;
      choose(key, row?.id === key ? proposal : null);
      if (trials && row && row.id !== key) message('正在接续已保存的单件，请先撤销或另建试摆。', true);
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
    message(action === 'apply' ? '更新演示版本…' :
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
  return { ids, open, trials, health(status) {
    if (!trials) return;
    const pause = status.pending !== false || !status.failed || Object.keys(status.failed).length > 0;
    if (pause === blocked) return;
    blocked = pause;
    if (dlg.open && ready && !pending && !loading) update();
  } };
}
