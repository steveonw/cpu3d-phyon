// Run via depth.py. Read the proposed box scenes on stdin.
import { readFileSync } from 'node:fs';
import { resolve, join } from 'node:path';
import { pathToFileURL } from 'node:url';

const root = resolve(process.argv[2]);
const api = await import(pathToFileURL(join(root, 'src/index.js')));
const base = JSON.parse(readFileSync(join(root, 'examples/chess.json'), 'utf8'));
const cases = JSON.parse(readFileSync(0, 'utf8'));
const results = [];
for (const {objects, camera} of cases) {
  const data = new api.SceneDocument({...base, objects, camera});
  const scene = api.buildRenderScene(data.data, s => data.geometry(s), {time: 0});
  const record = {};
  for (const quality of ['fast', 'high']) {
    const r = new api.Renderer({width: 64, height: 64});
    r.quality = quality;
    r.shadows = false;
    r.render(scene, api.cameraFromState(camera));
    const i = 32*64 + 32;
    const rgb = Array.from(r.pixels.slice(4*i, 4*i + 3));
    record[quality] = {rgb, depth: r.depth[i], winner: rgb[0] > rgb[1] ? 'red' : 'green'};
  }
  results.push(record);
}
console.log(JSON.stringify(results));
