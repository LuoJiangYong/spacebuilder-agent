import {byId, manifest, status} from './common.js';

const movie = byId('movie');
const download = byId('download');
const evidence = byId('evidence');
const samples = byId('samples');
const reload = byId('reload');

function metrics(items) {
  byId('metrics').replaceChildren(...items.flatMap(([label, value]) => {
    const dt = document.createElement('dt'), dd = document.createElement('dd');
    dt.textContent = label;
    dd.textContent = value;
    return [dt, dd];
  }));
}

function failed(error) {
  movie.hidden = true;
  download.hidden = true;
  download.removeAttribute('href');
  status(error.message, true);
  reload.disabled = false;
}

async function load() {
  reload.disabled = true;
  status('正在核对本地视频');
  movie.hidden = true;
  download.hidden = true;
  evidence.hidden = true;
  samples.hidden = true;
  movie.onloadedmetadata = movie.onerror = null;
  movie.removeAttribute('src');
  movie.removeAttribute('poster');
  movie.load();
  try {
    const data = await manifest();
    const media = data.media;
    const atlas = data.kind === 'atlas-walkthrough';
    if ((!atlas && data.kind !== 'walkthrough') || media.ref !== 'walkthrough.mp4' || media.full_decode !== 'passed'
        || data.evidence !== 'evidence.json') throw Error('交付清单缺少核验过的本地视频');
    const kind = atlas ? 'Atlas 短镜头' : '原生漫游';
    byId('delivery-kind').textContent = kind;
    document.title = `Spacebuilder · ${kind}`;
    movie.setAttribute('aria-label', `本地${kind}`);
    byId('project').textContent = data.label;
    const version = atlas ? `atlasGenerate ${data.operation.version}` : `Blender ${data.blender}`;
    byId('revision').textContent = `${version} · ${data.room} · 来源 ${data.source.version.slice(0, 12)}`;
    const details = [
      ['实际文件', `${media.width}×${media.height} · H.264 · 无声`],
      ['时长与帧', `${media.duration_s.toFixed(3)} 秒 · ${media.frames} 帧 · ${media.fps} fps`]
    ];
    if (atlas) {
      if (data.operation.state !== 'SUCCEEDED' || data.matched_cameras !== media.frames) {
        throw Error('交付清单缺少原操作或完整机位核验');
      }
      details.push(
        ['云端原操作', data.operation.id],
        ['按序返回机位', `${data.matched_cameras}/${media.frames} 对齐`],
        ['原生路径最小净空', `${data.route.minimum_clearance_m.toFixed(3)} 米`],
        ['完整解码', '通过'],
        ...data.visual.map(item => [item.label, item.note])
      );
    } else {
      const closest = data.route.segments.reduce((a, b) => a.clearance_m <= b.clearance_m ? a : b);
      details.push(
        ['路线最小净空', `${closest.clearance_m.toFixed(3)} 米 · ${closest.object}`],
        ['要求的净空', `${data.route.clearance_m.toFixed(2)} 米`],
        ['独立重开与全片解码', `通过 · 复核帧 ${data.rechecked_frames.join('、')}`],
        ['同任务失败与恢复', `${data.failed_attempts.length} 次尝试失败 · 复用 ${data.reused_chunks.length} 个已核验帧段`]
      );
    }
    metrics(details);
    evidence.href = data.evidence;
    evidence.hidden = false;
    samples.replaceChildren(...data.samples.map((row, i) => {
      const item = document.createElement('figure');
      const image = document.createElement('img');
      const caption = document.createElement('figcaption');
      const role = ['起点', '中段', '终点'][i];
      if (!/^samples\/frame-\d{4}\.(?:png|jpg)$/.test(row.ref)) throw Error('样张路径不受支持');
      image.src = row.ref;
      image.alt = `${role}样张`;
      caption.textContent = `${role} · 第 ${row.pose.frame} 帧`;
      item.append(image, caption);
      return item;
    }));
    samples.hidden = false;
    movie.poster = data.samples[0].ref;
    movie.onerror = () => failed(Error('实际视频无法读取，请核对文件后重新读取。'));
    movie.onloadedmetadata = () => {
      if (movie.videoWidth !== media.width || movie.videoHeight !== media.height
          || Math.abs(movie.duration - media.duration_s) > .001) {
        failed(Error('视频元数据与交付记录不一致。'));
        return;
      }
      movie.hidden = false;
      download.href = media.ref;
      download.hidden = false;
      status('已读取实际视频');
      reload.disabled = false;
    };
    movie.src = media.ref;
  } catch (error) {
    failed(error);
  }
}

reload.addEventListener('click', load);
load();
