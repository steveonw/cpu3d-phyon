// Capture the color immediately before/after the stock shadowed atmosphere pass.
// Run against alparn/cpu3d 122de8a48c802065fd8a606f075f2939429d155e.
import {readFileSync, writeFileSync, mkdirSync} from 'node:fs';
import {resolve, join} from 'node:path';
import {pathToFileURL} from 'node:url';
const root = resolve(process.argv[2]), out=resolve(process.argv[3]);
const api=await import(pathToFileURL(join(root,'src/index.js')));
const {atmosphereRows,prepare}=await import(pathToFileURL(join(root,'src/lighting.js')));
const doc=new api.SceneDocument(JSON.parse(readFileSync(join(root,'examples/seagrass.json'))));
const scene=api.buildRenderScene(doc.data,s=>doc.geometry(s));
const kelp={yaw:34,pitch:17,distance:17,target:[2,2.7,-15]};
const bed={yaw:-15,pitch:5,distance:4.5,target:[-4,.85,3]};
const cases=[...[0,3,6,9,12,15,18,21].map(t=>['path'+t,t]),['kelp',1.37,kelp],['bed',6.9,bed],
  ['seek',3], ['odd',4.9,bed,637,359],
  ...Array.from({length:9},(_,i)=>['motion'+i,6+i/30,undefined,960,540,true]),
  ['large',9,undefined,1920,1080]];
mkdirSync(out,{recursive:true});
let r,ctx,base;
const results=[];
for(const [name,t,state,W=960,H=540,temporal=false] of cases) {
  if (!r||r.width!==W||r.height!==H) {
    r=new api.Renderer({width:W,height:H});
    // Capture the actual inputs on the single-threaded render path.
    const post=r._post.bind(r);
    r._post=(job,...args)=>{base=job.color.slice();post(job,...args)};
    const begin=r._begin.bind(r);
    r._begin=(...args)=>ctx=begin(...args);
  }
  api.updateAnimation(scene,t);
  const camera=api.cameraFromState(state??api.cameraAt(doc.data,t));
  const a=scene.atmosphere;
  scene.atmosphere=null;
  r.render(scene,camera,{temporal});
  scene.atmosphere=a;
  ctx.atmos={...a,time:scene.time};
  // Histories are not compared here. Include jitter and the shorter temporal march,
  // omit the YCoCg conversion used after the raw RGB is written.
  if(ctx.taa) ctx.taa.ycc=null;
  const {colK,rowK}=prepare(ctx);
  const {shadow:s,light:l,atmos:A}=ctx;
  const m=[...ctx.eye,...ctx.R,...ctx.U,...ctx.F,l.lx,l.ly,l.lz,...s.R,...s.U,s.ox,s.oy,s.scale,
    ...A.color,...A.rayColor,A.density,A.rays,A.scale,A.speed,A.far,A.time,ctx.frame];
  const save=(key,array)=>writeFileSync(join(out,name+'.'+key),new Uint8Array(array.buffer,array.byteOffset,array.byteLength));
  save('dx',colK);save('dy',rowK);save('shadow',s.depth);save('base',base);save('depth',ctx.depth);
  const sample=()=>{ctx.color.set(base);let start=performance.now();atmosphereRows(ctx,0,H);return performance.now()-start};
  sample();
  save('lit',ctx.color);
  ctx.shadow=null;sample();save('noshadow',ctx.color);
  ctx.shadow=s;
  const steps=ctx.post==='temporal'&&ctx.taa.valid?6:10;
  results.push({name,t,W,H,size:s.size,m,steps});
  console.log(name,W,H,steps);
}
writeFileSync(join(out,'cases.json'),JSON.stringify({node:process.version,results},null,2));
