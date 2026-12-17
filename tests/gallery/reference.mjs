// Read-only adapter for the pinned CPU3D gallery. Run via audit.py after hash checks.
import {readFileSync} from 'node:fs';
import {endianness} from 'node:os';
import {join, resolve} from 'node:path';
import {pathToFileURL} from 'node:url';

const root = resolve(process.argv[2]);
const {SceneDocument, animatedMatrix, animatedEmissive, cameraAt} =
    await import(pathToFileURL(join(root, 'src/index.js')));
const {times, include} = JSON.parse(readFileSync(0, 'utf8'));
const read = name => JSON.parse(readFileSync(join(root, 'examples', name + '.json'), 'utf8'));
function encode(array) {
  const bytes = Buffer.from(array.buffer, array.byteOffset, array.byteLength);
  return (endianness() === 'LE' ? bytes : Buffer.from(bytes).swap32()).toString('base64');
}
const scenes = {};
for (const {id, objects, triangles} of read('index')) {
  const input = read(id);
  const doc = new SceneDocument(input);
  const wanted = new Set(include[id]);
  const ids = new Map(), meshes = [], rows = [];
  let faces = 0;
  for (const o of doc.data.objects) {
    const g = doc.geometry(o.shape);
    faces += g.triangleCount;
    let mesh = null;
    // Don't ship millions of unsupported scatter vertices in the offline fixture.
    if (wanted.has(o.id)) {
      const key = JSON.stringify(o.shape);
      if (!ids.has(key)) {
        ids.set(key, meshes.length);
        meshes.push([g.positions, g.indices, g.normals, ...(g.colors ? [g.colors] : [])].map(encode));
      }
      mesh = ids.get(key);
    }
    // Keep blocked tracks too, so implementing spin or flow needs no new oracle.
    const samples = o.animation ? times.map(t =>
      [[...animatedMatrix(o, t)], animatedEmissive(o, t)]) : null;
    // Fast mode uses the first two pattern colors only (renderer.js).
    const row = {id: o.id, mesh, samples};
    if (o.material.pattern) {
      const [a, b] = o.material.pattern.colors.map(c => [1, 3, 5].map(i => parseInt(c.slice(i, i+2), 16)/255));
      row.tint = '#' + Buffer.from(a.map((c, i) => Math.round((c+b[i])/2*255))).toString('hex');
    }
    rows.push(row);
  }
  if (rows.length !== objects || faces !== triangles) throw Error(id + ': unexpected gallery totals');
  const cameras = times.map(t => cameraAt(doc.data, t));
  scenes[id] = {input, triangles, meshes, rows, cameras};
}
process.stdout.write(JSON.stringify(scenes));
