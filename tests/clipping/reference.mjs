// Compare against the upstream rasterizer independently of its editor limits.
import {readFileSync} from 'node:fs';
import {resolve, join} from 'node:path';
import {pathToFileURL} from 'node:url';

const api = await import(pathToFileURL(join(resolve(process.argv[2]), 'src/index.js')));
const {width, height, cases} = JSON.parse(readFileSync(0, 'utf8'));
function draw(doc) {
  const scene = api.buildRenderScene(doc, s => api.box(s.width, s.height, s.depth));
  const r = new api.Renderer({width, height});
  r.quality = 'fast';
  r.render(scene, api.cameraFromState(doc.camera));
  return r;
}
const bytes = a => Buffer.from(a.buffer, a.byteOffset, a.byteLength).toString('base64');
const result = [];
for (const doc of cases) {
  const r = draw(doc);
  // Give each object a unique primary color in an independent second draw.
  const colors = ['#ff0000', '#00ff00', '#0000ff'];
  if (doc.objects.length > colors.length) throw Error('Too many ID colors');
  for (const [i, item] of doc.objects.entries()) {
    item.material = {color: colors[i], emissive: 1, shininess: 24, specular: 0};
  }
  const mask = draw(doc);
  const ids = Int8Array.from(mask.depth, (z, i) => {
    if (z === 0) return -1;
    const channels = mask.pixels.slice(4*i, 4*i+3);
    return channels.indexOf(Math.max(...channels));
  });
  result.push({clipped:r.stats.clipped, depth:bytes(r.depth), rgba:bytes(r.pixels), ids:bytes(ids)});
}
console.log(JSON.stringify(result));
