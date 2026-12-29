import { requestPage as fetch } from './offline.js';
import * as T from 'three';
import { OrbitControls } from './vendor/examples/jsm/controls/OrbitControls.js';
import { GLTFLoader } from './vendor/examples/jsm/loaders/GLTFLoader.js';

export async function sha256(bytes) {
  const hash = await crypto.subtle.digest('SHA-256', bytes);
  return Array.from(new Uint8Array(hash), b => b.toString(16).padStart(2, '0')).join('');
}

// Both ends frame the actual local mesh in the same Y-up, unit-longest-side space.
export async function objectView(host, url, item, failed) {
  const response = await fetch(url, {cache:'no-store'});
  if (!response.ok) throw Error('模型或版本凭据无法核对，请恢复原文件后重试。');
  const bytes = await response.arrayBuffer();
  if (item.model && await sha256(bytes) !== item.model) throw Error('模型摘要不符。');
  const {scene:object} = await new GLTFLoader().parseAsync(bytes, '');
  const scene = new T.Scene();
  const camera = new T.PerspectiveCamera(36, 4/3, .01, 20);
  const renderer = new T.WebGLRenderer({antialias:true, alpha:true, powerPreference:'high-performance'});
  const canvas = renderer.domElement;
  const bounds = new T.Box3().setFromObject(object, true);
  const size = bounds.getSize(new T.Vector3());
  const scale = 1 / Math.max(...size.toArray());
  const center = bounds.getCenter(new T.Vector3());
  object.scale.setScalar(scale);
  object.position.copy(center).multiplyScalar(-scale);
  let surface;
  object.traverse(mesh => {
    if (!mesh.isMesh) return;
    if (!mesh.geometry.attributes.normal) mesh.geometry.computeVertexNormals();
    surface = mesh.material;
    mesh.userData.base=surface.color.clone();
    surface.side = T.DoubleSide;
  });
  if (!surface || !item.model || (item.object && (!surface.map || !surface.roughnessMap || surface.color.getHexString() !== item.tint.slice(1)))) {
    renderer.dispose();
    throw Error('贴图或版本色调不符。');
  }
  renderer.setPixelRatio(Math.min(devicePixelRatio, 1.6));
  renderer.toneMapping = T.ACESFilmicToneMapping;
  renderer.toneMappingExposure = 1.03;
  const key = new T.DirectionalLight(0xfff6e7, 2.2);
  key.position.set(-6, 23, 9);
  const fill = new T.DirectionalLight(0xe4efff, 1);
  fill.position.set(8, 5, -6);
  scene.add(object, key, fill, new T.HemisphereLight(0xfffaff, 0xc8c2b8, 2.03));
  const sheet = document.createElement('canvas');
  sheet.width = sheet.height = 128;
  const ctx = sheet.getContext('2d'), gradient = ctx.createRadialGradient(64,64,0,64,64,64);
  gradient.addColorStop(0,'#241f1980');
  gradient.addColorStop(.62,'#30292245');
  gradient.addColorStop(1,'#30292200');
  ctx.fillStyle = gradient;
  ctx.fillRect(0,0,128,128);
  const shade = new T.Mesh(new T.PlaneGeometry(1,1),
    new T.MeshBasicMaterial({map:new T.CanvasTexture(sheet),transparent:true,depthWrite:false}));
  shade.rotation.x = -Math.PI / 2;
  shade.position.y = -size.y * scale / 2 - .004;
  shade.scale.set(size.x * scale * 1.65, size.z * scale * 1.65, 1);
  scene.add(shade);
  const controls = new OrbitControls(camera, canvas);
  controls.enablePan = false;
  controls.minDistance = .7;
  controls.maxDistance = 6;
  const draw = () => {
    shade.visible = camera.position.y > shade.position.y;
    renderer.render(scene, camera);
  };
  const view = () => ({projection:'perspective', eye:camera.position.toArray(), target:[0,0,0], fov:36, aspect:'4:3'});
  function restore(v) {
    camera.position.fromArray(v?.eye || [ .92, .82, 1.62 ]);
    controls.update();
    draw();
  }
  function resize() {
    renderer.setSize(Math.max(1,host.clientWidth), Math.max(1,host.clientHeight), false);
    draw();
  }
  function keypress(e) {
    const dir = {ArrowLeft:-.2, ArrowRight:.2}[e.key];
    if (dir) camera.position.applyAxisAngle(new T.Vector3(0,1,0),dir);
    else if (e.key === '+' || e.key === '=') camera.position.multiplyScalar(.88);
    else if (e.key === '-') camera.position.multiplyScalar(1.14);
    else return;
    e.preventDefault();
    controls.update();
  }
  canvas.tabIndex = 0;
  canvas.setAttribute('aria-label','三维单件，左右键旋转，加减键缩放');
  canvas.addEventListener('keydown', keypress);
  canvas.addEventListener('webglcontextlost', failed);
  controls.addEventListener('change', draw);
  const observer = new ResizeObserver(resize);
  observer.observe(host);
  restore(item.view);
  resize();
  return {
    canvas, view, restore,
    tint(value) { if(item.object) surface.color.set(value); else object.traverse(o=>{if(o.isMesh) o.material.color.copy(o.userData.base).multiply(new T.Color(value));}); draw(); },
    dispose() {
      observer.disconnect();
      controls.dispose();
      canvas.removeEventListener('webglcontextlost', failed);
      scene.traverse(mesh => {
        if (!mesh.isMesh) return;
        mesh.geometry.dispose();
        for (const tex of new Set(Object.values(mesh.material).filter(v => v?.isTexture))) {
          tex.dispose();
          tex.image?.close?.();
        }
        mesh.material.dispose();
      });
      renderer.dispose();
      renderer.forceContextLoss();
      canvas.remove();
    }
  };
}
