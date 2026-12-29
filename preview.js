import { feedbackDraft } from './show.js';
import { requestPage as fetch } from './offline.js';
import {objectView} from './object-view.js';

async function request(command) {
  const response = await fetch('preview', command ? {
    method:'POST', headers:{'Content-Type':'application/json'}, body:JSON.stringify(command)
  } : {cache:'no-store'});
  const result = await response.json().catch(() => null);
  if (!response.ok) throw Error(result?.error || '文件或来源无法核对，请恢复后重新读取。');
  return result;
}

export async function objectPreview(data, locate, autoOpen) {
  const entry = document.getElementById('preview');
  let readonly = false;
  try {
    const initial = await request();
    if (!initial) return;
    readonly = !!initial.readonly;
  } catch { /* Allow a retry after restoring the project. */ }
  entry.hidden = false;
  const dlg = document.createElement('dialog');
  dlg.id = 'object-review';
  dlg.setAttribute('aria-label', '单件预览与反馈');
  dlg.innerHTML = `
    <div class="pv-head"><h2>预览与反馈</h2><span id="pv-tag"></span>
      <div class="grow"></div><button id="pv-locate">整屋定位</button><button id="pv-close">关闭 ×</button></div>
    <div class="pv-body">
      <div class="pv-stage">
        <div class="pv-caption"><strong id="pv-label"></strong><span id="pv-version"></span></div>
        <div id="pv-screen"></div>
        <div class="pv-strip"><button id="pv-home">初始视角</button><button id="pv-angle">反馈视角</button>
          <div class="grow"></div><button id="pv-before">上一版</button><button id="pv-current">当前版</button>
          <button id="pv-proposal">建议色调</button></div>
      </div>
      <div class="pv-panel">
        <label>独立版本<select id="pv-list"></select></label>
        <div id="pv-path"></div>
        <button id="pv-build">生成独立包</button>
        <hr>
        <h3>接收反馈</h3>
        <label class="pv-import">选择反馈文件并预检<input type="file" accept=".json,application/json" id="pv-file"></label>
        <div id="pv-diff"></div>
        <label id="pv-choice"><input type="checkbox" id="pv-select">选择这项改色，保留位置与角度</label>
        <button id="pv-draft">保存所选草稿</button>
        <div class="pv-actions"><button id="pv-discard">撤销草稿</button>
          <button id="pv-apply">应用到新副本</button></div>
        <p id="pv-status" role="status"></p>
        <div class="pv-actions"><button id="pv-retry">重新读取</button><button id="pv-undo">撤销上次应用</button></div>
        <small>仅在当前副本中操作。整屋图显示原登记。反馈、试摆与采用分别记录。</small>
      </div>
    </div>`;
  document.body.append(dlg);
  const $ = key => dlg.querySelector('#pv-' + key);
  function readOnlyPanel() {
    readonly = true;
    entry.hidden = false;
    dlg.querySelector('h2').textContent='单件回查';
    dlg.querySelector('.pv-panel h3').textContent='反馈记录';
    dlg.querySelector('.pv-panel small').textContent='此处回放改色记录。返回整屋后可在试摆中试改。';
    for(const el of dlg.querySelectorAll('#pv-build,.pv-import,#pv-choice,#pv-draft,#pv-apply,#pv-discard,#pv-undo'))
      el.hidden=true;
  }
  if (readonly) readOnlyPanel();
  let state, item, view, row, ready, busy, ticket = 0, envelope, checked, timer;
  const buttons = ['before','current','proposal'];
  function notice(text, error = false) {
    $('status').textContent = text;
    $('status').classList.toggle('warn', error);
  }
  function controls() {
    const disabled = !ready || busy;
    const editable = !readonly && item?.current && !disabled;
    const draft = item?.current && state?.draft;
    $('list').disabled = busy || !state;
    $('retry').disabled = busy;
    $('build').disabled = !editable || !!draft;
    $('file').disabled = !editable || !item.exists || !!draft;
    $('choice').hidden = $('draft').hidden = !checked || !!draft;
    $('select').disabled = !editable;
    $('draft').disabled = !editable || !$('select').checked;
    $('apply').hidden = $('discard').hidden = !draft;
    $('apply').disabled = $('discard').disabled = !editable;
    $('undo').disabled = !editable || !!draft || !state.undo;
    $('locate').disabled = !row;
    $('angle').hidden = !(checked || item?.view);
    $('before').hidden = !item?.previous;
    $('proposal').hidden = !checked;
    for (const k of [...buttons,'angle','home']) $(k).disabled = disabled;
  }
  function colour(mode) {
    for (const key of buttons) $(key).setAttribute('aria-pressed', mode === key);
    const tint = mode === 'proposal' ? checked.proposed : mode === 'before' ? item.previous.tint : item.tint;
    view.tint(tint);
    $('version').textContent = (mode === 'before' ? item.previous.revision : item.revision) + '  ·  ' + tint.toUpperCase();
  }
  function feedback(value) {
    checked = value;
    $('select').checked = false;
    const diff = value || (item.previous && {tint:item.previous.tint, proposed:item.tint});
    $('diff').textContent = diff ? (value ? '所选单件' : '上次修改') + '　' + diff.tint + ' → ' + diff.proposed : '';
    if (value) view.restore(value.view);
    colour(value ? 'proposal' : 'current');
  }
  function reset() {
    envelope = checked = null;
    $('file').value = '';
    $('select').checked = false;
    $('diff').textContent = '';
    clearTimeout(timer);
    timer = null;
  }
  async function load(revision, message) {
    const generation = ++ticket;
    reset();
    busy = true;
    ready = false;
    controls();
    notice('正在核对版本与原生凭据，大工程首次读取需要一点时间。');
    try {
      const next = await request();
      if (generation !== ticket) return;
      if (next.readonly && !readonly) readOnlyPanel();
      if (next.busy || next.pending) {
        notice(next.busy ? '后台处理尚未结束，完成后会重新读取。' : '正在核对整屋来源，请保持服务运行。');
        timer = setTimeout(() => load(revision, message), 2000);
        return;
      }
      if (next.failed) throw Error('整屋来源变化。请返回整屋核对后重试。');
      const wanted = revision || next.pinned;
      const selected = next.versions.find(v => wanted ? v.revision === wanted : v.current);
      if (!selected) throw Error('版本不可用，请重新读取。');
      if (readonly && !selected.exists) throw Error('未找到该版本的独立包，请恢复后重试。');
      const fresh = await objectView($('screen'), 'preview/' + selected.revision + '/model.glb', selected,
        () => { ready = false; controls(); notice('三维显示中断，请重新读取。', true); });
      if (generation !== ticket) { fresh.dispose(); return; }
      view?.dispose();
      view = fresh;
      state = next;
      item = selected;
      row = data.rows.find(r => r.id === state.id);
      $('screen').replaceChildren(view.canvas);
      $('label').textContent = row.label;
      $('tag').textContent = (item.test ? '测试 · ' : '') + '待采用';
      $('list').replaceChildren(...state.versions.map(v => new Option(
        (v.current ? '当前' : '历史') + ' · ' + v.revision + (v.exists ? ' · 演示' : ' · 未打包'),v.revision)));
      $('list').value = item.revision;
      $('current').textContent = item.current ? '当前版' : '此版本';
      $('build').textContent = item.exists ? '重新核对独立包' : '生成当前版独立包';
      $('path').textContent = item.exists ? '从预览副本打开 packages/' + item.folder + '/open.cmd' : '仅打包当前单件、预览组件和许可。';
      if (readonly) $('path').textContent='目录选版 · '+next.pinned;
      feedback(item.current ? state.draft : null);
      feedbackDraft(dlg,item,view,()=>colour('current'));
      ready = true;
      notice(readonly ? '展示模型已加载。可切换版本和反馈视角。' : message || (!item.current ? '历史版本仅供回看。' : state.draft ? '已恢复草稿和反馈机位，请核对后应用。'
        : item.exists ? '已核对独立包。可导入此版建议。' : '请先核对当前版，再生成独立包。'));
    } catch (error) {
      if (generation !== ticket) return;
      if (item) $('list').value = item.revision;
      notice(error.message + (view ? ' 已保留上次画面，暂停写入。' : ''), true);
    } finally {
      if (generation === ticket && !timer) { busy = false; controls(); }
    }
  }
  async function send(action, file) {
    if (readonly) return;
    const generation = ticket;
    busy = true;
    controls();
    notice(action === 'apply' ? '正在另存并重开新副本，可能需要几分钟。请保留服务窗口。' : '正在核对来源与内容…');
    try {
      const command = {action,head:state.head};
      if (action === 'check') {
        feedback(null);
        envelope = null;
        $('file').value = '';
        if (!file || file.size > 6144) throw Error('请选择本预览导出的反馈 JSON。');
        const text = await file.text();
        if (generation !== ticket) return;
        command.feedback = text;
      } else if (action === 'draft') command.feedback = envelope;
      else if (action !== 'build') command.operation = crypto.randomUUID().replaceAll('-', '');
      const result = await request(command);
      if (generation !== ticket) return;
      if (action === 'check') {
        envelope = command.feedback;
        feedback(result.feedback);
        notice('预检通过。已定位反馈机位，可对照当前版，再勾选改色。');
      } else {
        await load(null, {apply:'新副本已重开，请核对前后并生成新包。', build:'独立包已核对。仅复制上方所示单个目录。',
          draft:'已保存所选草稿，应用前仍可撤销。', discard:'已撤销草稿。', undo:'已退回上版，历史副本和旧包保留。'}[action]);
      }
    } catch (error) {
      if (generation === ticket) notice(error.message + ' 请核对文件或重新读取。', true);
    } finally {
      if (generation === ticket) { busy = false; controls(); }
    }
  }
  $('file').onchange = () => send('check', $('file').files[0]);
  $('select').onchange = controls;
  for (const key of buttons) $(key).onclick = () => colour(key);
  for (const action of ['build','draft','apply','discard','undo']) $(action).onclick = () => send(action);
  $('home').onclick = () => view.restore();
  $('angle').onclick = () => view.restore(checked?.view || item.view);
  $('retry').onclick = () => load(readonly ? $('list').value : null);
  $('list').onchange = () => load($('list').value);
  $('locate').onclick = () => { dlg.close(); locate(row); };
  $('close').onclick = () => dlg.close();
  dlg.onclose = () => {
    ++ticket;
    reset();
    view?.dispose();
    view = null;
    if (location.hash === '#preview') history.replaceState(null, '', location.pathname + location.search);
  };
  entry.onclick = () => {
    history.replaceState(null, '', '#preview');
    dlg.showModal();
    load();
  };
  if (autoOpen) entry.click();
}
