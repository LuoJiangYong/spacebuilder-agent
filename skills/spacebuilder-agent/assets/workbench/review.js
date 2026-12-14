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
const check = (r) => r.checks.find((c) => c.id === 'shape');
const status = (r) => check(r)?.status || (r.asset ? 'not_checked' : 'native');
const states = { failed: '外形失败', not_checked: '外形未检查', passed: '外形通过', native: '原生单独登记' };
const data = await fetch('data')
  .then((r) => r.json())
  .catch(() => {
    $('loading').textContent = '项目读取失败，请检查服务后重开';
    throw Error('Missing project');
  });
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
function persist() {
  clearTimeout(saveTimer);
  saveTimer = setTimeout(() => {
    const packed = { revision, state, camera: frame, view: planBox };
    const text = JSON.stringify(packed);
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
    !s ||
    !['plan', 'iso', 'top', 'perspective'].includes(s.mode) ||
    (s.room && !Object.hasOwn(rooms, s.room)) ||
    (s.id && byID.get(s.id)?.room !== s.room) ||
    flags.some((k) => typeof s[k] !== 'boolean') ||
    !(s.level >= 0.1 && s.level <= layout.height && s.alpha >= 0 && s.alpha <= 100) ||
    (p.camera && (!coords(p.camera, 7) || p.camera[6] <= 0)) ||
    (p.view && (!coords(p.view, 4) || Math.min(...p.view.slice(2)) <= 0))
  )
    throw Error('旧版本或无效位置');
  state = s;
  frame = p.camera;
  planBox = p.view;
}
let planBox = null;
let locationCode;
try {
  locationCode = localStorage.getItem('spacebuilder.review.' + revision);
} catch {}
if (location.hash || locationCode)
  try {
    restore(location.hash ? decodeURIComponent(location.hash.slice(1)) : locationCode);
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
  '外形失败 ' + failed.length + '　未检查 ' + defs.filter((r) => status(r) === 'not_checked').length;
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
        button('查看原始图纸', () => enlarge(layout.cad, 'CAD 候选底图'), 'issue'),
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
      isolate,
      notice,
      caption(
        '用户采用 · ' +
          (r.adoption === 'pending' ? '待确认' : r.adoption === 'unknown' ? '未登记' : r.adoption) +
          '　现场安装 · 待验',
      ),
    ),
  );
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
    planBox = [Math.min(...xs) - margin, Math.min(...ys) - margin, dim(xs) + 2 * margin, dim(ys) + 2 * margin];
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
      svg('circle', { cx: (a[0] + b[0]) / 2, cy: -(a[1] + b[1]) / 2, r: chosen ? 0.112 : 0.058, fill: color }),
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
$('original').onclick = () => enlarge(layout.cad, '完整 CAD 底图');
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
  area.value = JSON.stringify({ revision, state, camera: frame, view: planBox });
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
  for (const [file, problem] of Object.entries(failures)) body.append(node('p', problem + ' · ' + file, 'warn'));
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
let timer;
async function health(which = 'status') {
  clearTimeout(timer);
  try {
    lastStatus = await fetch(which).then((r) => r.json());
    failures = lastStatus.failed;
    const n = Object.keys(failures).length;
    $('stale').hidden = !n;
    const b = $('health');
    b.replaceChildren(
      icon('refresh'),
      n ? n + ' 份来源异常' : lastStatus.pending ? '来源核对中' : '来源一致 · ' + data.files,
    );
    b.className = n ? 'warn' : lastStatus.pending ? '' : 'ok';
    b.disabled = lastStatus.pending && !n;
    if (n) $('history').classList.add('warn');
    else $('history').classList.remove('warn');
  } catch {
    $('health').textContent = '服务不可用 · 重试';
    $('health').disabled = false;
  }
  timer = setTimeout(() => health(lastStatus.pending ? 'status' : 'refresh'), lastStatus.pending ? 900 : 6000);
}
$('health').onclick = () => {
  if (Object.keys(failures).length) $('history').click();
  health('rescan');
};
window.addEventListener('focus', () => health('refresh'));
adapt();
directory();
inspect();
sync();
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
  });
  $('loading').textContent = bad.length ? bad.length + ' 个三维资源失效 · 保留平面和图证' : '';
  if (bad.length) {
    console.warn('失效资源', bad);
    health();
  }
} catch (e) {
  console.error(e);
  fallback();
}
