// Regenerate reference.json from alparn/cpu3d 122de8a through its scene loader,
// so upstream's defaults apply. Usage:
//   python tests/defaults/export_cases.py | node tests/defaults/reference.mjs /path/to/cpu3d > tests/defaults/reference.json
import { readFileSync } from 'node:fs';
import { createHash } from 'node:crypto';
import { join, resolve } from 'node:path';
import { pathToFileURL } from 'node:url';
const api = await import(pathToFileURL(join(resolve(process.argv[2]), 'src', 'index.js')));
const { size: [W, H], cases, cameras } = JSON.parse(readFileSync(0, 'utf8'));
const sha = (bytes) => createHash('sha256').update(bytes).digest('hex');
const out = { upstream: '122de8a', size: [W, H], cases: {} };
for (const [name, scene] of Object.entries(cases)) {
  const doc = new api.SceneDocument(scene);
  const drawn = api.buildRenderScene(doc.data, (s) => doc.geometry(s), { time: 0 });
  const r = new api.Renderer({ width: W, height: H }); r.quality = 'fast';
  const views = cameras.map((c) => {
    r.render(drawn, api.cameraFromState(c ?? doc.data.camera));
    const rgb = Buffer.alloc(W * H * 3);
    for (let i = 0; i < W * H; i++) for (let k = 0; k < 3; k++) rgb[3 * i + k] = r.pixels[4 * i + k];
    return { rgb: sha(rgb), depth: sha(Buffer.from(r.depth.buffer, r.depth.byteOffset, r.depth.byteLength)) };
  });
  out.cases[name] = { camera: doc.data.camera, environment: doc.data.environment, views };
}
console.log(JSON.stringify(out, null, 1));
