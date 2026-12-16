// Node bridge for the colored, indexed Kai meshes. Run via run_kai.py.
import {readFileSync, writeFileSync} from 'node:fs';
import {join} from 'node:path';
import {pathToFileURL} from 'node:url';

const [root, n] = process.argv.slice(2), count = Number(n);
const {Geometry, Renderer, Mesh, RenderPool, cameraFromState} =
  await import(pathToFileURL(join(root, 'src/index.js')));
function read(name, T) {
  const data = readFileSync(name);
  return new T(data.buffer, data.byteOffset, data.byteLength / T.BYTES_PER_ELEMENT);
}
const geo = new Geometry(read('positions', Float32Array), read('indices', Uint32Array),
                         {colors: read('colors', Float32Array)});
const config = JSON.parse(readFileSync('config.json', 'utf8'));
const rgb = code => [1, 3, 5].map(i => parseInt(code.slice(i, i+2), 16)/255);
const env = config.environment;
const scene = {
  meshes: [new Mesh(geo, {...config.objects[0].material, color: [1,1,1]})],
  background: {top: rgb(env.background.top), bottom: rgb(env.background.bottom)},
  light: {...env.light, color: rgb(env.light.color), sky: [.30,.33,.4], ground: [.12,.10,.09]}
};
const pool = count === 1 ? null : await RenderPool.create({threads: count});
if (count === 8 && !pool) throw Error('Missing worker pool');
const renderer = new Renderer({width: 960, height: 540}).setPool(pool);
renderer.quality = 'fast';
renderer.shading = 'gouraud';
renderer.fog = false;
const times = [];
try {
  for (let trial=-1; trial<3; ++trial) {
    const lap = [];
    for (let i=0; i<36; ++i) {
      const t = performance.now();
      const camera = cameraFromState({...config.camera, yaw: i*10});
      if (pool) await renderer.renderAsync(scene, camera);
      else renderer.render(scene, camera);
      lap.push(Math.round((performance.now()-t)*1e6));
      if (pool && renderer.pool !== pool) throw Error('Worker pool failed');
      if (trial < 0) {
        writeFileSync(i+'.rgba', renderer.pixels);
        writeFileSync(i+'.depth', renderer.depth);
      }
    }
    if (trial >= 0) times.push(lap);
  }
} finally {
  pool?.terminate();
}
writeFileSync('js.json', JSON.stringify({node: process.version, times}));
