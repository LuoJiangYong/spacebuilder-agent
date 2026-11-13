'use strict';

const $ = id => document.getElementById(id);
const labels = {start: '起点', end: '终点', line: '墙线平移', thickness: '厚度', height: '高度'};
const fmt = value => Number(value.toFixed(7)).toString();
const vector = xyz => xyz.map(fmt).join(', ');
const itemKey = op => JSON.stringify([op.element_id, op.control]);
let state, preview, recovery;
let operations = [], checked = new Set(), busy = false, dirty = false;

function element(tag, content, className) {
  const node = document.createElement(tag);
  if (content) node.textContent = content;
  if (className) node.className = className;
  return node;
}

function status(text, error = false) {
  $('status').textContent = text;
  $('status').classList.toggle('error', error);
}

async function api(action, body = {}) {
  const response = await fetch('api/' + action, {
    method: 'POST', headers: {'Content-Type': 'application/json'}, body: JSON.stringify(body),
  });
  const value = await response.json();
  if (!response.ok) throw Error(value.error || '工作台请求失败');
  return value;
}

function wall() {
  return state?.walls.find(w => w.element_id === $('wall').value);
}

function sourceBlocked() {
  return !state || state.source_errors.length > 0;
}

function staleDraft() {
  return state?.draft.operations.length && state.draft.base_revision !== state.revision;
}

function buttons() {
  const current = wall();
  const formDisabled = busy || sourceBlocked() || !current || Boolean(current.lock);
  const controlLocked = Boolean(current?.controls[$('control').value]?.lock);
  $('wall').disabled = busy || !state;
  $('control').disabled = formDisabled;
  $('target').disabled = formDisabled || controlLocked;
  $('stage').disabled = formDisabled || controlLocked;
  $('save').disabled = busy || sourceBlocked() || !dirty;
  $('preview').disabled = busy || sourceBlocked() || !checked.size || Boolean(state.global_lock);
  $('apply').disabled = busy || sourceBlocked() || !preview?.preview_digest;
  $('recover').hidden = !recovery;
  $('recover').disabled = busy || sourceBlocked();
  $('reload').disabled = busy;
  for (const control of $('changes').querySelectorAll('input,button')) {
    control.disabled = busy || control.dataset.stale === 'true';
  }
}

async function run(action) {
  if (busy) return;
  busy = true;
  buttons();
  try {
    await action();
  } catch (error) {
    status(error.message + '。已完成版本和已保存草稿可重读。', true);
  } finally {
    busy = false;
    buttons();
  }
}

function svgNode(tag, attrs) {
  const node = document.createElementNS('http://www.w3.org/2000/svg', tag);
  for (const [name, value] of Object.entries(attrs)) node.setAttribute(name, value);
  return node;
}

function draw() {
  $('map').replaceChildren();
  if (!state?.room) {
    $('map').append(element('p', '暂无可用于联动的闭合房间几何。', 'subtle'));
    return;
  }
  const {geometry, openings} = state.room;
  const boundary = geometry.boundary;
  const vertices = boundary.concat(preview?.after_boundary || []);
  const x = vertices.map(p => p[0]), y = vertices.map(p => p[1]);
  const minX = Math.min(...x), maxX = Math.max(...x), minY = Math.min(...y), maxY = Math.max(...y);
  const scale = Math.min(496 / (maxX - minX), 268 / (maxY - minY));
  const project = p => [280 + (p[0] - (minX + maxX) / 2) * scale, 160 - (p[1] - (minY + maxY) / 2) * scale];
  const svg = svgNode('svg', {viewBox: '0 0 560 320', role: 'img', 'aria-label': '房间内边界、当前墙段和门窗洞口'});
  const polygon = (points, klass) => svgNode('polygon', {points: points.map(p => project(p).join(',')).join(' '), class: klass});
  const line = (a, b, klass) => {
    const [x1, y1] = project(a), [x2, y2] = project(b);
    return svgNode('line', {x1, y1, x2, y2, class: klass});
  };
  svg.append(polygon(boundary, 'wall-boundary'));
  for (const row of state.walls) {
    const w = geometry.walls[row.element_id];
    const end = w.origin.map((v, i) => v + w.direction[i] * w.length);
    const segment = line(w.origin, end, 'wall-line' + (row === wall() ? ' selected' : '') + (row.lock ? ' locked' : ''));
    segment.append(svgNode('title', {}));
    segment.firstChild.textContent = row.label;
    svg.append(segment);
  }
  for (const opening of Object.values(openings)) {
    svg.append(line(opening.start, opening.start.map((v, i) => v + opening.direction[i] * opening.width), 'wall-opening'));
  }
  if (preview?.after_boundary) svg.append(polygon(preview.after_boundary, 'wall-target-boundary'));
  $('map').append(svg);
  $('clear-size').textContent = fmt(geometry.clear.x) + ' × ' + fmt(geometry.clear.y) + ' m 净尺寸';
}

function displayControl(resetTarget = true) {
  const row = wall();
  const role = $('control').value;
  const control = row?.controls[role];
  $('original').textContent = control ? fmt(control.value) : '—';
  $('wall-source').textContent = row?.source_ref ? '结构来源 ' + row.source_ref : '';
  $('lock').textContent = row?.lock || control?.lock || '';
  $('control-note').textContent = control?.axis
    ? control.axis + ' 轴绝对坐标。相连墙线和洞口影响在预检中显示。' : '';
  if (resetTarget) $('target').value = '';
  draw();
  buttons();
}

function renderDraft() {
  $('changes').replaceChildren();
  $('draft-status').textContent = staleDraft()
    ? '剩余项来自旧源。复核原值后重新加入，或移除。'
    : dirty ? '有未保存修改' : state.draft.number ? '已保存草稿 v' + state.draft.number : '';
  if (!operations.length) $('changes').append(element('p', '尚无草稿。', 'subtle'));
  for (const op of operations) {
    const key = itemKey(op);
    const row = state.walls.find(w => w.element_id === op.element_id);
    const original = row?.controls[op.control]?.value;
    const stale = original === undefined || Math.abs(original - op.from) > 1e-7;
    const text = (row?.label || op.element_id) + ' · ' + labels[op.control] + ' · ' +
      fmt(op.from) + ' → ' + fmt(op.to) + ' m' + (stale ? ' · 原值已变化' : '');
    const field = element('label');
    const select = document.createElement('input');
    select.type = 'checkbox';
    select.checked = checked.has(key) && !stale;
    select.dataset.stale = String(stale);
    select.onchange = () => {
      if (select.checked) checked.add(key); else checked.delete(key);
      invalidate();
    };
    if (stale) checked.delete(key);
    field.append(select, element('span', text));
    const remove = element('button', '移除');
    remove.type = 'button';
    remove.setAttribute('aria-label', '移除 ' + (row?.label || op.element_id) + ' ' + labels[op.control]);
    remove.onclick = () => {
      operations = operations.filter(candidate => itemKey(candidate) !== key);
      checked.delete(key);
      dirty = true;
      invalidate();
      renderDraft();
    };
    const line = element('div', null, 'wall-change');
    line.append(field, remove);
    $('changes').append(line);
  }
  buttons();
}

function invalidate() {
  preview = null;
  renderResult(state?.applied, true);
  draw();
  buttons();
}

function renderResult(diff, applied = false) {
  $('result').hidden = !diff;
  $('result-body').replaceChildren();
  if (!diff) return;
  $('result-title').textContent = applied ? '已应用的实际成果' : '所选差异';
  const body = $('result-body');
  const list = (title, rows) => {
    if (!rows.length) return;
    const ul = element('ul');
    for (const row of rows) ul.append(element('li', row));
    body.append(element('h3', title), ul);
  };
  const dims = value => fmt(value.x) + ' × ' + fmt(value.y);
  list('空间与构件（m）', [
    '房间净尺寸 ' + dims(diff.before_room) + ' → ' + dims(diff.after_room),
    ...diff.changes.map(change => {
      const {before: a, after: b} = change;
      const heading = change.label + ' · ' + change.element_id + ' · ';
      if (change.kind === 'openings') return heading + '宿主 ' + b.host_id + '，洞心 [' + vector(a.center) +
        '] → [' + vector(b.center) + ']，沿墙 ' + fmt(b.along) + '，洞宽 × 高 ' + fmt(b.width) + ' × ' + fmt(b.height);
      const keys = ['length', 'width', 'thickness', 'height'];
      const names = {length: '长度', width: '宽度', thickness: '厚度', height: '高度'};
      const edits = keys.filter(key => a[key] !== b[key]).map(key => names[key] + ' ' + fmt(a[key]) + ' → ' + fmt(b[key]));
      if (a.origin.some((v, i) => v !== b.origin[i])) edits.unshift('起点 [' + vector(a.origin) + '] → [' + vector(b.origin) + ']');
      return heading + (edits.length ? edits.join('，') : '复核联动构件');
    }),
  ]);
  list('来源与尺寸链', diff.measures.map(m => m.owner + ' / ' + m.role + ' · ' + m.old_measure + ' → ' + m.new_measure +
    ' · ' + fmt(m.value) + ' m（设计，待确认）'));
  list('支撑与资产复核', [
    ...diff.anchors.map(a => a.anchor_id + ' · ' + (a.status === 'unresolved' ? '几何待补' : '按新空间复核')),
    ...diff.impacts.map(task => {
      const related = [
        ...task.supports.map(s => s.target_anchor), ...task.dimensions.map(d => d.role),
        ...task.instances.map(i => i.instance_id + '（原位）'), ...task.checks.map(c => c.check_id),
      ];
      return task.task_id + ' · ' + task.task_revision + (task.receipt_id ? ' · ' + task.receipt_id : '') +
        ' · ' + (task.status === 'recheck' ? '待复核 ' + related.join('、') : '已绑定新空间');
    }),
  ]);
  if (applied && state.verification) {
    const verified = state.verification;
    list('Blender 独立重开', [
      '墙角接合 ' + verified.corners.length + ' 处，门窗洞口 ' + verified.openings.length + ' 处，墙底与楼板接触 ' + verified.wall_floor.length + ' 处',
      ...verified.openings.map(o => o.element_id + ' · ' + o.host_id + ' · 沿墙 ' + fmt(o.along_m) + ' m · ' + o.clear_samples + ' 个洞内采样'),
    ]);
  }
}

async function refresh({replace = false} = {}) {
  const current = $('wall').value;
  const next = await api('state');
  if (dirty && !replace && next.revision !== state?.revision) {
    throw Error('成功源已变化。当前未保存输入保留，请记录后重新打开页面');
  }
  state = next;
  if (replace || !dirty) {
    operations = [...state.draft.operations];
    checked = new Set(staleDraft() ? [] : operations.map(itemKey));
    dirty = false;
  }
  preview = null;
  recovery = [...state.operations].reverse().find(op => op.status !== 'applied' && op.request.base_revision === state.revision);
  $('wall').replaceChildren(...state.walls.map(w => {
    const option = element('option', w.label + (w.lock ? ' · 已锁定' : ''));
    option.value = w.element_id;
    return option;
  }));
  if (state.walls.some(w => w.element_id === current)) $('wall').value = current;
  $('version').textContent = state.plan_ref.scene_revision;
  $('model').hidden = false;
  $('model-status').textContent = state.verification ? '已独立重开并核对模型' : '当前基底';
  $('model-path').textContent = state.model;
  $('model-sha').textContent = state.model_sha256;
  renderDraft();
  displayControl(false);
  renderResult(state.applied, true);
  const problem = state.source_errors[0] || state.global_lock;
  status(problem || (recovery ? '存在未完成操作，可恢复原所选请求。' : '已读取当前模型与 C1。'), Boolean(problem));
}

async function save() {
  if (!dirty) return;
  state.draft = await api('draft', {operations, expected: state.draft.digest, base_revision: state.revision});
  dirty = false;
  renderDraft();
}

$('wall').onchange = () => displayControl();
$('control').onchange = () => displayControl();
$('dark').onchange = () => { document.documentElement.dataset.theme = $('dark').checked ? 'dark' : 'light'; };
$('reload').onclick = () => run(() => refresh());
$('stage').onclick = () => {
  const row = wall(), role = $('control').value;
  const from = row.controls[role].value, to = $('target').valueAsNumber;
  if (!Number.isFinite(to) || Math.abs(to - from) <= 1e-7) return status('请输入不同于原值的有限数值。', true);
  const op = {element_id: row.element_id, control: role, from, to, unit: 'm'};
  const key = itemKey(op);
  operations = operations.filter(old => itemKey(old) !== key).concat(op);
  checked.add(key);
  dirty = true;
  invalidate();
  renderDraft();
};
$('save').onclick = () => run(async () => {
  await save();
  status('草稿已保存到项目。');
});
$('preview').onclick = () => run(async () => {
  invalidate();
  await save();
  const request = {edit_version: '1', base_revision: state.revision, operation_id: 'wall-' + crypto.randomUUID(),
    operations: operations.filter(op => checked.has(itemKey(op)))};
  const result = await api('preview', {request});
  if (result.blocked) {
    if (result.changes) renderResult(result);
    return status('所选组已锁定 · ' + result.blocked, true);
  }
  preview = result;
  renderResult(preview);
  draw();
  status('所选差异已预检。应用后会从 Blender 独立重开读取新副本。');
});

function apply(action, selected) {
  return run(async () => {
    try {
      const result = await api(action, {request: selected.request, preview_digest: selected.preview_digest});
      await refresh({replace: true});
      status(result.replayed ? '已重读原操作的成功副本。' : '已应用并回读实际新副本。');
    } catch (error) {
      await refresh();
      throw error;
    }
  });
}
$('apply').onclick = () => apply('apply', preview);
$('recover').onclick = () => apply('recover', recovery);
run(() => refresh({replace: true}));
