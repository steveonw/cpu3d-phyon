// Optional comparison against alparn/cpu3d checkout 122de8a (Node 18.17+).
// Usage: node reference.mjs /path/to/cpu3d [output-directory]
import { readFileSync, writeFileSync, mkdirSync } from 'node:fs';
import { resolve, join } from 'node:path';
import { pathToFileURL } from 'node:url';
if (!process.argv[2]) throw new Error("Supply the path to an alparn/cpu3d checkout");
const repo = resolve(process.argv[2]), out = process.argv[3];
if (out) mkdirSync(out, { recursive: true });
const { SceneDocument, Renderer, buildRenderScene, cameraFromState, RenderPool } =
    await import(pathToFileURL(join(repo,'src','index.js')));
const doc = new SceneDocument(JSON.parse(readFileSync(new URL('chess.json', import.meta.url),'utf8')));
const scene = buildRenderScene(doc.data, s => doc.geometry(s), {time:0});
const width=768, height=512, count=36;
const camera = (i) => cameraFromState({...doc.data.camera, yaw:doc.data.camera.yaw+i*10});
const cameras = Array.from({length:count},(_,i) => camera(i));
console.log('Chess at time zero, 768 x 512. Camera rotates in 10 degree steps.');
for(const [quality, threads] of [['fast',1],['high',8]]) {
  const pool = threads===1 ? null : await RenderPool.create({threads});
  if (threads!==1 && !pool) throw new Error("RenderPool unavailable");
  const r=new Renderer({width,height}).setPool(pool);
  r.quality=quality;
  try {
    const times=[];
    for(let i=-count; i<count*3; ++i) {
      const j=(i+count)%count;
      const start=performance.now();
      if (pool) await r.renderAsync(scene,cameras[j]);
      else r.render(scene,cameras[j]);
      const ms=performance.now()-start;
      if (i>=0) times.push(ms);
      if (pool && r.pool!==pool) throw new Error("Unexpected single-thread fallback");
      if(out && quality==='fast' && i>=0 && i<count) {
        writeFileSync(join(out,i+'.rgba'),r.pixels);
        writeFileSync(join(out,i+'.depth'),r.depth);
      }
    }
    times.sort((a,b)=>a-b);
    const median = (times[53]+times[54])/2;
    console.log(quality,threads,'threads',median.toFixed(2),'ms median,',times[102].toFixed(2),'ms p95');
  } finally {
    pool?.terminate();
  }
}
