import * as THREE from 'three';
import {OrbitControls} from './vendor/examples/jsm/controls/OrbitControls.js';
import {GLTFLoader} from './vendor/examples/jsm/loaders/GLTFLoader.js';
import {$,rows,fromRows,message} from './view-common.js';
const editable=window.SPACEBUILDER_EDITABLE===true;
export class Viewer{
 constructor(){
  this.scene=new THREE.Scene();this.scene.background=new THREE.Color(0xe6e8eb);this.scene.up.set(0,0,1);
  this.camera=new THREE.PerspectiveCamera(45,1,.01,1000);this.camera.up.set(0,0,1);
  this.renderer=new THREE.WebGLRenderer({antialias:true,alpha:false});this.renderer.setPixelRatio(Math.min(devicePixelRatio,2));this.renderer.setClearColor(0xe6e8eb);this.renderer.outputColorSpace=THREE.SRGBColorSpace;this.renderer.toneMapping=THREE.ACESFilmicToneMapping;this.renderer.toneMappingExposure=1.15;
  $('canvas').append(this.renderer.domElement);this.orbit=new OrbitControls(this.camera,this.renderer.domElement);this.orbit.enableDamping=true;
  this.ambient=new THREE.HemisphereLight(0xffffff,0x777c8a,2.5);this.sun=new THREE.DirectionalLight(0xffffff,3.2);this.sun.position.set(3,-4,8);this.scene.add(this.ambient,this.sun);
  this.groups=new Map();this.selected=null;this.ray=new THREE.Raycaster();this.pointer=new THREE.Vector2();
  let down=null;this.renderer.domElement.addEventListener('pointerdown',e=>{down=[e.clientX,e.clientY];});
  this.renderer.domElement.addEventListener('pointerup',e=>{if(!down||Math.hypot(e.clientX-down[0],e.clientY-down[1])>4||this.transform?.dragging)return;const r=this.renderer.domElement.getBoundingClientRect();this.pointer.set((e.clientX-r.left)/r.width*2-1,-(e.clientY-r.top)/r.height*2+1);this.ray.setFromCamera(this.pointer,this.camera);const hits=this.ray.intersectObjects([...this.groups.values()].filter(o=>o.visible),true);if(hits.length){let o=hits[0].object;while(o&&!o.userData.instance_id)o=o.parent;if(o)this.select(o.userData.instance_id);}});
  new ResizeObserver(()=>this.resize()).observe($('canvas'));
  this.renderer.domElement.addEventListener('webglcontextlost',e=>{e.preventDefault();message('图形上下文丢失；保留草稿，使用“重读实际成果”恢复。',true);});
  this.renderer.setAnimationLoop(()=>{this.orbit.update();this.helper?.update();this.renderer.render(this.scene,this.camera);});
  $('single').onclick=()=>this.isolate();$('global').onclick=()=>{for(const g of this.groups.values())g.visible=true;if(this.model)this.model.visible=true;this.focus();};$('reset').onclick=()=>this.focus(this.selected&&this.groups.get(this.selected));
  $('room').onchange=()=>{const room=$('room').value;for(const [id,g]of this.groups)g.visible=!room||this.data.instances.find(r=>r.instance_id===id).room_ref===room;if(this.selected&&!this.groups.get(this.selected).visible)this.select(null);this.focus();};
  $('solid').onchange=()=>document.body.classList.toggle('solid',$('solid').checked);$('dark').onchange=()=>document.body.classList.toggle('dark',$('dark').checked);
 }
 resize(){
  const {width,height}=$('canvas').getBoundingClientRect();if(!width||!height)return;
  const aspect=width/height;
  if(this.camera.isOrthographicCamera){
   this.camera.left=-this.span*aspect/2;this.camera.right=this.span*aspect/2;
   this.camera.top=this.span/2;this.camera.bottom=-this.span/2;
  }else this.camera.aspect=aspect;
  this.camera.updateProjectionMatrix();this.renderer.setSize(width,height,false);
 }
 view(){
  return {eye:this.camera.position.toArray(),target:this.orbit.target.toArray(),zoom:this.camera.zoom,
   span:this.span??null,near:this.camera.near,far:this.camera.far};
 }
 restoreView(view){
  this.orbit.target.fromArray(view.target);this.camera.position.fromArray(view.eye);
  this.camera.zoom=view.zoom;this.camera.near=view.near;this.camera.far=view.far;this.span=view.span??this.span;
  this.resize();this.orbit.update();
 }
 async load(manifest=null,{keepView=false}={}){
  message('正在回读实际模型与实例映射…');let data=manifest;if(!data){const response=await fetch('manifest.json',{cache:'no-store'});if(!response.ok)throw Error('实例清单无法读取');data=await response.json();}
  const modelURL=new URL(data.model||'scene.glb',location.href);
  if(modelURL.origin!==location.origin)throw Error('模型必须属于当前本地包');
  const response=await fetch(modelURL,{cache:'no-store'});if(!response.ok)throw Error('模型文件无法读取');const bytes=await response.arrayBuffer();const hash=Array.from(new Uint8Array(await crypto.subtle.digest('SHA-256',bytes)),v=>v.toString(16).padStart(2,'0')).join('');if(hash!==data.model_sha256)throw Error('运行模型内容与版本摘要不符');const gltf=await new GLTFLoader().parseAsync(bytes,new URL('.',location.href).href);
  const nextModel=new THREE.Group(),nextGroups=new Map();nextModel.rotation.x=Math.PI/2;nextModel.add(gltf.scene);nextModel.updateMatrixWorld(true);
  try{const matches=new Map();gltf.scene.traverse(o=>{const id=o.userData.instance_id;if(id){if(matches.has(id))throw Error('重复运行实例ID');matches.set(id,o);}});
   for(const row of data.instances){const raw=matches.get(row.instance_id);if(!raw)throw Error('缺少运行实例：'+row.instance_id);if(nextGroups.has(row.instance_id))throw Error('重复清单实例ID');
    const group=new THREE.Group();group.name=row.label;group.userData.instance_id=row.instance_id;group.matrix.copy(fromRows(row.matrix));group.matrix.decompose(group.position,group.quaternion,group.scale);group.matrixAutoUpdate=false;group.updateMatrixWorld(true);const world=raw.matrixWorld.clone();group.add(raw);raw.matrix.copy(group.matrixWorld.clone().invert().multiply(world));raw.matrixAutoUpdate=false;nextGroups.set(row.instance_id,group);
   }
  }catch(e){this.disposeRoots([nextModel,...nextGroups.values()]);throw e;}
  this.transform?.detach();this.disposeRoots([this.model,...this.groups.values()].filter(Boolean),this.previewMaterials);this.previewMaterials=new Set();if(this.helper){this.scene.remove(this.helper);this.helper.dispose();this.helper=null;}this.model=nextModel;this.groups=nextGroups;this.data=data;this.scene.add(this.model,...this.groups.values());this.scene.updateMatrixWorld(true);
  $('project').textContent=data.label;$('revision').textContent='源 '+data.revision.slice(0,16);$('instances').replaceChildren();$('room').replaceChildren(new Option('全部房间',''));
  for(const room of new Set(data.instances.map(r=>r.room_ref)))$('room').add(new Option(room,room));
  for(const row of data.instances){const b=document.createElement('button');b.className='instance';b.dataset.instance=row.instance_id;b.setAttribute('aria-pressed','false');const strong=document.createElement('strong');strong.textContent=row.label;const small=document.createElement('small');small.textContent=row.instance_id;b.append(strong,small);b.onclick=()=>this.select(row.instance_id);$('instances').append(b);}
  this.select(this.groups.has(this.selected)?this.selected:(keepView?null:data.instances[0]?.instance_id));if(!keepView)this.focus();message('已读取 '+data.instances.length+' 个真实实例 · 版本 '+data.revision.slice(0,10));
  window.dispatchEvent(new CustomEvent('spacebuilder-loaded',{detail:{revision:data.revision,instances:data.instances.length}}));
 }
 disposeRoots(roots,extraMaterials=[]){const geometries=new Set(),materials=new Set(extraMaterials),textures=new Set();for(const root of roots){root.traverse(o=>{if(o.geometry)geometries.add(o.geometry);for(const m of o.material?(Array.isArray(o.material)?o.material:[o.material]):[]){materials.add(m);for(const v of Object.values(m))if(v?.isTexture)textures.add(v);}});this.scene.remove(root);}for(const m of materials)for(const v of Object.values(m))if(v?.isTexture)textures.add(v);for(const item of [...geometries,...materials,...textures])item.dispose();}
 select(id){this.selected=id;const row=this.data?.instances.find(r=>r.instance_id===id);$('selection').textContent=row?.label||'尚未选择实例';$('info').replaceChildren();if(row)for(const text of [row.instance_id,'资产 '+row.asset_id+' / '+row.asset_revision,'实例版本 '+row.instance_revision,'支撑 '+(row.support||'未绑定'),'原生父对象 '+(row.parent||'无')]){const p=document.createElement('p');p.textContent=text;$('info').append(p);}
  for(const b of $('instances').children)b.setAttribute('aria-pressed',String(b.dataset.instance===id));if(this.helper){this.scene.remove(this.helper);this.helper.dispose();this.helper=null;}if(id){this.helper=new THREE.BoxHelper(this.groups.get(id),0x0066cc);this.scene.add(this.helper);}this.onSelect?.(row);
 }
 focus(object=null,direction=new THREE.Vector3(1,-1.25,2.7)){
  const box=new THREE.Box3();if(object)box.setFromObject(object);else{if(this.model?.visible)box.expandByObject(this.model);for(const g of this.groups.values())if(g.visible)box.expandByObject(g);}
  if(box.isEmpty())return;
  const center=box.getCenter(new THREE.Vector3()),size=box.getSize(new THREE.Vector3()).length();this.orbit.target.copy(center);
  this.camera.position.copy(center).add(direction.normalize().multiplyScalar(Math.max(size*1.15,1)));
  this.camera.near=Math.max(size/2000,.005);this.camera.far=Math.max(size*20,100);this.camera.zoom=1;
  this.span=Math.max(size*1.12,.5);this.resize();this.orbit.update();
 }
 isolate(){if(!this.selected)return;for(const [id,g]of this.groups)g.visible=id===this.selected;this.model.visible=false;this.focus(this.groups.get(this.selected));}
}
if(!document.body.hasAttribute('data-delivery')){
 try{const viewer=new Viewer();window.spacebuilderViewer=viewer;await viewer.load();if(editable){const {start}=await import('./editor.js');await start(viewer);}else $('reload').onclick=()=>viewer.load().catch(e=>message(e.message,true));}catch(e){message('模型未加载：'+e.message,true);console.error(e);}
}
