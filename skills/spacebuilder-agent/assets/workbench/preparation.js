(() => {
  'use strict';
  const cache=new Map();
  const views={hero:'效果视图',front:'正面',side:'右侧',top:'顶部',back:'背面',material:'材质细节',parts:'部件'};
  const checks={coverage:'视图覆盖',direction:'方向',silhouette:'轮廓比例',parts:'部件数量',openings:'开口/转角',materials:'材质一致',inference:'遮挡推断标注'};
  const routes={direct_blender:'AI驱动Blender',external_manual:'人工交接',existing_asset:'复用已有模型',hybrid:'混合生产',auto_service:'第三方3D服务'};
  const references={restore:'依据已有参考还原',blueprint:'线稿/规格蓝图',multiview:'一致多视图',reuse_only:'只沿用资料',undecided:'待决定'};
  const generation={off:'关闭',on:'开启意向，未执行',undecided:'待决定'};
  const node=(tag,text,cls)=>{const e=document.createElement(tag);if(text!==undefined)e.textContent=text;if(cls)e.className=cls;return e;};
  const clone=v=>JSON.parse(JSON.stringify(v));
  async function request(path,body){
    let r;try{r=await fetch(path,body===undefined?{cache:'no-store'}:{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(body)});}
    catch(_){throw new Error('本地服务中断或响应未知；未保存修改保留。恢复同一目录后重读或重放原保存/冻结请求。');}
    const value=await r.json();if(!r.ok)throw new Error(value.error||`请求失败 ${r.status}`);return value;
  }
  function control(label,options,accessibleLabel=label){
    const wrap=node('label',label);let input;
    if(options){input=node('select');for(const [v,text] of options){const o=node('option',text);o.value=v;input.append(o);}}
    else input=node('input');input.setAttribute('aria-label',accessibleLabel);wrap.append(input);return {wrap,input};
  }
  function mount(host,task){
    const key=task.plan.project_id+'/'+task.workbench_task_id;
    let entry=cache.get(key),blocked=false,busy=false,selected=entry?.selected||'',loaded=false;
    const root=node('section','','preparation-workspace');host.append(root);
    root.append(node('h2','参考与任务准备'),node('p','完成参考准备、实际候选查看/采用，再冻结本批任务。原件只读；不生成图像、模型或调用生成服务。','subtle'));
    const status=node('p','先保存路线，再打开本批准备。','notice');status.setAttribute('role','status');status.tabIndex=-1;root.append(status);
    const load=node('button','打开／重读准备（放弃未保存修改）');load.type='button';root.append(load);
    const body=node('div');root.append(body);
    const result=node('div','','preparation-result');root.append(result);
    const say=(text,error=false)=>{status.textContent=text;status.className=error?'notice error':'notice';};
    const tid=()=>selected;
    const setting=()=>entry.document.assets[tid()];
    function dirty(){entry.dirty=true;entry.previewed=false;result.replaceChildren();say('准备修改尚未保存；请预览检查，再保存。');buttons();}
    function buttons(){
      load.disabled=blocked||busy;
      for(const el of body.querySelectorAll('input,select,textarea,button'))el.disabled=blocked||busy;
      if(!entry)return;
      const save=body.querySelector('[data-action="save"]'),freeze=body.querySelector('[data-action="freeze"]'),instructions=body.querySelector('[data-action="instructions"]');
      if(save)save.disabled ||= !entry.dirty||!entry.previewed;
      if(freeze)freeze.disabled ||= entry.dirty||!entry.revision_sha256||!entry.source_current||!entry.rows.some(r=>r.included)||entry.rows.some(r=>r.included&&r.blockers.length);
      if(instructions)instructions.disabled ||= entry.dirty||!entry.revision_sha256;
    }
    function action(button,fn){button.addEventListener('click',async()=>{
      if(blocked||busy)return;const focused=document.activeElement;busy=true;buttons();
      try{await fn();}catch(e){say(e.message,true);}finally{busy=false;buttons();if(focused?.isConnected&&!focused.disabled)focused.focus({preventScroll:true});else status.focus({preventScroll:true});}
    });}
    async function preview(document=entry.document){
      entry.document=clone(document);entry.dirty=true;entry.previewed=false;
      const data=await request('preparation/preview',{task_id:task.workbench_task_id,document:entry.document});
      entry.rows=data.rows;entry.differences=data.differences;entry.source_current=data.source_current;entry.previewed=true;render();
    }
    function output(data){
      result.replaceChildren(node('h3','实际成果回读'));
      if(data.folder)result.append(node('p',data.folder),node('p',data.current?'对应当前已保存准备版本':'历史成果：当前源或选择已改变，不作为当前执行依据','notice'));
      else result.append(node('p',data.file),node('code','SHA256 '+data.sha256));
      if(data.manifest){
        result.append(node('p',`新C2：${data.manifest.tasks.length} 项；沿用原记录：${data.manifest.retained.length} 项。未执行生产。`));
        const list=node('ul');for(const [file,sha] of Object.entries(data.manifest.files))list.append(node('li',`${file} · ${sha}`));result.append(list);
      }
      const text=node('pre',data.text);text.tabIndex=0;text.setAttribute('role','region');text.setAttribute('aria-label','实际交接全文，可滚动');result.append(text);
    }
    function render(){
      body.replaceChildren();const ids=Object.keys(entry.document.assets);
      if(!ids.length){body.append(node('p','本工作批没有已登记C2，不创建假任务。','notice'));buttons();return;}
      const summary=node('details','','preparation-summary');summary.open=true;summary.append(node('summary','本批准备简报：所选资产、实际路线与阻塞'));
      const items=node('ul');summary.append(items);
      for(const item of entry.rows.filter(r=>r.included)){
        const line=node('li'),pick=node('button',item.label);pick.type='button';pick.addEventListener('click',()=>{selected=item.task_id;entry.selected=selected;render();});line.append(pick);
        line.append(node('p',`${item.retained?'沿用旧记录':item.blockers.length?'尚有阻塞':'准备就绪'} · ${routes[item.effective.production_route]||'待接入'} · 工具：${item.tool_preference||'未指定/已清除'} · 原任务 ${item.original_task_ref.task_revision}`));
        line.append(node('p',`参考：${item.effective.reference_modes.map(v=>references[v]).join('＋')||'未登记'} · 视图：${item.requested_views.map(v=>views[v]).join('、')||'未要求'} · 采用：${item.adoption_valid?'已记录且当前有效':'无有效采用'} · 生图：${generation[item.effective.image_generation]}`,'subtle'));
        for(const problem of item.blockers)line.append(node('p',problem,'route-warning'));items.append(line);
      }
      body.append(summary);
      if(!ids.includes(selected))selected=ids[0];entry.selected=selected;
      const choose=control('准备资产',ids.map(id=>[id,entry.rows.find(r=>r.task_id===id).label]));choose.input.value=selected;body.append(choose.wrap);
      choose.input.addEventListener('change',()=>{selected=choose.input.value;entry.selected=selected;render();});
      const row=entry.rows.find(r=>r.task_id===selected),asset=task.assets.find(a=>a.task?.task_id===selected).task,s=setting();
      body.append(node('p',`${row.asset_id} · ${selected} · 原设计 ${asset.design_revision} · ${row.included?'本批已勾选':'未纳入本批'} · ${row.retained?'沿用原记录，不再生产':routes[row.effective.production_route]||'待接路线'}`,'subtle'));
      const ready=node('div','','notice');ready.append(node('strong',row.retained?'已有记录保持':row.blockers.length?'冻结前待处理':'本项可冻结为准备任务'));
      for(const text of row.blockers)ready.append(node('p',text));for(const text of row.warnings)ready.append(node('p',text,'subtle'));body.append(ready);
      if(row.original_references?.length){const old=node('div');old.append(node('h3','原任务参考（保留原记录）'));
        for(const ref of row.original_references)old.append(node('p',`${views[ref.reference.view]} · ${ref.reference.status} · ${ref.file.project_ref||'未提供本地文件'} · ${ref.file.status}`,'subtle'));
        old.append(node('p','明确采用新候选集合后，新任务引用该集合；原C2和旧图保留。','subtle'));body.append(old);}
      const form=node('div','','preparation-grid');body.append(form);
      const tool=control('执行工具偏好',[['inherit','继承原工具（路线变化时须处理）'],['clear','明确清除原工具偏好'],['set','明确设置执行工具']]);tool.input.value=s.tool_choice;form.append(tool.wrap);
      tool.input.addEventListener('change',()=>{s.tool_choice=tool.input.value;dirty();});
      const name=control('执行工具名称');name.input.value=s.tool_preference;name.input.placeholder=asset.production.tool_preference||'未指定';form.append(name.wrap);name.input.addEventListener('input',()=>{s.tool_preference=name.input.value;dirty();});
      if(row.effective.production_route==='auto_service'&&!row.retained){
        const provider=node('button','选用 Hi3D MCP');provider.type='button';body.append(provider);
        provider.addEventListener('click',()=>{
          s.tool_choice='set';s.tool_preference='Hi3D MCP';tool.input.value=s.tool_choice;name.input.value=s.tool_preference;dirty();
        });
      }
      const requested=node('fieldset');requested.append(node('legend','实际要求的视图（分别勾选）'));
      for(const [view,label] of Object.entries(views)){const wrap=node('label'),c=node('input');c.type='checkbox';c.checked=s.requested_views.includes(view);c.setAttribute('aria-label','要求视图 '+label);wrap.append(c,node('span',label));requested.append(wrap);c.addEventListener('change',()=>{s.requested_views=[...requested.querySelectorAll('input:checked')].map(el=>el.dataset.view);s.adopted_binding='';dirty();});c.dataset.view=view;}
      body.append(requested);
      if(asset.parts.length){const parts=node('div','','preparation-grid');parts.append(node('h3','混合生产部件分工'));
        for(const p of asset.parts){const f=control(`部件 ${p.label} (${p.part_id})`,[['','沿用原分工'],...Object.entries(routes).filter(([id])=>id!=='hybrid'&&id!=='auto_service')]);f.input.value=s.part_routes[p.part_id]||'';parts.append(f.wrap);f.input.addEventListener('change',()=>{if(f.input.value)s.part_routes[p.part_id]=f.input.value;else delete s.part_routes[p.part_id];dirty();});}body.append(parts);}
      const reuse=control('复用模型路径（项目根内blend/GLB）');reuse.input.value=s.reuse_file;body.append(reuse.wrap);reuse.input.addEventListener('input',()=>{s.reuse_file=reuse.input.value;s.reuse_sha256='';dirty();});
      const verify=node('button','核对复用文件');verify.type='button';body.append(verify);action(verify,async()=>{const r=await request('preparation/reuse',{task_id:task.workbench_task_id,file_ref:s.reuse_file});s.reuse_sha256=r.sha256;await preview();say('复用文件/hash已读；几何和安装未检查。请保存准备。');});
      if(s.reuse_sha256)body.append(node('code',s.reuse_sha256));
      const add=node('details');add.append(node('summary','登记实际参考候选'));
      const grid=node('div','','preparation-grid');add.append(grid);
      const file=control('候选图片路径（项目根内PNG/JPEG/WebP）');grid.append(file.wrap);
      const view=control('候选视图',Object.entries(views));grid.append(view.wrap);
      const origin=control('候选来源',[['original','原有资料/人工原图'],['generated','已实际返回的生成图']]);grid.append(origin.wrap);
      const design=control('候选设计版本');design.input.value=asset.design_revision;grid.append(design.wrap);
      const register=node('button','读取并登记候选');register.type='button';add.append(register);body.append(add);
      action(register,async()=>{const candidate=await request('preparation/inspect',{task_id:task.workbench_task_id,asset_task_id:selected,file_ref:file.input.value,view:view.input.value,origin:origin.input.value,design_revision:design.input.value});
        if(!s.candidates.some(c=>c.candidate_id===candidate.candidate_id))s.candidates.push(candidate);await preview();say('已读真实候选文件；请查看图片并逐项记录观察，尚未采用。');});
      const gallery=node('div','','candidate-gallery');body.append(gallery);
      for(const c of s.candidates){
        const observed=row.candidates.find(x=>x.candidate_id===c.candidate_id),card=node('article','','candidate-card');gallery.append(card);
        card.append(node('h3',`${views[c.view]} · ${c.origin==='generated'?'已返回生成图':'原有资料'}`),node('code',c.file_ref),node('small',c.sha256));
        let decoded=true;
        if(observed?.preview){const img=node('img');img.src=observed.preview;img.alt=`候选 ${views[c.view]} ${c.file_ref}`;img.addEventListener('error',()=>{decoded=false;card.append(node('p','图片解码失败，不能据此观察采用。','notice error'));});card.append(img);}
        else {decoded=false;card.append(node('p',observed?.error||'候选未能读取','notice error'));}
        const pick=node('label'),check=node('input');check.type='checkbox';check.checked=s.adopted_ids.includes(c.candidate_id);check.setAttribute('aria-label',`采用候选 ${c.file_ref} ${c.view}`);pick.append(check,node('span','纳入采用范围'));card.append(pick);
        check.addEventListener('change',()=>{if(check.checked&&!decoded){check.checked=false;say('此图片未能解码，不能选择采用。',true);return;}s.adopted_ids=[...new Set(check.checked?[...s.adopted_ids,c.candidate_id]:s.adopted_ids.filter(id=>id!==c.candidate_id))];s.adopted_binding='';dirty();});
        const observer=control('观察者',null,`观察者 ${views[c.view]} ${c.file_ref}`);observer.input.value=c.reviewer;card.append(observer.wrap);observer.input.addEventListener('input',()=>{c.reviewer=observer.input.value;if(s.adopted_ids.includes(c.candidate_id))s.adopted_binding='';dirty();});
        const label=node('label','观察依据与差异（不编造实测尺寸）'),notes=node('textarea');notes.value=c.notes;notes.setAttribute('aria-label',`观察记录 ${views[c.view]} ${c.file_ref}`);label.append(notes);card.append(label);notes.addEventListener('input',()=>{c.notes=notes.value;if(s.adopted_ids.includes(c.candidate_id))s.adopted_binding='';dirty();});
        const items=node('div','','candidate-checks');card.append(items);
        for(const [id,text] of Object.entries(checks)){const f=control(text,[['not_checked','未检查'],['passed','观察符合'],['failed','发现冲突']],`${text} ${views[c.view]} ${c.file_ref}`);f.input.value=c.checks[id];items.append(f.wrap);f.input.addEventListener('change',()=>{c.checks[id]=f.input.value;if(s.adopted_ids.includes(c.candidate_id))s.adopted_binding='';dirty();});}
      }
      const adopt=node('button','采用本资产勾选候选');adopt.type='button';body.append(adopt);
      action(adopt,async()=>{const r=await request('preparation/adopt',{task_id:task.workbench_task_id,document:entry.document,asset_task_id:selected});entry.document=r.document;entry.rows=r.rows;entry.differences=r.differences;entry.dirty=true;entry.previewed=true;render();say('已记录所选候选采用，尚未保存；这些是人工观察声明，不是自动视觉验收。');});
      const actions=node('div','','route-actions');body.append(actions);
      if(entry.differences?.length){const diff=node('div','','route-differences');diff.append(node('h3','相对磁盘准备记录的变更'));
        const fields={tool_choice:'工具处理方式',tool_preference:'执行工具',requested_views:'视图要求',part_routes:'部件分工',reuse_file:'复用文件',reuse_sha256:'复用内容绑定',candidates:'候选/观察记录',adopted_ids:'所选参考集合',adopted_binding:'采用有效性'};
        for(const d of entry.differences)diff.append(node('p',`${d.label}：${d.fields.map(k=>fields[k]).join('、')}`));body.append(diff);}
      for(const [id,text] of [['preview','预览准备检查'],['save','保存准备记录'],['instructions','导出参考准备指令'],['freeze','冻结并回读任务包']]){
        const b=node('button',text,id==='freeze'?'primary':'');b.type='button';b.dataset.action=id;actions.append(b);
        action(b,async()=>{
          if(id==='preview'){await preview();say('已检查当前准备差异与阻塞项；尚未保存。');}
          else if(id==='save'){const r=await request('preparation/save',{task_id:task.workbench_task_id,document:entry.document,expected_revision:entry.revision_sha256,route_revision:entry.route_revision});Object.assign(entry,r,{dirty:false,previewed:true});render();say(`已保存准备记录 p${r.revision}；原件保持。`);}
          else {const r=await request('preparation/'+id,{task_id:task.workbench_task_id,expected_revision:entry.revision_sha256,route_revision:entry.route_revision});output(r);say(id==='freeze'?'新C1/C2与交接已真实校验并回读；未执行生产。':'已回读真实参考指令文件；未执行生图。');if(id==='freeze'){const saved=await request('preparation?task='+encodeURIComponent(task.workbench_task_id));entry.bundles=saved.bundles;render();}}
        });
      }
      if(!entry.source_current)body.append(node('p','源已变化；准备和旧成果保留，停止相关冻结。','notice error'));
      const history=node('div');body.append(history);history.append(node('h3','冻结包历史'));
      for(const bundle of entry.bundles){const b=node('button',`${bundle.state==='read'?'回读':'核对失败'} ${bundle.operation_id.slice(0,12)}`);b.type='button';history.append(b);action(b,async()=>output(await request('preparation/readback',{task_id:task.workbench_task_id,operation_id:bundle.operation_id})));}
      buttons();
    }
    action(load,async()=>{const fresh=await request('preparation?task='+encodeURIComponent(task.workbench_task_id));entry={...fresh,dirty:false,previewed:true,selected};cache.set(key,entry);loaded=true;render();say(`已重读磁盘准备 p${entry.revision}；先处理所选资产的阻塞项。`);});
    if(entry){loaded=true;render();say(entry.dirty?'已恢复本工作批未保存准备修改；保存前检查。':`已恢复准备 p${entry.revision}；可重读核对当前路线。`);}
    return {setBlocked(value){blocked=value;buttons();if(value)say('路线尚未保存或正在修改；先保存路线，已有准备修改保留。');else if(!loaded)say('路线已保存，可打开本批参考与任务准备。');}};
  }
  window.SpacebuilderPreparation={mount};
})();
