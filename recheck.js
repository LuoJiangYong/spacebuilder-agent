// Full-resolution media are loaded only on demand. The base inventory stays unchanged.
export function partReview({ data, modal, show, node, button, picture, viewer, locate }) {
  const { items, rubric } = data.recheck;
  const rows = new Map(data.rows.map((row) => [row.id, row]));
  const bar = document.getElementById('comparison');
  let active, banner, launch, ready = false, pending = true;
  const has = (row) => items.some((v) => v.id === row?.id);
  function stop() {
    if (active) viewer()?.restore(active.id);
    active = null;
    bar.hidden = true;
    delete bar.dataset.busy;
    bar.replaceChildren();
  }
  function health(status) {
    pending = status.pending === true;
    ready = !pending && status.failed && !Object.keys(status.failed).length;
    if (!ready && !pending) stop();
    if (banner) {
      banner.textContent = statusText();
      banner.className = ready ? 'ok' : 'warn';
      launch.disabled = !ready || !viewer();
    }
    for (const b of bar.querySelectorAll('[data-swap]')) b.disabled = !ready || !!bar.dataset.busy;
  }
  function statusText() {
    if (ready) return '局部复验 · 仅看模型差异';
    return pending ? '正在核对来源，可先看图' : '来源异常或服务不可用，仅供回查';
  }
  function start(item, row) {
    if (!ready || !viewer()) return;
    stop();
    modal.close();
    locate(row);
    active = item;
    bar.hidden = false;
    const message = node('span');
    message.setAttribute('role', 'status');
    const options = [button('原件', () => swap(row.sha))];
    options[0].dataset.swap = row.sha;
    if (item.mode === 'repair') {
      const patch = button('修复候选', () => swap(item.sha));
      patch.dataset.swap = item.sha;
      options.push(patch);
    }
    bar.append(...options, message, button('看图证', () => open(row)), button('退出对照', stop));
    async function swap(sha) {
      if (active !== item || !ready) return;
      bar.dataset.busy = '1';
      options.forEach((b) => b.disabled = true);
      message.textContent = '读取中…';
      try {
        if (!await viewer().compare(row.id, sha)) return;
        for (const b of options) b.setAttribute('aria-pressed', String(b.dataset.swap === sha));
        message.textContent = sha === row.sha ? row.version : item.version + ' · 未采用';
      } catch {
        viewer()?.restore(row.id);
        options.forEach((b) => b.removeAttribute('aria-pressed'));
        message.textContent = '载入失败 · 已恢复轻量预览';
      } finally {
        if (message.isConnected) {
          delete bar.dataset.busy;
          options.forEach((b) => b.disabled = !ready);
        }
      }
    }
    swap(row.sha);
  }
  function open(row) {
    const item = items.find((v) => v.id === row?.id) || items[0];
    row = rows.get(item.id);
    const repair = item.mode === 'repair';
    const tabs = node('div', '', 'rc-row');
    for (const v of items) {
      const b = button(rows.get(v.id).label + (v.mode === 'repair' ? ' · 局部修复' : ' · 补证'),
        () => open(rows.get(v.id)));
      b.setAttribute('aria-pressed', String(v === item));
      tabs.append(b);
    }
    launch = button(repair ? '原位对比' : '原位查看', () => start(item, row), 'primary');
    launch.id = 'rc-locate';
    launch.disabled = !ready || !viewer();
    tabs.append(launch);
    banner = node('small', statusText(), ready ? 'ok' : 'warn');
    const gallery = node('div', '', 'rc-pair');
    const angles = node('div', '', 'rc-row');
    function photo(sha, label) {
      const b = button('', () => {
        gallery.classList.toggle('rc-zoom');
        if (gallery.classList.contains('rc-zoom')) gallery.prepend(b);
        else draw(selected);
      }, 'rc-photo');
      b.title = '点击放大或还原';
      b.append(picture(sha, label), node('span', label));
      return b;
    }
    let selected;
    function draw(v) {
      selected = v;
      gallery.classList.remove('rc-zoom');
      for (const b of angles.children) b.setAttribute('aria-pressed', String(b.textContent === v.label));
      const source = repair ? v : item.views[0];
      gallery.replaceChildren(
        photo(source.original, '原件 · ' + source.label),
        repair ? photo(v.candidate, '候选 · ' + v.label) : photo(v.original, '同一原件 · ' + v.label)
      );
    }
    const choices = repair ? item.views : item.views.slice(1);
    choices.forEach((v) => angles.append(button(v.label, () => draw(v))));
    draw(choices[0]);
    const summary = node('div', '', 'rc-summary');
    summary.append(node('strong', item.reason), node('div', item.limit), banner);
    const findings = node('div', '', 'rc-grid');
    item.parts.forEach((part) => {
      const r = node('div');
      r.append(node('strong', part.label), node('small',
        '　' + (part.changed ? '已调整' : part.action === 'protect' ? '保护' : '已补证') + ' · ' + part.material),
        node('div', part.note));
      findings.append(r);
    });
    const info = node('details');
    const values = item.scores;
    info.append(node('summary', '原判断、评分与版本依据　·　支撑采样 ' + item.samples + ' 点未变'),
      node('p', '原检查　' + row.checks.find((c) => c.id === 'shape')?.reason),
      node('p', '自审 ' + item.total + ' / 10　参考一致 ' + values.reference + '　表面 ' + values.surface +
        '　可辨性 ' + values.readability + '　' + (item.meets ? '达到' : '未达到') + '试摆门槛（单项 ' +
        rubric.floor_each + '，综合 ' + rubric.floor_weighted + '）。现场未核。'),
      node('p', row.task + '　·　' + row.id),
      node('p', '原件 ' + row.version + '　' + row.sha),
      node('p', (repair ? '候选 ' : '沿用 ') + item.version + '　' + item.sha + '　·　' + item.triangles + ' 三角面'),
      node('p', '新副本　' + data.recheck.scene));
    if (row.references.length) info.append(picture(row.references[0], '原任务参考图'));
    show('部件复验', tabs, angles, gallery, summary, findings, info);
    modal.className = 'rc-dialog';
  }
  return { has, open, health, sync(id) { if (active && id !== active.id) stop(); } };
}
