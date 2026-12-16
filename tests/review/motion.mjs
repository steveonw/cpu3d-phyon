import {readFileSync} from "node:fs";
import {join,resolve} from "node:path";
import {pathToFileURL} from "node:url";
const repo=resolve(process.argv[2]);
const {SceneDocument,buildRenderScene,cameraFromState,Renderer,updateAnimation}=await import(pathToFileURL(join(repo,"src/index.js")));
const load=name=>JSON.parse(readFileSync(join(repo,"examples",name+".json"),"utf8"));
const sum=meshes=>meshes.reduce((v,m)=>v+m.geometry.indices.length/3,0);
const results={};
for(const {id} of load("index")){
 const d=new SceneDocument(load(id)), scene=buildRenderScene(d.data,s=>d.geometry(s),{time:0});
 const objects=scene.meshes.filter(m=>m.object), moving=objects.filter(m=>m.dynamic)
 const r=results[id]={objects:objects.length,dynamic: moving.length,triangles:sum(objects),dynamicTriangles:sum(moving),dynamicShadowCasters:moving.filter(m=>m.castShadow!==false).length,geometries:new Set(objects.map(m=>m.geometry)).size};

 const width=960,height=540, pixels=width*height;
 const ren=new Renderer({width,height}); ren.quality="fast";
 const cam=cameraFromState(d.data.camera);
 function frame(t){
  updateAnimation(scene,t);
  ren.render(scene,cam);
  return {rgba:ren.pixels.slice(),depth:ren.depth.slice()};
 }
 const initial=frame(0);
 let prev=initial;
 const samples=[];
 function diff(a,b){
  let rgb=0,depth=0,union=0,rows=0;
  const marks=new Uint8Array((width/16)*Math.ceil(height/16));
  for(let y=0,i=0;y<height;y++){
   let hit=false;
   for(let x=0;x<width;x++,i++){
    const j=4*i;
    const c=a.rgba[j]!==b.rgba[j]||a.rgba[j+1]!==b.rgba[j+1]||a.rgba[j+2]!==b.rgba[j+2];
    const z=a.depth[i]!==b.depth[i];
    if(c)rgb++;
    if(z)depth++;
    if(c||z){union++;hit=true;marks[(y>>4)*(width/16)+(x>>4)]=1;}
   }
   if(hit)rows++;
  }
  const tiles=marks.reduce((a,b)=>a+b,0);
  return {rgb,depth,union,rows,tiles};
 }
 for(let i=1;i<=120;i++){
  const next=frame(i/60);
  samples.push(diff(prev,next));
  prev=next;
 }
 r.returnToZero=diff(initial,frame(0)).union;
 r.first=samples[0];
 for(const key of Object.keys(samples[0])){
  const values=samples.map(v=>v[key]).sort((a,b)=>a-b);
  r[key]={min:values[0],median:(values[59]+values[60])/2,p95:values[113],max:values.at(-1)};
 }
 r.percentPixels=r.union.median*100/pixels;
 r.percentRows=r.rows.median*100/height;
 r.percentTiles=r.tiles.median*100/((width/16)*Math.ceil(height/16));
 console.error(id,r.dynamicTriangles,r.triangles, r.union.median,r.percentPixels.toFixed(3),r.rows.median,r.percentTiles.toFixed(2),r.returnToZero);
}
console.log(JSON.stringify(results,null,2))
