// Exercise the upstream main cascade without a camera crop or a second pass.
// Keep the upstream caster selection, bounds, size memory and shadowBasis.
import {readFileSync} from 'node:fs';
import {resolve} from 'node:path';
import {pathToFileURL} from 'node:url';
const root = resolve(process.argv[2]);
const api = await import(pathToFileURL(resolve(root, 'src/index.js')));
const r = new api.Renderer({width:64,height:64});
const camera = new api.Camera({position:[0,0,150],target:[0,0,0]});
const scene = {light:{softness:1}};
const rows = [];
r._cascade = (s, meshes, name, light, center, radius) => {
  if (name !== 'main') throw new Error('Unexpected detail map');
  return {center, radius, count:meshes.length};
};
const {shadowBasis} = await import(pathToFileURL(resolve(root,'src/lighting.js')));
const light=[.6,0,.8];
for (const sample of JSON.parse(readFileSync(0,'utf8'))) {
  scene.meshes = sample.map(o => {
    const mesh = new api.Mesh({center:[0,0,0],radius:o.r},{position:[o.x,0,0]});
    mesh.visible = o.visible;
    mesh.castShadow = o.cast;
    return mesh.updateMatrix();
  });
  const fit = r._shadowFor(scene,camera,light);
  if (fit) {
    const {ox,oy,scale} = shadowBasis(light,fit.center,fit.radius,1024,()=>null);
    rows.push({...fit,ox,oy,scale});
  } else rows.push(null);
}
console.log(JSON.stringify(rows));
