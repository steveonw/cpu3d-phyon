// Use JS's own vertex projection and shadow rasterizer with the same light
// framing as Python. This isolates wind and caster selection from map fitting.
import {readFileSync, writeFileSync} from 'node:fs';
import {join, resolve} from 'node:path';
import {pathToFileURL} from 'node:url';

const root = resolve(process.argv[2]), out = resolve(process.argv[3]);
const api = await import(pathToFileURL(join(root, 'src/index.js')));
const {shadowPlan, runShadowPlan} = await import(pathToFileURL(join(root, 'src/lighting.js')));
const doc = new api.SceneDocument(JSON.parse(readFileSync(join(root, 'examples/seagrass.json'))));
const scene = api.buildRenderScene(doc.data, s => doc.geometry(s));
const cases = JSON.parse(readFileSync(0, 'utf8'));
for (const [index, {time, ...view}] of cases.entries()) {
  api.updateAnimation(scene, time);
  for (const subset of ['scene', 'kelp']) {
    const casters = scene.meshes.filter(m => subset === 'scene' || m.wind);
    const depth = new Float32Array(view.size**2);
    const plan = shadowPlan([{map: {...view, depth}, fill: 'clear', casters}], time,
                            (T, n) => new T(n));
    runShadowPlan(plan);
    for (const [name, values] of Object.entries({x: plan.X, y: plan.Y, z: plan.Z, depth})) {
      writeFileSync(join(out, subset + index + '.' + name), new Uint8Array(values.buffer,
                    values.byteOffset, values.byteLength));
    }
  }
}

// Fast lighting is independent of the atmospheric medium. Confirm that the
// switch is meaningful in high mode as a positive control.
api.updateAnimation(scene, 0);
const fog = scene.atmosphere;
if (!fog) throw Error('Missing atmosphere');
const camera = api.cameraFromState(doc.data.camera);
const effects = {};
for (const quality of ['fast', 'high']) {
  const render = atmosphere => {
    const r = new api.Renderer({width: 320, height: 180});
    r.quality = quality;
    r.shadows = false;
    scene.atmosphere = atmosphere;
    r.render(scene, camera);
    return r;
  };
  const a = render(fog), b = render(null);
  let pixels = 0;
  for (let i = 0; i < a.depth.length; i++) {
    if (a.depth[i] !== b.depth[i]) throw Error('Atmosphere changed geometry');
    const j = i * 4;
    if (a.pixels[j] !== b.pixels[j] || a.pixels[j+1] !== b.pixels[j+1] ||
        a.pixels[j+2] !== b.pixels[j+2]) pixels++;
  }
  effects[quality] = pixels;
}
writeFileSync(join(out, 'atmosphere.json'), JSON.stringify(effects));
