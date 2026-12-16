import {readFileSync} from 'node:fs';
import {join,resolve} from 'node:path';
import {pathToFileURL} from 'node:url';
const repo=resolve(process.argv[2]);
const {SceneDocument,buildRenderScene,cameraFromState,Renderer}=await import(pathToFileURL(join(repo,"src/index.js")));
const {scene}=JSON.parse(readFileSync(process.argv[3],'utf8'));
const base=JSON.parse(readFileSync(join(repo,'examples/chess.json'),'utf8'));
base.objects=scene.objects.map(o=>({...o,shape:{...o.shape,width:1,height:1,depth:1},position:[0,0,0],rotation:[0,0,0],scale:[1,1,1],visible:true}));
base.camera=scene.camera;
const d=new SceneDocument(base);
const rs=buildRenderScene(d.data,s=>d.geometry(s),{time:0});
const out={};
for(const quality of ['fast','high']){
 const r=new Renderer({width:64,height:64});r.quality=quality;
 r.shadows=false;
 r.render(rs,cameraFromState(d.data.camera));
 const i=32*64+32;
 out[quality]={rgb:Array.from(r.pixels.slice(i*4,i*4+3)),depth:r.depth[i]};
}
console.log(JSON.stringify(out,null,2));
