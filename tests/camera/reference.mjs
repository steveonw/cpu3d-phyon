// Test-only readout of the pinned Renderer. Recompute the shots independently
// from the kit's calibration and compare the actual Camera matrices and pixels.
import {readFileSync, writeFileSync} from 'node:fs';
import {join} from 'node:path';
import {pathToFileURL} from 'node:url';

const [root, calibration] = process.argv.slice(2);
const {Camera, Geometry, Mesh, Renderer} = await import(pathToFileURL(join(root, 'src/index.js')));
function read(name, Type) {
  const b = readFileSync(name);
  return new Type(b.buffer, b.byteOffset, b.byteLength / Type.BYTES_PER_ELEMENT);
}
const geo = new Geometry(read('positions', Float32Array), read('indices', Uint32Array),
                         {colors: read('colors', Float32Array)});
const scene = {
  meshes: [new Mesh(geo, {color: [1,1,1], specular: .04, doubleSided: true})],
  background: {top: [.902,.902,.902], bottom: [.902,.902,.902]},
  light: {direction: [.3,.6,.8], color: [.5,.5,.5], sky: [.78,.78,.78], ground: [.6,.6,.6]}
};
const shots = JSON.parse(readFileSync(calibration)).views.map(v => {
  const [cx,cy] = v.centre_px, s = v.pixels_per_unit;
  const target = v.origin.map((x,i) => x + v.right[i]*(640-cx)/s + v.down[i]*(640-cy)/s);
  const position = target.map((x,i) => x + v.toward_camera[i]*30);
  const fov = 2*Math.atan(640/s/30)*180/Math.PI;
  return {name: v.id, width: 640, height: 640, camera: {position, target, fov, near: 1, far: 200}};
});
shots.push(...JSON.parse(readFileSync(0, 'utf8')));

// A second draw writes the original face number into 24 bits, including all
// pieces emitted by the clipper. Depth and coverage must stay unchanged.
function tag(renderer) {
  const core = renderer._core, triangle = core.triangle, raster = core._raster;
  let id;
  core.triangle = function(t) {
    id = t / 3;
    return triangle.call(this, t);
  };
  core._raster = function(...args) {
    for (let j=3; j<18; j+=6) {
      args[j] = id & 255;
      args[j+1] = (id >> 8) & 255;
      args[j+2] = id >> 16;
    }
    return raster.apply(this, args);
  };
}
const records = {};
const normal = new Renderer({width: 640, height: 640});
const tagged = new Renderer({width: 640, height: 640});
tag(tagged);
for (const r of [normal, tagged]) {
  r.quality = 'fast';
  r.shading = 'gouraud';
  r.fog = false;
}
for (const {name, width, height, camera} of shots) {
  const cam = new Camera(camera);
  for (const r of [normal, tagged]) {
    if (r.width !== width || r.height !== height) r.setSize(width, height);
    r.render(scene, cam);
  }
  if (!Buffer.from(normal.depth.buffer).equals(Buffer.from(tagged.depth.buffer)))
    throw Error(name + ': tagging changed depth');
  const p = tagged.pixels;
  const faces = Int32Array.from(normal.depth, (z, i) =>
    z === 0 ? -1 : p[4*i] + 256*p[4*i+1] + 65536*p[4*i+2]);
  writeFileSync(name+'.rgba', normal.pixels);
  writeFileSync(name+'.depth', normal.depth);
  writeFileSync(name+'.faces', faces);
  records[name] = {view: [...normal._view], projection: [...normal._proj],
                   clipped: normal.stats.clipped};
}
writeFileSync('reference.json', JSON.stringify(records));
