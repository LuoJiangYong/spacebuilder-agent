import {byId as $, manifest, memoryArea, status} from './common.js';

const roles = {diagnostic:'构图诊断图',sample:'低成本样张',final:'正式静帧'};
const stages = {pending:'待诊断',sampled:'已有样张',cropped:'主体超出画幅',
  rendered:'已出图，复渲待验',reproduced:'已出图，复渲像素一致'};

function details(target, fields) {
  $(target).replaceChildren();
  for (const [label,value] of fields) {
    const term=document.createElement('dt'), number=document.createElement('dd');
    term.textContent=label;number.textContent=value;$(target).append(term,number);
  }
}

async function start() {
  const data=await manifest();
  if(data.kind!=='stills') throw Error('交付类型不匹配');
  $('project').textContent=data.label;
  $('revision').textContent=data.plan_ref.scene_revision+' · '+data.source.version.slice(0,16);
  const store=memoryArea('spacebuilder-stills:'+JSON.stringify([data.source,data.label,data.recipe]));
  const previous=store.read();
  const select=$('view'), role=$('role'), image=$('image'), figure=$('figure'), link=$('file');
  let current, generation=0;
  select.replaceChildren(...data.views.map(view=>new Option(view.label,view.id)));
  const preferred=data.views.find(view=>view.id===previous?.view)??data.views.find(view=>view.files.final)??data.views[0];
  select.value=preferred.id;
  function show() {
    const index=++generation;
    const file=current.files[role.value];
    figure.hidden=true;link.hidden=true;
    $('stage').textContent=stages[current.status];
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
      link.href=file.ref;link.hidden=false;figure.hidden=false;
      $('caption').textContent=`${file.width} × ${file.height} · ${file.samples} samples · ${file.seconds} 秒`;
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
    role.disabled=!available.length;
    show();
  }
  select.onchange=()=>choose();role.onchange=show;$('reload').onclick=()=>location.reload();
  choose(previous?.role);
}

start().catch(error=>status('静帧交付无法打开。'+error.message,true));
