import { requestPage as fetch } from './offline.js';
// The comparison window only reads explicitly pinned versions. The whole-project scene stays intact.
const noop = () => {};
const titles = { furniture: '家具试摆', repair: '部件修复', opening: '开口试改' };
const modes = { iso: '轴测', perspective: '透视', top: '俯视' };
const policy = { version: '完整方案', tint: '只看改色', lighting: '只看光照' };
const blank = () => ({ mode:'iso', light:'day', scope:'version', white:false, split:50, side:'split', nearby:false });
const frameOK = (v) => Array.isArray(v) && v.length === 7 && v.every(x=>Number.isFinite(x) && Math.abs(x)<1e6) && v[6] > 0;
const label = (tag, text) => {
  const el = document.createElement(tag);
  el.textContent = text;
  return el;
};
async function read(path) {
  const response = await fetch(path, {cache:'no-store'});
  if (!response.ok) throw Error('版本或来源核对失败');
  return response.json();
}
function template() {
  const dialog = document.createElement('dialog');
  dialog.id = 'pairs';
  dialog.setAttribute('aria-label','方案比较');
  dialog.innerHTML = `
    <div class="pairHead">
      <strong>方案比较</strong><span>同机位 · 只读</span>
      <div id="pc-cases"></div><button id="pc-close">返回整屋 ×</button>
    </div>
    <div class="pairBody">
      <section id="pc-stage">
        <div id="pc-views"></div>
        <div id="pc-overlay" hidden>
          <b id="pc-a"></b><b id="pc-b"></b>
          <div id="pc-line"><span>‹ ›</span></div>
          <input id="pc-slider" type="range" min="0" max="100" aria-label="左右分界位置">
          <div id="pc-side" class="pairBar"><button value="a">原版</button><button value="split">滑动对照</button><button value="b">候选</button></div>
          <div id="pc-mode" class="pairBar"></div>
          <div id="pc-fit"><button id="pc-near">看周边</button><button id="pc-reset">重置机位</button></div>
        </div>
        <div id="pc-status" role="status"><span></span><button id="pc-retry" hidden>重试</button></div>
      </section>
      <section id="pc-info">
        <p id="pc-room"></p><h2 id="pc-name">等待核对</h2>
        <div id="pc-controls" hidden>
          <h3>比较内容</h3>
          <div id="pc-scope" class="pairBar"></div>
          <p id="pc-explain"></p>
          <h3>实时光照</h3>
          <div class="pairTools">
            <div id="pc-light" class="pairBar"><button value="day">日光</button><button value="warm">暖光</button></div>
            <button id="pc-white" aria-pressed="false">白模</button>
          </div>
          <h3>版本差异</h3><table id="pc-table"></table>
          <p id="pc-note"></p>
          <details><summary>版本与依据</summary><div id="pc-proof"></div></details>
          <p>局部实时预览，光照仅供对照。候选独立保留，尚未采用。</p>
        </div>
      </section>
    </div>`;
  document.body.append(dialog);
  return dialog;
}
function surfaces(data, item, {scope,nearby}) {
  const opening = item.kind === 'opening', furniture = item.kind === 'furniture';
  const row = data.rows.find(r => r.id === item.id);
  let focus, neighbors=[];
  if (opening) {
    const x = (item.original.ends[0]+item.proposed.ends[1])/2000;
    const y = (item.sides[0]+item.sides[1])/2;
    focus = [{bounds:[[x-1.48,y-1,0],[x+1.48,y+1,1.1]]}];
  } else {
    focus = [row, {bounds:item.bounds || row.bounds}];
    if (nearby) {
      neighbors = data.rows.filter(r => r.id!==row.id && r.room===row.room && focus.some(({bounds}) =>
        [0,1].every(k => r.bounds[1][k] >= bounds[0][k]-1.25 && r.bounds[0][k] <= bounds[1][k]+1.25)));
      focus.push(...neighbors);
    }
  }
  const layers = [false,true].map(right => {
    const proposed = right || scope === 'lighting';
    const layout = structuredClone(data.layout);
    if (opening) {
      for (const [i,index] of item.indices.entries()) {
        const wall = layout.walls[index];
        wall.study = true;
        if (proposed) wall.points = item.profiles[i].map(([x,y]) =>
          [Math.abs(x*1000-item.original.ends[i]) < .01 ? item.proposed.ends[i]/1000 : x,y]);
      }
      const rows = data.rows.filter(r => item.affected.includes(r.id));
      if (rows.length !== item.affected.length) throw Error('挂件映射不全');
      return { layout, rows, exact:{}, resource:k=>'media/'+k };
    }
    const model = proposed ? item.sha : item.left?.sha || row.sha;
    const entry = { ...row, model };
    if (furniture && item.synthetic) entry.demoTint = (proposed ? item : item.left)?.values?.tint;
    const pose = proposed && scope !== 'tint' ? item : item.left;
    if (furniture && pose) Object.assign(entry,{bounds:pose.bounds,placement:pose.placement});
    return { layout, rows:[entry,...neighbors], exact:{[model]:true}, resource:k=>furniture && k===model ?
      'comparison/'+item.index+(proposed ? '/b' : '/a') : 'media/'+k };
  });
  return { layers, focus, opening };
}

async function mount(host, data, item, settings, record, lost, signal) {
  const { space } = await import('./space.js');
  const { layers, focus, opening } = surfaces(data, item, settings);
  const pair = document.createElement('div');
  pair.className = 'pairScene';
  pair.style.visibility = 'hidden';
  host.append(pair);
  let live, passive, syncing = false, disposed = false;
  function dispose() {
    if (disposed) return;
    disposed = true;
    live?.dispose();
    passive?.dispose();
    pair.remove();
  }
  function sync(frame) {
    if (syncing || disposed) return;
    settings.frame = frame;
    passive.follow(frame);
    record();
  }
  function update(fit=false) {
    syncing = true;
    const state = { room:true, detail:true, mode:settings.mode, objects:true, walls:opening || settings.nearby,
      cut:true, level:opening ? .83 : .24, white:settings.white, light:settings.light };
    const frame = fit ? null : settings.frame;
    if (settings.scope === 'lighting') state.light = 'day';
    live.update(state, focus, !frame, frame);
    passive.update({...state,light:settings.scope === 'lighting' ? 'warm' : state.light},focus,!frame,frame);
    syncing = false;
    sync(live.camera());
  }
  try {
    if (signal.aborted) throw Error();
    signal.addEventListener('abort', dispose, {once:true});
    const views = [];
    for (const [i,layer] of layers.entries()) {
      const pane = document.createElement('div');
      pair.append(pane);
      const view = space(pane,layer,noop,i ? noop : sync,()=>{ dispose(); lost(); }, noop);
      if (i) passive = view;
      else live = view;
      views.push(view);
    }
    update();
    const bad = await Promise.all(views.map((view,i)=>view.load(noop,layers[i].exact,layers[i].resource)));
    layers.forEach((layer,i)=>{
      const r=layer.rows[0];
      if(r?.demoTint) views[i].pose(r.id,r.placement,r.demoTint);
    });
    if (bad.flat().length || disposed) throw Error('模型、材质或外包复核失败');
    await new Promise(resolve=>requestAnimationFrame(()=>requestAnimationFrame(resolve)));
    if (disposed) throw Error('三维视图不可用');
    return { pair, dispose, update, item, settings };
  } catch(e) {
    dispose();
    throw e;
  }
}

export function comparison(data, openComparison, onResume, onPosition) {
  const entry = document.getElementById('compare');
  let dialog, catalog, active, preparing, ready=false, pending, retry, saved={}, key, invalid=false;
  const el = id => document.getElementById('pc-'+id);
  const rowFor = item => data.rows.find(r=>r.id===item.id);
  function remember() {
    if (!active || invalid) return;
    saved.index = active.item.index;
    saved[active.item.index] = active.settings;
    if (catalog.resume) onPosition({signature:catalog.signature,index:saved.index,settings:active.settings});
    try { localStorage.setItem(key,JSON.stringify(saved)); } catch {}
  }
  function settingsFor(i,s=saved[i],base=blank()) {
    if (!s || !Object.hasOwn(modes,s.mode) || !['day','warm'].includes(s.light) ||
        !Object.hasOwn(policy,s.scope) || (s.scope==='tint' && catalog.cases[i].kind!=='furniture') ||
        !['a','b','split'].includes(s.side) || typeof s.white!=='boolean' || typeof s.nearby!=='boolean' ||
        !Number.isInteger(s.split) || s.split<0 || s.split>100 || !frameOK(s.frame)) return base;
    return { ...s };
  }
  function status(message,again) {
    el('status').hidden = !message;
    el('status').firstElementChild.textContent = message;
    retry = again;
    el('retry').hidden = !again;
  }
  function press(id,value) {
    for (const b of el(id).children) b.setAttribute('aria-pressed',String(b.value===String(value)));
  }
  function paint() {
    const {settings:s,item} = active, lighting=s.scope==='lighting', tint=s.scope==='tint';
    const a = lighting ? '日光' : item.a || '原版', b = lighting ? '暖光' : item.b || (tint ? '改色' : '候选');
    const split = s.side==='split' ? s.split : s.side==='a' ? 100 : 0;
    el('stage').style.setProperty('--cut',split+'%');
    el('slider').value = s.split;
    el('line').hidden = el('slider').hidden = s.side!=='split';
    el('a').hidden = split<12;
    el('b').hidden = split>88;
    el('a').textContent = 'A　'+a;
    el('b').textContent = 'B　'+b;
    el('side').firstElementChild.textContent = a;
    el('side').lastElementChild.textContent = b;
    for (const id of ['mode','side','light','scope']) press(id,lighting && id==='light' ? '' : s[id]);
    el('white').setAttribute('aria-pressed',String(s.white));
    el('white').disabled = tint;
    el('near').hidden = item.kind==='opening';
    el('near').textContent = s.nearby ? '看局部' : '看周边';
    for (const btn of el('light').children) btn.disabled = lighting;
    el('scope').querySelector('[value=tint]').hidden = item.kind!=='furniture';
    el('explain').textContent = lighting ? '两边均用候选，同一机位比较两套光照。' :
      tint ? '固定左侧摆位，只对照贴图乘色。' : '两边共用光照与机位。拖动中央分界线比较，拖动画面旋转，滚轮缩放。';
    el('overlay').hidden = el('controls').hidden = false;
    press('cases',item.index);
  }
  function describe(item) {
    const row=rowFor(item), lines=[['项目',item.a || '原版',item.b || '候选']];
    el('room').textContent = (row ? data.rooms[row.room]+' · ' : '')+(item.b || titles[item.kind])+
      (item.test?' · 测试':'')+(item.historical || item.left?.historical?' · 历史':'');
    el('name').textContent = row?.label || '等宽开口';
    let note;
    if (item.kind==='furniture') {
      const v=item.values, signed=n=>(n>0?'+':'')+n;
      const left=item.left?.values;
      lines.push(['X 位移',left?signed(left.x)+' mm':'0',signed(v.x)+' mm'],
        ['Y 位移',left?signed(left.y)+' mm':'0',signed(v.y)+' mm'],
        ['旋转',signed(left?.angle??0)+'°',signed(v.angle)+'°'],['贴图乘色',left?.tint || '原色',v.tint]);
      note='保留原贴图、网格和适配变换。周边只显示同室邻近登记物件，未判定净空。';
    } else if (item.kind==='repair') {
      lines.push(['部件',row.version,item.version],['位置','原位','原位']);
      note=item.reason+' '+item.limit;
    } else {
      const a=item.original,b=item.proposed;
      lines.push(['左端 X',a.ends[0],b.ends[0]],['右端 X',a.ends[1],b.ends[1]],
        ['右墙长度',a.length,b.length],['柜体重合',a.overlap.toFixed(1),b.overlap.toFixed(1)],
        ['挂件余量',a.clearance.toFixed(1),b.clearance.toFixed(1)]);
      note='单位为毫米。绿色标记联动墙段。分界线两侧属于不同版本，核对洞宽请切到单版。柜体净区取自切面，现场未核。';
    }
    el('table').replaceChildren(...lines.map((line,j)=>{
      const tr=document.createElement('tr');
      tr.append(...line.map(v=>label(j?'td':'th',v)));
      return tr;
    }));
    el('note').textContent=note;
    el('proof').replaceChildren(...[['对象',item.id],['左侧 SHA-256',item.left?.model || catalog.base],
      ['候选版本',item.revision],['候选 SHA-256',item.model]].flatMap(([k,v])=>[label('p',k),label('code',v)]));
  }
  async function choose(i,scope,nearby) {
    preparing?.abort();
    const task=preparing=new AbortController();
    const again=()=>choose(i,scope,nearby);
    pending = null;
    if (!ready) {
      pending=again;
      status('正在核对整屋来源，核对后继续',again);
      return;
    }
    const settings=settingsFor(i);
    if (catalog.resume && active?.item.id===catalog.cases[i].id && active.item.index!==i)
      Object.assign(settings,active.settings,{scope:'version',side:'split'});
    if (nearby!==undefined) {
      settings.nearby=nearby;
      delete settings.frame;
    }
    if (scope) {
      settings.scope=scope;
      if(scope==='tint') settings.white=false;
      settings.side='split';
    }
    status('正在核对版本并加载两侧模型…');
    let next;
    try {
      const item = await read('comparison/'+i);
      if(task.signal.aborted) return;
      if (item.signature!==catalog.signature || item.id!==catalog.cases[i].id) throw Error('版本清单已变化');
      const snapshot=JSON.stringify(item);
      item.index=i;
      next = await mount(el('views'),data,item,settings,()=>{ if(next && active===next) remember(); },
        ()=>{ if(next && active===next) { invalid=true; status('三维视图中断，请重试',again); } },task.signal);
      const checked=await read('comparison/'+i);
      if(task.signal.aborted) return;
      if(!ready || JSON.stringify(checked)!==snapshot) throw Error('来源已变化');
      next.snapshot=snapshot;
      if (active?.item.index===i && active.settings.mode===settings.mode && active.settings.nearby===settings.nearby) {
        settings.frame=active.settings.frame;
        next.update();
      }
      active?.dispose();
      active=next;
      preparing=null;
      invalid=false;
      describe(item);
      paint();
      next.pair.style.visibility='visible';
      remember();
      status('');
    } catch(e) {
      next?.dispose();
      if(task.signal.aborted) return;
      preparing=null;
      status('切换失败 · '+(active?'保留上次画面，':'')+'请核对版本和模型',again);
    }
  }
  function controls() {
    const fill=(name,values)=>Object.entries(values).forEach(([k,v])=>{
      const btn=label('button',v);
      btn.value=k;
      el(name).append(btn);
    });
    fill('cases',catalog.cases.map(c=>c.a ? (c.kind==='furniture' ? c.a+' / '+c.b : c.b) : rowFor(c)?.label || titles[c.kind]));
    fill('scope',policy);
    fill('mode',modes);
    if (catalog.resume) {
      const code=label('button','接续位置');
      code.id='pc-code';
      code.onclick=()=>document.getElementById('resume').click();
      el('controls').append(code);
    }
    for(const id of ['cases','scope','side','mode','light']) el(id).onclick=e=>{
      if(e.target.tagName!=='BUTTON') return;
      const v=e.target.value;
      if(id==='cases') return choose(Number(v));
      if(id==='scope') return choose(active.item.index,v);
      const s=active.settings;
      s[id]=v;
      if(id!=='side') active.update(id==='mode');
      paint();
      remember();
    };
    el('slider').oninput=e=>{active.settings.split=Number(e.target.value);paint();remember();};
    el('reset').onclick=()=>active.update(true);
    el('near').onclick=()=>choose(active.item.index,null,!active.settings.nearby);
    el('white').onclick=()=>{active.settings.white=!active.settings.white;active.update();paint();remember();};
    el('retry').onclick=()=>retry?.();
    el('close').onclick=()=>dialog.close();
    dialog.onclose=()=>{
      preparing?.abort();
      preparing=pending=null;
      active?.dispose();
      active=null;
      if(catalog.resume) onPosition(null);
      el('overlay').hidden=el('controls').hidden=true;
      el('room').textContent='';
      el('name').textContent='等待核对';
      press('cases',-1);
    };
  }
  async function verify() {
    const current=active;
    if (!current || preparing || invalid) return;
    try {
      if (!ready || JSON.stringify(await read('comparison/'+current.item.index))!==current.snapshot) throw Error();
    } catch {
      if (current!==active || preparing) return;
      invalid=true;
      status('版本暂不可核对 · 当前为历史画面',()=>choose(current.item.index));
    }
  }
  function open(i) {
    if(!dialog) { dialog=template(); controls(); }
    dialog.showModal();
    choose(i);
  }
  function position(p,apply) {
    if (!catalog?.resume || catalog.signature!==p.signature || !Number.isInteger(p.index) ||
        !catalog.cases[p.index] || !p.settings || !settingsFor(p.index,p.settings,null)) return false;
    if (apply) {
      saved[p.index]=p.settings;
      open(p.index);
    }
    return true;
  }
  read('comparison').then(result=>{
    if (!result || result.review!==data.revision) return onResume({});
    catalog=result;
    key='spacebuilder.compare.'+catalog.signature;
    try { saved=JSON.parse(localStorage.getItem(key)) || {}; } catch {}
    if (!saved || typeof saved!=='object' || Array.isArray(saved)) saved={};
    entry.hidden=false;
    entry.onclick=()=>open(Number.isInteger(saved.index) && catalog.cases[saved.index] ? saved.index : 0);
    onResume(catalog);
    if(openComparison) entry.click();
  }).catch(()=>{ entry.hidden=false;entry.textContent='比较不可用';entry.onclick=()=>location.reload(); });
  return { open, position, health(state) {
    ready = !!state.failed && (!state.pending || ready) && !Object.keys(state.failed).length;
    if(!dialog?.open) return;
    if(ready && pending) pending();
    else if(!state.failed || Object.keys(state.failed).length) {
      pending=null;
      invalid=true;
      status('来源异常 · 请返回整屋核对后重试',()=>choose(active?.item.index ?? 0));
    } else if(ready) verify();
  }};
}
