import * as THREE from 'three';
import {OrbitControls} from './vendor/examples/jsm/controls/OrbitControls.js';
import {GLTFLoader} from './vendor/examples/jsm/loaders/GLTFLoader.js';
import {byId as $, manifest, memoryArea, saveFile, status} from './common.js';

const names = {spz:'SPZ 空间',glb:'GLB 网格',video:'MP4 成片'};
const labels = {checked:'已回收', missing:'未提供', invalid:'不可读取', partial:'部分资料可用'};
const words = {rgb:'图像',depth:'线性深度 EXR',confidence:'置信图'};
const DISPLAY_POINTS = 120000;

async function verified(asset) {
  const response = await fetch(asset.ref, {cache:'no-store'});
  if (!response.ok) throw Error('文件缺失或内容变化');
  const data = await response.arrayBuffer();
  const hash = [...new Uint8Array(await crypto.subtle.digest('SHA-256',data))]
    .map(v=>v.toString(16).padStart(2,'0')).join('');
  if(hash!==asset.sha256||data.byteLength!==asset.bytes)throw Error('文件与归档摘要不符');
  return data;
}

function dispose(root) {
  const resources=new Set();
  root.traverse(object=>{
    if(object.geometry)resources.add(object.geometry);
    if (!object.material) return;
    for(const material of Array.isArray(object.material)?object.material:[object.material]){
      resources.add(material);
      for(const value of Object.values(material))if(value?.isTexture)resources.add(value);
    }
  });
  for(const resource of resources)resource.dispose();
  root.removeFromParent();
}

function renderer() {
  const scene=new THREE.Scene();
  scene.background=new THREE.Color(0x18202b);
  const camera=new THREE.PerspectiveCamera(48,1,.02,1500);
  const webgl=new THREE.WebGLRenderer({antialias:false});
  webgl.setPixelRatio(1);
  const viewport=$('canvas');
  viewport.replaceChildren(webgl.domElement);
  const orbit = new OrbitControls(camera, webgl.domElement);
  orbit.enableDamping=true;
  scene.add(new THREE.HemisphereLight(0xffffff,0x8894a2,2.2));
  const sun=new THREE.DirectionalLight(0xffffff,2);
  sun.position.set(3,8,4);scene.add(sun);
  const resize=()=>{
    const {width,height}=viewport.getBoundingClientRect();
    if (!width||!height) return;
    camera.aspect=width/height;camera.updateProjectionMatrix();webgl.setSize(width,height,false);
  };
  new ResizeObserver(resize).observe(viewport);
  webgl.setAnimationLoop(()=>{
    if(document.hidden||viewport.hidden)return;
    orbit.update();webgl.render(scene,camera);
  });
  webgl.domElement.addEventListener('webglcontextlost',event=>{
    event.preventDefault();
    status('图形上下文丢失，可重读页面或查看可用成片和机位资料。',true);
  });
  return {scene,camera,webgl,orbit,resize};
}

function renderCameras(data) {
  $('camera-status').textContent=labels[data.camera_status]+' · '+data.cameras.length+' 个机位资料条目';
  for(const camera of data.cameras){
    const detail=document.createElement('details');
    const heading=document.createElement('summary');
    heading.textContent='机位 '+camera.number+' · '+labels[camera.status];
    detail.append(heading);
    if(camera.intrinsics){
      const line=document.createElement('p');
      line.textContent=camera.intrinsics.width+' × '+camera.intrinsics.height+' · '+camera.axes+
        ' · '+camera.position.map(value=>value.toFixed(3)).join(', ');
      detail.append(line);
    }
    for(const [key,file] of Object.entries(camera.files)){
      const line=document.createElement('p');
      const link=document.createElement('a');
      link.href=file.ref;link.download='';link.textContent=words[key];
      line.append(link);detail.append(line);
    }
    if(camera.files.rgb){
      const image=document.createElement('img');
      image.alt='机位 '+camera.number+' 归档图';image.loading='lazy';image.src=camera.files.rgb.ref;
      detail.append(image);
    }
    $('cameras').append(detail);
  }
}

async function start() {
  const data=await manifest();
  if(data.kind!=='atlas')throw Error('交付类型不匹配');
  $('project').textContent=data.label;$('revision').textContent='World Labs Atlas · '+data.source.version;
  const mode=$('mode'), video=$('video');
  const available=Object.entries(data.artifacts).filter(([,item])=>item.status==='checked').map(([key])=>key);
  for(const [key,item] of Object.entries(data.artifacts)){
    const row=document.createElement('div');
    row.textContent=names[key]+' · '+labels[item.status];
    if(item.ref){
      const download=document.createElement('a');download.href=item.ref;download.download='';download.textContent=' 获取文件';
      row.append(download);
    }
    $('artifacts').append(row);
  }
  renderCameras(data);
  const storage=memoryArea('spacebuilder-atlas:'+JSON.stringify([data.label,data.source.version,data.artifacts]));
  mode.replaceChildren(...available.map(key=>new Option(names[key],key)));
  let graphics, model, active='', busy=false;
  let extent;

  function focus(){
    if(!extent||!graphics)return;
    const target=extent.getCenter(new THREE.Vector3());
    const scale=Math.max(extent.getSize(new THREE.Vector3()).length(),.1);
    const {camera,orbit}=graphics;
    orbit.target.copy(target);
    camera.position.copy(target).add(new THREE.Vector3(.65,.4,1.25).normalize().multiplyScalar(scale*.9));
    camera.near=Math.max(scale/4000,.001);camera.far=Math.max(scale*18,10);
    camera.updateProjectionMatrix();orbit.update();
  }

  function display(key) {
    video.hidden=key!=='video';
    $('canvas').hidden=key==='video'||!key;
    if(video.hidden)video.pause();
    $('capture').disabled=!key||key==='video';$('reset').disabled=$('capture').disabled;
    if (graphics) graphics.resize();
  }

  async function choose(key) {
    if (busy||!available.includes(key)) return;
    busy=true;mode.disabled=true;
    let candidate;
    try{
      if (key==='video'){
        if (!video.getAttribute('src')) video.src=data.artifacts.video.ref;
        active=key;display(key);status('已打开归档 MP4 · 使用播放器播放');
      } else {
        status('正在读取 '+names[key]+'…');
        graphics??=renderer();
        const asset=data.artifacts[key];
        if(key==='spz'){
          const {SplatMesh,SparkRenderer}=await import('./spark/spark.module.min.js');
          // The local server checks the sealed file before the worker streams it.
          const url=new URL(asset.ref,location.href);
          if(url.origin!==location.origin)throw Error('SPZ 必须属于当前本地包');
          const spark=new SparkRenderer({renderer:graphics.webgl,enableLod:false});
          const mesh=new SplatMesh({url:url.href,lod:false,editable:false,raycastable:false});
          let displayed=mesh, raw=mesh;
          spark.visible=false;
          candidate={root:mesh,remove(){
            displayed.removeFromParent();displayed.dispose();
            if(displayed!==raw)raw?.dispose();
            spark.removeFromParent();spark.dispose();
          }};
          let timer;
          try {
            await Promise.race([mesh.initialized,new Promise((_resolve,reject)=>{
              timer=setTimeout(()=>reject(Error('SPZ 解码超时，请重读或使用其他已归档文件')),75000);
            })]);
          } finally {clearTimeout(timer);}
          if(mesh.numSplats!==asset.points)throw Error('解码点数和归档摘要不一致');
          if(mesh.numSplats>DISPLAY_POINTS){
            const stride=mesh.numSplats/DISPLAY_POINTS;
            displayed=new SplatMesh({maxSplats:DISPLAY_POINTS,editable:false,raycastable:false,
              constructSplats(packed){
                for(let i=0;i<DISPLAY_POINTS;i++){
                  const point=mesh.packedSplats.getSplat(Math.floor(i*stride));
                  packed.pushSplat(point.center,point.scales,point.quaternion,point.opacity,point.color);
                }
              },
            });
            await displayed.initialized;
            mesh.dispose();raw=null;
          }
          candidate.root=displayed;candidate.points=displayed.numSplats;
          candidate.box=displayed.getBoundingBox(true);
          graphics.scene.add(spark);spark.visible=true;
        }else{
          const bytes=await verified(asset);
          const result=await new GLTFLoader().parseAsync(bytes,new URL('.',location.href).href);
          candidate={root:result.scene,box:new THREE.Box3().setFromObject(result.scene),remove(){dispose(result.scene);}};
        }
        if(candidate.box.isEmpty()||!Number.isFinite(candidate.box.getSize(new THREE.Vector3()).length()))throw Error('实际空间没有有效范围');
        model?.remove();model=candidate;candidate=null;extent=model.box;
        graphics.scene.add(model.root);
        active=key;display(key);focus();
        const counts=asset.points?' · '+asset.points.toLocaleString()+' 点源文件'
          +(model.points<asset.points?' · 显示采样 '+model.points.toLocaleString()+' 点':''):'';
        status('已读取 '+names[key]+counts);
      }
      mode.value=key;storage.write(key);
    }catch(error){
      candidate?.remove();mode.value=active;
      display(active);
      status(names[key]+' 读取失败。'+error.message+(active?'。已保留上一次显示。':''),true);
    }finally{busy=false;mode.disabled=false;}
  }

  video.addEventListener('error',()=>status('播放器无法读取影片，可核对文件或下载使用本地播放器。',true));
  $('reload').onclick=()=>location.reload();
  $('capture').onclick=()=>{
    if(!graphics||active==='video')return;
    graphics.webgl.render(graphics.scene,graphics.camera);
    graphics.webgl.domElement.toBlob(blob=>{if(blob)saveFile(blob,'atlas-'+active+'.png');});
  };
  $('reset').onclick=focus;
  mode.onchange=()=>choose(mode.value);
  const previous=storage.read();
  if(available.length) await choose(available.includes(previous)?previous:available[0]);
  else {display('');status('已读取可用机位资料。');}
}

start().catch(error=>status('本地成果无法打开。'+error.message,true));
