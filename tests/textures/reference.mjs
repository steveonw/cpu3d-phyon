// Read the pinned high-quality geometry buffer before light, tone, fog and TAA.
import {readFileSync, writeFileSync} from 'node:fs';
import {join, resolve} from 'node:path';
import {pathToFileURL} from 'node:url';
const root = resolve(process.argv[2]), out = resolve(process.argv[3]);
const api = await import(pathToFileURL(join(root, 'src/index.js')));
const {loadTextures, setTextureLoader} = await import(pathToFileURL(join(root, 'src/textures.js')));
const {decodePNG} = await import(pathToFileURL(join(root, 'server/png.js')));
const {inputs, captures, width, height, images} = JSON.parse(readFileSync(0,'utf8'));
setTextureLoader(async src => decodePNG(Buffer.from(images[src], 'base64')));
if ((await loadTextures(Object.keys(images))).some(x => !x)) throw Error('Texture missing');
const renderer = new api.Renderer({width, height});
renderer.quality = 'high';
renderer.shadows = false;
for (const [name, input] of Object.entries(inputs)) {
  const doc = new api.SceneDocument(input);
  const scene = api.buildRenderScene(doc.data, s => doc.geometry(s), {time: 0});
  for (const [key, camera] of Object.entries(captures[name])) {
    const view = api.cameraFromState({...doc.data.camera, ...camera});
    // cameraFromState supplies the orbit only. Preserve an explicit lens.
    view.fov = camera.fov ?? input.camera.fov ?? view.fov;
    view.near = camera.near ?? input.camera.near ?? view.near;
    view.far = camera.far ?? input.camera.far ?? view.far;
    const frame = renderer._begin(scene, view, {});
    const core = renderer._core;
    core.begin(frame, null);
    for (const d of frame.draws) core.vertices(d, 0, d.n);
    core.clear();
    for (const d of frame.draws) core.triangles(d);
    writeFileSync(join(out, key+'.rgba'), renderer.pixels);
    writeFileSync(join(out, key+'.depth'), renderer.depth);
  }
}
