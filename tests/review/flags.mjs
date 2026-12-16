import {readFileSync} from 'node:fs';
import {join,resolve} from 'node:path';
import {pathToFileURL} from 'node:url';
const repo=resolve(process.argv[2]);
const {SceneDocument,buildRenderScene,cameraFromState,Renderer}=await import(pathToFileURL(join(repo,"src/index.js")));
const width=960,height=540,pixels=width*height;
const flags=['obj_61','obj_66','obj_71','obj_76'];
function run(t,quality,omit){
 const doc=new SceneDocument(JSON.parse(readFileSync(join(repo,"examples","castle.json"),"utf8")));
 for(const o of doc.data.objects) if(omit.includes(o.id))o.visible=false;
 const scene=buildRenderScene(doc.data,s=>doc.geometry(s),{time:t});
 const ren=new Renderer({width,height}); ren.quality=quality;
 const cam=cameraFromState(doc.data.camera);
 ren.render(scene,cam);
 if(quality==="high")for(let i=1;i<8;i++)ren.render(scene,cam,{accumulate:true});
 return ren.pixels;
}
function diff(a,b){
 const channels=[0,0,0];let changed=0,worst=0,windowMax=0;
 const blocks=new Float64Array(60*34);
 for(let p=0;p<pixels;p++){
  let delta=0;
  for(let k=0;k<3;k++){
   const v=Math.abs(a[p*4+k]-b[p*4+k]);
   channels[k]+=v;delta+=v;worst=Math.max(worst,v);
  }
  if(delta)changed++;
  const block=60*Math.floor(p/(16*width))+Math.floor((p%width)/16);
  blocks[block]+=delta;
  windowMax=Math.max(windowMax,blocks[block]/(3*16*(block<60*33?16:12)));
 }
 return {changed,worst,perChannelMAE:channels.map(x=>x/pixels),peakBlockMAE:windowMax};
}
const rows=[];
for(const quality of ['fast','high']){
 for(const t of [0,0.375,0.75,1.125]){
  const a=run(t,quality,[]);
  const metrics={quality,t,...diff(a,run(t,quality,flags))};
  if(t===0){
   metrics.control=diff(a,run(t,quality,[])).changed;
   if(quality==='fast')metrics.individual=flags.map(flag=>diff(a,run(t,quality,[flag])).changed);
  }
  rows.push(metrics);
 }
}
console.log(JSON.stringify(rows,null,2));
