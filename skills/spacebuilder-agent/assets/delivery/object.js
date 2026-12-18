import { objectView, sha256 } from './object-view.js';

const $ = id => document.getElementById(id);
const palette = ['#ffffff','#f2d5af','#dc9d7c','#aec9b3','#96c8df','#94a1bb'];
function fail(error) {
  $('notice').textContent = error.message || '图形显示中断，请恢复后重试。';
  $('retry').hidden = false;
  for (const b of document.querySelectorAll('button:not(#retry),input')) b.disabled = true;
}
$('retry').onclick = () => location.reload();

async function start() {
  const response = await fetch('manifest.json', {cache:'no-store'});
  if (!response.ok) throw Error('清单不可读，请恢复完整预览目录。');
  const item = await response.json();
  const mark = item.test ? '测试' : '本地';
  $('tag').textContent = mark + '预览 · 未采用';
  $('name').textContent = item.label;
  $('revision').textContent = item.revision;
  document.title = item.label + ' · 单件预览';
  const view = await objectView($('screen'), 'model.glb', item, fail);
  $('screen').replaceChildren(view.canvas);
  const key = 'spacebuilder.object.' + item.delivery;
  try {
    const saved = JSON.parse(localStorage.getItem(key));
    const eye = saved?.eye;
    if (eye?.length === 3 && eye.every(Number.isFinite) && Math.hypot(...eye) >= .699 && Math.hypot(...eye) <= 6.001)
      view.restore(saved);
  } catch {}
  window.addEventListener('pagehide', () => {
    try { localStorage.setItem(key, JSON.stringify(view.view())); } catch {}
  });
  $('home').onclick = () => view.restore();
  $('angle').hidden = !item.view;
  $('angle').onclick = () => view.restore(item.view);
  $('before').hidden = !item.previous;
  $('tint').value = item.tint;
  const buttons = ['current', 'trial', 'before'];
  function show(which) {
    const proposed = $('tint').value;
    const source = which === 'before' ? item.previous : item;
    const trial = which === 'trial';
    const tint = trial ? proposed : source.tint;
    view.tint(tint);
    $('value').textContent = proposed.toUpperCase();
    $('showing').textContent = (trial ? '建议色调' : source.revision) + '  ·  ' + tint.toUpperCase();
    $('download').disabled = !trial || proposed === item.tint;
    $('notice').textContent = $('download').disabled
      ? '选择新色调，转到想让制作人查看的角度。'
      : '将保存' + mark + '建议和当前机位。请将文件交给制作人，原版保持不变。';
    for (const id of buttons) $(id).setAttribute('aria-pressed', id === which);
    for (const swatch of $('swatches').children) swatch.setAttribute('aria-pressed', swatch.value === proposed);
  }
  for (const choice of buttons) $(choice).onclick = () => show(choice);
  for (const color of palette) {
    const b = document.createElement('button');
    b.value = b.style.backgroundColor = color;
    b.setAttribute('aria-label', '试用 ' + color);
    b.onclick = () => { $('tint').value = color; show('trial'); };
    $('swatches').append(b);
  }
  $('tint').oninput = () => show('trial');
  $('download').onclick = async () => {
    const {version, test, object, revision, delivery, tint} = item;
    const operation = crypto.randomUUID().replaceAll('-', '');
    const payload = JSON.stringify({version, test, object, revision, delivery, tint, operation,
      view:view.view(), proposed:$('tint').value});
    const checksum = await sha256(new TextEncoder().encode(payload));
    const a = document.createElement('a');
    a.href = URL.createObjectURL(new Blob([JSON.stringify({payload, sha256:checksum})], {type:'application/json'}));
    a.download = (test ? 'test-' : '') + 'feedback-' + revision + '-' + operation.slice(0,8) + '.json';
    a.click();
    setTimeout(() => URL.revokeObjectURL(a.href), 2000);
    $('notice').textContent = '已请求下载' + mark + '反馈，请在下载目录核对文件并交给制作人。';
  };
  show('current');
}

start().catch(fail);
