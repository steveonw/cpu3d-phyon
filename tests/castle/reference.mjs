// Test-only readout of alparn/cpu3d at 122de8a. No changes to the checkout.
import {mkdirSync, readFileSync, writeFileSync} from 'node:fs';
import {join, resolve} from 'node:path';
import {pathToFileURL} from 'node:url';

const root = resolve(process.argv[2]), out = resolve(process.argv[3]);
const api = await import(pathToFileURL(join(root, 'src/index.js')));
const request = JSON.parse(readFileSync(0, 'utf8'));
const example = ['chess', 'station', 'city', 'phone', 'desk', 'fair', 'showcase', 'watch', 'garage', 'neon', 'engine', 'garden', 'lighthouse', 'plush', 'seagrass'].includes(request.example) ? request.example : 'castle';
const wind = example === 'seagrass' ? await import(pathToFileURL(join(root, 'src/wind.js'))) : null;
const {windFrame} = await import('../seagrass/wind.mjs');
const doc = new api.SceneDocument(JSON.parse(readFileSync(join(root, 'examples', example + '.json'))));
if (example === 'neon') {
  const {decodePNG} = await import(pathToFileURL(join(root, 'server/png.js')));
  const {setTextureLoader, loadTextures} = await import(pathToFileURL(join(root, 'src/textures.js')));
  setTextureLoader(async src => decodePNG(readFileSync(join(root, src))));
  const sources = [...new Set(doc.data.objects.map(o => o.material.texture).filter(Boolean))];
  const textures = await loadTextures(sources);
  if (textures.some(t => !t)) throw Error('Neon texture failed to load');
  mkdirSync(out, {recursive: true});
  writeFileSync(join(out, 'means.json'), JSON.stringify(Object.fromEntries(sources.map((s, i) => [s, textures[i].avg]))));
}
const scene = api.buildRenderScene(doc.data, s => doc.geometry(s), {time: 0});
const camera = doc.data.camera, size = {width: 960, height: 540};
mkdirSync(out, {recursive: true});

// Fast mode uses the mean of each loaded PNG. Decode the pinned screen
// with upstream's server code before drawing either the normal or tagged pass.
if (example === 'phone') {
  const {decodePNG} = await import(pathToFileURL(join(root, 'server/png.js')));
  const {setTextureLoader, loadTexture} = await import(pathToFileURL(join(root, 'src/textures.js')));
  const src = 'examples/textures/screen.png';
  setTextureLoader(async () => decodePNG(readFileSync(join(root, src))));
  const texture = await loadTexture(src);
  if (!texture) throw Error('Phone texture failed to load');
  writeFileSync(join(out, 'screen.json'), JSON.stringify(texture.avg));
  const plain = api.buildRenderScene(doc.data, s => doc.geometry(s), {time: 0});
  for (const mesh of plain.meshes) mesh.texture = null;
  const control = new api.Renderer(size);
  control.quality = 'fast';
  control.render(plain, api.cameraFromState(camera));
  writeFileSync(join(out, 'untextured.rgba'), control.pixels);
  writeFileSync(join(out, 'untextured.depth'), control.depth);
}

// A per-instance wrapper retains the same vertex and index buffers. Draw
// numbers can change under culling and different objects can share a recipe.
const taggedScene = api.buildRenderScene(doc.data, s => Object.create(doc.geometry(s)), {time: 0});
const offsets = new Map();
let faces = 0;
// The optional ground still participates in depth and lighting. Give it the
// background picking ID, without shifting the authored source-face numbers.
const meshes = taggedScene.meshes.filter(m => {
  if (m.objectId != null) return true;
  offsets.set(m.geometry, -1);
  return false;
}).map(m => {
  const g = m.geometry;
  offsets.set(g, faces);
  faces += g.indices.length / 3;
  return {id: m.objectId, normals: request.motion ? [...g.normals] : undefined, positions: [...g.positions], indices: [...g.indices], matrix: [...m.matrix]};
});
writeFileSync(join(out, 'meshes.json'), JSON.stringify(meshes));
const normal = new api.Renderer(size), tagged = new api.Renderer(size);
normal.quality = tagged.quality = 'fast';

// For Phone controls only, read the actual high-mode texture samples
// after geometry and before lighting, shadows, or temporal processing.
const albedo = request.albedo?.length ? new api.Renderer(size) : null;
if (albedo) {
  albedo.quality = 'high';
  albedo.shadows = false;
}

// Paint a constant source-face number after clipping, before the stock depth
// test. All fragments of a split triangle receive the same number.
const core = tagged._core, triangle = core.triangle, raster = core._raster;
let source;
core.triangle = function(t) {
  const start = offsets.get(this._d.geo);
  if (start === undefined) throw Error('Unrecognized draw');
  source = start < 0 ? 0xffffff : start + t / 3;
  return triangle.call(this, t);
};
core._raster = function(...args) {
  for (let i = 3; i < 18; i += 6) {
    args[i] = source & 255;
    args[i + 1] = (source >> 8) & 255;
    args[i + 2] = source >> 16;
  }
  return raster.apply(this, args);
};

const flags = taggedScene.meshes.filter(m => m.doubleSided);
if (example === 'castle' && flags.length !== 4) throw Error('Unexpected two-sided mesh count');
const decode = r => Int32Array.from(r.depth, (z, i) => {
  const id = r.pixels[4*i] + 256*r.pixels[4*i+1] + 65536*r.pixels[4*i+2];
  return z === 0 || id === 0xffffff ? -1 : id;
});

for (const {name, yaw, distance, time, fixed, pitch = camera.pitch, target = camera.target} of request.views) {
  if (time !== undefined) {
    api.updateAnimation(scene, time);
    api.updateAnimation(taggedScene, time);
    const tracked = request.motion ? taggedScene.meshes : flags;
    const matrices = Object.fromEntries(tracked.map(m => [m.objectId, [...m.matrix]]));
    writeFileSync(join(out, name + '.json'), JSON.stringify(matrices));
  }
  const state = request.path && time !== undefined && !fixed ? api.cameraAt(doc.data, time) :
    {...camera, yaw, distance, pitch, target};
  if (request.path) writeFileSync(join(out, name + '.camera'), JSON.stringify(state));
  const cam = api.cameraFromState(state);
  if (wind && (time !== undefined || name === 'yaw0')) {
    writeFileSync(join(out, name + '.wind'), new Uint8Array(windFrame(wind, scene).buffer));
  }
  normal.render(scene, cam);
  tagged.render(taggedScene, cam);
  if (!Buffer.from(normal.depth.buffer).equals(Buffer.from(tagged.depth.buffer)))
    throw Error('Face tagging changed depth');
  writeFileSync(join(out, name + '.depth'), normal.depth);
  writeFileSync(join(out, name + '.faces'), decode(tagged));
  writeFileSync(join(out, name + '.rgba'), normal.pixels);
  if (request.albedo?.includes(name)) {
    const ctx = albedo._begin(scene, cam, {});
    const core = albedo._core;
    core.begin(ctx, null);
    for (const d of ctx.draws) core.vertices(d, 0, d.n);
    core.clear();
    for (const d of ctx.draws) core.triangles(d);
    if (!Buffer.from(normal.depth.buffer).equals(Buffer.from(albedo.depth.buffer)))
      throw Error('High geometry pass changed depth');
    writeFileSync(join(out, name + '.albedo'), albedo.pixels);
  }
  if (request.motion) continue;
  // Change only the fog switch. Keep the geometry, lighting and camera intact.
  normal.fog = false;
  normal.render(scene, cam);
  if (!Buffer.from(normal.depth.buffer).equals(Buffer.from(tagged.depth.buffer)))
    throw Error('Fog changed depth');
  writeFileSync(join(out, name + '.clear'), normal.pixels);
  normal.fog = true;
  if (time !== undefined) continue;
  // One-sided control for the five historical flag pixels.
  for (const flag of flags) flag.doubleSided = false;
  tagged.render(taggedScene, cam);
  writeFileSync(join(out, name + '.culled'), decode(tagged));
  for (const flag of flags) flag.doubleSided = true;
}

if (request.motion) process.exit(0);

// An open triangle exposes a missing back face even if a closed flag would
// hide the mistake. The 64-square light map uses +Y up and 16 texels/unit.
const {buildShadowMap} = await import(pathToFileURL(join(root, 'src/lighting.js')));
const probe = new api.Renderer({width: 96, height: 96});
probe.quality = 'fast';
probe.fog = false;
for (const reversed of [0, 1]) {
  const g = new api.Geometry([-1, -.5, -1, 1, -.5, -1, 0, 1, -1],
                             reversed ? [0, 2, 1] : [0, 1, 2]);
  const mesh = new api.Mesh(g, {color: [1, .8, .2], doubleSided: true});
  mesh.updateMatrix();
  const shadow = buildShadowMap([mesh], [0, 0, 1], [0, 0, 0], 2, 64);
  writeFileSync(join(out, 'shadow-' + reversed), shadow.depth);
  for (const flat of [0, 1]) for (const yaw of [0, 180]) {
    mesh.flat = Boolean(flat);
    const cam = api.cameraFromState({target: [0, 0, -1], distance: 3, pitch: 0, yaw});
    probe.render({...scene, meshes: [mesh]}, cam);
    const name = join(out, 'triangle-' + [reversed, flat, yaw].join('-'));
    writeFileSync(name + '.rgba', probe.pixels);
    writeFileSync(name + '.depth', probe.depth);
  }
}

// Fog cases use the same sky and light as Castle. The smooth path stores
// float32 colors before clipping, while flat triangles keep a centroid color.
probe.fog = true;
for (const test of request.probes) {
  const g = new api.Geometry(test.positions.flat(), [0, 1, 2]);
  const m = new api.Mesh(g, {color: [1, .8, .2], doubleSided: true});
  m.flat = test.flat;
  const cam = api.cameraFromState({target: [0, 0, 0], distance: test.distance, pitch: 0, yaw: 0});
  const fog = {...scene.fog, near: test.near, far: test.far};
  probe.render({...scene, meshes: [m], fog}, cam);
  writeFileSync(join(out, 'fog-' + test.name + '.rgba'), probe.pixels);
  writeFileSync(join(out, 'fog-' + test.name + '.depth'), probe.depth);
}
