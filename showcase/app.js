'use strict';

// All state comes from the finite catalogue. Never use a URL fragment as a path or markup.
const $ = id => document.getElementById(id);
const paths = {
  iso: 'M12 2 3 7v10l9 5 9-5V7z M3 7l9 5 9-5 M12 12v10',
  plan: 'M2 7l10-5 10 5-10 5z M2 12l10 5 10-5 M2 17l10 5 10-5',
  room: 'M3 10l9-8 9 8v11h-7v-7h-4v7H3z',
  expand: 'M3 9V3h6m6 0h6v6M3 15v6h6m6 0h6v-6',
  shrink: 'M9 3v6H3m12-6v6h6M3 15h6v6m6 0v-6h6',
  next: 'M3 12h17m-7-7 7 7-7 7',
  again: 'M3 12a9 9 0 1 1 2 6M3 5v7h7',
  zoom: 'M18 18l4 4 M19 10.5a8.5 8.5 0 1 0-17 0 8.5 8.5 0 1 0 17 0M6 10.5h9M10.5 6v9',
  split: 'M9 8l-4 4 4 4m6-8 4 4-4 4'
};
const icon = key => `<svg viewBox="0 0 24 24" aria-hidden="true"><path d="${paths[key]}"/></svg>`;
const angles = {iso:'轴测',plan:'俯视',room:'室内'};
const pages = ['work','panel','compare','results'];
const entries = Object.keys(catalog);
const nav = [...document.querySelectorAll('nav a')];
const pick = (choices, raw) => choices.includes(raw) ? raw : choices[0];
const stage = $('stage'), surface = $('surface'), inspector = $('inspector');
let state;

function parseHash() {
  const [p,k,c,v,m] = location.hash.slice(1).split('/');
  const page = pick(pages,p), key = pick(entries,k), view = pick(Object.keys(angles),v);
  const shade = Number(pick(['0','1','2'],c));
  const mode = page === 'panel' ? pick(['0','1','2'],m) :
    page === 'results' && m === 'tour' ? 'tour' : '';
  return {page,key,shade,view,mode};
}

function link(patch) {
  const {page,key,shade,view,mode} = {...state,...patch};
  return '#' + [page,key,shade,view,mode].join('/').replace(/\/$/,'');
}
function route(change) {
  const hash = link(change);
  if (location.hash !== hash) location.hash = hash;
}

function action(id, text, attr='', selected=null, cls='') {
  const pressed = selected===null ? '' : `aria-pressed="${selected}"`;
  return `<button id="${id}" class="${cls}" ${attr} ${pressed}>${text}</button>`;
}
function details(rows) {
  return '<dl>' + rows.map(([name,value]) =>
    `<div><dt>${name}</dt><dd>${value}</dd></div>`).join('') + '</dl>';
}
function cta(text) {
  return action('next',text+icon(state.page==='results'?'again':'next'),'data-next',null,'cta');
}
function photo(view,key,shade) {
  return 'media/' + view + '-' + (shade ? key+'-'+shade : 'base') + '.webp';
}
function samples(item,shade,onlyVariants=false) {
  return `<div class="row"><h3>材质颜色</h3><span>${item.names[shade]}</span></div>
    <div class="samples" role="group" aria-label="选择颜色">${item.names.map((name,i)=>
      onlyVariants && !i ? '' : action('color-'+i,'',`data-color="${i}" aria-label="${name}" title="${name}"`,shade===i)
    ).join('')}</div>`;
}

function work(item,shade,key) {
  return `<h2>单件试色</h2>
    <p>点击场景中的标记，选择一件家具。</p>
    <div class="objects" role="group" aria-label="选择物件">${entries.map(id =>
      action('select-'+id,`<img src="media/${id}.webp" alt="" width="336" height="336"><span>${catalog[id].name}</span>`,
        `data-item="${id}"`,key===id)).join('')}</div>
    <section>${samples(item,shade)}</section>
    ${details([['实例编号',item.code],['尺寸',item.size.join(' × ')+' mm'],['材质',item.fabric]])}
    <div class="end"><p class="hint">单件预览，切换物件会回到原配色。</p>${cta('下一步 · Blender 面板')}</div>`;
}

function panel(item,shade,step) {
  const labels = ['选中面料','调整颜色','重开核对'];
  const notes = [
    `在 3D 视图选中「${item.editable}」，按 N 打开「空间构建」。位置由${item.name}的根对象控制。`,
    `保留位置、旋转和比例，只把面料从${item.names[0]}调成${item.names[shade]}。另存副本，原版可随时重开。`,
    `重开副本，读回${item.name}的${item.names[shade]}面料。已核对其余两件的参数，场景内物件和相机的变换保持不变。`
  ];
  const v = step ? shade : 0;
  return `<h2>空间构建</h2><p>Blender 5.3.0 · 原生操作回看</p>
    <div class="steps" role="group" aria-label="原生操作步骤">${labels.map((t,i)=>
      action('step-'+i,`<b>0${i+1}</b>${t}`,`data-step="${i}"`,step===i)).join('')}</div>
    <p class="explain">${notes[step]}</p>
    ${details([['实例',item.name+' · '+item.code],
      ['位置',item.position.join(' / ')+' m'],['旋转 Z',item.angle+'°'],['颜色',item.names[v]+' · #'+item.colors[v].toUpperCase()],
      ['粗糙度',item.roughness.toFixed(3)]])}
    <div class="end"><p class="hint">${step===2?'同源副本实渲，未改变原工程。':'原生界面截图，可按步骤切换。'}</p>
    ${cta('下一步 · '+(labels[step+1] || '方案对比'))}</div>`;
}

function compare(item,shade) {
  return `<h2>同机位对比</h2><p>${item.name} · ${item.code} · ${angles[state.view]}</p>
    <p class="explain">拖动分隔线查看改色前后。试试另一种面料颜色，观察周围的反光。</p>
    <section>${samples(item,shade,true)}</section>
    ${details([['原版',item.names[0]],['试色版',item.names[shade]],['保护项','位置、旋转、比例不变']])}
    <div class="choices">${[100,Math.round(item.pos[state.view][0]),0].map((v,i)=>action('cut-'+v,['仅原版','分屏','仅试色版'][i],`data-cut="${v}"`,i===1)).join('')}</div>
    <div class="end"><p class="hint">对比只影响预览，未登记方案采用。</p>${cta('下一步 · 查看成果')}</div>`;
}

function results(item,shade,key,tour) {
  const picked = shade ? item.name+' · '+item.names[shade] : '原版配色';
  return `<h2>成果回看</h2><p>日光客厅 · ${tour?'原版短片':picked}</p>
    <div class="gallery" role="group" aria-label="选择成果">
    ${Object.entries(angles).map(([v,name])=>action('still-'+v,
      `<img loading="lazy" src="${photo(v,key,shade)}" alt=""><span>${name}</span>`,`data-view="${v}"`,!tour&&v===state.view)).join('')}
    ${action('tour','<span class="play">▷</span><span>短片</span>','data-tour',tour)}</div>
    <p class="explain">${tour?'从窗边休闲椅移向沙发。短片只拍摄了原版，选择试色不会改变这段影像。':
      '三张图片取自同一版场景。短片单独保留拍摄时的原始配色。'}</p>
    ${details([['来源',tour?'原版配色':picked],['规格',tour?'960 × 540 · 4 秒 · 无声':'1440 × 1200 px'],['制作','Blender Cycles']])}
    <h3>质量核对</h3>
    <p class="quality">${tour?'96 帧 · 24 帧/秒 · 整片解码通过':'实例、变换和材质读回一致'}<br>合成场景，未核实现场尺寸和安装。</p>
    <details class="quality"><summary>${tour?'查看镜头信息':'查看核对记录'}</summary>
      ${tour?'<p>相机横移并逐渐靠近沙发。画面只用原版配色，已核对首、中、末帧。</p>':
        `<ul><li>${item.code} 的局部尺寸为 ${item.size.join(' × ')} mm。</li>
        <li>面料色值 #${item.colors[0].toUpperCase()}${shade?' → #'+item.colors[shade].toUpperCase():'，保留原值'}。</li>
        <li>另两件的选定参数保持不变。以模型为准，未进行现场复测。</li></ul>`}
    </details>
    <div class="end">${cta('返回工作台')}</div>`;
}

function setCut(percent) {
  surface.style.setProperty('--cut',percent+'%');
  $('wipe').value = percent;
  $('wipe').setAttribute('aria-valuetext',`原版占 ${percent}%`);
  inspector.querySelectorAll('[data-cut]').forEach(b=>b.setAttribute('aria-pressed',String(+b.dataset.cut === percent)));
}

function setZoom(on) {
  document.body.classList.toggle('zoom',on);
  document.querySelector('header').inert = on;
  inspector.inert = on;
  const button = $('expand');
  button.innerHTML = icon(on?'shrink':'expand');
  button.setAttribute('aria-pressed',String(on));
  button.title = on ? '退出放大' : '放大展示区';
  button.setAttribute('aria-label',button.title);
}

function loadFigure(markup) {
  $('failure').hidden = true;
  const video = surface.querySelector('video');
  if (video) video.pause();
  surface.innerHTML = markup;
  const assets = [...surface.querySelectorAll('img,video')];
  function fail() {
    if (!surface.contains(this)) return;
    surface.classList.add('missing');
    $('failure').hidden = false;
    $('failure').querySelector('p').textContent = this.tagName==='VIDEO'
      ? '短片未能播放。请重试，或选择其他成图。'
      : '画面未能加载。请重试，或选择其他画面。';
  }
  for (const media of assets) {
    media.addEventListener('error',fail,{once:true});
    if (media.tagName==='IMG' && media.complete && !media.naturalWidth) fail.call(media);
  }
}

function render() {
  const prev = state;
  const focused = document.activeElement.id;
  const enlarged = document.body.classList.contains('zoom');
  state = parseHash();
  const {page,key,shade,view,mode} = state;
  const chapter = pages.indexOf(page);
  const item = catalog[key], alt = shade || 1;
  const native = page==='panel' && mode!=='2';
  const tour = page==='results' && mode==='tour';
  const trial = page==='compare' || page==='panel' ? alt : shade;
  const figure = photo(view,key,trial);
  const desc = '日光客厅 · '+angles[view]+' · '+item.name+' · '+item.names[trial];
  document.title = nav[chapter].textContent + ' · 日光客厅 · SpaceBuilder';
  for (const anchor of nav) {
    const target = anchor.dataset.page;
    anchor.href = link({page:target,mode:'',shade:['panel','compare'].includes(target)?alt:trial});
    if (page===target) anchor.setAttribute('aria-current','page');
    else anchor.removeAttribute('aria-current');
  }
  stage.className = native ? 'native' : tour ? 'film' : view==='room' ? 'interior' : '';
  surface.className = 'surface';
  $('expand').hidden = false;
  $('subtitle').textContent = native ? 'Blender · 原生截图' : tour ? '原版 · 镜头 01' :
    page==='work' ? '合成场景 · 01' : page==='compare' ? '原版 / 试色版' : desc.slice(7);
  $('views').hidden = tour;
  $('views').innerHTML = native ?
    action('detail',icon('zoom')+'放大侧栏','data-detail',false) :
    Object.entries(angles).map(([id,label])=>action('view-'+id,icon(id)+label,`data-view="${id}"`,view===id)).join('');
  const image = (file,label,css='') => `<img class="${css}" src="${file}" alt="${label}" draggable="false">`;
  if (page==='work') {
    inspector.innerHTML = work(item,shade,key);
    loadFigure(image(figure,desc)+entries.map(id=>action('pin-'+id,'',
      `data-item="${id}" aria-label="场景中的${catalog[id].name}" title="${catalog[id].name}"`,id===key,'pin')).join(''));
    for (const id of entries) {
      const [x,y] = catalog[id].pos[view];
      const b = $('pin-'+id);
      b.style.left = x+'%';
      b.style.top = y+'%';
    }
  } else if (page==='panel') {
    inspector.innerHTML = panel(item,alt,Number(mode));
    loadFigure(native ? image(`media/panel-${key}-${mode==='0'?0:alt}.webp`,
      'Blender 空间构建面板 · '+item.name+' · '+item.names[mode==='0'?0:alt]) : image(figure,desc));
  } else if (page==='compare') {
    inspector.innerHTML = compare(item,alt);
    loadFigure(image(figure,desc)+image(photo(view,key,0),'原版 · '+item.names[0],'original')+
      `<div class="seam">${icon('split')}</div><input type="range" id="wipe" aria-label="原版显示比例" min="0" max="100" value="50">`);
    const [x,y] = item.pos[view];
    surface.style.setProperty('--grip',(y > 48 ? y-20 : y+19)+'%');
    setCut(Math.round(x));
  } else {
    inspector.innerHTML = results(item,shade,key,tour);
    loadFigure(tour ?
      '<video src="media/daylight.mp4" poster="media/room-base.webp" preload="metadata" aria-label="日光客厅原版，镜头从休闲椅移向沙发，四秒无声" controls playsinline></video>' :
      image(figure,desc));
  }
  inspector.querySelectorAll('[data-color]').forEach(b=>b.style.setProperty('--fabric','#'+item.colors[b.dataset.color]));
  const moved = prev && prev.page!==page;
  setZoom(enlarged && !moved);
  $('notice').textContent = tour ? '四秒原版短片' : native ? surface.querySelector('img').alt : desc;
  if (moved) {
    inspector.scrollTop = 0;
    window.scrollTo(0,0);
    if (focused==='next') nav[chapter].focus({preventScroll:true});
  } else if (focused && $(focused) && !$(focused).closest('[hidden]')) {
    $(focused).focus({preventScroll:true});
  }
  if (!enlarged && prev && window.matchMedia('(max-width:820px)').matches && stage.getBoundingClientRect().top < -30) {
    window.scrollTo(0,0);
  }
}

document.addEventListener('click',e=>{
  const b=e.target.closest('button');
  if (!b) return;
  const d=b.dataset;
  if (b.id==='help') $('guide').showModal();
  else if (b.id==='expand') setZoom(!document.body.classList.contains('zoom'));
  else if (b.id==='retry') render();
  else if ('item' in d && d.item!==state.key) route({key:d.item,shade:0});
  else if ('view' in d) route({view:d.view,mode:state.page==='results'?'':state.mode});
  else if ('step' in d) route({mode:d.step});
  else if ('color' in d) route({shade:d.color});
  else if ('cut' in d) setCut(+d.cut);
  else if ('tour' in d) route({mode:'tour'});
  else if ('detail' in d) {
    const on=surface.classList.toggle('detail');
    b.setAttribute('aria-pressed', String(on));
    b.innerHTML=icon('zoom')+(on?'查看全图':'放大侧栏');
  } else if ('next' in d) {
    if (state.page==='panel' && state.mode!=='2') route({mode:String(Number(state.mode)+1)});
    else route({page:pages[(pages.indexOf(state.page)+1)%pages.length],mode:'',
                shade:['compare','panel'].includes(state.page)?state.shade||1:state.shade});
  }
});
surface.addEventListener('input',e=>{if (e.target.id==='wipe') setCut(+e.target.value);});
document.addEventListener('keydown',e=>{
  if(e.key==='Escape' && document.body.classList.contains('zoom')) {
    setZoom(false);
    $('expand').focus();
  }
});
window.addEventListener('hashchange',render);
if (typeof catalog!=='undefined') render();
