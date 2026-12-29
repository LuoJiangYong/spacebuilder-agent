import { requestPage as fetch } from './offline.js';
// Project-only notes are separate from the evidence and source documents.
export function projectLibrary({ data, modal, body, show, node, button, select, media, calibrationView, editor }) {
  const lib = data.library,
    items = lib.items,
    rows = new Map(data.rows.map((r) => [r.id, r]));
  const status = {
    reuse: '复用准备',
    modify: '可改候选',
    repair: '待修复',
    check: '待复核',
    external: '外部候选',
    blocked: '缺依据',
    hold: '暂缓',
    clear: '已撤回',
  };
  const stateOrder = ['reuse', 'modify', 'repair', 'check', 'blocked', 'external'];
  const local = items.filter((i) => i.sha),
    gaps = local.filter((i) => ['repair', 'check', 'blocked'].includes(i.state));
  const sizes = (v) => v?.map((n) => (n == null ? '未知' : Math.round(n * 1000))).join(' × ') + ' mm';
  const dimensions = (i) =>
    i.placement ||
    (i.observed?.width && i.observed.depth && i.observed.height
      ? [i.observed.width, i.observed.depth, i.observed.height]
      : null);
  const distance = (a, b) => {
    const dims = (i) => {
      const d = dimensions(i);
      return d ? [Math.max(d[0], d[1]), Math.min(d[0], d[1]), d[2]] : null;
    };
    const x = dims(a),
      y = dims(b);
    return x && y ? Math.hypot(...x.map((v, n) => v - y[n])) : Infinity;
  };
  let source = '核对来源中',
    refresh = () => {};
  function health(value) {
    source =
      value.failed && Object.keys(value.failed).length
        ? '来源异常 · 仅回看历史'
        : value.pending === false
          ? ''
          : '来源待核';
    refresh();
  }
  function open(row = null, room = '') {
    const target = row ? local.find((i) => !i.historic && i.instances.includes(row.id)) : null;
    const nav = node('nav', '', 'lib-tabs'),
      filter = node('div', '', 'lib-filters'),
      grid = node('section', '', 'lib-grid'),
      detail = node('section', '', 'lib-detail');
    const banner = node('span', '', 'lib-banner'),
      counter = node('strong'),
      hint = node('span', '', 'caption'),
      line = node('div', '', 'lib-line');
    line.append(counter, hint, banner);
    const list = node('div', '', 'lib-list');
    list.append(line, grid);
    show('项目素材库 · ' + data.label, nav, filter, list, detail);
    modal.className = 'inventory';
    let tab = target ? 'similar' : 'local',
      chosen = target,
      log = null,
      busy = false,
      failure = '',
      pending = true;
    const controls = {},
      views = [];
    const search = node('input');
    search.type = 'search';
    search.placeholder = '搜索名称、类别或 ID';
    search.setAttribute('aria-label', '搜索素材');
    search.oninput = () => render();
    filter.append(search);
    function picker(key, label, values) {
      const n = node('select');
      n.setAttribute('aria-label', label);
      n.add(new Option(label, ''));
      for (const [value, name] of values) n.add(new Option(name, value));
      n.onchange = () => render();
      controls[key] = n;
      filter.append(n);
    }
    const unique = (key) =>
      [...new Set(items.map((i) => i[key]))].sort((a, b) => a.localeCompare(b, 'zh')).map((v) => [v, v]);
    picker('category', '全部分类', unique('category'));
    picker('room', '全部房间', Object.entries(lib.rooms));
    picker('style', '风格与特征', unique('style'));
    picker(
      'format',
      '文件格式',
      [...new Set(items.flatMap((i) => i.format.split(' / ')))].sort().map((v) => [v, v]),
    );
    picker('terms', '用途与许可', [
      ['project', '仅本项目复核'],
      ['CC0', 'CC0 标注'],
      ['CC BY', 'CC BY 标注'],
      ['Fab', 'Fab 待核'],
      ['unknown', '用途待核'],
    ]);
    picker(
      'state',
      '全部状态',
      stateOrder.map((k) => [k, status[k]]),
    );
    controls.room.value = room;
    const reset = () => {
      search.value = '';
      for (const ctl of Object.values(controls)) ctl.value = '';
    };
    filter.append(
      button('重置', () => {
        reset();
        render();
      }),
    );
    function current(i) {
      return log?.history.findLast((e) => e.key === i.key);
    }
    function saved(i) {
      const e = current(i);
      return e && e.action !== 'clear';
    }
    for (const [k, name] of [
      ...(target ? [['similar', '同类对照']] : []),
      ['local', '本地素材'],
      ['reuse', '复用准备'],
      ['modify', '可改候选'],
      ['gap', '缺口清单'],
      ['external', '外部候选'],
      ['saved', '已记录'],
    ]) {
      const btn = button('', () => {
        reset();
        tab = k;
        chosen = k === 'similar' ? target : null;
        render();
      });
      btn.dataset.list = k;
      nav.append(btn);
      views.push({ k, name, btn });
    }
    function matches(i, k) {
      if (k === 'similar') return i.category === target.category;
      if (k === 'saved') return saved(i);
      if (k === 'local') return !!i.sha;
      if (k === 'gap') return gaps.includes(i);
      return k === i.state;
    }
    function allowed(i, key, v) {
      if (key === 'terms')
        return v === 'project' ? i.allowed : v === 'unknown' ? !i.allowed && !i.terms : i.terms?.includes(v);
      if (key === 'format') return i.format.split(' / ').includes(v) || i.format === v;
      return i[key] === v;
    }
    function picture(i) {
      if (!i.image) return node('div', i.format, 'lib-file');
      const img = node('img');
      img.loading = 'lazy';
      img.alt = i.label + ' · 模型缩略图';
      img.src = media(i.image);
      img.onerror = () => img.replaceWith(node('div', '缩略图不可用', 'lib-file'));
      return img;
    }
    const badge = (i) => node('span', status[i.state], 'lib-badge ' + i.state);
    function render() {
      for (const v of views) {
        v.btn.textContent = v.name + ' ' + items.filter((i) => matches(i, v.k)).length;
        v.btn.setAttribute('aria-pressed', String(v.k === tab));
      }
      const q = search.value.trim().toLowerCase();
      const result = items.filter(
        (i) =>
          matches(i, tab) &&
          Object.entries(controls).every(([k, n]) => !n.value || allowed(i, k, n.value)) &&
          [
            i.label,
            i.key,
            i.category,
            i.kind,
            i.provider,
            i.room && lib.rooms[i.room],
            i.style,
            i.task,
            i.job,
            i.sha,
          ]
            .join(' ')
            .toLowerCase()
            .includes(q),
      );
      result.sort((a, b) => {
        if (tab === 'similar') {
          if (a === target || b === target) return Number(b === target) - Number(a === target);
          const kind = Number(b.kind === target.kind) - Number(a.kind === target.kind);
          if (kind) return kind;
        }
        return (
          stateOrder.indexOf(a.state) - stateOrder.indexOf(b.state) ||
          (tab === 'similar' ? distance(a, target) - distance(b, target) : 0)
        );
      });
      if (!result.includes(chosen)) chosen = result[0];
      counter.textContent = result.length + ' 项';
      hint.textContent =
        tab === 'similar'
          ? '同子类优先，再按复用状态及可比包围尺寸排列'
          : tab === 'gap'
            ? '按已登记需求盘点 · 外形失败、待复核和依据缺失'
            : tab === 'external'
              ? '目录线索 · 未取得文件或本项目许可'
              : '按资产版本计数，重复实例合并展示';
      grid.replaceChildren();
      grid.scrollTop = 0;
      if (!result.length) grid.append(node('p', '暂无匹配素材，试试清除筛选。', 'lib-empty'));
      for (const i of result) {
        const b = button(
          '',
          () => {
            grid.querySelector('[aria-pressed=true]')?.setAttribute('aria-pressed', 'false');
            b.setAttribute('aria-pressed', 'true');
            chosen = i;
            inspect();
          },
          'lib-card',
        );
        b.dataset.key = i.key;
        b.setAttribute('aria-pressed', String(chosen === i));
        const img = node('div', '', 'lib-img');
        img.append(picture(i), badge(i));
        const meta = i.sha
          ? lib.rooms[i.room] +
            ' · ' +
            i.format +
            (i.instances.length > 1 ? ' · ' + i.instances.length + ' 实例' : '')
          : i.provider;
        b.append(img, node('b', i.label), node('span', (saved(i) ? '已记 · ' : '') + meta, 'caption'));
        grid.append(b);
      }
      inspect();
    }
    function inspect() {
      detail.replaceChildren();
      detail.scrollTop = 0;
      const i = chosen;
      if (!i) return;
      const head = node('div', '', 'lib-line');
      head.append(node('strong', i.category + ' / ' + i.kind), badge(i));
      detail.append(head, node('h2', i.label));
      const reason = node('div', '', 'lib-reason ' + i.state);
      reason.append(...i.reasons.map((r) => node('div', r)));
      detail.append(reason);
      if (editor?.trials && target && tab === 'similar') {
        const eligible = editor.trials[row.id]?.[i.key];
        if (eligible) {
          const launch = button(i === target ? '单件试摆' : '在「' + row.label + '」处试换', () => {
            modal.close();
            editor.open(row, i.key);
          }, 'issue');
          launch.id = 'lib-trial';
          detail.append(launch);
        } else {
          const why = !editor.trials[row.id] ? '目标实例未开放试摆' :
            !i.sha || !i.allowed ? '缺少本地文件或用途依据' :
            target.kind !== i.kind ? '与目标子类不同' :
            i.state !== 'reuse' ? '缺本版复用依据' : '未绑定本次试摆，需核目标宿主与版本';
          detail.append(node('p', '仅对照 · ' + why, 'caption'));
        }
      }
      const add = (label, value, box = detail) => {
        const pair = node('div', '', 'lib-fact');
        pair.append(node('span', label, 'caption'), node('span', value));
        box.append(pair);
      };
      if (i.sha) {
        if (!i.historic) {
          const buttons = node('div', '', 'lib-locate');
          i.instances.forEach((id, j) =>
            buttons.append(
              button(
                i.instances.length > 1 ? '实例 ' + (j + 1) : '在空间定位  ↗',
                () => {
                  modal.close();
                  select(rows.get(id));
                },
                'issue',
              ),
            ),
          );
          detail.append(buttons);
        }
        const cal = data.calibration;
        if (i.key === cal.opening.asset || i.key === cal.corner.asset)
          detail.append(
            button(
              '核对校准结果  ↗',
              () => calibrationView(i.key === cal.opening.asset ? 'opening' : 'seat'),
              'issue',
            ),
          );
        add('登记', lib.rooms[i.room] + ' · ' + (i.historic ? '历史版本' : '整屋试摆') + ' · ' + i.format);
        add('试摆外包', i.placement ? sizes(i.placement) : '当前未核');
        add('来源外包', i.extent.map((v) => Number(v.toFixed(4))).join(' × ') + ' BU');
        add('实物尺寸', '待核 · 外包值不作施工依据');
        add(
          '模型能力',
          i.meshes +
            ' 网格 · ' +
            i.materials +
            ' 材质 · ' +
            i.images +
            ' 纹理' +
            (i.editable ? ' · 已有编辑检查' : ' · 部件能力待核'),
        );
        add('使用范围', i.allowed ? '仅本项目复核 · 对外许可未核' : '使用依据待核');
        const facts = node('details');
        facts.append(node('summary', '版本、回收与检查依据'));
        for (const [k, v] of [
          ['目录键', i.key],
          ['来源', i.provider],
          ['版本', i.version],
          ['任务', i.task],
          ['上游任务', i.job],
          ['回收', i.receipt],
          ['当前文件', i.file],
          ['SHA-256', i.sha],
          ['调整前', i.origin !== i.sha ? i.origin : null],
          ['检查', i.inspection],
          [
            '来源轴',
            i.frame.up
              ? i.frame.up + ' 向上 / ' + i.frame.forward + ' 前向 · ' + i.frame.unit
              : '仅核 Blender 世界 XYZ',
          ],
          ['修改器', i.modifiers.join('、') || '未登记'],
          ['使用依据', lib.basis],
        ])
          if (v) add(k, v, facts);
        for (const id of i.historic ? [i.key] : i.instances) {
          const c = cal.contacts[id];
          if (c)
            add(
              '支撑采样',
              c.host +
                ' · ' +
                c.hits +
                '/' +
                c.total +
                (c.low == null
                  ? ''
                  : ' · ' + (c.low * 1000).toFixed(1) + ' 至 ' + (c.high * 1000).toFixed(1) + ' mm'),
              facts,
            );
        }
        detail.append(facts);
      } else {
        add('来源', i.provider + ' · ' + i.format);
        add('上游 ID', i.upstream);
        add('证据日期', i.date);
        add('版本', i.version);
        add('价格', i.price);
        add('许可', i.terms);
        for (const [label, url] of [
          ['单品或来源目录 ↗', i.url],
          ['许可依据 ↗', i.terms_url],
        ]) {
          if (!url || !url.startsWith('https://')) continue;
          const a = node('a', label);
          a.href = url;
          a.target = '_blank';
          a.rel = 'noopener noreferrer';
          detail.append(a);
        }
      }
      if (i.state !== 'reuse') {
        const peers = items.filter((x) => x !== i && x.kind === i.kind && x.category === i.category);
        const available = peers.filter((v) => ['reuse', 'modify'].includes(v.state));
        detail.append(
          node(
            'p',
            available.length
              ? '同子类可进一步比对 ' + available.length + ' 项，尚未证明可替换。'
              : '未找到同子类可直接准备或可改的其他本地版本。',
            'caption',
          ),
        );
      }
      if (!row && i.sha && !i.historic)
        detail.append(button('同类候选对照', () => open(rows.get(i.instances[0])), 'issue'));
      if (!log) return;
      const last = current(i);
      if (last) {
        detail.append(node('b', '上次记录 · ' + status[last.action]), node('p', last.note));
        if (last.reuse)
          detail.append(
            button(
              '查看已有模型交接',
              () => {
                const t = detail.querySelector('textarea[readonly]') || node('textarea');
                t.value = JSON.stringify(last.reuse, null, 2);
                t.readOnly = true;
                detail.append(t);
                t.focus();
                t.select();
              },
              'issue lib-write',
            ),
          );
      }
      const note = node('textarea');
      note.placeholder = '复核备注（可选）';
      note.maxLength = 400;
      note.setAttribute('aria-label', '复核备注');
      const save = async (action) => {
        if (source || busy || !log) return;
        busy = true;
        refresh();
        try {
          const response = await fetch('library/choices', {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({
              version: data.revision,
              head: log.head,
              key: i.key,
              action,
              note: note.value,
            }),
          });
          if (!response.ok) throw Error();
          log = await response.json();
          render();
        } catch {
          failure = '未保存 · 请重新核对来源并重开素材库';
        } finally {
          busy = false;
          refresh();
        }
      };
      const group = node('div', '', 'lib-actions');
      group.append(
        button('记录' + status[i.state], () => save(i.state), 'primary lib-write'),
        button('暂缓', () => save('hold'), 'issue lib-write'),
      );
      if (saved(i)) group.append(button('撤回', () => save('clear'), 'issue lib-write'));
      detail.append(note, group, node('span', '仅记录本页演练判断，不修改模型或采用状态。', 'caption'));
      refresh();
    }
    refresh = () => {
      banner.textContent =
        failure || source || (busy ? '保存中' : pending ? '读取记录中' : log ? '可记录 · 模型只读' : '只读');
      banner.className = 'lib-banner ' + (failure || source ? 'warn' : 'ok');
      detail
        .querySelectorAll('.lib-write')
        .forEach((b) => (b.disabled = !!(failure || source || busy || pending)));
      if (failure || source.startsWith('来源异常')) detail.querySelector('textarea[readonly]')?.remove();
    };
    const update = refresh;
    render();
    refresh();
    fetch('library/choices')
      .then((r) => {
        if (!r.ok) throw Error();
        return r.json();
      })
      .then((data) => {
        log = data;
        if (refresh === update && modal.open && modal.classList.contains('inventory')) render();
      })
      .catch(() => {
        failure = '记录异常 · 仅浏览';
      })
      .finally(() => {
        pending = false;
        update();
      });
  }
  return { open, health };
}
