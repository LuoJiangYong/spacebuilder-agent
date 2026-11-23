(() => {
  'use strict';
  const data = JSON.parse(document.getElementById('workbench-data').textContent);
  const $ = id => document.getElementById(id);
  const instanceEditing=Boolean($('instance-editor-entry'));
  const wallEditor=$('wall-editor-entry');
  const wallEditing=t=>wallEditor?.dataset.task===t.workbench_task_id;
  const cacheKey = `spacebuilder-workbench:${data.project_ref}:${data.snapshot_sha256}`;
  const memories = new Map();
  const routeUI = window.SpacebuilderRoutes.create();
  let state = {}, currentHealth = null, healthError = '', busy = false;
  function node(tag, text, className) {
    const item = document.createElement(tag);
    if (text !== undefined && text !== null) item.textContent = String(text);
    if (className) item.className = className;
    return item;
  }
  const label = (value, mapping) => mapping[value] || value || '未知';
  const fileState = value => label(value, {read:'已读文件字节',missing:'缺少文件',hash_mismatch:'文件hash冲突',unreadable:'读取失败',statement:'仅陈述，未附文件',not_read:'未读取'});
  const basis = value => label(value, {drawing:'图纸',design:'设计',measured:'实测',unknown:'未知',inferred:'推断',estimated:'暂估',user_confirmed:'用户确认'});
  const checkState = value => label(value, {passed:'原记录通过；本页未复验',failed:'原记录失败',not_checked:'未检查',not_applicable:'不适用',pending:'待用户反馈',accepted:'用户已采用（原记录）',rejected:'用户未采用（原记录）'});
  function saveCache() {
    try { localStorage.setItem(cacheKey, JSON.stringify({state, theme:$('theme').value, solid:$('solid').checked})); } catch (_) { /* Cache is optional; project snapshots and URL remain authoritative. */ }
  }
  function task() { return data.tasks.find(t => t.workbench_task_id === state.task); }
  function rooms(t) { return (t.plan?.spaces || []).filter(s => t.space_ids.includes(s.space_id)); }
  function setRoute(patch) {
    state = {...state, ...patch};
    const query = new URLSearchParams(state);
    location.hash = query.toString();
    render();
  }
  function normalize() {
    if (!data.tasks.some(t => t.workbench_task_id === state.task)) state.task = data.default_task;
    const t = task();
    if (!rooms(t).some(r => r.space_id === state.space)) state.space = rooms(t)[0]?.space_id || '';
    if (!t.instances.some(i => i.instance.instance_id === state.instance && i.instance.room_ref === state.space)) state.instance = '';
    if (!t.sources.some(s => s.source_id === state.source)) state.source = t.sources[0]?.source_id || '';
    if (!['space','sources',...(routeUI.enabled?['routes']:[])].includes(state.view)) state.view = 'space';
  }
  function button(text, action, selected=false, className='') {
    const item = node('button', text, className);
    item.type = 'button'; item.setAttribute('aria-pressed', String(selected));
    item.addEventListener('click', action); return item;
  }
  function detail(list) {
    const dl = node('dl');
    for (const [name,value] of list) { dl.append(node('dt',name),node('dd',value)); }
    return dl;
  }
  function heading(title, subtitle) {
    const el = node('div','', 'panel-heading'); el.append(node('h2',title));
    if (subtitle) el.append(node('span',subtitle,'subtle'));
    return el;
  }
  function empty(title, text) { const el = node('div','','empty'); el.append(node('h2',title),node('p',text)); return el; }
  function renderDirectory(t) {
    const area = $('directory'); area.replaceChildren();
    for (const room of rooms(t)) {
      const b = button(room.label, () => setRoute({space:room.space_id,instance:'',view:state.view==='routes'?'space':state.view}), state.space === room.space_id && !state.instance);
      b.dataset.focusKey=`room:${room.space_id}`;
      b.append(node('small',room.space_id)); area.append(b);
      for (const [index,entry] of t.instances.filter(i => i.instance.room_ref === room.space_id).entries()) {
        const id = entry.instance.instance_id;
        const child = button(`${index+1}. ${entry.label}`, () => setRoute({space:room.space_id,instance:id,view:'space'}), state.instance === id,'instance-button');
        child.dataset.focusKey=`instance:${id}`;
        child.append(node('small',id)); area.append(child);
      }
    }
    if (!rooms(t).length) area.append(node('p','此任务没有可显示的房间记录。','subtle'));
  }
  function origin(instance) {
    const fit = instance.fit.matrix, placement = instance.placement.matrix;
    return placement.slice(0,3).map(row => row[0]*fit[0][3]+row[1]*fit[1][3]+row[2]*fit[2][3]+row[3]);
  }
  function renderSpace(t) {
    const content = $('content');
    const room = rooms(t).find(r => r.space_id === state.space);
    const frame = t.plan.coordinate_frame;
    const panel = node('section','','panel');
    panel.append(heading('空间依据',`${frame.unit} · ${frame.up}向上`));
    if (!room?.boundary) {
      panel.append(empty('尚无空间几何', '可以继续查看任务与来源。未知边界保留未知，此处没有填入演示模型。'));
    } else {
      const axes = [0,1,2].filter(i => 'XYZ'[i] !== frame.up.replace('-',''));
      const [ax,ay] = axes;
      const entries = t.instances.filter(i => i.instance.room_ref === state.space);
      const points = [...room.boundary, ...entries.map(i => origin(i.instance))];
      const lo = [Math.min(...points.map(p=>p[ax])),Math.min(...points.map(p=>p[ay]))];
      const hi = [Math.max(...points.map(p=>p[ax])),Math.max(...points.map(p=>p[ay]))];
      const scale = Math.min(640/Math.max(hi[0]-lo[0],.001),220/Math.max(hi[1]-lo[1],.001));
      const project = p => [370+(p[ax]-(lo[0]+hi[0])/2)*scale,150-(p[ay]-(lo[1]+hi[1])/2)*scale];
      const ns = 'http://www.w3.org/2000/svg';
      const svg = document.createElementNS(ns,'svg');
      svg.setAttribute('viewBox','0 0 740 300'); svg.setAttribute('aria-label','C1房间边界与C3实例原点示意');
      const polygon = document.createElementNS(ns,'polygon');
      polygon.setAttribute('points',room.boundary.map(p=>project(p).join(',')).join(' ')); polygon.setAttribute('class','room-shape'); svg.append(polygon);
      for (const [index,entry] of entries.entries()) {
        const [x,y] = project(origin(entry.instance));
        const group = document.createElementNS(ns,'g');
        const point = document.createElementNS(ns,'circle');
        const id = entry.instance.instance_id;
        point.setAttribute('cx',x); point.setAttribute('cy',y); point.setAttribute('r',12);
        point.setAttribute('class','instance-point'); point.setAttribute('role','button'); point.setAttribute('tabindex','0');
        point.setAttribute('aria-label',`选择实例 ${id}`); point.setAttribute('aria-pressed',String(state.instance===id));
        point.dataset.focusKey=`point:${id}`;
        const pick = () => setRoute({instance:id});
        point.addEventListener('click',pick); point.addEventListener('keydown',e => { if (['Enter',' '].includes(e.key)) { e.preventDefault(); pick(); } });
        const title = document.createElementNS(ns,'title'); title.textContent=id; point.append(title);
        const text = document.createElementNS(ns,'text'); text.setAttribute('x',x); text.setAttribute('y',y+4); text.setAttribute('text-anchor','middle'); text.setAttribute('class',state.instance===id?'map-label selected-label':'map-label'); text.textContent=String(index+1);
        group.append(point,text); svg.append(group);
      }
      const caption = node('p',`${'XYZ'[ax]}/${'XYZ'[ay]}正交示意 · 只显示C1边界与实例原点，未读取模型轮廓，不证明安装成立。`,'canvas-caption');
      const canvas = node('div','','canvas'); canvas.append(svg); panel.append(canvas,caption);
    }
    content.append(panel);
    const tablePanel = node('section','','panel table-panel'); tablePanel.append(heading('尺寸与来源','保持原记录的依据与确认状态'));
    const elements = t.plan.elements.filter(e=>e.space_refs.includes(state.space));
    const refs = new Set(elements.flatMap(e=>e.measure_refs));
    const measures = t.plan.measures.filter(m=>refs.has(m.measure_id));
    if (!measures.length) tablePanel.append(empty('未记录此房间的结构尺寸','不从房间名、示意图或实例点推算精确数值。'));
    else {
      const scroll = node('div','','table-scroll'), table = node('table');
      const head = node('thead'), tr = node('tr');
      for (const name of ['尺寸ID','原值 / 单位','依据 / 确认','来源']) { const th=node('th',name); th.scope='col'; tr.append(th); } head.append(tr); table.append(head);
      const body=node('tbody');
      for (const m of measures) {
        const row=node('tr'); row.append(node('td',m.measure_id),node('td',m.value===null?'未知':`${m.value} ${m.unit}`,'value'),node('td',`${basis(m.basis)} / ${m.confirmation==='confirmed'?'已确认':'未确认'}`),node('td',m.source_refs.join('、') || '未附来源'));
        body.append(row);
      }
      table.append(body); scroll.append(table); tablePanel.append(scroll);
    }
    content.append(tablePanel);
  }
  function renderSources(t) {
    const list=node('div','','source-list');
    if (!t.sources.length) list.append(empty('尚无来源记录','没有从其他任务补入资料。'));
    for (const source of t.sources) {
      const item=button('',()=>setRoute({source:source.source_id}),state.source===source.source_id,'source-button');
      item.dataset.focusKey=`source:${source.source_id}`;
      item.append(node('strong',source.description || source.source_id),node('small',`${source.source_id} · ${label(source.kind,{image:'用户图片',cad:'原图/CAD',dimension_document:'尺寸/设计文档',user_statement:'陈述/接续记录',generated_reference:'生成参考，非量测依据'})}`),node('p',fileState(source.file.status),'source-status'));
      list.append(item);
    }
    $('content').append(list);
  }
  function renderInspector(t) {
    const panel=$('inspector'); panel.replaceChildren();
    if (state.view==='sources') {
      const source=t.sources.find(s=>s.source_id===state.source);
      if (!source) { panel.append(node('h2','来源详情')); return; }
      panel.append(node('h2',source.source_id),node('p',source.description || '未附说明','subtle'));
      panel.append(detail([['文件',source.local_ref || '未附文件'],['实际读取',fileState(source.file.status)],['内容/尺寸解释','本工作台未执行识图或量测'],['实际hash',source.file.sha256 || '未读取'],['记录hash',source.sha256 || '未锁定']]));
      if (source.file.reason) panel.append(node('p',source.file.reason,'subtle'));
      if (source.file.preview) { const image=node('img'); image.src=source.file.preview; image.alt=source.description || source.source_id; image.className='preview'; image.addEventListener('error',()=>image.replaceWith(node('p','图像预览解码失败；文件字节已读不代表图像有效。','subtle'))); panel.append(image); }
      else panel.append(node('p','此格式未内嵌预览；保留文件名、来源和读取结果。','subtle'));
      return;
    }
    const selected=t.instances.find(i=>i.instance.instance_id===state.instance);
    if (selected) {
      const i=selected.instance;
      const asset=t.assets.find(a=>a.assembly?.receipt_id===selected.receipt_id);
      panel.append(node('h2',selected.label),node('code',i.instance_id));
      panel.append(detail([['对象类型','场景实例'],['资产定义 / 版本',`${i.asset_ref.asset_id} / ${i.asset_ref.asset_revision}`],['实例版本',i.instance_revision],['房间',i.room_ref],['实例原点',`${origin(i).map(v=>Number(v.toFixed(6))).join(', ')} ${t.plan.coordinate_frame.unit}`],['回收记录',selected.receipt_id],['模型文件',asset.files.length ? asset.files.map(f=>`${f.file_ref} · ${fileState(f.status)}`).join('；') : '未附模型文件，仅有实例登记'],['用户采用',checkState(asset.assembly.user_review.status)]]));
      const checks=asset.assembly.checks;
      panel.append(node('h3','原记录检查'));
      for (const c of checks) panel.append(node('p',`${c.check_id}：${checkState(c.status)}`,'subtle'));
      const details=node('details'); details.append(node('summary','查看原始变换记录'),node('pre',JSON.stringify({fit:i.fit,placement:i.placement},null,2))); panel.append(details);
    } else {
      const room=rooms(t).find(r=>r.space_id===state.space);
      panel.append(node('h2',room?.label || '任务范围'),node('code',room?.space_id || t.workbench_task_id));
      panel.append(detail([['空间版本',t.plan.scene_revision],['单位 / 尺度',`${t.plan.coordinate_frame.unit} / ${label(t.plan.coordinate_frame.scale_status,{known:'已知',assumed:'暂定',unknown:'未知'})}`],['边界',room?.boundary?'C1记录已提供；非本轮几何验收':'未知'],['三维基底',t.base?'文件/报告/C1已关联；本轮未重开':'未附本任务基底证据'],['资产任务',`${t.assets.filter(a=>a.task).length} 项有效记录`],['实例',`${t.instances.filter(i=>i.instance.room_ref===state.space).length} 项登记`]]));
      if (room && $('deliveries-entry')) {
        const link = node('a', '房间方案参考', 'nav-button');
        const query = new URLSearchParams({task:t.workbench_task_id, room:room.space_id});
        link.href = `./room-references/?${query}`;
        panel.append(link);
      }
      if (t.base) { panel.append(node('h3','既有基底证据'),node('p',t.base.model_ref,'subtle'),node('p',t.base.report_status || '未附报告状态','subtle'),node('p',`未建项：${t.base.unbuilt_elements.join('、') || '报告未列出'}`,'subtle')); }
      panel.append(node('h3','当前可做'),node('p',wallEditing(t)?'直墙联动入口提供墙段参数、所选预检和新副本回读。':instanceEditing?'此页查看原任务/资料登记；实例调整入口读取绑定任务的真实新源、变更和V0/V1浏览。其他制作能力按实际范围接入。':'查看任务、资料、版本和登记位置。生产路线、参数应用、3D浏览和下游制作待接入。','subtle'));
      for (const asset of t.assets.filter(a=>a.task)) {
        const a=asset.task, details=node('details');
        details.append(node('summary',`资产任务：${a.label}`));
        details.append(detail([['任务 / 版本',`${a.task_id} / ${a.task_revision}`],['资产 / 设计',`${a.asset_id} / ${a.design_revision}`],['原生产路线',label(a.production.route,{direct_blender:'AI驱动Blender',external_manual:'人工交接',existing_asset:'复用已有模型',hybrid:'混合',auto_service:'第三方3D服务'})],['原生产状态',label(a.production.status,{planned:'待生产',waiting_external:'等待外部',received:'已回收',checked:'已检查（原记录）',needs_revision:'待返修',assembled:'已组装（原记录）'})],['参考图开关',label(a.reference_generation.effective_choice,{on:'开启',off:'关闭',undecided:'未决定'})],['保护尺寸',a.protected_dimensions.join('、') || '未列出']]));
        details.append(node('p','此处仅回显原选择，没有启动生产或修改路线。','subtle')); panel.append(details);
      }
    }
  }
  function renderIssues(t) {
    const area=$('issues'); area.replaceChildren();
    const issues=[...(t.plan?.unresolved || []),...t.assets.flatMap(a=>[...(a.task?.unresolved || []),...(a.assembly?.issues || [])])];
    const ul=node('ul');
    for (const item of issues) ul.append(node('li',`${item.issue_id || item.object_id || '记录问题'}：${item.reason || JSON.stringify(item)}`));
    if (!issues.length) ul.append(node('li','原记录未列未决项；不代表所有检查通过。'));
    area.append(ul,node('p','本页核对文件字节与契约版本，绘制已有空间/实例登记。几何、安装、模型视觉、导出与模型运行端均未在此复验；界面运行与模型运行分别报告。'));
    area.append(node('p',instanceEditing?'有限实例入口交付原生/C3/GLB和V0/V1实际回读；本页保留原快照。其他下游沿用中文简报，未接能力不冒称制作或发布。':'下游模型包、蓝图、静帧、网站与动画沿用对话简报/交接规则。本工作台不制作或发布这些成果。'));
  }
  function showHealth() {
    const t=task(), area=$('health');
    area.className='notice';
    if (healthError) { area.classList.add('warning'); area.textContent=healthError; return; }
    if (!currentHealth) { area.textContent='正在核对本地来源…'; return; }
    const changes=t.input_refs.filter(ref=>currentHealth.files[ref]?.status!=='unchanged');
    if (changes.length) { area.classList.add('error'); area.textContent=`源文件已变化或无法读取：${changes.join('、')}。当前显示旧快照，相关检查不适用于新源；请重新读取并生成新快照。`; }
    else area.textContent=`输入与此快照一致 · 核对于 ${new Date(currentHealth.checked_at).toLocaleString('zh-CN')}。缺失/未知项仍按下方记录保留。`;
  }
  function render() {
    const focusKey=document.activeElement?.dataset.focusKey;
    normalize(); const t=task(); memories.set(state.task,{...state});
    $('task-select').value=state.task; $('task-title').textContent=t.label;
    $('version').textContent=t.plan?`${t.plan.project_id} / ${t.plan.scene_id} · ${t.plan.scene_revision}`:'项目输入读取失败 · 未生成空间依据';
    $('space-view').setAttribute('aria-pressed',String(state.view==='space'));
    $('source-view').setAttribute('aria-pressed',String(state.view==='sources'));
    $('routes-view').setAttribute('aria-pressed',String(state.view==='routes'));
    const execution = $('production-entry');
    if (wallEditor) {
      wallEditor.hidden = !wallEditing(t);
      const editRow = [...$('workflow').children].find(row=>row.dataset.stage==='人工编辑');
      editRow.querySelector('span').textContent = wallEditor.hidden ? editRow.dataset.status : '直墙所选预检、应用与回读';
    }
    if (execution) {
      execution.hidden = execution.dataset.task !== t.workbench_task_id;
      const capabilities = execution.dataset.kind==='hi3d_mcp' ? {
        '生产任务': '回读 Hi3D MCP 原任务、进度与积分',
        '回收检查': '回读下载与 C3 检查'
      } : {
        '生产任务': '回读实际后台执行和预算',
        '协作与依赖': '回读独立审稿、返修与复测',
        '回收检查': '回读封存候选与检查'
      };
      for (const row of $('workflow').children) {
        if (Object.hasOwn(capabilities,row.dataset.stage)) {
          row.querySelector('span').textContent = execution.hidden ? row.dataset.status : capabilities[row.dataset.stage];
        }
      }
    }
    renderDirectory(t); $('errors').replaceChildren();
    for (const error of t.errors) $('errors').append(node('p',error,'notice error'));
    if (state.view==='routes' && t.plan) routeUI.show(t);
    else {
      routeUI.hide(); $('content').replaceChildren();
      if (!t.plan) { $('content').append(empty('任务暂不可读','保留原文件与失败原因；其他任务可以继续查看。修正输入后请生成新的快照。')); $('inspector').replaceChildren(node('h2','未加载空间')); }
      else { if (state.view==='sources') renderSources(t); else renderSpace(t); renderInspector(t); }
    }
    renderIssues(t); showHealth(); saveCache();
    if (focusKey) [...document.querySelectorAll('[data-focus-key]')].find(el=>el.dataset.focusKey===focusKey)?.focus({preventScroll:true});
  }
  async function refresh() {
    if (location.protocol==='file:') { healthError='离线快照：本页未核对当前源文件。需要最新核对时，请用workbench.py check或只读本地服务打开。'; render(); return; }
    if (busy) return;
    busy=true; $('refresh').disabled=true;
    try { const response=await fetch('health',{cache:'no-store'}); if (!response.ok) throw new Error(`HTTP ${response.status}`); currentHealth=await response.json(); healthError=''; }
    catch (_) { healthError='当前无法核对源文件。保留旧快照；恢复本地服务后再点“核对源文件”，不将离线结果视为当前通过。'; }
    finally { busy=false; $('refresh').disabled=false; render(); }
  }
  $('project-label').textContent=data.label;
  $('snapshot-info').textContent=`快照 ${data.snapshot_sha256.slice(0,12)} · ${new Date(data.captured_at).toLocaleString('zh-CN')}`;
  for (const t of data.tasks) { const option=node('option',t.label); option.value=t.workbench_task_id; $('task-select').append(option); }
  for (const [name,status] of [['目标与接续','任务记录只读'],['资料库与识读','来源/字节可读，未自动识图'],['统一空间','C1边界与版本只读'],['资产盘点','C2/C3登记只读'],['批次与路线','待接入'],['参考与设计','待接入'],['生产任务','待接入'],['协作与依赖','待接入'],['回收检查','只读已有记录，未执行检查'],['组装安装','只读实例原点，未校准'],['人工编辑','待接入'],['质量与验收','仅原记录，未复评'],['下游任务','仅知识/准备交接'],['交付与历史','重开当前快照；历史差异待接入']]) {
    const actual=instanceEditing&&name==='人工编辑'?'绑定任务有限实例移旋/材质及副本应用':instanceEditing&&name==='下游任务'?'V0/V1实际浏览；其余按能力准备':status;
    const row=node('p',name,'workflow-row');
    row.dataset.stage=name; row.dataset.status=actual;
    row.append(node('span',actual)); $('workflow').append(row);
  }
  try { const cached=JSON.parse(localStorage.getItem(cacheKey) || '{}'); state=cached.state || {}; $('theme').value=cached.theme==='dark'?'dark':'light'; $('solid').checked=!!cached.solid; } catch (_) { /* Cache unavailable. */ }
  if (location.hash.length>1) state=Object.fromEntries(new URLSearchParams(location.hash.slice(1)));
  function preferences() { document.documentElement.dataset.theme=$('theme').value; document.documentElement.dataset.solid=String($('solid').checked); saveCache(); }
  $('theme').addEventListener('change',preferences); $('solid').addEventListener('change',preferences);
  $('task-select').addEventListener('change',()=> { const id=$('task-select').value; state=memories.get(id) || {task:id,view:'space'}; setRoute({task:id}); refresh(); });
  $('space-view').addEventListener('click',()=>setRoute({view:'space'}));
  $('source-view').addEventListener('click',()=>setRoute({view:'sources'}));
  $('routes-view').hidden=!routeUI.enabled;
  if (routeUI.enabled) {
    document.title='spacebuilder · 生产准备工作台';
    $('workbench-mode').textContent='生产准备 · 原件只读';
    document.querySelector('.sidebar-note').textContent='保存路线、参考采用和新任务包；C1/C2/C3原件与模型保持。';
    const batchRow=[...$('workflow').children].find(el=>el.firstChild.textContent==='批次与路线');
    if (batchRow) batchRow.querySelector('span').textContent='路线/参考/任务包回读；未生产';
  }
  $('routes-view').addEventListener('click',()=>setRoute({view:'routes'}));
  $('refresh').addEventListener('click',refresh);
  window.addEventListener('hashchange',()=> { state=Object.fromEntries(new URLSearchParams(location.hash.slice(1))); render(); });
  window.addEventListener('focus',refresh);
  preferences(); render(); refresh();
})();
