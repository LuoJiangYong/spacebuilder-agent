import {byId, manifest, memoryArea, status} from './common.js';

const movie = byId('movie');
const download = byId('download');
const evidence = byId('evidence');
const samples = byId('samples');
const reload = byId('reload');
let generation = 0;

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
  samples.hidden = true;
  byId('position').hidden = byId('sample-note').hidden = true;
}

async function sourceState(id) {
  let state = 'history';
  try {
    const response = await fetch('state', {cache:'no-store'});
    if (response.ok) state = await response.json();
  } catch {}
  if (id !== generation) return;
  const origin = byId('origin');
  origin.dataset.state = state;
  origin.textContent = ({checking:'正在核对整屋来源', current:'来源一致',
    history:'历史短片 · 来源已变或不可用'})[state] || '来源待核';
  if (state === 'checking') setTimeout(() => sourceState(id), 2000);
}

function scene(data, id) {
  const producer = data.presentation === 'project';
  document.body.classList.add('photo', data.presentation);
  byId('home').hidden = byId('photo').hidden = !producer;
  byId('origin').hidden = false;
  byId('origin').textContent = producer ? '正在核对整屋来源' : '仅供本地审阅';
  if (producer) sourceState(id);
  window.onfocus = producer ? () => sourceState(id) : null;
  byId('scope').textContent = '仅核对镜头与模型的间距。实际通行、安装和用色仍待确认。';
  byId('revision').textContent = (data.test ? '测试版 · 未采用' : '待核版 · 未采用') + '\n' + (producer ? data.source : data.version);
  const route = byId('route');
  if (producer && data.chapters) {
    byId('home').href='../../';
    byId('photo').href='../#view='+encodeURIComponent(data.view);
    byId('photo').textContent='查看导览成图';
  }
  route.hidden = !producer;
  route.replaceChildren();
  if (producer) {
    const title = document.createElement('h2');
    title.textContent = '拍摄路径';
    route.append(title);
    if (data.passage) {
      const gate=document.createElement('p');
      gate.textContent=data.passage.entry+' → '+data.passage.room+'\n第 '+data.passage.frame+' 帧进入 · 开口宽 '+
        data.passage.width.toFixed(2)+' m\n第 '+data.turn.join('–')+' 帧转场';
      route.append(gate);
      data.views.forEach((view,i)=>{
        const link=document.createElement('a');
        link.href='../#view='+encodeURIComponent(view);
        link.textContent=data.chapters[i+1].label+' · 看成图';
        route.append(link);
      });
    }
    for (const stop of data.stops) {
      const p = document.createElement('p');
      p.textContent = '第 ' + stop.frame + ' 帧 · ' + stop.lens_mm + ' mm\n眼点 ' +
        stop.eye.join(' / ') + ' m\n瞄点 ' + stop.target.join(' / ') + ' m';
      route.append(p);
    }
  }
}

function playback(data, id) {
  const media = data.media;
  const store = memoryArea('spacebuilder-movie:' + data.version);
  const position = byId('position');
  const note = byId('sample-note');
  position.hidden = note.hidden = false;
  note.textContent = '点按样张可在成片中停到对应帧。';
  samples.replaceChildren(...data.samples.map((row, i) => {
    if (!/^frame-\d{4}\.png$/.test(row.ref) || data.rechecked_frames[i] !== row.frame)
      throw Error('关键帧索引与复渲证据不一致');
    const button = document.createElement('button');
    const image = new Image();
    const caption = document.createElement('span');
    image.alt = '';
    image.onerror = () => {
      if (id !== generation) return;
      image.hidden = true;
      note.textContent = '部分样张无法读取，仍可按帧号跳转。请从可信副本恢复。';
    };
    image.src = row.ref;
    const chapter=data.chapters?.[i];
    if (chapter && chapter.frame!==row.frame) throw Error('导览位置和样张不符');
    caption.textContent = (chapter?.label || ['起点','中段','终点'][i]) + ' · ' + row.frame + ' 帧';
    button.append(image, caption);
    button.onclick = () => {
      movie.pause();
      movie.currentTime = (row.frame - .5) / media.fps;
    };
    return button;
  }));
  function update() {
    const frame = Math.min(media.frames, Math.floor(movie.currentTime * media.fps) + 1);
    position.textContent = '第 ' + frame + ' / ' + media.frames + ' 帧';
    if (data.chapters) {
      const focus=frame<data.chapters[1].start?0:frame<data.chapters[2].start?1:2;
      Array.from(samples.children).forEach((item,i)=>item.setAttribute('aria-current',String(i===focus)));
      if(data.views) byId('photo').href='../#view='+encodeURIComponent(data.views[focus===2?1:0]);
    }
    if (movie.readyState && !movie.seeking) store.write({at: movie.ended ? 0 : movie.currentTime});
  }
  const saved = store.read()?.at;
  if (saved > 0 && saved < media.duration_s) movie.currentTime = saved;
  movie.ontimeupdate = movie.onseeked = movie.onpause = update;
  update();
}

async function load() {
  const id = ++generation;
  reload.disabled = true;
  status('正在核对本地视频');
  movie.hidden = true;
  download.hidden = true;
  evidence.hidden = true;
  samples.hidden = true;
  movie.onloadedmetadata = movie.onerror = movie.ontimeupdate = movie.onseeked = movie.onpause = null;
  movie.removeAttribute('src');
  movie.removeAttribute('poster');
  movie.load();
  try {
    const data = await manifest();
    const media = data.media;
    const atlas = data.kind === 'atlas-walkthrough';
    const project = data.kind === 'walkthrough' && ['project','receiver'].includes(data.presentation);
    if ((!atlas && data.kind !== 'walkthrough') || media.ref !== 'walkthrough.mp4' || media.full_decode !== 'passed'
        || (!project && data.evidence !== 'evidence.json')) throw Error('交付清单缺少核验过的本地视频');
    const kind = atlas ? 'Atlas 短镜头' : '原生漫游';
    byId('delivery-kind').textContent = kind;
    document.title = `Spacebuilder · ${kind}`;
    movie.setAttribute('aria-label', `本地${kind}`);
    byId('project').textContent = data.label;
    const version = atlas ? `atlasGenerate ${data.operation.version}` : `Blender ${data.blender}`;
    if (project) scene(data, id);
    else byId('revision').textContent = `${version} · ${data.room} · 来源 ${data.source.version.slice(0, 12)}`;
    const details = [
      ['实际文件', `${media.width}×${media.height} · H.264 · 无声`],
      ['时长与帧', `${media.duration_s.toFixed(3)} 秒 · ${media.frames} 帧 · ${media.fps} fps`]
    ];
    if (project) {
      details.push(['渲染', version + ' · Cycles'],
        [data.lower_bound ? '连续净空下限' : '连续最小净空', (data.clearance*100).toFixed(2) +
          ' cm · 要求 ' + (data.minimum*100).toFixed(0) + ' cm'],
        ['完整解码与独立复渲', '已通过 · 第 ' + data.rechecked_frames.join('、') + ' 帧']);
      if (data.presentation === 'project') {
        details.push(['最近障碍',data.nearest],['拍摄范围',data.contacts + ' 件主体已核接触 · 全段略去 ' + data.excluded + ' 个画外网格'],
          ['同任务恢复',data.failed + ' 次失败 · 复用 ' + data.reused + ' 个完整帧段']);
      } else details.push(['MP4 文件摘要',media.sha256]);
    } else if (atlas) {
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
    if (!project) {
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
    }
    movie.onerror = () => failed(Error('实际视频无法读取，请核对文件后重新读取。'));
    movie.onloadedmetadata = () => {
      if (movie.videoWidth !== media.width || movie.videoHeight !== media.height
          || Math.abs(movie.duration - media.duration_s) > .001) {
        failed(Error('视频元数据与交付记录不一致。'));
        return;
      }
      if (project) {
        try { playback(data, id); }
        catch (error) { failed(error); return; }
      }
      movie.hidden = false;
      samples.hidden = false;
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
