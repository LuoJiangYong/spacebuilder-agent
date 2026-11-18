import {byId, manifest, status} from './common.js';

const files = {
  rgb: ['blender-reference.png', 'src'],
  depth: ['depth-preview.png', 'src'],
  exr: ['depth.exr', 'href'],
  camera: ['camera.json', 'href'],
  request: ['request-template.json', 'href'],
  checks: ['checks.json', 'href'],
};
const resultIds = {generated: 'src', 'download-result': 'href', receipt: 'href'};
const labels = {passed: '对照一致', review: '生成差异', not_visible: '画面未覆盖'};

function showResult(result) {
  const isResult = result.kind === 'atlas-chisel-result';
  for (const id of ['generated-figure', 'generated-link', 'receipt-link', 'observations']) {
    byId(id).hidden = !isResult;
  }
  byId('chisel-frames').classList.toggle('comparison', isResult);
  if (!isResult) return {};
  const image = result.artifacts.image;
  if (!/^atlas-image\.(jpg|png)$/.test(image)) throw Error('成图文件名无效');
  const visual = result.visual.map(row => {
    const item = document.createElement('li');
    item.textContent = `${row.label} · ${labels[row.status]} · ${row.note}`;
    return item;
  });
  byId('visual').replaceChildren(...visual);
  return {generated: [image, 'src'], 'download-result': [image, 'href'], receipt: ['atlas-receipt.json', 'href']};
}

async function load() {
  byId('reload').disabled = true;
  for (const [id, [, attr]] of Object.entries(files)) byId(id).removeAttribute(attr);
  for (const [id, attr] of Object.entries(resultIds)) byId(id).removeAttribute(attr);
  try {
    status('正在核对本地文件');
    const result = await manifest();
    const isResult = result.kind === 'atlas-chisel-result' && result.status === 'completed';
    if (!isResult && (result.kind !== 'atlas-chisel-input' || result.status !== 'prepared')) throw Error('交付类型或状态无效');
    byId('project').textContent = result.label;
    document.title = 'Spacebuilder · ' + result.label;
    byId('revision').textContent = result.source.version;
    byId('state').textContent = isResult
      ? (result.camera.status === 'matched' ? '云端单图已完成 · 返回机位已对齐' : '云端单图已完成 · 返回机位待复核')
      : '已封存的单机位输入';
    const {width, height, near_m, far_m} = result.depth;
    byId('spec').textContent = `${width}×${height} · RUB / 米 · ${near_m.toFixed(3)}–${far_m.toFixed(3)} m`;
    const references = {...files, ...showResult(result)};
    byId('depth').closest('details').toggleAttribute('open', !isResult);
    const states = await Promise.all(Object.entries(references).map(async ([id, [ref, attr]]) => {
      const response = await fetch(ref, {headers: {Range: 'bytes=0-0'}, cache: 'no-store'});
      if (response.ok) byId(id).setAttribute(attr, ref);
      else byId(id).removeAttribute(attr);
      return response.ok;
    }));
    if (states.some(ok => !ok)) throw Error('部分文件缺失或摘要已变化，可用文件仍可查看');
    status('本地文件已读回');
  } catch (error) {
    status(error.message, true);
  } finally {
    byId('reload').disabled = false;
  }
}

byId('reload').addEventListener('click', load);
load();
