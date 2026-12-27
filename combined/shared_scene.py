"""Shared GLB scene for the combined renderer.
Supports ordinary static, embedded GLB triangles; rejects unsupported animation/skin/extensions.
Uses Studio conventions and preserves per-renderer texture sampling and lighting.
"""
import io, struct, json, hashlib
from pathlib import Path
import numpy as np
from PIL import Image
from scipy.spatial.transform import Rotation
from native import Raster,unit
from preview import linear_to_srgb,srgb_to_linear
from preview_uv import RasterUV,Scene
from multi_camera import Camera
from finish import Look
from inspect_views import ENVS,whole_view
import cpu3d

class SharedScene:
    def __init__(self,path):
        self.path=Path(path);raw=self.path.read_bytes()
        self.sha=hashlib.sha256(raw).hexdigest()
        if len(raw)<28 or struct.unpack_from('<4sII',raw)!=(b'glTF',2,len(raw)): raise ValueError('Not GLB 2')
        k,kind=struct.unpack_from('<I4s',raw,12);doc=json.loads(raw[20:20+k])
        size,bkind=struct.unpack_from('<I4s',raw,20+k)
        if kind!=b'JSON' or bkind!=b'BIN\0' or size!=len(raw)-28-k:raise ValueError('Invalid chunks')
        if doc.get('extensionsRequired') or doc.get('animations') or len(doc['buffers'])!=1 or any('uri' in b for b in doc['buffers']):raise ValueError('Unsupported GLB; use existing workflows')
        buf=memoryview(raw)[28+k:];cache={};images={};uvimages=[];known={};seen={}
        def view(i):
            v=doc['bufferViews'][i];o=v.get('byteOffset',0);return buf[o:o+v['byteLength']]
        def acc(i):
            if i not in cache:
                a=doc['accessors'][i]
                if 'sparse' in a:raise ValueError('Sparse accessors unsupported')
                dt=np.dtype({5120:'i1',5121:'u1',5122:'<i2',5123:'<u2',5125:'<u4',5126:'<f4'}[a['componentType']])
                c={'SCALAR':1,'VEC2':2,'VEC3':3,'VEC4':4}[a['type']];v=doc['bufferViews'][a['bufferView']]
                r=np.ndarray((a['count'],c),dt,view(a['bufferView']),a.get('byteOffset',0),(v.get('byteStride',c*dt.itemsize),dt.itemsize))
                if a.get('normalized') and dt.kind in 'iu':r=np.maximum(r.astype('f4')/np.iinfo(dt).max,-1)
                cache[i]=r
            return cache[i]
        def uvacc(i):
            a=doc['accessors'][i]
            if a['componentType'] not in (5121,5123,5126):raise ValueError('UV preview cannot decode accessor')
            r=acc(i)
            return r.astype('f4')/(np.iinfo(r.dtype).max if r.dtype.kind=='u' else 1)
        def texinfo(t):
            x=doc['textures'][t];s=doc['samplers'][x['sampler']] if 'sampler' in x else {};src=x['source']
            if src not in images:images[src]=np.asarray(Image.open(io.BytesIO(view(doc['images'][src]['bufferView']))).convert('RGB'),'f4')/255
            im=images[src];ws=s.get('wrapS',10497);wt=s.get('wrapT',10497);m={33071:0,10497:1,33648:2}
            if t not in known:
                known[t]=len(uvimages);uvimages.append((np.ascontiguousarray(srgb_to_linear(im),'f4'),m[ws],m[wt]))
            return im,ws,wt,known[t]
        def bilinear(im,uv,ws,wt):
            h,w=im.shape[:2]
            def coords(c,sz,mode):
                if mode==10497:c=np.mod(c,1)
                elif mode==33648:c=1-np.abs(np.mod(c,2)-1)
                elif mode==33071:c=np.clip(c,0,1)
                else:raise ValueError(mode)
                return c*(sz-1)
            x=coords(uv[:,0],w,ws);y=coords(uv[:,1],h,wt);x0=x.astype('i4');y0=y.astype('i4');x1=np.minimum(x0+1,w-1);y1=np.minimum(y0+1,h-1);u=(x-x0)[:,None];v=(y-y0)[:,None]
            return ((1-u)*(1-v)*im[y0,x0]+u*(1-v)*im[y0,x1]+(1-u)*v*im[y1,x0]+u*v*im[y1,x1]).astype('f4')
        arrays=[[] for _ in range(10)];modules=[];parts=[];offset=0
        def walk(i,parent,anc):
            nonlocal offset
            if i in anc:raise ValueError('Cyclic hierarchy')
            node=doc['nodes'][i]
            if 'skin' in node:raise ValueError('Skin unsupported')
            if 'matrix' in node:M=np.array(node['matrix']).reshape(4,4).T
            else:
                M=np.eye(4);M[:3,:3]=Rotation.from_quat(node.get('rotation',[0,0,0,1])).as_matrix()@np.diag(node.get('scale',[1,1,1]));M[:3,3]=node.get('translation',[0,0,0])
            M=parent@M;A=M[:3,:3];T=M[:3,3]
            if 'mesh' in node:
                mesh=doc['meshes'][node['mesh']];modules.append(node.get('name',mesh.get('name',str(i))));base=node.get('name',mesh.get('name',f'node {i}'))
                for q in mesh['primitives']:
                    if q.get('mode',4)!=4 or 'targets' in q or q.get('extensions'):raise ValueError('Static triangles only')
                    at=q['attributes'];pd=acc(at['POSITION']).astype('f8')@A.T+T;p=pd.astype('f4')
                    f=(acc(q['indices']).ravel() if 'indices' in q else np.arange(len(p))).reshape(-1,3).astype('u4')
                    if not len(f) or f.max()>=len(p):raise ValueError('Invalid primitive')
                    if np.linalg.det(A)<0:f=f[:,[0,2,1]]
                    if 'NORMAL' in at:n=unit(acc(at['NORMAL'])@np.linalg.inv(A)).astype('f4')
                    else:
                        n=np.zeros_like(p);fn=np.cross(p[f[:,1]]-p[f[:,0]],p[f[:,2]]-p[f[:,0]])
                        for j in range(3):np.add.at(n,f[:,j],fn)
                        n=unit(n)
                    m=doc['materials'][q['material']] if 'material' in q else {};b=m.get('pbrMetallicRoughness',{});factor=b.get('baseColorFactor',[1,1,1,1])
                    if m.get('alphaMode','OPAQUE') not in ('OPAQUE','BLEND'):raise ValueError('Alpha mask unsupported by combined renderer')
                    if set(m.get('extensions',{}))-{'KHR_materials_clearcoat','KHR_materials_transmission','KHR_materials_ior'} or any(q0 in m for q0 in ('normalTexture','occlusionTexture','emissiveTexture')) or 'metallicRoughnessTexture' in b:raise ValueError('Advanced material maps/extensions unsupported; use original material-aware workflow or another renderer')
                    if len(factor)!=4 or not np.isfinite(factor).all():raise ValueError('Invalid material factor')
                    c=np.tile(np.array(factor[:3],'f4'),(len(p),1));tint=c.copy();enginec=c.copy();uv=np.zeros((len(p),2),'f4');tid=-1
                    if 'baseColorTexture' in b:
                        r=b['baseColorTexture']
                        if r.get('extensions'):raise ValueError('Texture transform unsupported')
                        uvkey='TEXCOORD_'+str(r.get('texCoord',0));uv=uvacc(at[uvkey]);im,ws,wt,tid=texinfo(r['index'])
                        c*=srgb_to_linear(bilinear(im,acc(at[uvkey]),ws,wt))
                        if 'TEXCOORD_0' in at:
                            u=acc(at['TEXCOORD_0']);h,w=im.shape[:2];enginec*=srgb_to_linear(im[(np.mod(u[:,1],1)*(h-1)).astype(int),(np.mod(u[:,0],1)*(w-1)).astype(int)])
                    if 'COLOR_0' in at:
                        c*=acc(at['COLOR_0'])[:,:3];enginec*=acc(at['COLOR_0'])[:,:3];tint*=uvacc(at['COLOR_0'])[:,:3]
                    c=np.clip(linear_to_srgb(c)*255,0,255).astype('f4');enginec=np.clip(linear_to_srgb(enginec),0,1)
                    seen[base]=seen.get(base,0)+1;name=base if seen[base]==1 else f'{base} #{seen[base]}'
                    parts.append(dict(name=name,p=pd,f=f.astype('i8'),c=enginec,material=m))
                    for a,v in zip(arrays,(p,n,c,tint,uv,np.full(len(p),tid,'i4'),f+offset,np.full(len(p),factor[3] if m.get('alphaMode')=='BLEND' else 1.),np.full(len(p),b.get('roughnessFactor',1.)),np.full(len(p),b.get('metallicFactor',1.)))):a.append(v)
                    offset+=len(p)
            for child in node.get('children',[]):walk(child,M,anc|{i})
        for i in doc['scenes'][doc.get('scene',0)]['nodes']:walk(i,np.eye(4),set())
        if not parts:raise ValueError('No meshes')
        self.p,self.n,self.c,self.tint,self.uv,self.tex,self.f,self.alpha,self.rough,self.metal=map(np.concatenate,arrays)
        if not all(np.isfinite(x).all() for x in (self.p,self.n,self.c,self.uv)):raise ValueError('Nonfinite values')
        self.ignored_optional_material_extensions=sorted({k for q in parts for k in q["material"].get("extensions",{})});self.parts=parts;self.modules=modules;self.images=uvimages;self.center=(self.p.min(0)+self.p.max(0))*.5
        self._r=None;self._uv=None
    @property
    def raster(self):
        if self._r is None:self._r=Raster()
        return self._r
    @property
    def rasteruv(self):
        if self._uv is None:self._uv=RasterUV(self.images)
        return self._uv
    def studio(self):
        a=Camera.__new__(Camera);a.path=self.path;a.source_sha256=self.sha;a.p,a.n,a.c,a.f,a.modules=self.p,self.n,self.c,self.f,self.modules;a.center=self.center;a.r=self.raster;return a
    def uv_preview(self):
        a=Scene.__new__(Scene);a.p=self.p-self.center;a.n,a.tint,a.uv,a.tex,a.f,a.names=self.n,self.tint,self.uv,self.tex,self.f,self.modules;a.r=self.rasteruv;a.textures=len(self.images);a.radius=float(np.linalg.norm(a.p[:,[0,2]],axis=1).max());a.height=float(abs(a.p[:,1]).max());return a
    def finish(self):
        a=Look.__new__(Look);a.p,a.n,a.tint,a.uv,a.tex,a.f,a.names=self.p,self.n,self.tint,self.uv,self.tex,self.f,self.modules;a.r=self.rasteruv;a.z=self.raster;a.alpha,a.rough,a.metal=self.alpha,self.rough,self.metal;a.clear=a.alpha[a.f[:,0]]<1;return a

def perspective(parts,w,h):
    objs=[dict(id=q['name'],shape=dict(type='mesh',positions=q['p'].ravel().tolist(),indices=q['f'].ravel().tolist(),colors=q['c'].ravel().tolist()),material=dict(color='#ffffff',specular=0,doubleSided=True)) for q in parts]
    scene=dict(environment=dict(dict(fog=None,ground=False),**ENVS['studio']),objects=objs)
    p=np.concatenate([q['p'] for q in parts]);lo,hi=p.min(0),p.max(0)
    return cpu3d.StaticView(scene,w,h,shadows=True,backend='auto'),[whole_view(lo,hi,side,w/h) for side in ('hero','front')]
