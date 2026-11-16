import * as THREE from 'three';
import {TransformControls} from './vendor/examples/jsm/controls/TransformControls.js';
import {$,rows,fromRows,message} from './view-common.js';

export async function start(viewer){
 let state,operations=[],selected=new Set(),preview=null,pending=null,failed=null,draftDigest=null,oldDrafts=[],busy=false,generation=0;
 const api=async(action,body={})=>{const response=await fetch('api/'+action,{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(body)});const value=await response.json();if(!response.ok)throw Error(value.error||'请求失败');return value;};
 const row=id=>state.instances.find(r=>r.instance_id===id);
 const ready=()=>{const ok=state?.revision===viewer.data?.revision;if(!ok)message('显示模型与成功源版本不同，请先重读实际成果。',true);return ok;};
 const invalid=()=>{generation++;preview=null;$('apply').disabled=true;};
 const run=async(fn)=>{if(busy)return;busy=true;for(const b of [$('preview'),$('apply'),$('recover'),$('save'),$('undo')])b.disabled=true;try{await fn();}catch(e){message(e.message+'；成功源与草稿保留。',true);if(failed)$('recover').disabled=false;}finally{busy=false;$('preview').disabled=false;$('save').disabled=false;$('undo').disabled=state.number===0;$('apply').disabled=!preview;}};
 function fields(r){if(!r)return;const matrix=viewer.groups.get(r.instance_id).matrixWorld;$('x').value=matrix.elements[12].toFixed(6);$('y').value=matrix.elements[13].toFixed(6);$('z').value=matrix.elements[14].toFixed(6);$('z').disabled=r.driven;$('support').disabled=r.driven;$('z').title=r.driven?'标高受原生驱动保护':'';$('yaw').value=THREE.MathUtils.radToDeg(Math.atan2(matrix.elements[1],matrix.elements[0])).toFixed(3);$('support').value=r.support||'';$('material').replaceChildren();for(const c of r.colours){const option=new Option(c.label+(c.supported?'':' · 不支持直接改色'),c.key);option.disabled=!c.supported;$('material').add(option);}const first=r.colours.find(c=>c.supported);if(first){$('material').value=first.key;$('colour').value='#'+new THREE.Color(...first.rgba.slice(0,3)).getHexString();}}
 const control=new TransformControls(viewer.camera,viewer.renderer.domElement);viewer.transform=control;control.setSpace('world');viewer.scene.add(control.getHelper());
 control.addEventListener('dragging-changed',e=>{viewer.orbit.enabled=!e.value;});
 control.addEventListener('objectChange',()=>{if(!viewer.selected)return;const r=row(viewer.selected),g=viewer.groups.get(r.instance_id),base=fromRows(r.matrix);let target=base.clone();if(control.getMode()==='rotate'){const yaw=new THREE.Euler().setFromQuaternion(g.quaternion,'XYZ').z;target=new THREE.Matrix4().makeRotationZ(yaw-Math.atan2(base.elements[1],base.elements[0])).multiply(base);}target.setPosition(g.position);g.matrix.copy(target);g.updateMatrixWorld(true);fields(r);});
 control.addEventListener('mouseUp',()=>{if(viewer.selected)stageTransform(rows(viewer.groups.get(viewer.selected).matrixWorld));});
 viewer.onSelect=r=>{if(r&&ready()){control.attach(viewer.groups.get(r.instance_id));fields(r);}else control.detach();};
 function render(){
  $('change-list').replaceChildren();operations.forEach((op,index)=>{const line=document.createElement('div');line.className='change';const label=document.createElement('label');const checkbox=document.createElement('input');checkbox.type='checkbox';checkbox.checked=selected.has(index);checkbox.onchange=()=>{checkbox.checked?selected.add(index):selected.delete(index);invalid();};label.append(checkbox,document.createTextNode(' '+(op.type==='transform'?'移旋／支撑：':'材质改色：')+(op.instance_id||op.group_id)));const remove=document.createElement('button');remove.textContent='忽略此项';remove.onclick=()=>{oldDrafts.push(structuredClone(operations));operations.splice(index,1);selected=new Set(operations.map((_,i)=>i));invalid();render();};line.append(label,remove);$('change-list').append(line);});
  if(!operations.length){const p=document.createElement('p');p.textContent='没有待应用修改。保存草稿不会写入原生模型。';$('change-list').append(p);}
 }
 function stage(op){if(!ready())return;oldDrafts.push(structuredClone(operations));const same=a=>a.type===op.type&&a.instance_id===op.instance_id&&a.group_id===op.group_id&&a.material_key===op.material_key;const index=operations.findIndex(same);if(index<0)operations.push(op);else operations[index]=op;selected=new Set(operations.map((_,i)=>i));invalid();render();message('草稿已更新；尚未写入3D源。');}
 function stageTransform(matrix){const r=row(viewer.selected);if(!r)return;stage({type:'transform',instance_id:r.instance_id,matrix,support:$('support').value||null,expected_revisions:{[r.instance_id]:r.instance_revision}});}
 async function refresh(loadModel=true){
  state=await api('state');control.detach();draftDigest=state.draft.digest;operations=structuredClone(state.draft.operations);selected=new Set(operations.map((_,i)=>i));invalid();
  $('support').replaceChildren(new Option('无支撑关系／明确解除',''));for(const s of state.surfaces)$('support').add(new Option(s.label+' · '+s.kind,s.surface_id));
  $('colour-scope').replaceChildren(new Option('仅当前实例','instance'));for(const key of Object.keys(state.material_groups))$('colour-scope').add(new Option('材质组：'+key,'group:'+key));
  if(loadModel)await viewer.load();viewer.select(viewer.selected);render();$('undo').disabled=state.number===0;
  const incomplete=state.operations.filter(o=>!o.complete).at(-1);if(incomplete){pending=incomplete.request;failed={request:pending,preview_digest:incomplete.preview_digest};$('recover').disabled=false;message('存在未完成原操作；可明确恢复，失败attempt会保留。',true);}
  if(state.source_errors.length)message(state.source_errors.join('；'),true);
  $('preview-link').hidden=false;$('preview-link').href='preview/';$('mode').textContent='实例调整 · 待应用与成功源分开';
 }
 $('editor').hidden=false;$('changes').hidden=false;
 const importLabel=document.createElement('label');
 importLabel.textContent='导入预览反馈 ';
 const feedback=document.createElement('input');
 feedback.id='feedback-file';feedback.type='file';feedback.accept='.json,application/json';feedback.disabled=true;
 importLabel.append(feedback);$('change-list').before(importLabel);
 feedback.onchange=()=>{
  const file=feedback.files[0];feedback.value='';
  if(!file)return;
  run(async()=>{
   if(!ready())return;
   if(file.size>262144)throw Error('反馈文件超出 256 KiB');
   const draft=JSON.parse(await file.text());
   if(draft?.edit_version!=='1'||!Array.isArray(draft.operations)||!draft.operations.length)throw Error('反馈草稿格式无效');
   if(draft.base_revision!==state.revision)throw Error('反馈源版本已过期');
   const canonical = value => JSON.stringify(value, (_key,item)=>item && typeof item==='object' && !Array.isArray(item)
     ? Object.fromEntries(Object.keys(item).sort().map(key=>[key,item[key]])) : item);
   const existing=new Set(operations.map(canonical));
   const additions=draft.operations.filter(op=>!existing.has(canonical(op)));
   const combined=[...operations,...additions];
   const result=await api('draft',{operations:combined,expected:draftDigest,base_revision:draft.base_revision});
   operations=result.operations;draftDigest=result.digest;selected=new Set(operations.map((_,i)=>i));
   invalid();render();message('反馈已保存为草稿。请预检并核对所选差异。');
  });
 };
 $('translate').onclick=()=>{control.setMode('translate');control.showX=control.showY=true;control.showZ=!row(viewer.selected)?.driven;};
 $('rotate').onclick=()=>{control.setMode('rotate');control.showX=control.showY=false;control.showZ=true;};
 const steps=()=>{control.setTranslationSnap(Number($('step').value)||null);control.setRotationSnap(THREE.MathUtils.degToRad(Number($('angle').value))||null);};$('step').onchange=steps;$('angle').onchange=steps;steps();
 $('stage-transform').onclick=()=>{if(!ready())return;const r=row(viewer.selected);if(!r)return;const numbers=['x','y','z','yaw'].map(id=>Number($(id).value));if(!numbers.every(Number.isFinite))return message('请输入有效数值。',true);const m=fromRows(r.matrix),oldYaw=Math.atan2(m.elements[1],m.elements[0]);const rotation=new THREE.Matrix4().makeRotationZ(THREE.MathUtils.degToRad(numbers[3])-oldYaw);rotation.multiply(m);rotation.setPosition(...numbers.slice(0,3));const g=viewer.groups.get(r.instance_id);g.matrix.copy(rotation);rotation.decompose(g.position,g.quaternion,g.scale);g.updateMatrixWorld(true);stageTransform(rows(rotation));};
 $('stage-colour').onclick=()=>{const r=row(viewer.selected);if(!r||!$('material').value)return;const c=new THREE.Color($('colour').value),scope=$('colour-scope').value,key=$('material').value;const ids=scope==='instance'?[r.instance_id]:state.material_groups[scope.slice(6)];const op={type:'colour',scope:scope==='instance'?'instance':'group',material_key:key,rgba:[c.r,c.g,c.b,1],expected_revisions:Object.fromEntries(ids.map(id=>[id,row(id).instance_revision]))};if(scope==='instance')op.instance_id=r.instance_id;else op.group_id=scope.slice(6);stage(op);};
 $('save').onclick=()=>run(async()=>{const result=await api('draft',{operations,expected:draftDigest});draftDigest=result.digest;message('草稿版本 '+result.number+' 已保存到项目磁盘；源模型未应用。');});
 $('discard').onclick=()=>{operations=oldDrafts.pop()||[];selected=new Set(operations.map((_,i)=>i));invalid();render();viewer.load().then(()=>message('未应用草稿已撤销；成功源未改变。')).catch(e=>message(e.message,true));};
 $('preview').onclick=()=>run(async()=>{if(!ready())return;const epoch=generation;const saved=await api('draft',{operations,expected:draftDigest});draftDigest=saved.digest;pending={edit_version:'1',operation_id:'edit-'+crypto.randomUUID(),base_revision:state.revision,operations:operations.filter((_,i)=>selected.has(i))};const result=await api('preview',{request:pending});if(generation!==epoch){invalid();return message('草稿或所选范围已变化，请重新预检。',true);}preview=result;showDiff();});
 function showDiff(){
  $('diff').textContent='仅以下所选内容及其真实关联影响会应用。\n'+preview.diff.map(d=>`${d.label} (${d.instance_id})\n位置 ${d.before.matrix.slice(0,3).map(r=>r[3].toFixed(5)).join(', ')} → ${d.after.matrix.slice(0,3).map(r=>r[3].toFixed(5)).join(', ')} m\n支撑 ${d.before.support||'无'} → ${d.after.support||'无'}\n颜色 ${JSON.stringify(d.before.colours.map(c=>c.rgba))} → ${JSON.stringify(d.after.colours.map(c=>c.rgba))}`).join('\n\n')+'\n\n接触检查：'+preview.contacts.map(c=>`${c.surface_id} ${c.samples}点 ${c.status}`).join('；')+'\n草稿之外的字段未获应用；现场安装与用户视觉未由此验收。';
  for(const d of preview.diff){const g=viewer.groups.get(d.instance_id);g.matrix.copy(fromRows(d.after.matrix));g.matrix.decompose(g.position,g.quaternion,g.scale);g.updateMatrixWorld(true);g.traverse(o=>{if(!o.material)return;const list=Array.isArray(o.material)?o.material:[o.material];const next=list.map(material=>{const c=d.after.colours.find(c=>{const before=d.before.colours.find(b=>b.key===c.key);return c.supported&&before&&(material.name===before.label||material.name==='Web_PBR_'+before.label);});if(!c)return material;viewer.previewMaterials.add(material);const replacement=material.clone();replacement.color?.setRGB(...c.rgba.slice(0,3));return replacement;});o.material=Array.isArray(o.material)?next:next[0];});}
  message('真实原生预检完成，涉及 '+preview.diff.length+' 个实例。请核对差异后应用所选内容。');
 }
 const apply=recover=>run(async()=>{const body=recover?failed:pending&&preview?{request:pending,preview_digest:preview.preview_digest}:null;if(!body)return;failed=body;message('正在保存副本、独立重开并核对 GLB…');const response=await api(recover?'recover':'apply',body);pending=null;preview=null;failed=null;$('recover').disabled=true;await refresh();$('diff').textContent='实际应用成功：新源 '+response.revision+'\nBlender副本保存和独立重开、派生模型与实例映射已回读；未选草稿保留。';message((response.replayed?'已返回原已核实结果':'已应用并回载真实新源')+' · '+response.revision.slice(0,12));});
 $('apply').onclick=()=>apply(false);$('recover').onclick=()=>apply(true);
 $('undo').onclick=()=>run(async()=>{pending=await api('undo');preview=await api('preview',{request:pending});showDiff();message('已预览撤销上次应用；应用后将形成新版本，历史保留。');});
 $('reload').onclick=()=>run(()=>refresh());
 window.addEventListener('keydown',e=>{if(/INPUT|SELECT|TEXTAREA/.test(document.activeElement?.tagName)||e.isComposing)return;if(document.activeElement!==$('canvas')&&document.activeElement!==viewer.renderer.domElement)return;if(e.key.toLowerCase()==='w')$('translate').click();if(e.key.toLowerCase()==='r')$('rotate').click();if(e.key==='Escape'){control.detach();viewer.orbit.enabled=true;}});
 window.addEventListener('blur',()=>{viewer.orbit.enabled=true;control.axis=null;});
 await refresh(false);viewer.select(viewer.selected);feedback.disabled=false;
}
