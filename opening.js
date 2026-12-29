import { requestPage as fetch } from './offline.js';
import { space } from './space.js';

const fmt = n => Math.round(n * 10) / 10;
const mm = n => n + ' mm';
async function read(command) {
  const response = await fetch('opening', command ? {
    method:'POST', headers:{'Content-Type':'application/json'}, body:JSON.stringify(command)
  } : {cache:'no-store'});
  const body = await response.json().catch(() => null);
  if (!response.ok) throw Error(body?.error || '版本核对失败，请保留现场并重开');
  return body;
}

function plan(svg, info, x) {
  const {start,width,sides,gap,seam} = info;
  const scale = 211/width, X = u => 450+(u-start-width/2)*scale, Y = v => 316-(v-sides[0])*1000*scale;
  const wallY = Y(sides[1]), back = Y(info.cabinet_bounds[1][1]);
  svg.replaceChildren();
  function shape(tag, attrs, cls, content) {
    const el = document.createElementNS('http://www.w3.org/2000/svg', tag);
    for (const [k,v] of Object.entries(attrs)) el.setAttribute(k, v);
    el.setAttribute('class', cls);
    if (content) el.textContent = content;
    svg.append(el);
  }
  const line = (x1,y1,x2,y2,cls) => shape('line',{x1,y1,x2,y2},cls);
  const text = (x,y,value,cls='label') => shape('text',{x,y,'text-anchor':'middle'},cls,value);
  const rect = (l,t,r,b,cls) => shape('rect',{x:l,y:t,width:r-l,height:b-t},cls);
  for (let i=0;i<900;i+=32) line(i,0,i,564,'grid');
  for (let i=0;i<564;i+=32) line(0,i,900,i,'grid');
  for (const [i,ring] of profiles(info,x).entries()) {
    shape('polygon',{points:ring.map(([u,v]) => X(1000*u)+','+Y(v)).join(' ')}, i===2?'fixed':'moving');
  }
  for (const item of info.affected) {
    const [a,b] = item.bounds;
    rect(X(a[0]*1000),Y(b[1]),X(b[0]*1000),Y(a[1]),'item');
  }
  text(X((info.guard+Math.min(seam,...info.affected.map(i => i.bounds[1][0]*1000)))/2),Y(sides[1]) - 77,'挂件','tiny');
  text((X(seam)+900)/2,356,'固定邻墙','tiny');
  const left = X(x), right = X(x+width);
  rect(-10,back,X(gap[0]),570,'cabinet');
  rect(X(gap[1]),back,920,570,'cabinet');
  text(170,back+56,'柜体切面投影');
  for (const at of [start,start+width]) line(X(at),wallY-76,X(at),back+16,'original');
  for (const at of [left,right]) line(at,wallY-61,at,back+28,'boundary');
  line(left,wallY-48,right,wallY-48,'boundary');
  text((left+right)/2,wallY-64,'洞宽  '+mm(width),'amount');
  for (const at of [gap[0],gap[1]]) line(X(at),back-35,X(at),back+112,'guide');
  const lo = Math.max(left,X(gap[0])), hi = Math.min(right,X(gap[1]));
  if (hi>lo) rect(lo,316,hi,back,'overlap');
  text((lo+hi)/2,(back+316)/2+6,fmt(Math.max(0,hi-lo)/scale)+'','amount');
  text((X(gap[0])+X(gap[1]))/2,back+90,mm(fmt(gap[1]-gap[0])),'label');
  line(X(gap[0]),back+100,X(gap[1]),back+100,'guide');
  text(190,wallY-32,'墙端联动','tiny');
  text(149,114,'X  →','tiny');
}

function profiles(info,x) {
  return info.profiles.map((ring,i) => ring.map(([u,v]) =>
    [i<2 && Math.abs(u*1000-info.start-i*info.width)<0.01 ? (x+i*info.width)/1000 : u, v]));
}

export async function openingStudy(data) {
  const entry=document.getElementById('opening');
  let state;
  try { state=await read(); }
  catch {
    entry.hidden=false;
    entry.textContent='开口记录异常';
    entry.disabled=true;
    return;
  }
  if (!state) return;
  const info=state.info, base=info.start;
  const dlg=document.createElement('dialog');
  dlg.className='op-study';
  dlg.setAttribute('aria-label','开口联动');
  dlg.innerHTML=`
    <div class="op-head"><h2>开口联动</h2><span id="op-rev"></span>
      <div class="grow"></div><button id="op-close">返回整屋 ×</button></div>
    <div class="op-grid">
      <div class="op-visual">
        <div class="op-tools"><button id="op-plan" aria-pressed="true">平面量尺</button>
          <button id="op-model" aria-pressed="false">三维复核</button>
          <div class="grow"></div><button id="op-compare">对照原件</button></div>
        <svg viewBox="0 0 900 564" id="op-map" role="img" aria-label="墙端、洞口与柜体净区的平面投影"></svg>
        <div id="op-space" hidden></div>
        <div class="op-legend" id="op-key">虚线为原洞口　深绿为联动墙段　浅绿为重合投影　单位 mm</div>
      </div>
      <div class="op-panel">
        <strong>等宽平移</strong><small id="op-id"></small>
        <label>左端 X · 毫米<input id="op-x" type="number" step="1"></label>
        <input id="op-slider" aria-label="开口位置" type="range" step="1">
        <div class="op-range"><small id="op-limits"></small><button id="op-reset">撤回预览</button></div>
        <div id="op-diff"></div>
        <p class="op-alert" id="op-alert"></p>
        <p id="op-status" role="status"></p>
        <div class="op-actions">
          <button id="op-discard">撤销草稿</button><button id="op-draft">保存草稿</button>
          <button id="op-undo">回退原版</button><button id="op-apply">应用到演示版</button>
        </div>
        <details open><summary>相邻构件与安装复核</summary><div id="op-mounts"></div></details>
        <details><summary>版本与依据</summary><div id="op-history"></div></details>
        <small>仅用于独立建模方案。结构性质、洞高和门扇开启待核，不能作为现场施工依据。</small>
      </div>
    </div>`;
  document.body.append(dlg);
  const $ = k => dlg.querySelector('#op-'+k);
  let viewer, timer, busy=false, compare=false, ticket=0, shown=base;
  const saved=()=>state.actual?.[0] ?? state.draft?.values.x ?? base;
  const message=(txt,bad=false)=>{
    $('status').textContent=txt;
    $('status').classList.toggle('warn',bad);
  };
  const paragraph=(el,txt)=>{
    const p=document.createElement('p');
    p.textContent=txt;
    el.append(p);
  };
  function render() {
    const value=$('x').valueAsNumber, valid=$('x').validity.valid && Number.isInteger(value);
    const locked=busy || state.busy;
    const dirty=value!==saved(), editing=!state.current && !locked && !compare;
    for(const k of ['x','slider']) $(k).disabled=!editing;
    $('reset').disabled=!editing || !dirty;
    $('compare').disabled=!valid || value===base || locked;
    $('compare').textContent=compare?'返回方案':'对照原件';
    $('draft').disabled=!editing || !valid || !dirty || value===base;
    $('apply').disabled=!editing || !state.draft || dirty;
    $('discard').disabled=!editing || !state.draft;
    $('undo').disabled=locked || compare || !state.current;
    if (!valid) {
      message('请输入范围内的整数，画面保留上次有效预览。',true);
      return;
    }
    $('slider').value=value;
    const x=shown=compare?base:value;
    plan($('map'),info,x);
    if(viewer) profiles(info,x).slice(0,2).forEach((points,i)=>viewer.setProfile(info.indices[i],points));
    const overlap=n=>Math.max(0,Math.min(n+info.width,info.gap[1])-Math.max(n,info.gap[0]));
    const diff=$('diff');
    diff.replaceChildren();
    for (const [label,old,now] of [
      ['毫米','原件',compare?'原件':state.current?'演示结果':'方案'],
      ['开口右端',base+info.width,x+info.width],
      ['右墙长度',info.seam-base-info.width,info.seam-x-info.width],
      ['与柜体重合',fmt(overlap(base)),fmt(overlap(x))],
      ['至挂件边缘',fmt(info.guard-base-info.width),fmt(info.guard-x-info.width)]
    ]) for(const content of [label,old,now]) {
      const span=document.createElement('span');
      span.textContent=content;
      diff.append(span);
    }
    $('alert').textContent='柜体共同净宽比洞口少 '+mm(fmt(info.width-info.gap[1]+info.gap[0]))+'。平移只能改变重合范围。';
    if (locked) return;
    message(compare?'当前为原件对照。':state.current?'演示方案已应用，可回退再试。未进行原生检测。':
      dirty?'尚未保存，关闭会丢弃本次输入。':state.draft?'已保存草稿，可应用到演示版。':'输入绝对位置或拖动滑块预览。');
  }
  function sync() {
    compare=false;
    $('x').value=saved();
    $('rev').textContent=state.current?'试改版 '+state.current.revision:'原件副本 '+state.base.slice(0,8);
    $('history').replaceChildren();
    paragraph($('history'),'CAD 线 '+info.line+' · 原件 '+state.base.slice(0,12));
    for(const item of state.history.slice().reverse()) paragraph($('history'),item.result?
      item.result.revision+' · X '+mm(item.result.values.x):'已回退原版');
    render();
  }
  async function refresh() {
    const run=++ticket;
    clearTimeout(timer);
    busy=true;
    render();
    try {
      const current=await read();
      if (run!==ticket) return;
      state=current;
      busy=false;
      sync();
      if(state.busy) {
        message('正在后台处理，保持本地服务运行。');
        timer=setTimeout(refresh,4000);
      }
    } catch {
      if (run===ticket) message('无法核对版本，请保留文件，检查服务后重开。',true);
    }
  }
  async function save(action) {
    const run=ticket;
    const command={head:state.head,operation:crypto.randomUUID().replaceAll('-',''),action};
    if (action==='draft') Object.assign(command,{id:info.id,values:{x:$('x').valueAsNumber}});
    busy=true;
    render();
    message(action==='apply'?'正在另存和独立重开，可能需要数分钟。请保持服务运行。':'正在核对版本…');
    try {
      const result=await read(command);
      if(run!==ticket)return;
      state=result;
      busy=false;
      sync();
    } catch(e) {
      if(run!==ticket)return;
      busy=false;
      render();
      message(e.message+'。若连接中断请重开核对。',true);
    }
  }
  async function mode(model) {
    $('space').hidden=!model;
    $('map').toggleAttribute('hidden',model);
    $('plan').setAttribute('aria-pressed',String(!model));
    $('model').setAttribute('aria-pressed',String(model));
    $('key').textContent=model?'剖切示意 · 拖动旋转，滚轮缩放 · 柜体净区请看平面量尺':'虚线为原洞口　深绿为联动墙段　浅绿为重合投影　单位 mm';
    if(!model || viewer)return;
    const layout=structuredClone(data.layout);
    info.indices.slice(0,2).forEach(i=>layout.walls[i].study=true);
    const fail=()=>{ $('key').textContent='三维资源不完整，请先看平面并核对来源。'; };
    try {
      const scene=viewer=space($('space'),{layout,rows:data.rows},()=>{},()=>{},fail,()=>{});
      const x=(base+info.width/2)/1000, y=info.sides[0];
      scene.update({room:true,mode:'iso',objects:true,cut:true,walls:true,level:1.05},
        [{bounds:[[x-1.6,y-1,0],[x+1.6,y+1,1.4]]}],true);
      profiles(info,shown).slice(0,2).forEach((points,i)=>scene.setProfile(info.indices[i],points));
      if((await scene.load(()=>{})).length && viewer===scene) fail();
    } catch { fail(); }
  }
  for(const k of ['x','slider']) {
    $(k).min=info.low;
    $(k).max=info.high;
    $(k).oninput=()=>{ $('x').value=$(k).value; render(); };
  }
  $('limits').textContent=info.low+' – '+mm(info.high);
  $('id').textContent=info.names.slice(0,2).join('  /  ');
  paragraph($('mounts'),info.names[2]+' · 接缝 X '+mm(info.seam)+' 固定');
  paragraph($('mounts'),info.cabinet+' · 保留原位');
  for(const item of info.affected) paragraph($('mounts'),item.label+' · 原间隙约 '+mm(fmt(item.gap))+'，待核');
  for(const action of ['draft','discard','apply','undo']) $(action).onclick=()=>save(action);
  $('compare').onclick=()=>{ compare=!compare; render(); };
  $('reset').onclick=sync;
  $('close').onclick=()=>dlg.close();
  $('plan').onclick=()=>mode(false);
  $('model').onclick=()=>mode(true);
  entry.hidden=false;
  entry.onclick=()=>{
    dlg.showModal();
    mode(false);
    $('x').value=saved();
    refresh();
  };
  dlg.onclose=()=>{
    ticket++;
    clearTimeout(timer);
    viewer?.dispose();
    viewer=null;
    $('space').replaceChildren();
  };
}
