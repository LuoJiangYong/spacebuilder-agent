import { mountPages } from './show.js';
import { recording } from './offline.js';
import { requestPage as fetch } from './offline.js';
const $ = (id) => document.getElementById(id);
const paths = {
  stack: 'M2 7l10-5 10 5-10 5z M2 12l10 5 10-5 M2 17l10 5 10-5',
  link: 'M9 15l6-6 M10 6l2-2a6 6 0 0 1 8 8l-2 2 M14 18l-2 2a6 6 0 0 1-8-8l2-2',
  sun: 'M12 2v2m0 16v2M2 12h2m16 0h2M5 5l1 1m12 12 1 1M5 19l1-1M18 6l1-1M17 12a5 5 0 1 0-10 0 5 5 0 1 0 10 0',
  search: 'M17 10a7 7 0 1 0-14 0 7 7 0 1 0 14 0m-2 5 6 6',
  left: 'M14 6l-6 6 6 6',
  right: 'M9 6l6 6-6 6',
  down: 'M6 9l6 6 6-6',
  plan: 'M3 3h18v18h-6m-5 0H3zM3 12h9v-3m0-6v2m0 7h4',
  tree: 'M3 5h18M3 12h18M3 19h18',
  panel: 'M3 4h18v16H3z M14 4v16',
  cube: 'M12 2 3 7v10l9 5 9-5V7z M3 7l9 5 9-5 M12 12v10',
  eye: 'M2 12Q12-4 22 12 12 28 2 12z M15 12a3 3 0 1 0-6 0 3 3 0 1 0 6 0',
  top: 'M3 3h18v18H3z M8 8h8v8H8z',
  home: 'M3 10l9-8 9 8v11h-7v-7h-4v7H3z',
  focus: 'M8 3H3v5 M16 3h5v5 M8 21H3v-5 M16 21h5v-5 M16 12a4 4 0 1 0-8 0 4 4 0 1 0 8 0',
  plus: 'M4 12h16m-8-8v16',
  minus: 'M4 12h16',
  close: 'M5 5l14 14M5 19 19 5',
  refresh: 'M20 10a8 8 0 1 0 0 5M20 4v6h-6',
};
function node(tag, text = '', cls = '') {
  const n = document.createElement(tag);
  n.textContent = text;
  n.className = cls;
  return n;
}
function icon(id) {
  const svg = document.createElementNS('http://www.w3.org/2000/svg', 'svg');
  svg.setAttribute('class', 'icon');
  svg.setAttribute('viewBox', '0 0 24 24');
  svg.setAttribute('aria-hidden', 'true');
  const path = document.createElementNS(svg.namespaceURI, 'path');
  path.setAttribute('d', paths[id]);
  svg.append(path);
  return svg;
}
for (const n of document.querySelectorAll('[data-icon]')) n.prepend(icon(n.dataset.icon));
function button(text, action, cls = '') {
  const n = node('button', text, cls);
  n.onclick = action;
  return n;
}
function box(...children) {
  const n = node('section');
  n.append(...children);
  return n;
}
const caption = (text) => node('span', text, 'caption');
const media = (key) => 'media/' + key;
const modal = $('modal'),
  body = $('dialogBody');
function show(title, ...items) {
  $('dialogTitle').textContent = title;
  modal.className = '';
  body.replaceChildren(...items);
  if (!modal.open) modal.showModal();
  modal.scrollTop = 0;
}
function picture(key, title) {
  const img = node('img');
  img.alt = title;
  img.src = media(key);
  img.onerror = () => img.replaceWith(node('p', '图证缺失或变化 · 待复核', 'warn'));
  return img;
}
function enlarge(key, title) {
  show(title, picture(key, title));
  modal.className = 'wide';
}
import { projectLibrary } from './library.js';
import { partReview } from './recheck.js';
import { furnitureEditor } from './furniture.js';
import { openingStudy } from './opening.js';
import { comparison } from './compare.js';
import { versionBrowser } from './versions.js';
import { qualityBrowser } from './quality.js';
import { objectPreview } from './preview.js';
const check = (r) => r.checks.find((c) => c.id === 'shape');
const status = (r) => check(r)?.status || (r.asset ? 'not_checked' : 'native');
const states = { failed: '外形失败', not_checked: '外形未检查', passed: '外形通过', native: '原生单独登记' };
const data = await fetch('data')
  .then((r) => r.json())
  .catch(() => {
    $('loading').textContent = '项目读取失败，请检查服务后重开';
    throw Error('Missing project');
  });
const example = data.example && (await import('./example.js')).exampleView(data);
const { rooms, layout, rows, batches, revision } = data;
const byID = new Map(rows.map((r) => [r.id, r]));
const defs = [...new Map(rows.filter((r) => r.asset).map((r) => [r.batch + '/' + r.asset, r])).values()];
const names = new Map();
for (const r of rows) {
  const peers = rows.filter((o) => o.label === r.label && o.room === r.room);
  names.set(r, r.label + (peers.length > 1 ? ' · ' + (peers.indexOf(r) + 1) : ''));
}
const roomRows = (id) => rows.filter((r) => !id || r.room === id);
const flags = ['objects', 'walls', 'white', 'cut', 'overlay', 'tags', 'solid', 'dark', 'solo'];
const defaults = {
  mode: 'iso',
  room: '',
  id: '',
  walls: true,
  objects: true,
  white: false,
  cut: true,
  level: Math.min(1.25, layout.height),
  overlay: !!layout.registration,
  alpha: 54,
  measurements: false,
  tags: true,
  dark: false,
  solid: false,
  solo: false,
};
let state = { ...defaults },
  viewer = null,
  frame = null,
  lastStatus = {},
  failures = {},
  saveTimer;
const current = () => byID.get(state.id);
const subset = () => (current() ? [current()] : roomRows(state.room));
let versions, pair, compare, quality;
const position = () => ({ revision, state, camera: frame, view: planBox, pair });
function persist() {
  clearTimeout(saveTimer);
  saveTimer = setTimeout(() => {
    const packed = position();
    const text = JSON.stringify(packed);
    if (location.hash !== '#preview' && !(modal.open && modal.classList.contains('versions')))
      history.replaceState(null, '', '#' + encodeURIComponent(text));
    try {
      localStorage.setItem('spacebuilder.review.' + revision, text);
    } catch {}
  }, 100);
}
function restore(text) {
  const p = JSON.parse(text),
    s = p.state;
  const coords = (a, n) =>
    Array.isArray(a) && a.length === n && a.every((x) => Number.isFinite(x) && Math.abs(x) < 1e6);
  if (
    p.revision !== revision ||
    (p.pair && compare && !compare.position(p.pair,false)) ||
    !s ||
    !['plan', 'iso', 'top', 'perspective'].includes(s.mode) ||
    (s.room && !Object.hasOwn(rooms, s.room)) ||
    (s.id && byID.get(s.id)?.room !== s.room) ||
    flags.some((k) => typeof s[k] !== 'boolean') ||
    (s.measurements !== undefined && typeof s.measurements !== 'boolean') ||
    !(s.level >= 0.1 && s.level <= layout.height && s.alpha >= 0 && s.alpha <= 100) ||
    (p.camera && (!coords(p.camera, 7) || p.camera[6] <= 0)) ||
    (p.view && (!coords(p.view, 4) || Math.min(...p.view.slice(2)) <= 0))
  )
    throw Error('旧版本或无效位置');
  state = s;
  frame = p.camera;
  planBox = p.view;
  pair = p.pair;
}
let planBox = null;
let locationCode;
try {
  locationCode = localStorage.getItem('spacebuilder.review.' + revision);
} catch {}
const openComparison = location.hash === '#compare';
const versionLink = new URLSearchParams(location.hash.slice(1)).get('versions');
const captureLink = new URLSearchParams(location.hash.slice(1)).get('capture');
const openPreview = location.hash === '#preview';
// Capture the deep link before the first render persists the workbench position.
const fromStill = location.hash.startsWith('#still-subject=') &&
  byID.get(new URLSearchParams(location.hash.slice(1)).get('still-subject'));
if (!fromStill && !versionLink && ((!openComparison && !openPreview && location.hash) || locationCode))
  try {
    restore(!openComparison && !openPreview && location.hash ? decodeURIComponent(location.hash.slice(1)) : locationCode);
  } catch {
    show('无法恢复', node('p', '位置属于其他版本或数据无效，已打开当前整屋。'));
  }
$('project').textContent = data.label;
document.title = data.label + ' · 整屋工作台';
$('stats').textContent =
  Object.keys(rooms).length + ' 个登记空间　' + rows.length + ' 个实例　' + batches.length + ' 批';
$('scope').textContent = (data.assumed ? '尺度暂估 · ' : '') + '安装待核';
const failed = defs.filter((r) => status(r) === 'failed');
$('problems').textContent =
  '资产外形失败 ' + failed.length + '　未检查 ' + defs.filter((r) => status(r) === 'not_checked').length;
function sidebar(side, open) {
  document.body.classList.toggle('no' + side, !open);
  if (open && innerWidth <= 800) document.body.classList.add(side === 'Left' ? 'noRight' : 'noLeft');
  requestAnimationFrame(resizePlan);
}
for (const side of ['Left', 'Right']) {
  $('open' + side).onclick = () => sidebar(side, true);
  $('close' + side).onclick = () => sidebar(side, false);
}
function adapt() {
  sidebar('Left', innerWidth > 800);
  sidebar('Right', innerWidth > 1100);
}
window.addEventListener('resize', adapt);
function filter(key) {
  $('filter').value = key;
  $('find').value = '';
  directory();
  sidebar('Left', true);
}
$('find').oninput = $('filter').onchange = () => directory();
$('problems').onclick = () => filter('failed');
function directory() {
  const query = $('find').value.trim().toLowerCase(),
    kind = $('filter').value;
  const tree = $('tree');
  tree.replaceChildren();
  function line(text, action, cls, symbol, count) {
    const b = button('', action, cls);
    if (symbol) b.append(icon(symbol));
    b.append(node('span', text));
    if (count != null) b.append(node('small', count));
    tree.append(b);
    return b;
  }
  line(
    '整屋总览',
    () => {
      filter('');
      select(null, '');
    },
    state.room ? '' : 'active',
    'home',
    rows.length,
  );
  const matches = rows.filter(
    (r) =>
      (!kind || status(r) === kind) &&
      [r.id, r.asset, r.label, r.room, rooms[r.room]].join(' ').toLowerCase().includes(query),
  );
  for (const [code, label] of Object.entries(rooms)) {
    const items = matches.filter((r) => r.room === code);
    if (!items.length) continue;
    const open = state.room === code || kind || query;
    const heading = line(
      label,
      () => select(null, state.room === code && !state.id ? '' : code),
      state.room === code ? 'active' : '',
      open ? 'down' : 'right',
      items.length,
    );
    heading.setAttribute('aria-expanded', String(!!open));
    if (items.some((r) => status(r) === 'failed')) heading.append(node('span', '', 'dot'));
    if (open)
      for (const r of items) {
        const b = line(names.get(r), () => select(r), r === current() ? 'child active' : 'child');
        b.title = r.id;
        b.dataset.id = r.id;
        if (status(r) === 'failed') b.append(node('span', '', 'dot'));
      }
  }
  if (!matches.length) tree.append(node('p', '没有匹配的登记物件'));
}
function issue(r) {
  const n = button('', () => select(r), 'issue'),
    info = node('div', names.get(r));
  info.append(node('small', rooms[r.room] + ' · ' + states[status(r)]));
  const pic = check(r)?.photo ?? r.references[0];
  if (pic) n.append(picture(pic, '审稿证据'));
  n.append(info);
  return n;
}
function inspect() {
  const detail = $('detail'),
    r = current(),
    list = roomRows(state.room);
  detail.replaceChildren();
  detail.scrollTop = 0;
  if (!r) {
    const counts = node('div', '', 'counts');
    const items = [...new Map(list.filter((v) => v.asset).map((v) => [v.batch + '/' + v.asset, v])).values()];
    for (const [key, title] of [
      ['passed', '通过'],
      ['failed', '失败'],
      ['not_checked', '未检查'],
    ]) {
      const b = button('', () => filter(key), key === 'failed' ? 'warn' : key === 'passed' ? 'ok' : '');
      b.append(node('b', items.filter((o) => status(o) === key).length), node('small', title));
      counts.append(b);
    }
    detail.append(
      box(
        node('h2', rooms[state.room] || '整屋概览'),
        caption(
          list.length +
            ' 个实例 · ' +
            items.length +
            ' 份资产定义' +
            (list.some((v) => !v.asset) ? ' · 含原生件' : ''),
        ),
        node('h3', '原外形检查'),
        counts,
        caption('按资产定义统计 · 本页未复验'),
      ),
    );
    if (data.calibration)
      detail.append(
        box(
          node('h3', '安装复核'),
          button('查看门洞、卡座和支撑面  ↗', () => calibrationView('opening'), 'issue'),
          caption('演示几何 · 现场尺寸与容差待确认'),
        ),
      );
    if (library) detail.append(button(state.room ? '盘点本房间素材  ↗' : '查看素材与缺口  ↗', () => library.open(null,state.room), 'issue'));
    const bad = list.filter((o) => status(o) === 'failed');
    if (bad.length) detail.append(box(node('h3', '待处理问题'), ...bad.map(issue)));
    if (state.room)
      detail.append(
        box(node('h3', '房间物件'), ...list.map((v) => button(names.get(v), () => select(v), 'issue'))),
      );
    detail.append(
      box(
        node('h3', '空间依据'),
        node('p', '房间按登记物件定位，边界未核。墙体与玻璃沿用结构草稿。', 'notice'),
        button('查看示意底图', () => enlarge(layout.cad, '合成平面图'), 'issue'),
      ),
    );
    return;
  }
  const batch = batches[r.batch],
    c = check(r);
  const notice = node('div', '', 'notice ' + (status(r) === 'failed' ? 'warn' : ''));
  notice.append(
    node('b', '原记录 · ' + states[status(r)]),
    c?.reason || '独立原生文件及摆放记录，缺少普通外形检查。',
  );
  const isolate = button(
    state.solo ? '显示周围环境' : '单件查看',
    () => {
      state.solo = !state.solo;
      state.objects = true;
      inspect();
      sync(true);
    },
    'issue',
  );
  detail.append(
    box(
      caption(rooms[r.room] + '  /  ' + batch.label),
      node('h2', names.get(r)),
      ...(example?.changes.has(r.id) ? [node('div','合版变更 · '+example.changes.get(r.id).revision+
          '。当前摆放取自合版，以下检查、图证与来源沿用底版。','notice')] : []),
      ...(quality?.has(r) ? [button('本实例质量问题', () => quality.open(r), 'issue')] : []),
      ...(versions ? [button('相关版本与成果', () => versions.open(r.id), 'primary')] : []),
      isolate,
      notice,
      caption(
        '用户采用 · ' +
          (r.adoption === 'pending' ? '待确认' : r.adoption === 'unknown' ? '未登记' : r.adoption) +
          '　现场安装 · 待验',
      ),
    ),
  );
  if (data.calibration) {
    const contact = data.calibration.contacts[r.id];
    detail.append(
      box(
        node('h3', '支撑面采样'),
        node('p', supportName(contact)),
        button(gapText(contact), () => calibrationView('contacts'), 'issue'),
        caption('模型距离 · 现场安装待验'),
      ),
    );
  }
  if (recheck?.has(r)) {
    const result = data.recheck.items.find((item) => item.id === r.id);
    const note = node('div', '', 'notice');
    note.append(node('b', result.mode === 'repair' ? '本次复验 · 局部修复候选' : '本次复验 · 原件补证'), result.reason);
    notice.after(note, button('查看部件复验与原位对照  ↗', () => recheck.open(r), 'issue'));
  }
  if (library) detail.append(button('查看素材与同类候选  ↗', () => library.open(r), 'issue'));
  if (editor?.ids.includes(r.id)) detail.append(button('在副本中调整这件家具  ↗', () => editor.open(r), 'issue'));
  const pictures = box(node('h3', '图像依据'));
  function photo(key, title) {
    const n = button('', () => enlarge(key, title), 'picture');
    n.append(picture(key, title), node('span', title + '　↗'));
    pictures.append(n);
  }
  if (c?.photo)
    photo(
      c.photo,
      defs.filter((o) => check(o)?.photo === c.photo).length > 1 ? '原外形审稿图 · 多件同场' : '原外形审稿图',
    );
  for (const ref of r.references) photo(ref, '制作参考图');
  if (pictures.childElementCount > 1) detail.append(pictures);
  const source = node('details');
  source.append(
    node('summary', '实例与来源 · ' + r.version),
    node('p', '轻量包围范围最大偏差 ' + (r.display_error_m * 1000).toFixed(2) + ' mm'),
  );
  for (const value of [
    r.id,
    r.task,
    r.file,
    r.sha,
    batch.scene_id,
    batch.scene_revision,
    batch.report,
    batch.model,
    r.normalization && '归一化 ' + JSON.stringify(r.normalization),
    r.fit && 'Fit ' + JSON.stringify(r.fit),
    '摆放 ' + JSON.stringify(r.placement),
  ])
    if (value) source.append(node('p', value));
  detail.append(
    box(
      node('h3', '登记位置 · 米'),
      caption(
        'XYZ　' +
          r.placement
            .slice(0, 3)
            .map((v) => v[3].toFixed(3))
            .join('　'),
      ),
      source,
    ),
  );
  for (const x of r.checks) {
    const n = node('details');
    n.append(
      node(
        'summary',
        ({ glb: '文件读取', shape: '外形', fit: '试摆', origin: '原点' }[x.id] || x.id) +
          ' · ' +
          ({ passed: '原记录通过', failed: '原记录失败', not_checked: '未检查' }[x.status] || x.status),
      ),
      node('p', x.reason),
    );
    if (x.file) n.append(node('p', x.file));
    detail.append(n);
  }
  detail.append(button('返回房间', () => select(null, r.room), 'issue'));
}
function select(r, room = '', refocus = true) {
  if (!r) state.solo = false;
  state.id = r?.id || '';
  state.room = r?.room || room;
  if (r) {
    state.objects = true;
    if (!$('tree').querySelector('[data-id="' + CSS.escape(r.id) + '"]')) {
      $('find').value = '';
      $('filter').value = '';
    }
  }
  if (innerWidth <= 800) sidebar('Left', false);
  if (r && innerWidth > 800) sidebar('Right', true);
  directory();
  inspect();
  sync(refocus);
  $('tree').querySelector('.child.active')?.scrollIntoView({ block: 'nearest' });
}

function svg(tag, attrs) {
  const n = document.createElementNS('http://www.w3.org/2000/svg', tag);
  for (const [k, v] of Object.entries(attrs)) n.setAttribute(k, v);
  return n;
}
const plan = $('plan'),
  toPoints = (pts) => pts.map(([x, y]) => x + ',' + -y).join(' ');
const tags = new Map();
for (const [code, label] of Object.entries(rooms)) {
  const b = button(label, () => select(null, code), 'room-tag');
  $('labels').append(b);
  tags.set(code, b);
}
function projectTags(project) {
  const used = [];
  for (const [code, b] of tags) {
    b.hidden = true;
    if (!state.tags || state.id || (state.room && state.room !== code)) continue;
    const pts = roomRows(code).flatMap((r) => r.bounds);
    if (!pts.length) continue;
    const [x, y] = project([0, 1].map((i) => pts.reduce((a, p) => a + p[i], 0) / pts.length));
    if (
      x < 30 ||
      y < 76 ||
      x > $('stage').clientWidth - 58 ||
      y > $('stage').clientHeight - 45 ||
      used.some(([a, c]) => Math.abs(a - x) < 72 && Math.abs(c - y) < 28)
    )
      continue;
    used.push([x, y]);
    b.hidden = false;
    b.style.left = x + 'px';
    b.style.top = y + 'px';
  }
}
function resizePlan() {
  if (!planBox || state.mode !== 'plan') return;
  plan.setAttribute('viewBox', planBox.join(' '));
  const m = plan.getCTM();
  if (m) projectTags(([x, y]) => [x * m.a + m.e, -y * m.d + m.f]);
}
function drawPlan(fit) {
  plan.replaceChildren();
  const { floor, walls, glass, registration: reg } = layout;
  if (!planBox || fit) {
    const pts = state.room ? subset().flatMap((r) => r.bounds) : floor;
    const xs = pts.map((p) => p[0]),
      ys = pts.map((p) => -p[1]);
    const dim = (a) => Math.max(...a) - Math.min(...a);
    const margin = current()?.id ? 1 : 0.8;
    planBox = [
      Math.min(...xs) - margin,
      Math.min(...ys) - margin,
      dim(xs) + 2 * margin,
      dim(ys) + 2 * margin,
    ];
  }
  resizePlan();
  plan.append(
    svg('polygon', { points: toPoints(floor), fill: '#ffffff', stroke: '#a5aaa9', 'stroke-width': 0.03 }),
  );
  if (state.overlay && reg) {
    const [x, y] = reg.origin,
      k = reg.scale;
    const image = svg('image', {
      href: media(layout.cad),
      x: -x / k,
      y: -y / k,
      opacity: state.alpha / 100,
      transform: 'scale(1)',
    });
    const probe = new Image();
    probe.onload = () => {
      image.setAttribute('width', probe.width / k);
      image.setAttribute('height', probe.height / k);
    };
    probe.onerror = () => {
      $('loading').textContent = '底图失效 · 显示草稿';
    };
    probe.src = media(layout.cad);
    plan.append(image);
  }
  if (state.walls && !state.solo) {
    for (const wall of walls)
      plan.append(
        svg('path', {
          d: [wall.points, ...wall.holes].map((p) => 'M' + toPoints(p) + 'Z').join(' '),
          fill: '#34434a',
          'fill-rule': 'evenodd',
        }),
      );
    for (const points of glass)
      plan.append(svg('polyline', { points: toPoints(points), stroke: '#71aec2', 'stroke-width': 0.08 }));
  }
  if (data.calibration && state.measurements && !state.solo) drawMeasurements(data.calibration);
  if (!state.objects) return;
  for (const r of [...rows].sort((a, b) => Number(a === current()) - Number(b === current()))) {
    if (state.solo && current() !== r) continue;
    const [a, b] = r.bounds,
      chosen = r === current();
    const g = svg('g', { 'data-id': r.id, tabindex: 0, role: 'button', 'aria-label': names.get(r) });
    const color = chosen ? '#00816b' : status(r) === 'failed' ? '#d65124' : '#4e7775';
    const title = svg('title', {});
    title.textContent = names.get(r);
    g.append(
      title,
      svg('rect', {
        x: a[0],
        y: -b[1],
        width: b[0] - a[0],
        height: b[1] - a[1],
        rx: 0.03,
        stroke: color,
        'stroke-width': chosen ? 0.065 : 0.023,
        fill: color,
        'fill-opacity': chosen ? 0.5 : 0.13,
      }),
      svg('circle', {
        cx: (a[0] + b[0]) / 2,
        cy: -(a[1] + b[1]) / 2,
        r: chosen ? 0.112 : 0.058,
        fill: color,
      }),
    );
    g.onclick = () => {
      if (!moved) select(r, '', false);
    };
    g.onkeydown = (e) => {
      if (e.key === 'Enter' || e.key === ' ') {
        e.preventDefault();
        select(r, '', false);
      }
    };
    plan.append(g);
  }
}
function drawMeasurements({ drawing, opening, corner, structure }) {
  const green = '#007463',
    red = '#bb4115';
  const layer = svg('g', { 'data-measurements': '', 'pointer-events': 'none' });
  const line = (p, q, color) =>
    layer.append(
      svg('polyline', {
        points: toPoints([p, q]),
        stroke: color,
        'stroke-width': 0.036,
        'stroke-linecap': 'round',
      }),
    );
  const label = (x, y, text, fill) => {
    const el = svg('text', {
      x,
      y: -y,
      fill,
      'font-size': 0.14,
      'text-anchor': 'middle',
      'font-weight': 700,
      'paint-order': 'stroke',
      stroke: 'white',
      'stroke-width': 0.045,
    });
    el.textContent = text;
    layer.append(el);
  };
  for (const [i, p] of drawing.anchors.entries()) {
    layer.append(
      svg('circle', {
        cx: p.xy[0],
        cy: -p.xy[1],
        r: 0.1,
        stroke: 'white',
        'stroke-width': 0.025,
        fill: p.matched ? green : red,
      }),
    );
    label(p.xy[0], p.xy[1] + 0.17, (i < 2 ? '控' : '检') + (i < 2 ? i + 1 : i - 1), p.matched ? green : red);
  }
  for (const w of structure.walls.filter((w) => w.mismatch)) {
    const ring = layout.walls[w.index].points;
    layer.append(
      svg('polygon', {
        points: toPoints(ring),
        fill: red,
        'fill-opacity': 0.65,
        stroke: red,
        'stroke-width': 0.03,
      }),
    );
  }
  const [a, b] = opening.bounds,
    [left, right] = opening.gap;
  for (const [x1, x2] of [
    [a[0], left],
    [right, b[0]],
  ])
    layer.append(
      svg('rect', {
        x: x1,
        y: -b[1],
        width: x2 - x1,
        height: b[1] - a[1],
        stroke: red,
        fill: red,
        'fill-opacity': 0.14,
        'stroke-width': 0.024,
        'stroke-dasharray': '.06 .03',
      }),
    );
  line(...drawing.edges, green);
  line([left, b[1]], [right, b[1]], red);
  label((left + right) / 2, b[1] - 0.22, '柜 ' + mm(opening.available), red);
  label(
    (opening.ends[0] + opening.ends[1]) / 2,
    drawing.edges[0][1] + 0.12,
    '门 ' + mm(opening.width),
    green,
  );
  for (const w of corner.wings) {
    const pos = (s, g) => (w.axis === 0 ? [w.plane + g, s] : [s, w.plane + g]);
    layer.append(
      svg('path', {
        d: 'M' + toPoints(w.stations.map((s, i) => pos(s, w.gaps[i]))),
        stroke: red,
        fill: 'none',
        'stroke-width': 0.022,
        'stroke-dasharray': '0.055 0.025',
      }),
    );
    w.stations.forEach((s, i) => line(pos(s, 0), pos(s, w.gaps[i]), red));
    const [x, y] = pos(w.stations[1], w.gaps[1]);
    label(x + (w.axis === 0 ? 0.69 : 0), y + (w.axis === 1 ? 0.19 : 0), '卡座 ' + mm(w.gaps[1]), red);
  }
  plan.append(layer);
}
let drag = null,
  moved = false;
plan.onpointerdown = (e) => {
  moved = false;
  drag = [e.clientX, e.clientY, ...planBox];
};
plan.onpointermove = (e) => {
  if (!drag || !e.buttons) return;
  const dx = drag[0] - e.clientX,
    dy = drag[1] - e.clientY;
  if (Math.hypot(dx, dy) < 4 && !moved) return;
  moved = true;
  const k = plan.getScreenCTM().a;
  planBox[0] = drag[2] + dx / k;
  planBox[1] = drag[3] + dy / k;
  resizePlan();
  persist();
};
plan.onpointerup = () => (drag = null);
function zoom(f) {
  if (state.mode !== 'plan') return viewer?.zoom(f);
  if (planBox[2] / f < 0.2 || planBox[2] / f > 100) return;
  for (let i = 0; i < 2; i++) {
    planBox[i] += (planBox[i + 2] * (1 - 1 / f)) / 2;
    planBox[i + 2] /= f;
  }
  resizePlan();
  persist();
}
plan.onwheel = (e) => {
  e.preventDefault();
  zoom(e.deltaY > 0 ? 0.88 : 1.14);
};
$('plus').onclick = () => zoom(1.25);
$('minus').onclick = () => zoom(0.8);
$('focus').onclick = () => sync(true);
$('reset').onclick = () => select(null);
$('layers').onclick = () => {
  const options = $('options');
  options.hidden = !options.hidden;
  $('layers').setAttribute('aria-expanded', String(!options.hidden));
  $('layers').classList.toggle('active', !options.hidden);
};
document.addEventListener('keydown', (e) => {
  if (e.key === 'Escape' && !$('options').hidden) $('layers').click();
});
const modes = [...document.querySelectorAll('[data-mode]')];
for (const b of modes)
  b.onclick = () => {
    state.mode = b.dataset.mode;
    sync(true);
  };
$('original').onclick = () => enlarge(layout.cad, '完整示意底图');
$('level').max = layout.height;
$('overlay').disabled = !layout.registration;
$('residual').textContent = layout.registration
  ? layout.registration.probes +
    ' 处检验点 · 最大偏差 ' +
    layout.registration.error.toFixed(2) +
    ' px，现场尺度待核。'
  : '底图未配准，仅可单独查看。';
for (const k of ['level', 'alpha'])
  $(k).oninput = () => {
    state[k] = Number($(k).value);
    sync();
  };
for (const k of flags.slice(0, 6))
  $(k).onchange = () => {
    state[k] = $(k).checked;
    sync();
  };
function sync(fit = false, restoring = false) {
  const flat = state.mode === 'plan';
  recheck?.sync(flat || !state.objects ? null : state.id);
  $('planOptions').hidden = !flat;
  plan.toggleAttribute('hidden', !flat);
  $('threeOptions').hidden = $('viewport').hidden = flat;
  $('height').textContent = Number(state.level).toFixed(2) + ' m';
  $('level').disabled = !state.cut;
  $('alpha').disabled = !state.overlay;
  for (const k of flags.slice(0, 6)) $(k).checked = state[k];
  for (const k of ['level', 'alpha']) $(k).value = state[k];
  for (const k of ['solid', 'dark']) document.body.classList.toggle(k, state[k]);
  for (const b of modes) b.setAttribute('aria-pressed', String(state.mode === b.dataset.mode));
  $('context').textContent = [
    rooms[state.room] || '整屋',
    names.get(current()) || roomRows(state.room).length + ' 个实例',
  ].join('  /  ');
  $('hint').textContent = flat
    ? '草稿轮廓与物件范围 · 滚轮缩放'
    : state.solo
      ? '单件预览 · 拖动旋转'
      : '轻量预览 · 拖动旋转 / 右键平移';
  $('measurements').checked = !!state.measurements;
  if (flat && state.measurements && data.calibration && !state.solo)
    $('hint').textContent = '校准标记 · 绿为匹配点和门线，橙为差异或待核 · 柜体为投影范围';
  if (flat) drawPlan(fit);
  else viewer?.update(state, subset(), fit, restoring ? frame : null);
  persist();
}
$('prefs').onclick = () => {
  show('显示设置');
  for (const [k, label] of [
    ['dark', '深色界面'],
    ['solid', '降低透明度'],
  ]) {
    const check = node('input');
    check.type = 'checkbox';
    check.checked = state[k];
    check.onchange = () => {
      state[k] = check.checked;
      sync();
    };
    const l = node('label');
    l.append(check, label);
    body.append(l);
  }
};
$('resume').onclick = () => {
  const area = node('textarea');
  area.value = JSON.stringify(position());
  area.setAttribute('aria-label', '当前位置码');
  const message = node('p', '换端口或重启时，在同版本的“接续位置”中粘贴此位置码。仅包含选择、视角与版本。');
  show(
    '接续位置',
    message,
    area,
    button('复制当前位置', async () => {
      area.select();
      try {
        await navigator.clipboard.writeText(area.value);
        message.textContent = '已复制';
      } catch {
        message.textContent = '请按 Ctrl+C 复制';
      }
    }),
    button(
      '恢复输入的位置',
      () => {
        try {
          restore(area.value);
        } catch {
          message.textContent = '版本不符或位置无效，已保留当前位置。';
          return;
        }
        $('find').value = $('filter').value = '';
        directory();
        inspect();
        sync(false, true);
        modal.close();
        if (pair) compare.position(pair,true);
      },
      'primary',
    ),
  );
};
$('history').onclick = () => {
  show(
    '版本与来源',
    node('p', '只读快照 · ' + revision.slice(0, 12) + '　' + data.files + ' 份来源及派生文件'),
    node('p', '显示各批原检查结论。工程内既有未登记物件不计入本次汇总。'),
  );
  for (const [file, problem] of Object.entries(failures))
    body.append(node('p', problem + ' · ' + file, 'warn'));
  for (const [i, b] of batches.entries()) {
    const section = box(
      node('b', b.label + '　' + rows.filter((r) => r.batch === i).length + ' 个实例'),
      caption(b.scene_id + ' / ' + b.scene_revision),
      node('p', b.model),
      caption('SHA-256 · ' + b.sha),
      caption(b.report),
    );
    section.className = 'section';
    body.append(section);
  }
};
function mm(n) {
  return Number((n * 1000).toFixed(1)) + ' mm';
}
function supportName(c) {
  return c.patches.length ? '开孔四周 · ' + c.patches.length + ' 块台面' : c.host;
}
function gapText(c) {
  const range = c.hits ? mm(c.low) + (c.high - c.low > 0.0001 ? ' 至 ' + mm(c.high) : '') : '未测得距离';
  return range + ' · ' + c.hits + '/' + c.total + ' 点命中';
}
function updateCalibrationStatus() {
  const el = $('calibrationStatus');
  if (!el) return;
  const stale = Object.keys(failures).length;
  el.textContent = stale ? '来源变化 · 仅供历史回看' : lastStatus.pending === false ? '演示快照' : '来源待核';
  el.className = stale ? 'warn' : 'caption';
}
function calibrationView(tab) {
  const cal = data.calibration;
  const { opening: op, corner, contacts, structure: base, drawing: cad } = cal;
  const tabs = node('nav');
  for (const [key, title] of [
    ['opening', '门洞与柜体'],
    ['seat', '转角卡座'],
    ['base', '图纸与建筑'],
    ['contacts', '支撑面 · ' + rows.length],
  ]) {
    const b = button(title, () => calibrationView(key));
    b.dataset.calibration = key;
    b.setAttribute('aria-pressed', String(tab === key));
    tabs.append(b);
  }
  const status = node('span');
  status.id = 'calibrationStatus';
  tabs.append(status);
  show('空间校准', tabs);
  modal.className = 'calibration';
  updateCalibrationStatus();
  const note = (str) => node('p', str, 'notice');
  const locate = (target) => {
    modal.close();
    state.mode = 'plan';
    state.overlay = !!layout.registration;
    state.walls = state.measurements = true;
    select(null);
    if (target) {
      const [a, b] = target.bounds;
      planBox = [a[0] - 0.8, -b[1] - 0.95, b[0] - a[0] + 1.6, b[1] - a[1] + 1.9];
      resizePlan();
      persist();
    }
  };
  const heading = (title, description) => body.append(node('h2', title), node('p', description));
  const table = (headers, values) => {
    const table = node('table');
    const head = table.createTHead().insertRow();
    headers.forEach((h) => head.append(node('th', h)));
    const list = table.createTBody();
    for (const cells of values) {
      const tr = list.insertRow();
      for (const cell of cells) tr.insertCell().append(cell);
    }
    const area = node('div', '', 'measure-grid');
    area.append(table);
    body.append(area);
  };
  const metrics = (items) => {
    const strip = node('section', '', 'metrics');
    for (const [label, value] of items) strip.append(box(caption(label), node('b', value)));
    body.append(strip);
  };
  const xy = (p) => p.map((n) => Number(n.toFixed(3))).join(' , ');
  if (tab === 'opening') {
    const [a, b] = op.gap,
      [x, y] = op.ends;
    heading(
      op.deficit > 0 ? '开口宽度不足，移至中心后仍差 ' + mm(op.deficit) : '门洞与柜体开口对照',
      op.name + ' · 历史资产 · 沿柜深投影，取各采样高度共有的净区间',
    );
    metrics([
      ['墙端净距', mm(op.width)],
      ['柜内采样净宽', mm(op.available)],
      ['当前重合宽度', mm(op.overlap)],
      ['柜内采样净高', mm(op.height)],
    ]);
    const chart = svg('svg', {
      viewBox: '0 0 700 164',
      role: 'img',
      'aria-label': '同一水平坐标下的墙端、柜体开口和对中预演',
    });
    const min = Math.min(x, a, a + op.shift),
      max = Math.max(y, b, b + op.shift);
    const pos = (n) => 140 + ((n - min) * 496) / (max - min);
    for (const v of [x, y]) {
      chart.append(
        svg('line', {
          x1: pos(v),
          x2: pos(v),
          y1: 20,
          y2: 139,
          stroke: 'var(--soft)',
          'stroke-dasharray': '3 4',
        }),
      );
    }
    for (const [name, start, end, h, color] of [
      ['原生墙端', x, y, 30, 'accent'],
      ['柜体开口', a, b, 79, 'alert'],
      ['仅平移预演', a + op.shift, b + op.shift, 128, 'soft'],
    ]) {
      const label = svg('text', { x: 15, y: h + 5, fill: 'currentColor' });
      label.textContent = name;
      chart.append(
        label,
        svg('rect', {
          x: pos(start),
          y: h - 6,
          width: pos(end) - pos(start),
          height: 12,
          rx: 3,
          fill: 'var(--' + color + ')',
        }),
      );
      for (const v of [start, end]) {
        const t = svg('text', { x: pos(v), y: h + 23, 'text-anchor': 'middle', fill: 'currentColor' });
        t.textContent = mm(v);
        chart.append(t);
      }
    }
    body.append(
      chart,
      button('在平面核对柜体和门线', () => locate(op), 'issue'),
      note(
        '对中需要沿 X 平移 ' +
          mm(op.shift) +
          '，宽度、柜深和顶高保持。' +
          (op.spill < 0 ? '移动后外缘还会越过楼板最西端 ' + mm(-op.spill) + '。' : '') +
          '未修改模型。需先确认门套、净高、开启方向及加工余量，再分件处理。',
      ),
    );
    table(
      ['构件依据', '模型测量'],
      [
        ['门洞墙段', op.jambs.join(' / ')],
        ['柜底对饰面', gapText(contacts[op.asset])],
        ['柜后缘至墙前平面投影', mm(op.back)],
        ['柜深 / 顶标高 / 网格数', mm(op.depth) + ' / ' + mm(op.top) + ' / ' + op.parts],
      ],
    );
    table(
      ['采样标高', '左内缘 X', '右内缘 X', '净宽'],
      op.profile.map(([z, l, r]) => [mm(z), mm(l), mm(r), mm(r - l)]),
    );
  } else if (tab === 'seat') {
    heading('卡座两翼分别对照实际窗框', corner.name + ' · ' + corner.parts + ' 个网格 · 历史资产');
    const wings = corner.wings;
    metrics(
      wings
        .map((w) => ['XY'[w.axis] + ' 向最小间距', mm(Math.min(...w.gaps))])
        .concat([['底部对饰面', gapText(contacts[corner.asset])]]),
    );
    body.append(
      note('两侧对应窗构件。当前只量到框面，承重墙、收口和安装容差待确认。不能按该距离直接推至贴合。'),
      button('在平面查看两翼间距', () => locate(corner), 'issue'),
    );
    for (const w of wings) {
      body.append(
        node('h3', 'XY'[w.axis] + ' 向 · ' + w.host + '　端点相对夹角 ' + w.angle.toFixed(3) + '°'),
      );
      table(
        ['采样标高', 'YX'[w.axis] + ' 向位置', '框面坐标', '卡座边缘', '有向间隙'],
        w.stations.map((s, i) => [w.z, s, w.plane, w.plane + w.gaps[i], w.gaps[i]].map(mm)),
      );
    }
  } else if (tab === 'base') {
    const [floor, finish, ceiling] = base.levels;
    const issues = base.walls.filter((w) => w.mismatch);
    heading(
      '从图纸到模型',
      cad.layer +
        ' · 原点 ' +
        xy(cad.origin) +
        ' · ' +
        cad.units_per_m +
        ' 图纸单位 / 米' +
        (data.assumed ? '（暂估）' : ''),
    );
    metrics([
      ['层高依据', mm(base.storey)],
      ['模型净高', mm(base.clear)],
      ['顶板厚度', mm(ceiling[1] - ceiling[0])],
      ['竖向闭合差', mm(base.closure)],
    ]);
    table(
      ['底图控制与独立检查', '模型坐标 / m', '同组 CAD 端点', '误差'],
      cad.anchors.map((p, i) => [
        i < 2 ? '控制 ' + (i + 1) : '检查 ' + (i - 1),
        xy(p.xy),
        p.matched ? '线段 ' + p.segment : '无近点',
        p.matched ? mm(p.error) : '待复核',
      ]),
    );
    body.append(
      note(
        '同图层组端点搜索半径 ' +
          mm(cad.snap) +
          '。底图拟合' +
          (layout.registration ? '最大残差 ' + layout.registration.error.toFixed(2) + ' px' : '无可靠结果') +
          '。底图对齐无法证实现场尺寸。',
      ),
    );
    table(
      ['尺寸依据', '实测或差异'],
      [
        [
          'CAD 门线 ' + cad.line + ' / 墙端 ' + cad.jambs.join('、'),
          mm(cad.edges[1][0] - cad.edges[0][0]) +
            ' · 与模型宽差 ' +
            mm(op.width - (cad.edges[1][0] - cad.edges[0][0])),
        ],
        ['X 向控制点间分段 · 模型', cad.chain ? cad.chain.model.map(mm).join(' + ') : '控制点待核'],
        ['X 向控制点间分段 · 图纸', cad.chain ? cad.chain.drawing.map(mm).join(' + ') : '控制点待核'],
        ...base.surfaces.map((name, i) => [name, [floor, finish, ceiling][i].map(mm).join(' 至 ')]),
        [
          '顶板底面',
          base.underside_area
            ? base.underside_area.toFixed(3) + ' m²'
            : '仅有底标高，未找到底面三角形。吊点待复核。',
        ],
        ['楼板 / 顶板轮廓点最大偏差', mm(base.floor_error) + ' / ' + mm(base.ceiling_error)],
        [
          '玻璃跨度',
          base.glass.length + ' 段 · 平面最大偏差 ' + mm(Math.max(...base.glass.map((v) => v.error))),
        ],
        [
          '墙段',
          base.walls.length + ' 段实测 · ' + issues.length + ' 段差异 · ' + base.missing.length + ' 段未映射',
        ],
        ...issues.map((w) => [
          w.name + ' · 内环 ' + w.holes,
          '顶面 ' + w.area.toFixed(3) + ' m² / 草稿 ' + w.expected.toFixed(3) + ' m²',
        ]),
        ['未映射草稿序号（从 0 起）', base.missing.join('、') || '无'],
      ],
    );
    body.append(button('在平面查看图纸', () => locate(null), 'issue'));
  } else {
    heading(
      '逐件核对安装方向',
      '取最外侧 0.5 mm 范围的极值点，开孔单独测搭接边下表面。正值为间隙，负值为越过目标表面。未命中需复核。选择物件可回到空间。',
    );
    const keys = ['missing', 'overlap', 'gap', 'touch'],
      labels = ['有点未命中', '越过表面', '留有间隙', '局部接触'];
    const ordered = [...rows].sort(
      (a, b) => keys.indexOf(contacts[a.id].state) - keys.indexOf(contacts[b.id].state),
    );
    metrics(
      keys.map((k, i) => [labels[i], ordered.filter((r) => contacts[r.id].state === k).length + ' 件']),
    );
    table(
      ['登记实例', '支撑构件 / 探测方向', '最近至最远', '采样状态'],
      ordered.map((r) => {
        const c = contacts[r.id];
        const b = button(
          names.get(r) + ' ↗',
          () => {
            modal.close();
            select(r);
          },
          'issue',
        );
        b.dataset.instance = r.id;
        return [
          b,
          supportName(c) + ' / ' + (c.sign > 0 ? '+' : '−') + 'XYZ'[c.axis],
          gapText(c),
          node('span', labels[keys.indexOf(c.state)], c.state === 'touch' ? '' : 'warn'),
        ];
      }),
    );
  }
  body.append(
    caption(
      'Blender ' +
        cal.blender +
        ' · ' +
        cal.build +
        ' · 基准 ' +
        cal.basis.slice(0, 12) +
        ' · 合成采样示意。现场尺寸、承载与安装均未验。',
    ),
  );
}
if (data.calibration) {
  $('measurementLayer').hidden = false;
  $('measurements').onchange = () => {
    state.measurements = $('measurements').checked;
    sync();
  };
  $('calibrate').hidden = false;
  $('calibrate').onclick = () => calibrationView('opening');
}

example?.mount({button, node, show, modal, names, byID, select});
const demoRows=data.rows.map(r=>({...r,sha:r.model,displayOnly:true}));
const editor = await furnitureEditor({...data,rows:demoRows}, current);
if (data.calibration) openingStudy(data);
compare = comparison(data, openComparison, catalog => {
  if (catalog.resume) {
    if (catalog.merge) document.querySelector('#project + .tag').textContent = '底版只读';
    versions = versionBrowser({catalog,modal,show,node,button,compare,select,byID,names,data});
    if (catalog.visual?.length) {
      const targets=catalog.visual;
      const photos=button('合版效果图',()=>targets.length===1 ? location.assign(targets[0]+'/') : versions.open());
      photos.id='visual';
      $('versions').after(photos);
      if (catalog.tours?.length) {
        const tours=catalog.tours;
        const tour=button('跨空间漫游',()=>tours.length===1 ? location.assign(tours[0]+'/tour/') : versions.open());
        tour.id='tour';
        photos.after(tour);
      }
      $('stills').textContent='原静帧图库';
      $('walkthrough').textContent='原漫游短片';
    }
    modal.addEventListener('close',()=>{if(location.hash.startsWith('#versions=')) persist();});
    inspect();
  }
  if (versionLink && versions && (versionLink===catalog.signature || versionLink==='open')) {
    const edited=catalog.cases.find(c=>c.b==='试色');
    versions.open(versionLink==='open' ? null : captureLink ? byID.get(captureLink)?.id : edited?.id);
  } else if (versionLink || (pair && !openComparison && !compare.position(pair,true))) {
    pair=undefined;
    show('无法恢复版本',node('p','目录不同或位置无效。请重新选择版本。'));
  }
}, next => { pair=next; persist(); });
objectPreview(data, row => select(row, '', false), openPreview);
for (const entry of ['stills','walkthrough']) fetch(entry).then(r => r.ok && r.json()).then(available => {
  if (!available) return;
  $(entry).hidden = false;
  $(entry).onclick = () => recording ? location.assign(entry+'/') : document.getElementById(entry==='stills'?'studio':'movie').click();
}).catch(() => {});
const library = data.library ? projectLibrary({data,modal,body,show,node,button,select,media,calibrationView,editor}) : null;
const recheck = data.recheck ? partReview({
  data, modal, show, node, button, picture, viewer: () => viewer,
  locate(row) {
    state.mode = 'perspective';
    state.white = state.solo = false;
    select(row);
    if (innerWidth <= 1100) sidebar('Right', false);
  },
}) : null;
if (recheck) {
  $('recheck').hidden = false;
  $('recheck').onclick = () => recheck.open(current());
}
if (library) {
  $('inventory').hidden=false;
  $('inventory').onclick=()=>library.open();
}
qualityBrowser({data,modal,show,node,button,names,byID,calibrationView,recheck,
  versions: id => versions?.open(id),
  locate(row,mode) {
    modal.close();
    state.mode=mode; state.solo=false; state.walls=true;
    select(row);
  }
}).then(panel=>{quality=panel;if(panel && current()) inspect();});

// Use the same enabled controls as the header, including late arrivals from the version catalogue.
mountPages({data, node, button, show, modal, select, sync, byID,
  state:()=>state, viewer:()=>viewer, compare, inspect, directory, persist});
const sections = [
  ['演示案例','guide native studio shots travel exampleLink'],
  ['工程与接续', 'handoff versions exampleScene history resume'],
  ['检查与素材', 'quality calibrate inventory recheck'],
  ['调整与对照', 'furniture opening compare preview'],
  ['成果回看', 'exampleShow visual tour stills walkthrough'],
  ['视图设置', 'prefs'],
];
const navigate = $('navigate');
const header = navigate.closest('header');
function fitHeader() {
  // Keep the original action available to the navigation dialog even when its shortcut does not fit.
  const shortcuts = Array.from(header.querySelectorAll('button:not([hidden])')).filter(el=>el!==navigate);
  for (const el of shortcuts) el.classList.remove('viaNavigation');
  while (shortcuts.length && header.scrollWidth > header.clientWidth) {
    const action = shortcuts.pop();
    if (action === document.activeElement) navigate.focus();
    action.classList.add('viaNavigation');
  }
}
new MutationObserver(fitHeader).observe(header,{subtree:true,childList:true,attributeFilter:['hidden']});
new ResizeObserver(fitHeader).observe(header);
fitHeader();
navigate.disabled = false;
navigate.onclick = async () => {
  const identity = node('small','正在读取运行版本…'), progress = node('div','','navProgress');
  const grid = node('div','','navGroups');
  const update = () => {
    progress.textContent = [$('health').textContent, $('loading').textContent].filter(Boolean).join('　·　');
    progress.classList.toggle('warn', !$('stale').hidden);
  };
  const entries = new Map();
  for (const [label, keys] of sections) {
    const group = node('section');
    group.append(node('h3',label));
    grid.append(group);
    for (const key of keys.split(' ')) {
      const item = button('', () => {
        const target = $(key);
        if (!target || target.hidden || target.disabled) return;
        modal.close();
        target.click();
      });
      item.dataset.target = key;
      entries.set(key,item);
      group.append(item);
    }
  }
  const syncGroups = () => {
    for (const [key,item] of entries) {
      const target = $(key);
      item.hidden = !target || target.hidden;
      if (!item.hidden) {
        item.textContent = target.textContent.trim() || target.getAttribute('aria-label');
        item.disabled = target.disabled;
      }
    }
    for (const group of grid.children) group.hidden = !group.querySelector('button:not([hidden])');
  };
  syncGroups();
  update();
  show('功能导航', progress, grid, identity);
  modal.classList.add('navigation');
  const observer = new MutationObserver(() => {
    if (!modal.open || !grid.isConnected) return observer.disconnect();
    update();
    syncGroups();
  });
  observer.observe(header, {subtree:true,childList:true,attributeFilter:['disabled','hidden']});
  for (const key of ['health','loading']) observer.observe($(key),{childList:true});
  modal.addEventListener('close',()=>observer.disconnect(),{once:true});
  try {
    const info = await fetch('runtime').then(r=>r.json());
    identity.textContent = 'Skill '+info.version+'　·　面板 '+info.panel.slice(0,12)+
      '　·　原生要求 Blender '+info.blender.version+' / '+info.blender.build;
  } catch {
    identity.textContent = '运行版本读取失败，请核对所选候选。';
  }
};
let timer;
async function health(which = 'status') {
  clearTimeout(timer);
  try {
    lastStatus = await fetch(which).then((r) => r.json());
    editor?.health(lastStatus);
    compare.health(lastStatus);
    failures = lastStatus.failed;
    quality?.health(lastStatus);
    versions?.health(lastStatus);
    recheck?.health(lastStatus);
    updateCalibrationStatus();
    library?.health(lastStatus);
    const n = Object.keys(failures).length;
    $('stale').hidden = !n;
    const b = $('health');
    b.replaceChildren(
      icon('refresh'),
      n ? n + ' 份来源异常' : lastStatus.pending ? '来源核对中'+(lastStatus.completed==null?'':' · '+lastStatus.completed+'/'+data.files)
        : (versions?'演示快照 · ':'演示快照 · ') + data.files,
    );
    b.className = n ? 'warn' : lastStatus.pending ? '' : 'ok';
    b.disabled = lastStatus.pending && !n;
    if (n) $('history').classList.add('warn');
    else $('history').classList.remove('warn');
  } catch {
    lastStatus = {};
    editor?.health(lastStatus);
    quality?.health(lastStatus);
    compare.health(lastStatus);
    recheck?.health(lastStatus);
    library?.health(lastStatus);
    updateCalibrationStatus();
    $('health').textContent = '服务不可用 · 重试';
    $('health').disabled = false;
  }
  timer = setTimeout(
    () => health(lastStatus.pending ? 'status' : 'refresh'),
    lastStatus.pending ? 900 : 6000,
  );
}
$('health').onclick = () => {
  if (Object.keys(failures).length) $('history').click();
  health('rescan');
};
window.addEventListener('focus', () => health('refresh'));
adapt();
if (fromStill) select(fromStill);
else {
  directory();
  inspect();
  sync();
}
health();
$('loading').textContent = '正在读取三维资源';
function fallback() {
  viewer = null;
  state.mode = 'plan';
  sync();
  for (const b of modes) b.disabled = b.dataset.mode !== 'plan';
  $('loading').textContent = '三维不可用 · 已保留平面和图证，恢复后刷新';
}
try {
  const { space } = await import('./space.js');
  viewer = space(
    $('viewport'),
    data,
    (r) => select(r, '', false),
    (value) => {
      frame = value;
      persist();
    },
    fallback,
    projectTags,
  );
  sync(false, true);
  const bad = await viewer.load((done, total) => {
    $('loading').textContent = '读取三维资源　' + done + ' / ' + total;
  }, example?.models, example?.resource);
  $('loading').textContent = bad.length ? bad.length + ' 个三维资源失效 · 保留平面和图证' : '';
  if (bad.length) {
    console.warn('失效资源', bad);
    health();
  }
} catch (e) {
  console.error(e);
  fallback();
}
