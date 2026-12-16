// Test-only readout of alparn/cpu3d at 122de8a. No changes to the checkout.
import {mkdirSync, readFileSync, writeFileSync} from 'node:fs';
import {join, resolve} from 'node:path';
import {pathToFileURL} from 'node:url';

const root = resolve(process.argv[2]), out = resolve(process.argv[3]);
const api = await import(pathToFileURL(join(root, 'src/index.js')));
const doc = new api.SceneDocument(JSON.parse(readFileSync(join(root, 'examples/castle.json'))));
const scene = api.buildRenderScene(doc.data, s => doc.geometry(s), {time: 0});
const camera = doc.data.camera, size = {width: 960, height: 540};
mkdirSync(out, {recursive: true});

// A per-instance wrapper retains the same vertex and index buffers. Draw
// numbers can change under culling and different objects can share a recipe.
const taggedScene = api.buildRenderScene(doc.data, s => Object.create(doc.geometry(s)), {time: 0});
const offsets = new Map();
let faces = 0;
const meshes = taggedScene.meshes.map(m => {
  const g = m.geometry;
  offsets.set(g, faces);
  faces += g.indices.length / 3;
  return {id: m.objectId, positions: [...g.positions], indices: [...g.indices], matrix: [...m.matrix]};
});
writeFileSync(join(out, 'meshes.json'), JSON.stringify(meshes));
const normal = new api.Renderer(size), tagged = new api.Renderer(size);
normal.quality = tagged.quality = 'fast';

// Paint a constant source-face number after clipping, before the stock depth
// test. All fragments of a split triangle receive the same number.
const core = tagged._core, triangle = core.triangle, raster = core._raster;
let source;
core.triangle = function(t) {
  const start = offsets.get(this._d.geo);
  if (start === undefined) throw Error('Unrecognized draw');
  source = start + t / 3;
  return triangle.call(this, t);
};
core._raster = function(...args) {
  for (let i = 3; i < 18; i += 6) {
    args[i] = source & 255;
    args[i + 1] = source >> 8;
    args[i + 2] = 0;
  }
  return raster.apply(this, args);
};

const flags = taggedScene.meshes.filter(m => m.doubleSided);
if (flags.length !== 4) throw Error('Unexpected two-sided mesh count');
const decode = r => Int32Array.from(r.depth, (z, i) => z === 0 ? -1 :
  r.pixels[4*i] + 256*r.pixels[4*i+1]);

for (const {name, yaw, distance} of JSON.parse(readFileSync(0, 'utf8'))) {
  const cam = api.cameraFromState({...camera, yaw, distance});
  normal.render(scene, cam);
  tagged.render(taggedScene, cam);
  if (!Buffer.from(normal.depth.buffer).equals(Buffer.from(tagged.depth.buffer)))
    throw Error('Face tagging changed depth');
  writeFileSync(join(out, name + '.depth'), normal.depth);
  writeFileSync(join(out, name + '.faces'), decode(tagged));
  // Control for the upcoming two-sided pass. Keep the original draw intact.
  for (const flag of flags) flag.doubleSided = false;
  tagged.render(taggedScene, cam);
  writeFileSync(join(out, name + '.culled'), decode(tagged));
  for (const flag of flags) flag.doubleSided = true;
  if (name === 'saved') writeFileSync(join(out, name + '.rgba'), normal.pixels);
}
