// Time only JavaScript fast animation + rendering. RenderPool failures invalidate the run.
import {readFileSync, writeFileSync} from 'node:fs';
import {join, resolve} from 'node:path';
import {pathToFileURL} from 'node:url';
import {createHash} from 'node:crypto';
import {cpus} from 'node:os';

const [repo, example, limit, output] = process.argv.slice(2);
const workers = Number(limit);
if (!['chess', 'castle'].includes(example) || ![1, 8].includes(workers))
  throw Error('Use a reference checkout, chess or castle, 1 or 8 workers and a fresh output file');
const root = resolve(repo);
const api = await import(pathToFileURL(join(root, 'src/index.js')));
const json = readFileSync(join(root, 'examples', example+'.json'));
const doc = new api.SceneDocument(JSON.parse(json));
const scene = api.buildRenderScene(doc.data, s => doc.geometry(s), {time:0});
const camera = api.cameraFromState(doc.data.camera), duration = doc.data.animation.duration;
const pool = workers === 1 ? null : await api.RenderPool.create({threads: workers});
if (workers === 8 && !pool) throw Error('Missing RenderPool');
const r = new api.Renderer({width:960, height:540}).setPool(pool);
r.quality = 'fast';
const trials = [], hashes = [];
try {
  for (let trial=0; trial<3; trial++) {
    const samples = [], hash = createHash('sha256');
    for (let lap=-1; lap<3; lap++) for (let i=0; i<120; i++) {
      const t = duration * i / 120;
      const start = performance.now();
      api.updateAnimation(scene, t);
      if (pool) await r.renderAsync(scene, camera);
      else r.render(scene, camera);
      const stop = performance.now();
      if (pool && r.pool !== pool) throw Error('Worker pool failed');
      if (lap >= 0) samples.push(Math.round((stop-start)*1e6));
      if (lap === -1) hash.update(r.pixels).update(r.depth);
    }
    trials.push(samples);
    hashes.push(hash.digest('hex'));
  }
} finally {
  pool?.terminate();
}
if (new Set(hashes).size !== 1) throw Error('Inconsistent reference draws');
const result = {example, workers, duration, size:[960,540], node:process.version, cpu:cpus()[0].model,
  document_sha256:createHash('sha256').update(json).digest('hex'),
  warmup_rgba_depth_sha256:hashes[0], trials_ns:trials};
writeFileSync(output, JSON.stringify(result)+'\n', {flag:'wx'});
console.log(example, workers, 'reference checked', hashes[0]);
