import {pathToFileURL} from 'node:url';
import {join, resolve} from 'node:path';
import {readFileSync} from 'node:fs';

const root = resolve(process.argv[2]);
const api = await import(pathToFileURL(join(root, 'src/index.js')));
const data = JSON.parse(readFileSync(join(root, 'examples/castle.json')));
const doc = new api.SceneDocument(data);
const scene = api.buildRenderScene(doc.data, shape => doc.geometry(shape), {time: 0});
const objects = doc.data.objects.map((o, i) => {
  const g = doc.geometry(o.shape), m = scene.meshes[i].matrix;
  return {id: o.id, v: Array.from(g.positions), f: Array.from(g.indices), model: Array.from(m)};
});
console.log(JSON.stringify(objects));
