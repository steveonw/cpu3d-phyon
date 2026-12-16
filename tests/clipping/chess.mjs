// Fresh fast reference frames for the close-up Chess camera path.
import {readFileSync} from 'node:fs';
import {resolve, join} from 'node:path';
import {pathToFileURL} from 'node:url';
const api = await import(pathToFileURL(join(resolve(process.argv[2]), 'src/index.js')));
const {width, height, chess, cameras} = JSON.parse(readFileSync(0, 'utf8'));
const doc = new api.SceneDocument(chess);
const scene = api.buildRenderScene(doc.data, s => doc.geometry(s), {time: 0});
const r = new api.Renderer({width, height});
r.quality = 'fast';
for (const camera of cameras) {
  r.render(scene, api.cameraFromState(camera));
  process.stdout.write(Buffer.from(r.pixels));
  process.stdout.write(Buffer.from(new Uint8Array(r.depth.buffer)));
}
