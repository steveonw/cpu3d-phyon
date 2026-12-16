// Check the whole owner mask, with background determined by zero depth.
import {readFileSync} from 'node:fs';
import {resolve, join} from 'node:path';
import {pathToFileURL} from 'node:url';
const root = resolve(process.argv[2]);
const api = await import(pathToFileURL(join(root, 'src/index.js')));
const base = JSON.parse(readFileSync(join(root, 'examples/chess.json'), 'utf8'));
const cases = JSON.parse(readFileSync(0, 'utf8'));
const out = [];
for (const {camera,objects,environment} of cases) {
  const doc = new api.SceneDocument({...base, objects, camera, environment});
  const scene = api.buildRenderScene(doc.data, s => doc.geometry(s), {time: 0});
  const record = {normalized:doc.data.camera.pitch};
  for (const q of ['fast','high']) {
    const r = new api.Renderer({width:64, height:64});
    r.quality = q;
    r.shadows = false;
    r.render(scene, api.cameraFromState(doc.data.camera));
    record[q] = {
      depth:Array.from(r.depth),
      sky:objects.some(o=>o.visible) ? null : Array.from(r.pixels),
      owner:Array.from(r.depth,(v,i)=> v===0 ? -1 : r.pixels[i*4]>r.pixels[i*4+1]? 0:1)
    };
  }
  out.push(record);
}
console.log(JSON.stringify(out));
