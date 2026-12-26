import {byId as $, manifest, memoryArea, status} from './common.js';

const roles = {diagnostic:'构图诊断图',sample:'低成本样张',final:'正式静帧'};
const stages = {pending:'待诊断',sampled:'已有样张',cropped:'主体超出画幅',obstructed:'主体被遮挡或过小',
  rendered:'已出图，复渲待验',reproduced:'已出图，复渲像素一致'};

function details(target, fields) {
  $(target).replaceChildren();
  for (const [label,value] of fields) {
    const term=document.createElement('dt'), number=document.createElement('dd');
    term.textContent=label;number.textContent=value;$(target).append(term,number);
  }
}

function sourceBadge() {
  const badge=$('origin');
  async function refresh() {
    clearTimeout(refresh.timer);
    try {
      const response=await fetch('state',{cache:'no-store'});
      if(!response.ok) throw Error();
      const value=await response.json();
      badge.dataset.state=value;
      badge.textContent=({checking:'正在核对整屋来源',current:'来源一致',history:'历史图 · 来源已变或不可用'})[value];
      if(value==='checking') refresh.timer=setTimeout(refresh,1800);
    } catch {
      badge.dataset.state='history';
      badge.textContent='来源暂时无法核对';
    }
  }
  refresh();
  window.addEventListener('focus',refresh);
}

function setupGallery(data,select) {
  const producer=data.presentation==='project';
  document.body.classList.add('photo',data.presentation);
  document.title=data.label+' · SpaceBuilder';
  $('revision').textContent=(data.origin?data.origin+' · ':'')+(data.test?'测试版':'待核版')+' · 未采用\n'+data.version;
  $('home').hidden=!producer;
  $('origin').hidden=false;
  $('origin').textContent=producer?'正在核对整屋来源':'仅供本地审阅';
  if(producer) sourceBadge();
  else {
    $('role').parentElement.hidden=true;
    document.querySelector('.inspector h2').textContent='交付信息';
  }
  const frames=$('frames');
  frames.hidden=false;
  frames.replaceChildren(...data.views.map((view,i)=>{
    const button=document.createElement('button'),thumb=document.createElement('img'),text=document.createElement('span');
    const best=view.files.final??view.files.sample??view.files.diagnostic;
    thumb.alt='';
    thumb.src=best.ref;
    thumb.onerror=()=>{thumb.hidden=true;};
    text.textContent=String(i+1).padStart(2,'0')+'　'+view.label;
    button.type='button';button.dataset.id=view.id;
    button.append(thumb,text);
    button.onclick=()=>{select.value=view.id;select.onchange();};
    return button;
  }));
}

const decisions={pass:'制作审稿通过',revise:'退修 · 暂不交付',pending:'待制作审稿'};
const drafts=new Map();
function showReview(data,view) {
  const panel=$('review');
  panel.hidden=!view.decision;
  panel.replaceChildren();
  if(panel.hidden) return;
  const review=data.review, saved=review.notes[view.id];
  const fields={material:'材质',lighting:'光照',composition:'构图',limits:'局限与待核'};
  const add=(root,tag,text)=>{
    const el=document.createElement(tag);
    el.textContent=text;
    root.append(el);
    return el;
  };
  panel.dataset.decision=view.decision;
  add(panel,'h2',decisions[view.decision]);
  if(saved) {
    const list=add(panel,'dl','');
    for(const [key,label] of Object.entries(fields)) {
      add(list,'dt',label);
      add(list,'dd',saved[key]);
    }
  }
  const key=review.head+view.id;
  if(!drafts.has(key)){
    const edit=document.createElement('details');
    add(edit,'summary',saved?'追加审稿意见':'填写审稿意见');
    const inputs={};
    for(const [field,label] of Object.entries(fields)){
      const input=inputs[field]=add(add(edit,'label',label),'textarea','');
      input.maxLength=400;
      input.rows=2;
      input.required=true;
    }
    const choice=add(add(edit,'label','制作结论'),'select','');
    choice.add(new Option('请选择',''));
    choice.add(new Option('通过','pass'));
    choice.add(new Option('退修','revise'));
    choice.required=true;
    const download=add(edit,'button','导出本图审稿单');
    add(edit,'p','仅导出草稿。用 review --submit 登记后重开，不会采用工程。');
    download.onclick=()=>{
      if($('origin').dataset.state!=='current') return status('请先核对当前拍摄来源。',true);
      if(!choice.reportValidity())return;
      const row={id:view.id,sha256:view.files.final.sha256,decision:choice.value};
      for(const [name,input] of Object.entries(inputs)){
        input.setCustomValidity(input.value.trim()?'':'请填写观察记录');
        if(!input.reportValidity())return;
        row[name]=input.value.trim();
      }
      const doc={action:'review',proof:review.proof.id,head:review.head,views:[row]};
      const a=document.createElement('a');
      a.href=URL.createObjectURL(new Blob([JSON.stringify(doc,null,2)],{type:'application/json'}));
      a.download='review-'+view.id+'.json';
      a.click();
      setTimeout(()=>URL.revokeObjectURL(a.href),30000);
    };
    drafts.set(key,edit);
  }
  panel.append(drafts.get(key));
}

function describe(data,current,file) {
  for(const button of $('frames').children) {
    button.setAttribute('aria-pressed',String(button.dataset.id===current.id));
    if(button.dataset.id===current.id && button.parentElement.clientHeight)
      button.scrollIntoView({block:'nearest',inline:'nearest'});
  }
  const camera=[['镜头',current.lens_mm+' mm'],['画幅',file.width+' × '+file.height+' px']];
  const info=[];
  if(data.presentation==='project') {
    showReview(data,current);
    if(file.exposure){
      const e=file.exposure;
      camera.push(['亮度分位',e.levels.map(x=>Math.round(x*100)+'%').join(' / ')+'（5、50、95）'],
        ['近黑 / 近白',[e.dark,e.bright].map(n=>(100*n/e.pixels).toFixed(2)+'%').join(' / ')]);
    }
    camera.push(['眼点（米）',current.eye.join(' / ')],['目标（米）',current.target.join(' / ')],
      ['布光',data.recipe.lights.length+' 盏区域灯 · 世界强度 '+data.recipe.world_strength],
      ['渲染',data.settings.engine+' · '+data.settings.device+' · '+data.settings.transform]);
    const frame=current.framing, area=frame.visibility.pixels;
    info.push(['构图',frame.status==='passed'?'主体入画，遮挡请看样张':stages[frame.status]],
      ['范围','画幅外省略 '+frame.excluded_count+' 个网格 · 贴图上限 '+data.settings.texture_limit+' px']);
    for(const key of current.subjects) {
      const contact=data.checks.contacts.find(c=>c.instance_id===key);
      const mat=data.settings.materials?.[key];
      const name=mat?.display??current.visible.find(r=>r.id===key)?.label??'未见主体';
      const ratio=100*(frame.visibility.hits[key]??0)/area;
      info.push([name,ratio.toFixed(1)+'% 画幅 · '+contact.samples+' 点接触 · 最大差 '+(contact.offset*1000).toFixed(4)+' mm']);
      if(mat) info.push(['贴图来源',mat.label+' · 双贴图核对一致'+
        (mat.tint.some(v=>v!==1)?' · 已调色':' · 原色')]);
    }
    const areaLinks=$('subjects');
    areaLinks.hidden=false;
    const title=document.createElement('h2');
    title.textContent='回到底版登记';
    areaLinks.replaceChildren(title);
    if (data.resume) {
      const link=document.createElement('a');
      link.href='../#versions='+encodeURIComponent(data.resume);
      if(data.selected) link.href+='&capture='+encodeURIComponent(data.selected.id || data.selected.kind);
      link.textContent='查看拍摄版本与修改历史 · '+data.source.version;
      areaLinks.prepend(link);
    }
    for (const item of current.visible) {
      const link=document.createElement('a');
      link.textContent=(data.settings.materials?.[item.id]?.slot??item.label)+(item.support==='touch'?'':' · 支撑待核');
      link.href='../#still-subject='+encodeURIComponent(item.id);
      areaLinks.append(link);
    }
    if (data.walkthrough === current.id || data.tour?.includes(current.id)) {
      const link=document.createElement('a');
      link.href=data.tour?'tour/':'../walkthrough/';
      link.textContent=data.tour?'观看跨空间漫游':'观看这个场景的漫游短片';
      areaLinks.prepend(link);
    }
    if(data.failures.length) info.push(['旧尝试','已保留 '+data.failures.length+' 次失败记录']);
  } else {
    camera.push(['输出','Blender Cycles · '+file.samples+' 采样'],['复渲','独立进程像素一致']);
    if(data.origin) info.push(['来源',data.origin+' · '+(data.test?'测试选版':'待确认')+' · 未采用']);
    info.push(['用途','核对构图、材质与空间关系。局部接触与现场安装另核。'],['文件摘要',file.sha256]);
  }
  details('camera',camera);details('quality',info);
}

async function start() {
  const data=await manifest();
  if(data.kind!=='stills') throw Error('交付类型不匹配');
  $('project').textContent=data.label;
  if(!data.presentation) $('revision').textContent=data.plan_ref.scene_revision+' · '+data.source.version.slice(0,16);
  const store=memoryArea('spacebuilder-stills:'+JSON.stringify([data.source??data.version,data.label,data.recipe]));
  const previous=store.read();
  const select=$('view'), role=$('role'), image=$('image'), figure=$('figure'), link=$('file');
  const clip=$('clip'), toggle=$('switchClip'), film=data.clip;
  const zoom=$('zoom'), original=$('original'), full=$('full'), pan=$('pan');
  zoom.onclick=async()=>{
    full.src=image.src;
    full.alt=image.alt;
    $('fullLabel').textContent=image.alt+' · '+image.naturalWidth+' × '+image.naturalHeight;
    original.showModal();
    try {
      await full.decode();
      pan.scrollTo((pan.scrollWidth-pan.clientWidth)/2,(pan.scrollHeight-pan.clientHeight)/2);
      pan.focus();
    } catch {
      original.close();
      status('原图无法读取，请核对文件。',true);
    }
  };
  $('fit').onclick=()=>original.close();
  if(film) {
    const anchor=data.views.find(v=>v.id===film.view);
    if(data.presentation!=='receiver' || !anchor || film.ref!=='walkthrough.mp4' ||
       film.full_decode!=='passed' || anchor.status!=='reproduced') throw Error('图影来源不完整');
    document.querySelector('.brand span').textContent='图集与漫游';
    const chapters=$('chapters');
    if(film.chapters) {
      if(film.chapters.length!==3 || film.chapters.some((c,i)=>c.frame!==film.rechecked[i] ||
          (i>0 && !data.views.some(v=>v.id===c.view && v.status==='reproduced'))))
        throw Error('导览与成图不对应');
      chapters.replaceChildren(...film.chapters.map(c=>{
        const btn=document.createElement('button');
        btn.textContent=c.label;
        btn.onclick=()=>{
          clip.pause();
          clip.currentTime=(c.frame-.5)/film.fps;
          select.value=c.view || film.view;
        };
        return btn;
      }));
    }
    toggle.hidden=false;
    toggle.onclick=()=>{
      if(!clip.hidden) return choose('final');
      select.value=film.view;
      choose('final');
      ++generation;
      zoom.hidden=figure.hidden=link.hidden=true;
      clip.hidden=false;
      chapters.hidden=!film.chapters;
      toggle.textContent='回到对应成图';
      $('stage').textContent=film.chapters?'跨空间漫游':anchor.label+' · 漫游';
      if(film.chapters) clip.ontimeupdate=()=>{
        if(token!==generation) return;
        const n=Math.floor(clip.currentTime*film.fps)+1;
        const i=n<film.chapters[1].start?0:n<film.chapters[2].start?1:2;
        select.value=film.chapters[i].view || film.view;
        Array.from(chapters.children).forEach((btn,j)=>btn.setAttribute('aria-current',String(j===i)));
      };
      status('正在核对短片…');
      const token=generation;
      function failed() {
        if(token!==generation)return;
        link.hidden=true;
        status('短片无法核对，请恢复完整交付包。',true);
      }
      clip.onerror=failed;
      clip.onloadedmetadata=()=>{
        if(token!==generation)return;
        if(clip.videoWidth!==film.width || clip.videoHeight!==film.height ||
           Math.abs(clip.duration-film.duration_s)>.05) return failed();
        link.href=film.ref;link.textContent='下载短片';link.hidden=false;
        status('短片已就绪 · 使用播放控件观看');
      };
      details('camera',[['对应成图',film.chapters?.slice(1).map(c=>c.label).join('、') || anchor.label],['画幅',film.width+' × '+film.height+' px'],
        ['片长',film.duration_s+' 秒 · '+film.fps+' fps']]);
      details('quality',[['来源',data.origin+' · 与成图同版 · 未采用'],['解码',film.frames+' 帧 · 已完整解码'],
        ['独立复渲','第 '+film.rechecked.join('、')+' 帧'],['文件摘要',film.sha256]]);
      clip.poster=anchor.files.final.ref;
      clip.preload='metadata';
      clip.src=film.ref;
    };
  }
  let current, generation=0;
  select.replaceChildren(...data.views.map(view=>new Option(view.label,view.id)));
  if(data.presentation) setupGallery(data,select);
  const fromMovie=data.walkthrough && location.hash==='#walkthrough';
  const requested=data.resume && new URLSearchParams(location.hash.slice(1)).get('view');
  if(requested && !data.views.some(v=>v.id===requested)) throw Error('指定的机位不在当前版本中');
  if (fromMovie) history.replaceState(null, '', location.pathname);
  const preferred=data.views.find(view=>view.id===(fromMovie?data.walkthrough:requested || previous?.view))??data.views.find(view=>view.files.final)??data.views[0];
  select.value=preferred.id;
  function show() {
    const index=++generation;
    if(film) {
      clip.pause();
      clip.hidden=true;
      $('chapters').hidden=true;
      toggle.textContent=current.id===film.view?'观看对应漫游':'查看漫游短片';
      link.textContent='下载图像';
    }
    const file=current.files[role.value];
    zoom.hidden=figure.hidden=link.hidden=true;
    $('stage').textContent=stages[current.status];
    if(data.presentation) describe(data,current,file);
    else {
    const settings=data.settings;
    details('camera',[['镜头',current.lens_mm+' mm'],
      ['机位（m）',current.eye.join(', ')],['目标（m）',current.target.join(', ')],
      ['渲染',settings.engine+' · '+settings.device+' · '+settings.transform],
      ['布光',data.recipe.lights.length+' 盏配方灯 · 世界强度 '+data.recipe.world_strength]]);
    const measurements=[['构图',current.framing?.status==='passed'?'主体投影通过':
      current.status==='cropped'?'主体超出画幅或留边不足':'待核'],
      ['原生',data.checks.geometry==='matched'?'已核实同一几何与材质':'待核']];
    for (const check of data.checks.contacts) measurements.push([check.instance_id,
      check.status==='passed'?check.samples+' 点接触样本 · '+(check.offset*1000).toFixed(5)+' mm':'待核']);
    details('quality',measurements);
    }
    if(!file){status('这个机位尚无实际图像。');return;}
    status('正在读取 '+roles[role.value]+'…');
    store.write({view:current.id,role:role.value});
    const next=new Image();
    next.onload=()=>{
      if(index!==generation)return;
      if(next.naturalWidth!==file.width||next.naturalHeight!==file.height){
        status('实际图像分辨率与已封存记录不符。',true);return;
      }
      image.alt=current.label+' · '+roles[role.value];
      image.src=next.src;
      zoom.hidden=!(data.presentation && role.value==='final');
      link.href=file.ref;link.hidden=false;figure.hidden=false;
      $('caption').textContent=data.presentation ?
        `${current.label}　/　${file.width} × ${file.height}　·　${file.samples} 采样` :
        `${file.width} × ${file.height} · ${file.samples} samples · ${file.seconds} 秒`;
      status('已读取 '+roles[role.value]);
    };
    next.onerror=()=>{if(index===generation)status('实际图像无法读取，可选择其他已归档成果。',true);};
    next.src=file.ref;
  }
  function choose(preferredRole) {
    current=data.views.find(view=>view.id===select.value);
    const available=Object.keys(roles).filter(name=>current.files[name]);
    role.replaceChildren(...available.map(name=>new Option(roles[name],name)));
    role.value=available.includes(preferredRole)?preferredRole:available.at(-1)??'';
    role.disabled=!available.length||Boolean(data.presentation && available.length===1);
    show();
  }
  select.onchange=()=>choose();role.onchange=show;$('reload').onclick=()=>location.reload();
  choose(fromMovie || requested?'final':previous?.role);
}

start().catch(error=>status('静帧交付无法打开。'+error.message,true));
