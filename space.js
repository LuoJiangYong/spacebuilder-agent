import { requestPage as fetch } from './offline.js';
import * as T from 'three';
import { OrbitControls } from './vendor/examples/jsm/controls/OrbitControls.js';
import { GLTFLoader } from './vendor/examples/jsm/loaders/GLTFLoader.js';

const vec = (a) => new T.Vector3(...a);
const matrix = (a) => new T.Matrix4().set(...a.flat());
const paint = (color, options = {}) => new T.MeshStandardMaterial({ color, roughness: 0.86, ...options });
const outline = (points) => points.map(([x, y]) => new T.Vector2(x, y));
function solid(points, height, material, holes = []) {
  const shape = new T.Shape(outline(points));
  shape.holes = holes.map((p) => new T.Path(outline(p)));
  return new T.Mesh(new T.ExtrudeGeometry(shape, { depth: height, bevelEnabled: false }), material);
}
function ground(layout, rows) {
  const slab = solid(layout.floor, 0.16, [paint(0xe9dfd1), paint(0xacaaa2)]);
  slab.position.z = -0.165;
  // Contact shading is display-only; use the registered footprint, never infer support.
  const c = document.createElement('canvas');
  c.width = c.height = 128;
  const ctx = c.getContext('2d'),
    gradient = ctx.createRadialGradient(64, 64, 4, 64, 64, 63);
  gradient.addColorStop(0, 'rgba(41,34,25,.45)');
  gradient.addColorStop(0.58, 'rgba(47,39,27,.21)');
  gradient.addColorStop(1, 'rgba(47,39,27,0)');
  ctx.fillStyle = gradient;
  ctx.fillRect(0, 0, 128, 128);
  const contact = new T.MeshBasicMaterial({ map: new T.CanvasTexture(c), transparent: true, depthWrite: false });
  const shading = new T.Group(),
    plane = new T.PlaneGeometry(1, 1);
  for (const { id,
    bounds: [a, b],
  } of rows) {
    if (a[2] > 0.25) continue;
    const shade = new T.Mesh(plane, contact);
    shade.name = id;
    shade.scale.set((b[0] - a[0]) * 1.65 + 0.25, (b[1] - a[1]) * 1.65 + 0.25, 1);
    shade.position.set((a[0] + b[0]) / 2, (a[1] + b[1]) / 2, -0.003);
    shading.add(shade);
  }
  return { slab, shading };
}
function architecture(layout) {
  const structure = new T.Group(),
    wall = [paint(0xfffefa), paint(0xe5e1d8)];
  const trim = paint(0x9fadae),
    glass = paint(0xb4d9e4, { transparent: true, opacity: 0.38, depthWrite: false });
  for (const w of layout.walls) {
    const material = w.study ? [paint(0x39a989), paint(0x117260)] : wall;
    structure.add(solid(w.points, 1, material, w.holes));
  }
  for (const [[x, y], [u, v]] of layout.glass) {
    const frame = new T.Group(),
      length = Math.hypot(u - x, v - y);
    frame.position.set((x + u) / 2, (y + v) / 2, 0);
    frame.rotation.z = Math.atan2(v - y, u - x);
    function bar(l, d, h, xx, zz, m) {
      const mesh = new T.Mesh(new T.BoxGeometry(l, d, h), m);
      mesh.position.set(xx, 0, zz);
      frame.add(mesh);
    }
    bar(length, 0.035, 0.96, 0, 0.5, glass);
    bar(length, 0.072, 0.032, 0, 0.984, trim);
    for (const sign of [-1, 1]) bar(0.045, 0.075, 1, (sign * length) / 2, 0.5, trim);
    structure.add(frame);
  }
  return structure;
}
export function space(host, data, pick, save, failed, projectTags) {
  const { layout, rows } = data,
    scene = new T.Scene(),
    renderer = new T.WebGLRenderer({ alpha: true, antialias: true, powerPreference: 'high-performance' });
  const canvas = renderer.domElement;
  host.append(canvas);
  renderer.setPixelRatio(Math.min(window.devicePixelRatio, 1.6));
  renderer.toneMapping = T.ACESFilmicToneMapping;
  renderer.toneMappingExposure = 1.03;
  const light = new T.DirectionalLight(0xfff6e7, 2.2);
  const middle = new T.Box3().setFromPoints(layout.floor.map((p) => vec([...p, 0]))).getCenter(new T.Vector3());
  light.target.position.copy(middle);
  scene.add(light.target);
  light.position.copy(middle).add(vec([-6, -9, 23]));
  renderer.shadowMap.enabled = true;
  renderer.shadowMap.type = T.PCFSoftShadowMap;
  renderer.shadowMap.autoUpdate = false;
  light.castShadow = true;
  light.shadow.mapSize.set(2048, 2048);
  const radius = Math.max(...layout.floor.map((p) => middle.distanceTo(vec([...p, 0]))));
  Object.assign(light.shadow.camera, { left: -radius, right: radius, top: radius, bottom: -radius, far: 80 });
  light.shadow.camera.updateProjectionMatrix();
  light.shadow.normalBias = 0.012;
  light.shadow.bias = -0.0001;
  const hemi = new T.HemisphereLight(0xfffaff, 0xc8c2b8, 2.03);
  hemi.position.set(0, 0, 10);
  const fill = new T.DirectionalLight(0xe4efff, 1);
  fill.position.set(8, 6, 5);
  const furniture = new T.Group(),
    structure = architecture(layout),
    { slab, shading } = ground(layout, rows);
  const white = paint(0xf6f4ed, { side: T.DoubleSide }),
    box = new T.Box3Helper(new T.Box3(), 0x00846e);
  box.material.depthTest = false;
  box.renderOrder = 100;
  slab.receiveShadow = true;
  structure.traverse((m) => {
    if (m.isMesh) {
      m.castShadow = !m.material.transparent;
      m.receiveShadow = true;
    }
  });
  const ring = new T.Mesh(
    new T.RingGeometry(0.978, 1, 64),
    new T.MeshBasicMaterial({ color: 0x00a386, side: T.DoubleSide, transparent: true, opacity: 0.85 }),
  );
  ring.renderOrder = 101;
  scene.add(hemi, light, fill, slab, shading, structure, furniture, box, ring);
  const ortho = new T.OrthographicCamera(-1, 1, 1, -1, 0.01, 500),
    persp = new T.PerspectiveCamera(40, 1, 0.01, 500);
  for (const cam of [ortho, persp]) cam.up.set(0, 0, 1);
  let cam = ortho,
    controls,
    state,
    selected,
    scheduled = false,
    disposed = false;
  const groups = new Map(),
    materials = new Map(),
    faded = new Map();
  function render() {
    if (!scheduled && !disposed) {
      scheduled = true;
      requestAnimationFrame(() => {
        scheduled = false;
        if (!host.clientWidth || disposed || !state) return;
        renderer.render(scene, cam);
        projectTags(([x, y]) => {
          const p = vec([x, y, 1.05]).project(cam);
          return [((p.x + 1) * host.clientWidth) / 2, ((1 - p.y) * host.clientHeight) / 2];
        });
      });
    }
  }
  function camera() {
    return [...cam.position.toArray(), ...controls.target.toArray(), cam.zoom];
  }
  function onChange() {
    render();
    save(camera());
  }
  function size() {
    if (!host.clientWidth) return;
    const w = host.clientWidth,
      h = host.clientHeight,
      a = w / h;
    renderer.setSize(w, h, false);
    persp.aspect = a;
    persp.updateProjectionMatrix();
    Object.assign(ortho, { left: -a, right: a, top: 1, bottom: -1 });
    ortho.updateProjectionMatrix();
    render();
  }
  const observer = new ResizeObserver(size);
  observer.observe(host);
  function focus(items) {
    const bounds = new T.Box3();
    for (const item of items) for (const p of item.bounds) bounds.expandByPoint(vec(p));
    if (items === rows || !state.room) for (const p of layout.floor) bounds.expandByPoint(vec([...p, 0]));
    if (bounds.isEmpty()) return;
    const center = bounds.getCenter(new T.Vector3());
    const dir = vec(
      state.mode === 'top' ? [0, -0.0001, 1] : state.mode === 'perspective' ? [0.48, -1, 0.82] : [0.45, -1, 1.2],
    ).normalize();
    cam.zoom = 1;
    cam.position.copy(center).addScaledVector(dir, 40);
    cam.lookAt(center);
    cam.updateMatrixWorld();
    const view = bounds.clone().applyMatrix4(cam.matrixWorldInverse).getSize(new T.Vector3());
    const visible = Math.max(view.x / persp.aspect, view.y, state.detail ? .15 : 1.35) * (state.id ? 1.58 : 1.11);
    if (cam === ortho) cam.zoom = 2 / visible;
    else cam.position.copy(center).addScaledVector(dir, visible / (2 * Math.tan(Math.PI / 9)) + view.z * 0.24);
    controls.target.copy(center);
    cam.updateProjectionMatrix();
    controls.update();
    onChange();
  }
  function style() {
    if (!state) return;
    const warm = state.light === 'warm';
    light.color.setHex(warm ? 0xffbf83 : 0xfff6e7);
    light.intensity = warm ? 2.8 : 2.2;
    light.position.copy(middle).add(vec(warm ? [14, -16, 13] : [-6, -9, 23]));
    hemi.intensity = warm ? .88 : 2.03;
    fill.intensity = warm ? .45 : 1;
    renderer.shadowMap.needsUpdate = true;
    const id = state.id;
    structure.visible = state.walls && !state.solo;
    structure.scale.z = state.cut ? state.level : layout.height;
    const ghost = !!id && state.objects;
    structure.traverse((o) => {
      if (!o.isMesh) return;
      for (const m of [o.material].flat()) {
        if (m.userData.opacity == null) m.userData.opacity = m.opacity;
        const alpha = ghost ? 0.1 : m.userData.opacity;
        if (alpha !== m.opacity) {
          m.opacity = alpha;
          m.transparent = alpha < 1;
          m.depthWrite = !m.transparent;
          m.needsUpdate = true;
        }
      }
      o.castShadow = !ghost && !o.material.transparent;
    });
    furniture.visible = state.objects;
    shading.visible = state.objects && !state.solo;
    slab.visible = !state.solo;
    slab.material[0].color.set(state.white ? 0xf5f5f5 : 0xe9dfd1);
    box.visible = ring.visible = Boolean(id && state.objects && groups.has(id));
    if (id) {
      const [a, b] = selected[0].bounds.map(vec);
      box.box.set(a, b).expandByScalar(0.035);
      ring.position.copy(a).lerp(b, 0.5);
      ring.position.z = a.z + 0.015;
      ring.scale.setScalar(Math.hypot(b.x - a.x, b.y - a.y) * 0.58 + 0.05);
    }
    for (const [key, g] of groups) {
      g.visible = !state.solo || id === key;
      g.traverse((o) => {
        if (!o.isMesh) return;
        const original = materials.get(o);
        if (!id || id === key) o.material = state.white ? white : original;
        else {
          const base = state.white ? white : original;
          if (!faded.has(base)) {
            const m = base.clone();
            m.transparent = true;
            m.opacity = 0.38;
            m.depthWrite = false;
            faded.set(base, m);
          }
          o.material = faded.get(base);
        }
      });
    }
    render();
  }
  function update(s, items, fit, frame) {
    state = s;
    selected = items;
    size();
    const next = s.mode === 'perspective' ? persp : ortho;
    if (next !== cam || !controls) {
      controls?.dispose();
      cam = next;
      controls = new OrbitControls(cam, canvas);
      controls.maxPolarAngle = Math.PI * 0.495;
      controls.minZoom = 0.01;
      controls.maxZoom = 30;
      controls.minDistance = 0.15;
      controls.maxDistance = 180;
      controls.addEventListener('change', onChange);
    }
    controls.enableRotate = s.mode !== 'top';
    if (frame) {
      cam.position.fromArray(frame);
      controls.target.fromArray(frame, 3);
      cam.zoom = frame[6];
      cam.updateProjectionMatrix();
      controls.update();
    } else if (fit || !controls.target.lengthSq()) focus(items);
    style();
  }
  const ray = new T.Raycaster();
  let down;
  canvas.addEventListener('pointerdown', (e) => {
    down = [e.clientX, e.clientY];
  });
  canvas.addEventListener('pointerup', (e) => {
    if (!state.objects || e.button || !down || Math.hypot(e.clientX - down[0], e.clientY - down[1]) > 4) return;
    const rect = canvas.getBoundingClientRect();
    ray.setFromCamera(
      new T.Vector2(
        ((e.clientX - rect.left) / rect.width) * 2 - 1,
        1 - ((e.clientY - rect.top) / rect.height) * 2,
      ),
      cam,
    );
    const hit = ray.intersectObjects(
      furniture.children.filter((g) => g.visible),
      true,
    )[0];
    if (hit) {
      let root = hit.object;
      while (root.parent !== furniture) root = root.parent;
      pick(root.userData.row);
    }
  });
  const loader = new GLTFLoader();
  const previews = new Map();
  let request = 0;
  function restore(id) {
    request++;
    const parent = groups.get(id);
    if (parent && previews.has(id) && !disposed) {
      if (parent.children[0] !== previews.get(id)) release(parent.children[0]);
      parent.clear().add(previews.get(id));
      delete canvas.dataset.revision;
      style();
    }
  }
  // Keep the original instance, transform chain, camera and controls. Only swap its child.
  async function compare(id, key, source) {
    const token = ++request;
    const parent = groups.get(id);
    if (!parent || disposed) throw Error('三维实例尚未就绪');
    const response = await fetch((source ? 'furniture/model/' : 'media/') + key, { cache: 'no-store' });
    if (!response.ok) throw Error('版本资源已变化');
    const bytes = await response.arrayBuffer();
    if (source) await verifyModel(bytes, key);
    const { scene: child } = await loader.parseAsync(bytes, '');
    const probe = new T.Group();
    probe.matrixAutoUpdate = false;
    if (source) {
      probe.matrix.copy(matrix(source.placement)).multiply(matrix(source.fit))
        .multiply(matrix(source.normalization)).multiply(new T.Matrix4().makeRotationX(Math.PI / 2));
    } else probe.matrix.copy(parent.matrix);
    probe.add(child);
    const bounds = new T.Box3().setFromObject(probe, true);
    const target = (source || parent.userData.row).bounds.flat();
    const valid = [...bounds.min.toArray(), ...bounds.max.toArray()].every((x, i) => Math.abs(x-target[i]) <= .0001);
    if (!valid || disposed || token !== request) {
      release(child);
      if (!valid) throw Error('原位外包不符');
      return false;
    }
    child.traverse((mesh) => {
      if (!mesh.isMesh) return;
      mesh.castShadow = mesh.receiveShadow = true;
      if (!mesh.geometry.attributes.normal) mesh.geometry.computeVertexNormals();
      materials.set(mesh, mesh.material);
    });
    if (!previews.has(id)) previews.set(id, parent.children[0]);
    const previous = parent.children[0];
    parent.clear().add(child);
    if (previous !== previews.get(id)) release(previous);
    canvas.dataset.revision = key;
    style();
    return true;
  }
  function release(child) {
    child.traverse((mesh) => {
      if (!mesh.isMesh) return;
      const m = materials.get(mesh) || mesh.material;
      for (const texture of Object.values(m)) if (texture?.isTexture) texture.dispose();
      faded.get(m)?.dispose();
      faded.delete(m);
      materials.delete(mesh);
      mesh.geometry.dispose();
      m.dispose();
    });
  }
  async function verifyModel(bytes, key) {
    const hash = new Uint8Array(await crypto.subtle.digest('SHA-256', bytes));
    if (Array.from(hash, v => v.toString(16).padStart(2, '0')).join('') !== key) throw Error('展示文件摘要不符');
  }
  async function load(progress, originals = {}, resource) {
    const pending = [...new Set(rows.map((r) => r.model))],
      total = pending.length,
      bad = [];
    let done = 0;
    async function worker() {
      while (pending.length && !disposed) {
        const key = pending.shift();
        try {
          const url = resource ? resource(key) : originals[key] ? 'furniture/model/' + originals[key] : 'media/' + key;
          const response = await fetch(url);
          if (!response.ok) throw Error('资源读取失败');
          const bytes = await response.arrayBuffer();
          if (resource || originals[key]) await verifyModel(bytes, resource ? key : originals[key]);
          const glb = await loader.parseAsync(bytes, '');
          if (disposed) {
            release(glb.scene);
            return;
          }
          glb.scene.traverse((o) => {
            if (o.isMesh) {
              o.castShadow = true;
              o.receiveShadow = true;
              if (!o.geometry.attributes.normal) o.geometry.computeVertexNormals();
              if (!originals[key]) o.material.metalness = Math.min(o.material.metalness, 0.12);
              o.material.side = T.DoubleSide;
            }
          });
          const instances = rows.filter((r) => r.model === key);
          for (const item of instances) {
            const parent = new T.Group();
            parent.matrixAutoUpdate = false;
            parent.matrix.copy(matrix(item.placement));
            if (item.fit) parent.matrix.multiply(matrix(item.fit)).multiply(matrix(item.normalization));
            parent.matrix.multiply(new T.Matrix4().makeRotationX(Math.PI / 2));
            parent.userData = { instance_id: item.id, row: item };
            const child = glb.scene.clone();
            if (originals[key] && instances.length > 1) child.traverse(o => {
              if (o.isMesh) o.material = o.material.clone();
            });
            parent.add(child);
            parent.updateMatrixWorld(true);
            const bounds = new T.Box3().setFromObject(parent, Boolean(originals[key] || item.synthetic));
            const deviation = Math.max(
              ...[...bounds.min.toArray(), ...bounds.max.toArray()].map((x, i) =>
                Math.abs(x - item.bounds.flat()[i]),
              ),
            );
            if (!(deviation <= (item.displayOnly ? Math.min(.01, Math.max(.0001,item.display_error_m+.000001)) : originals[key] ? .0001 : .01))) throw Error(item.id + ' 包围范围偏差 ' + deviation + ' m');
            child.traverse((o) => {
              if (o.isMesh) materials.set(o, o.material);
            });
            groups.set(item.id, parent);
            furniture.add(parent);
          }
          style();
        } catch (e) {
          bad.push(key);
          console.warn(key, e.message);
        }
        progress(++done, total);
      }
    }
    await Promise.all(Array.from({ length: 5 }, worker));
    canvas.dataset.instances = groups.size;
    return bad;
  }
  function zoom(f) {
    if (cam === ortho) {
      cam.zoom = T.MathUtils.clamp(cam.zoom * f, 0.01, 30);
      cam.updateProjectionMatrix();
    } else
      cam.position
        .sub(controls.target)
        .multiplyScalar(1 / f)
        .add(controls.target);
    controls.update();
    onChange();
  }
  function pose(id, placement, tint) {
    const parent = groups.get(id), item = parent.userData.row;
    parent.matrix.copy(matrix(placement)).multiply(matrix(item.fit)).multiply(matrix(item.normalization))
      .multiply(new T.Matrix4().makeRotationX(Math.PI / 2));
    parent.updateMatrixWorld(true);
    parent.traverse((mesh) => {
      if (!mesh.isMesh) return;
      const mat = materials.get(mesh);
      mat.userData.base ??= mat.color.clone();
      if (mat.map) mat.color.set(tint);
      else mat.color.copy(mat.userData.base).multiply(new T.Color(tint));
      faded.get(mat)?.color.copy(mat.color);
    });
    const bounds = new T.Box3().setFromObject(parent);
    item.bounds = [bounds.min.toArray(), bounds.max.toArray()];
    const shade = shading.getObjectByName(id);
    if (shade) {
      const center = bounds.getCenter(new T.Vector3());
      shade.position.set(center.x, center.y, -.003);
    }
    style();
  }
  function dragGround(begin) {
    const plane = new T.Plane(new T.Vector3(0,0,1), 0);
    const point = (e) => {
      const r = canvas.getBoundingClientRect();
      ray.setFromCamera(new T.Vector2(2*(e.clientX-r.left)/r.width-1, 1-2*(e.clientY-r.top)/r.height), cam);
      return ray.ray.intersectPlane(plane, new T.Vector3());
    };
    let drag;
    canvas.addEventListener('pointerdown', (e) => {
      if (!e.shiftKey || e.button || drag) return;
      const origin = point(e), move = begin();
      if (!origin || !move) return;
      e.stopImmediatePropagation();
      down = null;
      canvas.setPointerCapture(e.pointerId);
      drag = { origin, move, id: e.pointerId };
    }, true);
    canvas.addEventListener('pointermove', (e) => {
      if (drag?.id !== e.pointerId) return;
      const p = point(e);
      if (p) drag.move(p.x-drag.origin.x, p.y-drag.origin.y);
    });
    canvas.addEventListener('lostpointercapture', () => { drag = null; });
  }
  function setProfile(index, points) {
    const mesh = structure.children[index];
    if (!layout.walls[index].study) throw Error('墙段未参与试改');
    mesh.geometry.dispose();
    mesh.geometry = solid(points, 1, mesh.material).geometry;
    renderer.shadowMap.needsUpdate = true;
    render();
  }
  // A passive viewport mirrors the live camera without a second controls event loop.
  function follow(frame) {
    cam.position.fromArray(frame);
    controls.target.fromArray(frame, 3);
    cam.zoom = frame[6];
    cam.lookAt(controls.target);
    cam.updateProjectionMatrix();
    render();
  }
  function dispose() {
    if (disposed) return;
    disposed = true;
    window.removeEventListener('pagehide', leave);
    observer.disconnect();
    controls?.dispose();
    const resources = new Set([...materials.values(), ...faded.values(), white]);
    scene.traverse((o) => {
      if (o.geometry) resources.add(o.geometry);
      if (o.material) for (const m of [o.material].flat()) resources.add(m);
    });
    for (const v of resources) {
      for (const a of Object.values(v)) if (a?.isTexture) a.dispose();
      v.dispose();
    }
    for (const child of previews.values()) child.traverse((o) => o.geometry?.dispose());
    renderer.dispose();
  }
  canvas.addEventListener('webglcontextlost', () => {
    dispose();
    failed();
  });
  function leave(e) {
    if (!e.persisted) dispose();
  }
  window.addEventListener('pagehide', leave);
  return { update, load, zoom, compare, restore, pose, dragGround, setProfile, follow, camera, dispose };
}
