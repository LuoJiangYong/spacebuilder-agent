import {byId, manifest, status} from './common.js';

const files = {
  rgb: ['blender-reference.png', 'src'],
  depth: ['depth-preview.png', 'src'],
  exr: ['depth.exr', 'href'],
  camera: ['camera.json', 'href'],
  request: ['request-template.json', 'href'],
  checks: ['checks.json', 'href'],
};

async function load() {
  byId('reload').disabled = true;
  for (const [id, [, attr]] of Object.entries(files)) byId(id).removeAttribute(attr);
  try {
    status('正在核对本地文件');
    const result = await manifest();
    if (result.kind !== 'atlas-chisel-input' || result.status !== 'prepared') throw Error('交付类型或状态无效');
    byId('project').textContent = result.label;
    byId('revision').textContent = result.source.version;
    byId('state').textContent = '已准备 · 云端待提交';
    const {width, height, near_m, far_m} = result.depth;
    byId('spec').textContent = `${width}×${height} · RUB / 米 · ${near_m.toFixed(3)}–${far_m.toFixed(3)} m`;
    const states = await Promise.all(Object.entries(files).map(async ([id, [ref, attr]]) => {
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
