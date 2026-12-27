"""Stage 2, combined material perspective renderer on the original CPU3D native engine.
Direct mesh arrays + glTF authored normals, per-pixel UV, approximate specular/metal + emission,
shared opaque shadow map and a depth-tested nearest transparent layer.
Only static GLBs, no refraction, transmission shadows, PBR or multiple glass layers.
"""
from types import SimpleNamespace
from pathlib import Path
import numpy as np
from PIL import Image
from shared_scene import SharedScene
import cpu3d
from scene_records import Mesh,TWO_SIDED,NO_SHADOW
from textures import Mapping
from preview import linear_to_srgb
from inspect_views import ENVS,read_parts,whole_view
from scipy.spatial.transform import Rotation

def environment(kind):
    if kind=='forest':
        return dict(dict(fog=None,ground=False,reflections='studio'),**ENVS['outdoor'])
    return dict(dict(fog=None,ground=False,reflections='studio'),**ENVS['studio'])

def cameras(parts,kind,w,h,count):
    # For repeatability the fixed camera plan comes from the original GLB.
    pts=np.concatenate([q['p'] for q in parts]);lo,hi=pts.min(0),pts.max(0)
    def sub(words):
        pp=[q['p'] for q in parts if any(x in q['name'].lower() for x in words)]
        p=np.concatenate(pp) if pp else pts
        return p.min(0),p.max(0)
    def cam(bounds,side,fov=35,fill=1.03):
        return whole_view(*bounds,side,w/h,fov=fov,fill=fill)
    if kind=='forest':
        group=sub(('adult stag','spotted fawn','antler'))
        detail=sub(('brook','riverbank','river stone'))
        plan=[cam((lo,hi),'hero',37),cam(group,'hero',43,1.45),cam(detail,'hero',42,1.14)]
    else:
        # Front-view bar and bartender/label/texture close-ups.
        group=sub(('bartender','prepared rocks glass','small tumbler'))
        detail=sub(('prepared rocks glass','small tumbler','amber fill'))
        plan=[cam((lo,hi),'front',35),cam(group,'front',42,1.28),cam(detail,'hero',38,1.5)]
    # Add gently moving camera samples around each base shot.
    cams=[]
    for i in range(count):
        c=dict(plan[i%3]);p=np.asarray(c['position']);t=np.asarray(c['target']);vec=p-t
        angle=((i//3)%5-2)*2.5 if i>=3 else 0
        c['position']=(t+Rotation.from_rotvec([0,np.deg2rad(angle),0]).apply(vec)).tolist()
        cams.append(c)
    return cams

class Legacy:
    def __init__(self,path,w,h,kind):
        self.parts=read_parts(path);self.env=environment(kind)
        self.view=cpu3d.StaticView(dict(environment=self.env,objects=[dict(id=q['name'],shape=dict(type='mesh',positions=q['p'].ravel().tolist(),indices=q['f'].ravel().tolist(),colors=q['c'].ravel().tolist()),material=dict(color='#ffffff',specular=0,doubleSided=True)) for q in self.parts]),w,h,shadows=True,backend='native')
    def frame(self,cam):
        return np.asarray(self.view.frame(cam)),0

class Unified:
    def __init__(self,path,w,h,kind,glass=False,shadows=True):
        self.scene=path if isinstance(path,SharedScene) else SharedScene(path);s=self.scene;self.env=environment(kind);self.w=w;self.h=h;self.kind=kind
        self.overrides=[];self.image_cache={};self.maps={};self.materials=[];self.alpha=[];self.names=[]
        # Each primitive remains a material row and retains authored normals.
        # Native shader's gamma convention is 2.2. Convert glTF linear tint to its input space.
        p=np.concatenate([part['p'] for part in s.parts]);f=s.f.astype('i8');n=np.ascontiguousarray(s.n,'f8')
        colors=np.ascontiguousarray(np.clip(linear_to_srgb(s.tint),0,1).astype('f8')**2.2)
        local=np.zeros((len(p),3),'f8');row_ids=np.empty(len(f),'i8');alpha_faces=np.empty(len(f),'f4')
        offset=faceoff=0
        for row,q in enumerate(s.parts):
            vlen,flen=len(q['p']),len(q['f']);sl=slice(offset,offset+vlen);fl=slice(faceoff,faceoff+flen);m=q['material'];b=m.get('pbrMetallicRoughness',{})
            rough=float(np.clip(b.get('roughnessFactor',1.),.055,1.));metal=float(b.get('metallicFactor',1.))
            alpha=float(b.get('baseColorFactor',[1,1,1,1])[3]) if m.get('alphaMode')=='BLEND' else 1.
            # Historical bar exported glass as opaque. Explicitly infer only the named glassware;
            # labels, liquid, caps and opaque objects remain untouched. Asset itself is not edited.
            name=q['name'].lower()
            if glass and kind=='bar' and ('hollow glass' in name or 'stem glass hollow bowl' in name or 'stem glass foot and stem' in name):
                alpha=.30;rough=.13;metal=0;self.overrides.append(q['name'])
            if glass and kind=='bar' and 'formed bottle' in name:
                alpha=.68;rough=min(rough,.24);self.overrides.append(q['name'])
            shin=float(np.clip(2/(rough*rough)-2,4,256));spec=.035+.24*(1-rough)**2+.43*metal
            if alpha<1:spec=max(spec,.45)
            emission=float(np.dot(m.get('emissiveFactor',[0,0,0]),[.2126,.7152,.0722]))
            self.materials.append([1,1,1,spec,shin,emission]);self.alpha.append(alpha);self.names.append(q['name']);row_ids[fl]=row;alpha_faces[fl]=alpha
            tid=int(s.tex[offset]); 
            if tid>=0:
                tex,ws,wt=s.images[tid]
                # Native projected planar texture uses interpolated local coordinates.
                # Transform true UV to that parameterization. Repeat (2,2) and half-scaled UV
                # activate wrap at the proper texel boundaries without changing UV frequency.
                if ws!=wt or ws not in (0,1):raise ValueError('Mixed or mirrored wraps not supported in this pilot')
                if tid not in self.image_cache:self.image_cache[tid]=np.ascontiguousarray((np.clip(linear_to_srgb(tex),0,1)*255+.5).astype('u1'))
                repeat=2 if ws==1 else 1
                local[sl,0]=s.uv[sl,0]/repeat;local[sl,1]=1-s.uv[sl,1]/repeat
                self.maps[row]=(Mapping(self.image_cache[tid],'planar',(repeat,repeat),2,np.zeros(3),np.ones(3),np.zeros(3),1.),None)
            offset+=vlen;faceoff+=flen
        self.materials=np.asarray(self.materials,'f8');self.alpha=np.asarray(self.alpha,'f4')
        opacity=alpha_faces>=.99999;self.triangles=len(f);self.glass_triangles=int((~opacity).sum());self.textured_parts=len(self.maps)
        def mesh_subset(mask):
            faces=f[mask];ids=row_ids[mask]
            if not len(faces):return None,None,None
            # Remove unreferenced vertices for glass. Keep original vertex order and source face order.
            if mask.all():pv,nv,cv,lv=p,n,colors,local
            else:
                used=np.zeros(len(p),bool);used[faces.ravel()]=True
                if used.all():pv,nv,cv,lv=p,n,colors,local
                else:
                    ix=np.cumsum(used,dtype='i8')-1;faces=ix[faces];pv,nv,cv,lv=p[used],n[used],colors[used],local[used]
            modes=np.full(len(faces),TWO_SIDED,'u1')
            mesh=Mesh((pv,faces,nv,ids,self.materials),SimpleNamespace(faces=faces),modes,None,cv)
            t={i:self.maps[i] for i in np.unique(ids) if i in self.maps}
            return mesh,lv if t else None,t
        self.opaque,self.uv0,self.maps0=mesh_subset(opacity);self.glass,self.uv1,self.maps1=mesh_subset(~opacity)
        if self.opaque is None:raise ValueError('The materials route requires an opaque layer')
        self.shadow=cpu3d._shadow_for(self.opaque,self.env,'native',resolution=2048) if shadows else None
    def _pass(self,mesh,uv,maps,cam):
        r=cpu3d.camera_pass(mesh,cam,self.w,self.h,'native',local=uv)
        tex=(r.local,maps) if uv is not None else None
        img=cpu3d._shade_rgb(r.draw_mesh,self.env,self.w,self.h,'native',self.shadow,r[0],r[1],r[2],r.pieces,tex,r.parallel,False)
        return img,r
    def frame(self,cam):
        img,r=self._pass(self.opaque,self.uv0,self.maps0,cam)
        count=0
        if self.glass is not None:
            gi,g=self._pass(self.glass,self.uv1,self.maps1,cam)
            hit=(g.pieces>=0)&(g[3]>r[3]);count=int(hit.sum())
            # Blend in approximate linear-light space. Nearest transparent surface only.
            if count:
                lo=img.reshape(-1,3);hi=gi.reshape(-1,3);ids=g.draw_mesh[3][g.pieces[hit]]
                al=self.alpha[ids,None]
                lo[hit]=np.rint(np.clip(((lo[hit]/255.)**2.2*(1-al)+(hi[hit]/255.)**2.2*al)**(1/2.2),0,1)*255).astype('u1')
        return img,count

class PartCuller:
    """Conservative camera-only AABB culling. Shared full-scene shadow map is untouched."""
    def __init__(self,mesh,local,maps):
        self.mesh=mesh;self.local=local;self.maps=maps
        if mesh is None:return
        v,f,n,ids,mat=mesh
        self.starts=np.r_[0,1+np.flatnonzero(ids[1:]!=ids[:-1]),len(f)]
        bounds=[];vs=[]
        for a,b in zip(self.starts[:-1],self.starts[1:]):
            ff=f[a:b];l=int(ff.min());r=int(ff.max()+1);pts=v[l:r];bounds.append([pts.min(0),pts.max(0)]);vs.append([l,r])
        self.vs=np.asarray(vs);bounds=np.asarray(bounds)
        bits=np.array([[i&1,(i>>1)&1,(i>>2)&1] for i in range(8)],bool)
        self.corners=np.where(bits[None,:,:],bounds[:,1,None,:],bounds[:,0,None,:])
    def select(self,cam,w,h):
        mesh=self.mesh
        if mesh is None:return None,None,None,0
        view=cpu3d.camera_view(cam,h);eye,right,up,back=view[:12].reshape(4,3)
        x,y,z=((eye-self.corners)@np.stack((right,up,back)).T).transpose(2,0,1)
        focal,near,far=view[12:];gx=8*w/focal*1.05;gy=8*h/focal*1.05
        hide=np.any(np.stack([np.all(cond,axis=1) for cond in (z<near,z>far,x>gx*z,x< -gx*z,y>gy*z,y< -gy*z)]),axis=0)
        keep=~hide;counts=np.diff(self.starts);vis=int(counts[keep].sum());full=int(self.starts[-1])
        if vis==0 or vis>full*.83:return mesh,self.local,self.maps,full
        v,f,n,ids,mat=mesh
        runs=np.flatnonzero(np.diff(np.r_[False,keep,False])).reshape(-1,2)
        vs=[];ns=[];cs=[];fs=[];ms=[];rows=[];uv=[];off=0
        for a,b in runs:
            fa,fb=self.starts[a],self.starts[b];va=int(self.vs[a,0]);vb=int(self.vs[b-1,1]);sl=slice(va,vb)
            vs.append(v[sl]);ns.append(n[sl]);cs.append(mesh.colors[sl]);fs.append(f[fa:fb]-va+off);ms.append(mesh.modes[fa:fb]);rows.append(ids[fa:fb]);off+=vb-va
            if self.local is not None:uv.append(self.local[sl])
        newf=np.concatenate(fs)
        m=Mesh((np.concatenate(vs),newf,np.concatenate(ns),np.concatenate(rows),mat),SimpleNamespace(faces=newf),np.concatenate(ms),None,np.concatenate(cs))
        return m,np.concatenate(uv) if uv else None,self.maps,vis

class CulledView:
    def __init__(self,unified):
        self.u=unified
        self.opaque=PartCuller(unified.opaque,unified.uv0,unified.maps0)
        self.glass=PartCuller(unified.glass,unified.uv1,unified.maps1)
    def frame(self,cam):
        u=self.u
        mesh,uv,maps,n=self.opaque.select(cam,u.w,u.h)
        img,r=u._pass(mesh,uv,maps,cam)
        count=0
        if u.glass is not None:
            mesh,uv,maps,ng=self.glass.select(cam,u.w,u.h)
            gi,g=u._pass(mesh,uv,maps,cam);n+=ng
            hit=(g.pieces>=0)&(g[3]>r[3]);count=int(hit.sum())
            if count:
                lo=img.reshape(-1,3);hi=gi.reshape(-1,3);ids=g.draw_mesh[3][g.pieces[hit]];al=u.alpha[ids,None]
                lo[hit]=np.rint(np.clip(((lo[hit]/255.)**2.2*(1-al)+(hi[hit]/255.)**2.2*al)**(1/2.2),0,1)*255).astype('u1')
        return img,count,n
