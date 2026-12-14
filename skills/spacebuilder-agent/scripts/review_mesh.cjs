// Local preparation only. No installer or remote resources are invoked.
// node review_mesh.cjs <source.glb> <sha256> <new-target.glb> <dependency-directory>
const fs = require('node:fs'),
  crypto = require('node:crypto'),
  path = require('node:path');
const [name, dig, target, tools] = process.argv.slice(2);
if (!tools || !target.endsWith('.glb') || !name.endsWith('.glb'))
  throw Error('Expected GLB, SHA, new GLB and tool directory');
const tool = require('node:module').createRequire(path.resolve(tools, 'package.json'));
const sharp = tool('sharp');
const { MeshoptSimplifier: S } = tool('meshoptimizer'),
  { NodeIO, getBounds } = tool('@gltf-transform/core');
function compactPrimitive(p) {
  const idx = p.getIndices().getArray(),
    [map, len] = S.compactMesh(idx);
  for (let a of p.listAttributes()) {
    const v = a.getArray(),
      n = a.getElementSize(),
      d = new v.constructor(len * n);
    for (let i = 0; i < map.length; i++)
      if (map[i] < len) for (let j = 0; j < n; j++) d[map[i] * n + j] = v[i * n + j];
    a.setArray(d);
  }
  if (len < 65535) p.getIndices().setArray(new Uint16Array(idx));
}
const io = new NodeIO();
const hash = (x) => crypto.createHash('sha256').update(x).digest('hex');
async function reduce() {
  const src = fs.readFileSync(name);
  if (hash(src) !== dig) throw Error('stale');
  const header = JSON.parse(src.subarray(20, 20 + src.readUInt32LE(12)).toString());
  if (
    header.extensionsUsed?.length ||
    header.animations?.length ||
    header.skins?.length ||
    [...header.buffers, ...(header.images || [])].some((r) => 'uri' in r)
  )
    throw Error('Expected embedded static GLB');
  const doc = await io.readBinary(src),
    root = doc.getRoot(),
    sc = root.listScenes()[0];
  const before = getBounds(sc);
  let count = 0,
    orig = 0,
    err = 0;
  for (const m of root.listMeshes()) {
    m.setExtras({});
    for (const p of m.listPrimitives()) {
      if (!p.getIndices() || p.getMode() !== 4 || p.listTargets().length)
        throw Error('Only indexed static triangles');
      const v = p.getAttribute('POSITION').getArray(),
        ind = p.getIndices(),
        t = ind.getArray();
      orig += t.length / 3;
      if (t.length > 36000) {
        const lock = new Uint8Array(v.length / 3);
        for (let j = 0; j < 3; j++) {
          let l = j,
            h = j;
          for (let k = j; k < v.length; k += 3) {
            if (v[k] < v[l]) l = k;
            if (v[k] > v[h]) h = k;
          }
          lock[Math.floor(l / 3)] = lock[Math.floor(h / 3)] = 1;
        }
        const uv = p.getAttribute('TEXCOORD_0')?.getArray();
        const [idx, e] = S.simplifyWithAttributes(
          new Uint32Array(t),
          v,
          3,
          uv || v,
          uv ? 2 : 3,
          uv ? [0.018, 0.018] : [0, 0, 0],
          lock,
          30000,
          0.02,
          ['Prune'],
        );
        ind.setArray(idx);
        compactPrimitive(p);
        err = Math.max(e, err);
      }
      count += ind.getCount() / 3;
    }
  }
  for (const tex of root.listTextures()) {
    const image = sharp(tex.getImage()),
      alpha = (await image.metadata()).hasAlpha;
    const resized = image.resize({ width: 256, height: 256, fit: 'inside' });
    tex
      .setImage(await (alpha ? resized.png() : resized.jpeg({ quality: 84 })).toBuffer())
      .setMimeType(alpha ? 'image/png' : 'image/jpeg');
  }
  const data = await io.writeBinary(doc);
  const reread = await io.readBinary(data),
    after = getBounds(reread.getRoot().listScenes()[0]);
  const dev = Math.max(...['min', 'max'].flatMap((k) => before[k].map((x, i) => Math.abs(x - after[k][i]))));
  if (!Number.isFinite(dev) || !count || err > 0.021) throw Error('Invalid reduction');
  const result = { dig, sha: hash(data), bytes: data.length, orig, count, err, dev, before, after };
  if (fs.existsSync(target + '.json')) throw Error('Existing derivation record');
  fs.writeFileSync(target, data, { flag: 'wx' });
  fs.writeFileSync(target + '.json', JSON.stringify(result), { flag: 'wx' });
  console.log(JSON.stringify(result));
}
S.ready.then(reduce).catch((e) => {
  console.error(e.message);
  process.exitCode = 1;
});
