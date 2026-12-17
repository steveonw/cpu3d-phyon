// Small offline RGB controls using upstream's own atmosphere shader.
import {resolve} from 'node:path';
import {pathToFileURL} from 'node:url';
const {atmosphereRows,prepare}=await import(pathToFileURL(resolve(process.argv[2],'src/lighting.js')));
const W=7,H=5;
const out=[];
for (const [name,lx,ly,scale,time,steps] of [
  ['normal',.6,.8,3,1.37,10],['overhead',0,1,3,6.25,10],
  ['fine',.6,.8,.01,-.375,10],['temporal',.6,.8,5,13.1,6]]) {
  const shadow={size:4,L:[lx,ly,0], R:[0,0,-1], U:[-.8,.6,0], ox:-6,oy:-6,scale:1/3,
    depth:Float32Array.from({length:16},(_,i)=>i%3===0?-100:10)};
  const atmos={color:[12/255,58/255,72/255],rayColor:[166/255,236/255,1],
    density:.85,rays:2.6,scale,speed:.3,far:42,time};
  const ctx={W,H,eye:[.5,1,4],R:[1,0,0],U:[0,1,0],F:[0,0,-1],frame:5,
    light:{lx,ly,lz:0},shadow,atmos,post:steps===6?'temporal':'accumulate',
    taa:{valid:true},tanX:.72,tanY:.53,jx:0,jy:0,
    depth:Float32Array.from({length:W*H},(_,i)=>[0,.02,1,.2,.1,.5][i%6]),
    color:Uint32Array.from({length:W*H},(_,i)=>0xff000000|(i*110119&0xffffff))};
  const p=[...ctx.eye,...ctx.R,...ctx.U,...ctx.F,lx,ly,0,...shadow.R,...shadow.U,shadow.ox,
    shadow.oy,shadow.scale,...atmos.color,...atmos.rayColor,atmos.density,atmos.rays,
    scale,atmos.speed,atmos.far,time,ctx.frame];
  const {colK,rowK}=prepare(ctx);
  const input=ctx.color.slice();
  const rgb=()=>[...ctx.color].map(c=>[c&255,(c>>8)&255,(c>>16)&255]);
  const base=rgb();
  atmosphereRows(ctx,0,H);
  const lit=rgb();
  ctx.color.set(input);ctx.shadow=null;
  atmosphereRows(ctx,0,H);
  out.push({name,steps,p,base,depth:[...ctx.depth],col:[...colK],row:[...rowK],
    shadow:[...shadow.depth],lit,clear:rgb()});
}
console.log(JSON.stringify(out));
