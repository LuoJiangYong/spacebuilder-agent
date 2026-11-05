(() => {
  'use strict';
  const enabled=document.querySelector('meta[name="spacebuilder-route-mode"]').content==='enabled';
  const ref={restore:'依据已有参考还原',blueprint:'线稿/规格蓝图',multiview:'一致多视图',reuse_only:'只沿用资料，不补图',undecided:'待决定'};
  const prod={direct_blender:'AI驱动Blender',external_manual:'人工交接',existing_asset:'复用已有模型',hybrid:'混合生产',auto_service:'自动3D服务（待接入）',other_software:'其他软件（待适配）',undecided:'待决定'};
  const gen={off:'关闭',on:'开启意向，未执行',undecided:'待决定'};
  const origin={original:'原C2',project:'项目默认',batch:'批次默认',asset:'单项例外',protected:'保留原记录'};
  const titles={reference_modes:'参考准备',image_generation:'AI生图意向',production_route:'3D生产方式',included:'准备交接范围'};
  const clone=value=>JSON.parse(JSON.stringify(value));
  function node(tag,text,cls) { const el=document.createElement(tag);if(text!==undefined)el.textContent=text;if(cls)el.className=cls;return el; }
  function display(field,value) {
    if(field==='reference_modes')return value.length?value.map(v=>ref[v]).join('＋'):'原C2未登记完整参考方案';
    if(field==='production_route')return prod[value];
    if(field==='image_generation')return gen[value];
    return value?'纳入准备交接':'不纳入准备交接';
  }
  function create() {
    const cache=new Map();let active=null, ticket=0;
    async function request(path,body) {
      let response;
      try {response=await fetch(path,body===undefined?{cache:'no-store'}:{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(body)});}
      catch(_){throw new Error('本地服务中断或响应未知；保留未保存修改。恢复原服务/草稿目录后重读或重放同一保存，不另建生产任务。');}
      let result;try{result=await response.json();}catch(_){throw new Error('本地服务返回不可读结果；保留未保存修改并核对原请求。');}
      if(!response.ok)throw new Error(result.error || `请求失败 ${response.status}`);
      return result;
    }
    function current() { return active && active.record; }
    function status(text,error=false) {
      if(!active)return;
      active.status.textContent=text;active.status.className=error?'notice error':'notice';
    }
    function buttons() {
      if(!active || !current())return;
      const entry=current();active.save.disabled=entry.busy || active.formPending || !entry.previewed || !entry.dirty;
      active.export.disabled=entry.busy || active.formPending || entry.dirty || !entry.revision_sha256 || !entry.rows.some(r=>r.batch_id===active.task.workbench_task_id && r.included);
      const hasRows=entry.rows.some(r=>r.batch_id===active.task.workbench_task_id);
      active.save.disabled ||= !hasRows;
      active.preview.disabled=entry.busy || !hasRows;active.restore.disabled=entry.busy || !hasRows;active.reload.disabled=entry.busy;
      active.scope.disabled=entry.busy;
      for(const el of [...Object.values(active.inputs),...active.table.querySelectorAll('input')])el.disabled=entry.busy;
      active.preparation?.setBlocked(entry.busy || active.formPending || entry.dirty || !entry.saved);
    }
    function operation(fn) {
      return async () => {
        const view=active,entry=view?.record;if(!entry || entry.busy)return;
        const focused=document.activeElement;
        entry.busy=true;buttons();
        try {await fn(view,entry);}catch(error){if(active===view)status(error.message,true);}
        finally {entry.busy=false;if(active?.record===entry){if(active!==view){renderRows(active,entry);renderChanges(active,entry);}buttons();if(active===view && focused?.isConnected){if(!focused.disabled)focused.focus({preventScroll:true});else view.status.focus({preventScroll:true});}}}
      };
    }
    function field(label,id,items) {
      const wrap=node('label',label),select=node('select');select.id=id;select.setAttribute('aria-label',label);
      for(const [value,text] of items){const option=node('option',text);option.value=value;select.append(option);}
      wrap.append(select);return {wrap,select};
    }
    function selectedIds(view) { return [...view.table.querySelectorAll('input[data-task-id]:checked')].map(el=>el.dataset.taskId); }
    function markSelection(view,entry) {
      entry.draft.batches[view.task.workbench_task_id].included_tasks=selectedIds(view);
      entry.dirty=true;entry.previewed=false;view.brief.replaceChildren();
      status('准备交接范围已改，尚未保存；请预览差异。');buttons();
    }
    async function preview(view,entry,next) {
      // Keep edited data even if the server is interrupted or rejects this request.
      entry.draft=next;entry.dirty=true;entry.previewed=false;view.brief.replaceChildren();
      const result=await request('routes/preview',{task_id:view.task.workbench_task_id,draft:next});
      entry.rows=result.rows;entry.differences=result.differences;entry.previewed=true;
      if(active===view){view.formPending=false;for(const input of Object.values(view.inputs))input.value='keep';renderRows(view,entry);renderChanges(view,entry);status(`已预览 ${result.differences.length} 项变化；尚未保存。项目默认同时作用于本项目其他批次，例外/已有成果保持。`);}
    }
    function apply(view,entry,restore=false) {
      const next=clone(entry.draft),bid=view.task.workbench_task_id;
      next.batches[bid].included_tasks=selectedIds(view);
      const fields={};
      for(const [key,input] of Object.entries(view.inputs)) {
        if(input.value==='keep')continue;
        fields[key]=input.value==='inherit'?null:key==='reference_modes'?JSON.parse(input.value):input.value;
      }
      const target=view.scope.value;
      const ids=selectedIds(view);
      if((target==='asset' || restore) && !ids.length)throw new Error('请先勾选要局部设置/恢复继承的资产。');
      function update(values,locked={}) {
        if(restore){for(const key of Object.keys(values))delete values[key];return;}
        for(const [key,value] of Object.entries(fields)) {
          if(key in locked)continue;
          if(value===null)delete values[key];else values[key]=value;
        }
      }
      if(restore || target==='asset') {
        for(const id of ids) {
          const row=entry.rows.find(r=>r.batch_id===bid && r.task_id===id);
          const values=next.batches[bid].asset_overrides[id] || {};
          update(values,row.locked);
          if(Object.keys(values).length)next.batches[bid].asset_overrides[id]=values;else delete next.batches[bid].asset_overrides[id];
        }
      } else update(target==='project'?next.project_defaults:next.batches[bid].batch_defaults);
      return preview(view,entry,next);
    }
    function renderChanges(view,entry) {
      view.changes.replaceChildren(node('h3','相对已保存版本的差异'));
      if(!entry.differences.length){view.changes.append(node('p','有效选择无差异；默认层设置仍可保存。','subtle'));return;}
      const list=node('ul');
      for(const change of entry.differences) {
        const text=Object.entries(change.fields).map(([key,value])=>`${titles[key]}：${display(key,value.before)} → ${display(key,value.after)}`).join('；');
        list.append(node('li',`${change.batch_id} / ${change.asset_id}：${text}`));
      }
      view.changes.append(list);
    }
    function inspector(row) {
      const panel=document.getElementById('inspector');panel.replaceChildren(node('h2',row.label),node('code',row.asset_id));
      const dl=node('dl');
      for(const [name,value] of [['原任务/版本',`${row.task_id} / ${row.task_revision}`],['设计版本',row.design_revision],['原生产状态',row.original_production_status],['原工具偏好',row.original_tool || '未指定'],['保护尺寸',row.protected_dimensions.join('、') || '原任务未列出'],['本页能力',row.capability]])dl.append(node('dt',name),node('dd',value));
      panel.append(dl,node('h3','选择与依据'));
      for(const key of Object.keys(titles).filter(k=>k!=='included'))panel.append(node('p',`${titles[key]}：${display(key,row.effective[key])}（${origin[row.origins[key]]}）`,'subtle'));
      for(const issue of [...Object.values(row.locked),...row.issues])panel.append(node('p',issue,'route-warning'));
      panel.append(node('p','此处按C2资产任务选择路线，同一任务的多个实例共用。参考采用与新任务包见准备区；路线设置不改实例或启动制作。','subtle'));
    }
    function renderRows(view,entry) {
      const rows=entry.rows.filter(r=>r.batch_id===view.task.workbench_task_id);
      view.table.replaceChildren();
      const head=node('thead'),header=node('tr');
      for(const text of ['本批勾选 / 资产','参考准备 / 生图意向','3D生产 / 能力']){const th=node('th',text);th.scope='col';header.append(th);}head.append(header);view.table.append(head);
      const body=node('tbody');
      for(const row of rows) {
        const tr=node('tr'),name=node('td'),check=node('input');check.type='checkbox';check.checked=entry.draft.batches[row.batch_id].included_tasks.includes(row.task_id);check.dataset.taskId=row.task_id;check.setAttribute('aria-label',`勾选资产 ${row.asset_id} (${row.task_id})`);
        check.addEventListener('change',()=>markSelection(view,entry));
        const pick=node('button',row.label);pick.type='button';pick.addEventListener('click',()=>inspector(row));
        const nameLine=node('div','','route-asset');nameLine.append(check,pick);name.append(nameLine,node('small',`${row.asset_id} · ${row.task_id}`));
        if(Object.keys(row.locked).length)name.append(node('small','保留已有记录；相应字段受保护'));
        const references=node('td');references.append(node('p',display('reference_modes',row.effective.reference_modes)),node('small',origin[row.origins.reference_modes]),node('p',`生图：${display('image_generation',row.effective.image_generation)}`),node('small',origin[row.origins.image_generation]));
        const production=node('td');production.append(node('p',display('production_route',row.effective.production_route)),node('small',origin[row.origins.production_route]),node('p',row.capability,'subtle'));
        if(row.issues.length)production.append(node('p',row.issues.join('；'),'route-warning'));
        tr.append(name,references,production);body.append(tr);
      }
      view.table.append(body);
      if(rows.length)inspector(rows[0]);else document.getElementById('inspector').replaceChildren(node('h2','未登记C2资产任务'),node('p','先准备明确的资产任务。本页不自动创建生产任务。','subtle'));
      view.preview.disabled=!rows.length;view.restore.disabled=!rows.length;
    }
    function mount(task,entry) {
      const view={task,record:entry,formPending:false};active=view;
      const root=node('section','','route-workspace');view.root=root;
      root.append(node('h2','本批双路线草稿'),node('p','勾选用于局部设置和本次准备交接；项目/批次默认保留单项例外与已有成果。只保存计划，源数据和模型只读。','subtle'));
      view.status=node('p','正在读取项目草稿…','notice');view.status.setAttribute('role','status');view.status.setAttribute('aria-live','polite');view.status.tabIndex=-1;root.append(view.status);
      const editor=node('div','','route-editor');
      const scope=field('设置范围','route-scope',[['batch','本批默认'],['project','项目默认（含同项目其他批次）'],['asset','勾选资产的单项例外']]);view.scope=scope.select;editor.append(scope.wrap);
      const fields={
        reference_modes:[['keep','不改变此项'],['inherit','清除此层，恢复继承'],...Object.entries(ref).map(([v,t])=>[JSON.stringify([v]),t]),['["blueprint","multiview"]','蓝图＋多视图']],
        image_generation:[['keep','不改变此项'],['inherit','清除此层，恢复继承'],...Object.entries(gen)],
        production_route:[['keep','不改变此项'],['inherit','清除此层，恢复继承'],...Object.entries(prod)]
      };view.inputs={};
      for(const [key,options] of Object.entries(fields)){const f=field(titles[key],`route-${key}`,options);view.inputs[key]=f.select;editor.append(f.wrap);}
      for(const input of [...Object.values(view.inputs),view.scope])input.addEventListener('change',()=>{view.formPending=Object.values(view.inputs).some(el=>el.value!=='keep');if(view.formPending)status('设置尚未进入草稿；点击“预览所选设置”查看差异后再保存。');buttons();});
      root.append(editor);
      const actions=node('div','','route-actions');
      for(const [key,text] of [['preview','预览所选设置'],['restore','勾选资产恢复继承'],['save','保存路线草稿'],['export','导出中文准备交接'],['reload','放弃未保存修改并重读']]){view[key]=node('button',text,key==='save'?'primary':'');view[key].type='button';actions.append(view[key]);}
      root.append(actions);
      const scroll=node('div','','panel table-scroll');scroll.tabIndex=0;scroll.setAttribute('role','region');scroll.setAttribute('aria-label','资产路线表，可横向滚动');view.table=node('table');scroll.append(view.table);root.append(scroll);
      view.changes=node('div','','route-differences');root.append(view.changes);view.brief=node('div','','route-brief');root.append(view.brief);
      const preparation=node('div');root.append(preparation);
      view.preparation=window.SpacebuilderPreparation.mount(preparation,task);
      document.getElementById('content').replaceChildren(root);
      view.preview.addEventListener('click',operation((v,e)=>apply(v,e)));
      view.restore.addEventListener('click',operation((v,e)=>apply(v,e,true)));
      view.save.addEventListener('click',operation(async(v,e)=>{
        const result=await request('routes/save',{task_id:v.task.workbench_task_id,draft:e.draft,expected_revision:e.revision_sha256});
        Object.assign(e,result,{dirty:false,previewed:true});
        if(active===v){renderRows(v,e);renderChanges(v,e);status(`已保存项目草稿 r${e.revision}；原C1/C2/C3与模型未改。`);}
      }));
      view.export.addEventListener('click',operation(async(v,e)=>{
        const result=await request('routes/export',{task_id:v.task.workbench_task_id,expected_revision:e.revision_sha256});
        if(active===v){v.brief.replaceChildren(node('h3','实际准备成果回读'),node('p',result.file),node('code',`SHA256 ${result.sha256}`),node('pre',result.text));status(`已回读中文准备交接，关联草稿 r${result.revision}；未执行制作。`);}
      }));
      view.reload.addEventListener('click',operation(async(v,e)=>{
        const result=await request('routes?task='+encodeURIComponent(v.task.workbench_task_id));Object.assign(e,result,{dirty:false,previewed:true});
        if(active===v){v.formPending=false;for(const input of Object.values(v.inputs))input.value='keep';v.brief.replaceChildren();renderRows(v,e);renderChanges(v,e);status(`已重读磁盘草稿 r${e.revision}；已放弃本项目未保存修改。`);}
      }));
      renderRows(view,entry);renderChanges(view,entry);buttons();
      status(entry.dirty?'已恢复本项目未保存草稿；保存前请预览差异。':`磁盘草稿 r${entry.revision}；${entry.saved?'已保存，仅准备':'尚未保存'}。`);
    }
    async function show(task) {
      if(active?.task.workbench_task_id===task.workbench_task_id && active.root.parentElement)return;
      const turn=++ticket;
      const key=task.plan.project_id;
      if(cache.has(key)){mount(task,cache.get(key));return;}
      active=null;const container=document.getElementById('content');container.replaceChildren(node('p','正在读取项目路线草稿…','notice'));
      document.getElementById('inspector').replaceChildren(node('h2','正在读取当前任务路线依据…'));
      try {
        const result=await request('routes?task='+encodeURIComponent(task.workbench_task_id));
        const entry={...result,dirty:false,previewed:true,busy:false};
        if(ticket===turn){cache.set(key,entry);mount(task,entry);}else if(!cache.has(key))cache.set(key,entry);
      } catch(error) {if(ticket===turn){container.replaceChildren(node('p',error.message,'notice error'));document.getElementById('inspector').replaceChildren(node('h2','当前任务路线未加载'),node('p','原资料与空间仍可只读查看。','subtle'));}}
    }
    function hide(){ticket++;active=null;}
    return {enabled,show,hide};
  }
  window.SpacebuilderRoutes={create};
})();
