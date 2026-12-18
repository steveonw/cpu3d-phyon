// node reference.mjs CPU3D scene.json out time : upstream fast render through SceneDocument at a given time
import { readFileSync, writeFileSync } from 'node:fs';
import { join } from 'node:path';
import { pathToFileURL } from 'node:url';
const [, , repo, file, out, time] = process.argv;
const { SceneDocument, Renderer, buildRenderScene, cameraFromState } = await import(pathToFileURL(join(repo, 'src', 'index.js')));
try {
  const doc = new SceneDocument(JSON.parse(readFileSync(file, 'utf8')));
  const scene = buildRenderScene(doc.data, s => doc.geometry(s), { time: Number(time) });
  const r = new Renderer({ width: 160, height: 100 }); r.quality = 'fast';
  r.render(scene, cameraFromState(doc.data.camera));
  writeFileSync(out + '.rgba', r.pixels); writeFileSync(out + '.depth', r.depth);
  console.log('ok');
} catch (e) { console.log('error: ' + e.message); }
