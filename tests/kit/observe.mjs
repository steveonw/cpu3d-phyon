// Preload into the unmodified kit entry points. Record buffers after each real draw.
import {appendFileSync, writeFileSync} from "node:fs";
import {join} from "node:path";
import {pathToFileURL} from "node:url";

const {Renderer} = await import(pathToFileURL(join(process.env.CPU3D, "src/renderer.js")));
const out = process.env.KIT_OBSERVATIONS;
const draw = Renderer.prototype.render;
let index = 0;
Renderer.prototype.render = function (...args) {
  const value = draw.apply(this, args);
  writeFileSync(join(out, index++ + ".depth"), this.depth);
  appendFileSync(join(out, "frames.jsonl"), JSON.stringify({
    view: [...this._view], projection: [...this._proj],
    vertices: args[0].meshes.map(m => m.geometry.positions.length / 3),
    triangles: args[0].meshes.map(m => m.geometry.indices.length / 3),
  }) + "\n");
  return value;
};
