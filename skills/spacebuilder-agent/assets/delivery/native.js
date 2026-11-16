import * as THREE from 'three';
import {Viewer} from './viewer.js';
import {byId as $, manifest, memoryArea, saveFile, status} from './common.js';

const toggles = ['walls-layer','slab-layer','ceiling-layer','instances-layer','cut'];
const preferences = ['finish','lighting','quality'];
const box = new THREE.Box3();

function drawPlan(container, rooms, focus) {
  const ns = 'http://www.w3.org/2000/svg';
  const svg = document.createElementNS(ns, 'svg');
  const points = rooms.flatMap(room => room.boundary);
  if (!points.length) {container.textContent = '当前 C1 缺少可绘制的房间边界'; return;}
  const xs = points.map(p => p[0]), ys = points.map(p => -p[1]);
  const x = Math.min(...xs), y = Math.min(...ys);
  const width = Math.max(...xs)-x, height = Math.max(...ys)-y;
  const padding = Math.max(width,height,.1)*.12;
  svg.setAttribute('viewBox', [x-padding,y-padding,width+padding*2,height+padding*2].join(' '));
  svg.setAttribute('role', 'img');
  svg.setAttribute('aria-label', 'C1 房间平面，单位米');
  for (const room of rooms) {
    const polygon = document.createElementNS(ns,'polygon');
    polygon.setAttribute('points',room.boundary.map(p => [p[0],-p[1]].join(',')).join(' '));
    polygon.classList.toggle('active', room.space_id === focus);
    polygon.setAttribute('vector-effect','non-scaling-stroke');
    const title = document.createElementNS(ns,'title');
    title.textContent = room.label;
    polygon.append(title);
    const centroid = room.boundary.reduce(([cx,cy],p) => [cx+p[0],cy-p[1]],[0,0])
      .map(v => v/room.boundary.length);
    const text = document.createElementNS(ns,'text');
    text.setAttribute('x',centroid[0]);text.setAttribute('y',centroid[1]);
    text.setAttribute('font-size',String(padding*.28));text.textContent=room.label;
    svg.append(polygon,text);
  }
  const description = document.createElement('p');
  description.textContent = 'C1 平面 · 米 · X 向右，Y 向上';
  container.replaceChildren(svg,description);
}

function materialState(viewer) {
  viewer.renderer.localClippingEnabled = true;
  const clip = new THREE.Plane(new THREE.Vector3(0,0,-1), 1.42);
  const originals = new WeakMap();
  const whites = new Map();
  const walls = new Map();
  return (wallMeshes, assetMeshes, white, cutting, height) => {
    if (height !== undefined) clip.constant=height;
    for (const [meshes,isWall] of [[wallMeshes,true],[assetMeshes,false]]) {
      for (const mesh of meshes) {
        const original = originals.get(mesh) ?? mesh.material;
        originals.set(mesh,original);
        const replacements = (Array.isArray(original) ? original : [original]).map(material => {
          viewer.previewMaterials.add(material);
          let replacement = material;
          if (white && !material.transparent && !material.transmission) {
            if (!whites.has(material)) {
              const finish = new THREE.MeshStandardMaterial({color:0xe5e1d8,roughness:.85,side:material.side});
              whites.set(material,finish);
              viewer.previewMaterials.add(finish);
            }
            replacement=whites.get(material);
          }
          if (isWall) {
            if (!walls.has(replacement)) {
              const wallMaterial=replacement.clone();
              walls.set(replacement,wallMaterial);
              viewer.previewMaterials.add(wallMaterial);
            }
            replacement=walls.get(replacement);
          }
          const planes = isWall && cutting ? [clip] : [];
          const needsRecompile = replacement.clippingPlanes?.length !== planes.length;
          replacement.clippingPlanes=planes;
          if (needsRecompile) replacement.needsUpdate=true;
          return replacement;
        });
        mesh.material = Array.isArray(original) ? replacements : replacements[0];
      }
    }
  };
}

async function start() {
  const data = await manifest();
  if (data.kind !== 'native' || !data.variants.length) throw Error('交付版本不完整');
  const storage = memoryArea('spacebuilder-preview:'+data.source.version);
  const saved = storage.read();
  let viewer;
  try {
    viewer = new Viewer();
  } catch (error) {
    $('project').textContent=data.label;$('revision').textContent=data.source.version;
    $('canvas').hidden=true;$('plan').hidden=false;
    drawPlan($('plan'),data.rooms,'');
    $('export').href=data.variants[0].model;
    for (const control of document.querySelectorAll('main button, main select, main input')) control.disabled=true;
    $('reload').onclick=()=>location.reload();
    status('当前图形环境不可用。可以查看 C1 平面或获取本地 GLB。',true);
    return;
  }
  const view = $('view');
  const perspective = viewer.camera;
  const ortho = new THREE.OrthographicCamera(-2,2,2,-2,.01,100);
  ortho.up.set(0,0,1);
  let active, applyMaterials, station=0, scope='all', loading=false;
  let frameTimer=performance.now(), frames=0;

  function visible() {
    const room = $('room').value;
    viewer.model.visible = scope !== 'single';
    for (const [id,group] of viewer.groups) {
      const row=active.instances.find(entry=>entry.instance_id===id);
      group.visible=$('instances-layer').checked && (!room || row.room_ref===room)
        && (scope!=='single'||viewer.selected===id);
    }
    if(viewer.helper)viewer.helper.visible=Boolean(viewer.groups.get(viewer.selected)?.visible);
    const wallMeshes=[], surfaces=[];
    viewer.model.traverse(object => {
      const kind=active.layers[object.userData.spacebuilder_id];
      const layer=({wall:'walls-layer',slab:'slab-layer',ceiling:'ceiling-layer'})[kind];
      if (layer) {
        object.visible=$(layer).checked;
        if (kind==='wall') object.traverse(mesh=>{if(mesh.isMesh)wallMeshes.push(mesh);});
        else object.traverse(mesh=>{if(mesh.isMesh)surfaces.push(mesh);});
      }
    });
    for(const group of viewer.groups.values())group.traverse(mesh=>{if(mesh.isMesh)surfaces.push(mesh);});
    const roomData=data.rooms.find(entry=>entry.space_id===room)??data.rooms[0];
    applyMaterials(wallMeshes,surfaces,$('finish').value==='white',$('cut').checked,(roomData?.boundary[0][2]??0)+1.12);
    const evening = $('lighting').value==='evening';
    viewer.sun.intensity=evening?1.1:3.2;viewer.ambient.intensity=evening?.85:2.5;
    viewer.renderer.setPixelRatio($('quality').value==='low'?1:Math.min(devicePixelRatio,2));
    if (view.value==='plan') drawPlan($('plan'),data.rooms,room);
    viewer.resize();
  }

  function position(reset=true) {
    const kind=view.value;
    $('canvas').hidden=kind==='plan';$('plan').hidden=kind!=='plan';
    $('tour').hidden=kind!=='tour';
    $('capture').disabled=kind==='plan';
    viewer.camera=kind==='top'||kind==='iso'?ortho:perspective;viewer.orbit.object=viewer.camera;
    viewer.orbit.enableRotate=kind!=='top';
    if (kind==='tour') {
      const stop=data.tour[station];$('station').textContent=`${station+1}/${data.tour.length} · ${stop.label}`;
      $('previous').disabled=station===0;$('next').disabled=station+1===data.tour.length;
      if (reset) viewer.restoreView({eye:stop.eye,target:stop.target,zoom:1,near:.01,far:100});
    } else if (kind!=='plan'&&reset) {
      let direction=new THREE.Vector3(1,-1.25,2.7);
      if(kind==='top')direction=new THREE.Vector3(0,-.001,1);
      if(kind==='iso')direction=new THREE.Vector3(1,-1,1);
      viewer.focus(scope==='single'?viewer.groups.get(viewer.selected):null,direction);
    }
    visible();
  }

  function save() {
    if (loading || !active) return;
    storage.write({revision:active.revision,view:view.value,room:$('room').value,selected:viewer.selected,scope,
      camera:viewer.view(),station,toggles:toggles.map(key=>$(key).checked),preferences:preferences.map(key=>$(key).value)});
  }

  function feedbackChoices(row) {
    $('feedback-material').replaceChildren(...(row?.colours??[]).filter(colour=>colour.supported)
      .map(colour=>new Option(colour.label,colour.key)));
    $('feedback').disabled=!$('feedback-material').options.length;
  }

  async function switchVersion(variant, preserve) {
    if (loading) return;
    loading=true;$('scheme').disabled=true;
    const previous=active;
    const room=$('room').value;
    const camera=preserve&&previous?viewer.view():null;
    const start=performance.now();
    try {
      await viewer.load(variant,{keepView:Boolean(camera)});
      active=variant;applyMaterials=materialState(viewer);
      const choices = data.rooms.map(room=>new Option(room.label,room.space_id));
      $('room').replaceChildren(new Option('全部房间',''),...choices);
      $('room').value=choices.some(option=>option.value===room)?room:'';
      const types=Object.values(active.layers);
      $('walls-layer').disabled=!types.includes('wall');$('cut').disabled=$('walls-layer').disabled;
      $('slab-layer').disabled=!types.includes('slab');$('ceiling-layer').disabled=!types.includes('ceiling');
      if (scope==='single'&&!viewer.selected) scope='all';
      $('export').href=active.model;
      $('scheme').value=variant.revision;
      position(!camera);
      if(camera)viewer.restoreView(camera);
      $('resources').dataset.loadMs=String(Math.round(performance.now()-start));
    } catch (error) {
      $('scheme').value=previous?.revision??'';
      if (!previous) throw error;
      status('方案读取失败，仍显示 '+previous.revision.slice(0,10)+'。'+error.message,true);
    } finally {
      loading=false;$('scheme').disabled=false;
    }
    save();
  }

  $('scheme').replaceChildren(...data.variants.map((variant,i)=>
    new Option((i===0?'交付版':'对照版')+' · '+variant.number+' · '+variant.revision.slice(0,10),variant.revision)));
  view.querySelector('[value="plan"]').disabled=!data.rooms.length;
  view.querySelector('[value="tour"]').disabled=!data.tour.length;
  if(saved){
    if([...view.options].some(option=>option.value===saved.view&&!option.disabled))view.value=saved.view;
    if(Number.isInteger(saved.station)&&data.tour[saved.station])station=saved.station;
    if(Array.isArray(saved.toggles))toggles.forEach((key,i)=>{$(key).checked=saved.toggles[i]!==false;});
    if(Array.isArray(saved.preferences))preferences.forEach((key,i)=>{
      if([...$(key).options].some(option=>option.value===saved.preferences[i]))$(key).value=saved.preferences[i];
    });
  }
  viewer.onSelect = row => {feedbackChoices(row);if(active&&!loading){visible();save();}};
  const initial=data.variants.find(variant=>variant.revision===saved?.revision)??data.variants[0];
  let originalError;
  for(const variant of [initial,...data.variants.filter(item=>item!==initial)]){
    try {await switchVersion(variant,false);break;} catch(error) {originalError??=error;}
  }
  if(!active)throw originalError;
  if(originalError)status('首选方案无法读取，已打开可用版本 '+active.revision.slice(0,10)+'。',true);
  if(saved&&active.revision===saved.revision){
    if(data.rooms.some(room=>room.space_id===saved.room))$('room').value=saved.room;
    if(viewer.groups.has(saved.selected))viewer.select(saved.selected);
    scope=saved.scope==='single'&&viewer.selected?'single':'all';
    position(false);
    if(saved.camera?.eye?.length===3&&saved.camera?.target?.length===3
      && [...saved.camera.eye,...saved.camera.target,saved.camera.zoom,saved.camera.near,saved.camera.far].every(Number.isFinite)){
      viewer.restoreView(saved.camera);
    }
  }
  save();
  $('scheme').onchange=()=>switchVersion(data.variants.find(entry=>entry.revision===$('scheme').value),true);
  $('reload').onclick=()=>switchVersion(active,true);
  view.onchange=()=>{scope='all';position();save();};
  $('room').onchange=()=>{
    scope='all';
    if($('room').value&&active.instances.find(row=>row.instance_id===viewer.selected)?.room_ref!==$('room').value)viewer.select(null);
    position();save();
  };
  $('global').onclick=()=>{$('room').value='';scope='all';position();save();};
  $('single').onclick=()=>{if(viewer.selected){scope='single';view.value='perspective';position();save();}};
  $('reset').onclick=()=>{position();save();};
  [...toggles,...preferences].forEach(key=>{$(key).onchange=()=>{visible();save();};});
  function tourStep(delta){
    station=Math.min(data.tour.length-1,Math.max(0,station+delta));position();save();
  }
  $('previous').onclick=()=>tourStep(-1);$('next').onclick=()=>tourStep(1);
  $('canvas').onkeydown=event=>{
    if(view.value!=='tour'||!['ArrowLeft','ArrowRight'].includes(event.key))return;
    event.preventDefault();tourStep(event.key==='ArrowLeft'?-1:1);
  };
  viewer.orbit.addEventListener('end',save);
  window.addEventListener('pagehide',save);
  viewer.renderer.domElement.addEventListener('webglcontextlost',event=>{
    event.preventDefault();
    status('图形上下文丢失。可查看 C1 平面或重新载入页面。',true);
    if(data.rooms.length){view.value='plan';position();}
  });
  $('capture').onclick=()=>{
    viewer.renderer.render(viewer.scene,viewer.camera);
    viewer.renderer.domElement.toBlob(blob=>{
      if(blob)saveFile(blob,'preview-'+active.revision.slice(0,10)+'-'+view.value+'.png');
    });
  };
  $('feedback').onclick=()=>{
    const row=active.instances.find(item=>item.instance_id===viewer.selected);
    const material=row?.colours.find(item=>item.key===$('feedback-material').value&&item.supported);
    if(!material)return;
    const rgb=new THREE.Color($('feedback-colour').value).toArray();
    const operations=[{type:'colour',scope:'instance',instance_id:row.instance_id,material_key:material.key,
      rgba:[...rgb,material.rgba[3]],expected_revisions:{[row.instance_id]:row.instance_revision}}];
    const draft={edit_version:'1',operation_id:'feedback-'+crypto.randomUUID(),base_revision:active.revision,operations};
    saveFile(new Blob([JSON.stringify(draft,null,2)],{type:'application/json'}),'spacebuilder-feedback.json');
    status('反馈草稿已下载，可在工作台实例调整页导入。');
  };
  viewer.renderer.setAnimationLoop(time=>{
    if(document.hidden||view.value==='plan')return;
    viewer.orbit.update();viewer.helper?.update();viewer.renderer.render(viewer.scene,viewer.camera);
    frames++;
    if (time-frameTimer>1100) {
      const {geometries,textures}=viewer.renderer.info.memory;
      const interval=(time-frameTimer)/frames;
      $('resources').textContent=`${interval.toFixed(1)} ms/帧 · ${geometries} 网格 · ${textures} 贴图`;
      $('resources').dataset.frameMs=interval.toFixed(1);frameTimer=time;frames=0;
    }
  });
  window.spacebuilderDelivery=viewer;
}

start().catch(error=>status('交付预览无法读取。'+error.message,true));
