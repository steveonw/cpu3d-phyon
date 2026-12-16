// Test conservative region prediction against full upstream fast renders, without editing either engine.
import { readFileSync } from 'node:fs';
import { join,resolve } from 'node:path';
import { pathToFileURL } from 'node:url';
const root=resolve(process.argv[2]);
const {SceneDocument,buildRenderScene,cameraFromState,Renderer,updateAnimation,mat4}=
  await import(pathToFileURL(join(root,'src/index.js')));
const load=key=>JSON.parse(readFileSync(join(root,'examples',key+'.json'),'utf8'));
const width=960, height=540, pixels=width*height;
const sizes=[[8,8],[16,16],[32,32],[32,4],[960,1]];
const median=seq=>{seq.sort((a,b)=>a-b);return (seq[59]+seq[60])/2;};
function project(mesh,vp,near){
  if(mesh.wind) return null;
  const matrix=mat4.multiply(mat4.create(),vp,mesh.matrix);
  const {min,max}=mesh.geometry;
  let left=Infinity,top=Infinity,right=-Infinity,bottom=-Infinity;
  for(const x of [min[0],max[0]]) for(const y of [min[1],max[1]]) for(const z of [min[2],max[2]]){
    const f=i=>matrix[i]*x+matrix[i+4]*y+matrix[i+8]*z+matrix[i+12];
    const w=f(3);
    if(!(w>near))return null;
    const a=width*(1+f(0)/w)/2, b=height*(1-f(1)/w)/2;
    left=Math.min(left,a); top=Math.min(top,b); right=Math.max(right,a); bottom=Math.max(bottom,b);
  }
  return [Math.max(0,Math.floor(left)-1),Math.max(0,Math.floor(top)-1),
          Math.min(width,Math.ceil(right)+1),Math.min(height,Math.ceil(bottom)+1)];
}
function mark(groups,cols,tw,th,box){
  if(!box){groups.fill(1);return;}
  const [l,t,r,b]=box;
  if(l>=r||t>=b)return;
  for(let j=Math.floor(t/th);j<Math.ceil(b/th);j++)
    groups.fill(1,j*cols+Math.floor(l/tw),j*cols+Math.ceil(r/tw));
}
const report={};
for(const {id} of load('index')){
 const doc=new SceneDocument(load(id)), scene=buildRenderScene(doc.data,s=>doc.geometry(s),{time:0});
 const cam=cameraFromState(doc.data.camera),vp=mat4.multiply(mat4.create(),
    mat4.perspective(mat4.create(),cam.fov*Math.PI/180,width/height,cam.near,cam.far),
    mat4.lookAt(mat4.create(),cam.position,cam.target,cam.up));
 const renderer=new Renderer({width,height});renderer.quality='fast';
 const animated=scene.meshes.filter(m=>m.object?.animation);
 const groups=sizes.map(([tw,th])=>{
  const cols=Math.ceil(width/tw),rows=Math.ceil(height/th),n=cols*rows;
  const area=Array.from({length:n},(_,j)=>Math.min(tw,width-(j%cols)*tw)*Math.min(th,height-Math.floor(j/cols)*th));
  const lookup=Uint32Array.from({length:pixels},(_,i)=>Math.floor(i/width/th)*cols+Math.floor((i%width)/tw));
  return {tw,th,cols,lookup,area,actual:new Uint8Array(n),predicted:new Uint8Array(n),moving:new Uint8Array(n),
          actualArea:[],predictedArea:[],actualCount:[],predictedCount:[],misses:0,missesMoving:0};
 });
 let last,previousBounds,framesWithFallback=0;
 const rgb=[],union=[],depthOnly=[];
 for(let frame=0;frame<=120;frame++){
  updateAnimation(scene,frame/60);
  const currentBounds=animated.map(mesh=>project(mesh,vp,cam.near));
  if(frame){
    if(currentBounds.includes(null)||previousBounds.includes(null))framesWithFallback++;
    for(const g of groups){
      g.actual.fill(0);g.predicted.fill(0);g.moving.fill(0);
      for(let k=0;k<animated.length;k++)for(const bounds of [previousBounds[k],currentBounds[k]]){
        mark(g.predicted,g.cols,g.tw,g.th,bounds);
        if(animated[k].dynamic)mark(g.moving,g.cols,g.tw,g.th,bounds);
      }
    }
  }
  renderer.render(scene,cam);
  const now={rgba:renderer.pixels.slice(),depth:renderer.depth.slice()};
  if(frame){
    let color=0,changed=0;
    for(let i=0;i<pixels;i++){
      const j=4*i;
      const c=now.rgba[j]!==last.rgba[j]||now.rgba[j+1]!==last.rgba[j+1]||now.rgba[j+2]!==last.rgba[j+2];
      if(!c && now.depth[i]===last.depth[i])continue;
      color+=+c;changed++;
      for(const g of groups){
        const tile=g.lookup[i];
        g.actual[tile]=1;
        if(!g.predicted[tile])g.misses++;
        if(!g.moving[tile])g.missesMoving++;
      }
    }
    rgb.push(color);union.push(changed);depthOnly.push(changed-color);
    for(const g of groups){
      let a=0,b=0,c=0,d=0;
      for(let j=0;j<g.actual.length;j++){
        if(g.actual[j]){a+=g.area[j];c++;}
        if(g.predicted[j]){b+=g.area[j];d++;}
      }
      g.actualArea.push(a);g.predictedArea.push(b);g.actualCount.push(c);g.predictedCount.push(d);
    }
  }
  last=now; previousBounds=currentBounds;
 }
 const dynamic=scene.meshes.filter(m=>m.object&&m.dynamic);
 const r=report[id]={animated: animated.length,dynamic:dynamic.length,framesWithFallback,
   geometryCount:new Set(scene.meshes.filter(m=>m.object).map(m=>m.geometry)).size,
   dynamicCasterTriangles:dynamic.filter(m=>m.castShadow!==false).reduce((n,m)=>n+m.geometry.indices.length/3,0),
   rgbMedian:median(rgb),eitherMedian:median(union),depthOnlyMedian:median(depthOnly),regions:{}};
 for(const g of groups)r.regions[g.tw+'x'+g.th]={actualCount:median(g.actualCount),predictedCount:median(g.predictedCount),
   actualPct:100*median(g.actualArea)/pixels,predictedPct:100*median(g.predictedArea)/pixels,
   missedPixelFrames:g.misses,missedWhenMotionOnly:g.missesMoving};
 console.error(id, r.regions['16x16']);
}
console.log(JSON.stringify(report,null,2));
