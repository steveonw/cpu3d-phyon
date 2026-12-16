// Independent fixed-camera controls. Run via check_desk.py against the pinned checkout.
import {readFileSync, writeFileSync} from 'node:fs';
import {join, resolve} from 'node:path';
import {pathToFileURL} from 'node:url';

const root = resolve(process.argv[2]), out = resolve(process.argv[3]);
const api = await import(pathToFileURL(join(root, 'src/index.js')));
const {camera, times, lens} = JSON.parse(readFileSync(0, 'utf8'));
const input = JSON.parse(readFileSync(join(root, 'examples/desk.json')));
const doc = new api.SceneDocument(input);
const scene = api.buildRenderScene(doc.data, shape => doc.geometry(shape));
const r = new api.Renderer({width: 960, height: 540});
r.quality = 'fast';
function save(name, view, source = scene) {
  r.render(source, api.cameraFromState(view));
  writeFileSync(join(out, name + '.rgba'), r.pixels);
  writeFileSync(join(out, name + '.depth'), r.depth);
}
for (const [i, time] of times.entries()) {
  api.updateAnimation(scene, time);
  save('tick' + i, camera);
}
api.updateAnimation(scene, 0);
for (const mesh of scene.meshes) mesh.pattern = null;
save('plain', doc.data.camera);
// The front glass occludes two internal parts throughout the ordinary views.
for (const id of ['obj_17', 'obj_19']) {
  const isolated = new api.SceneDocument({...input, objects: input.objects.filter(o => o.id === id)});
  save(id, lens, api.buildRenderScene(isolated.data, shape => isolated.geometry(shape)));
}
