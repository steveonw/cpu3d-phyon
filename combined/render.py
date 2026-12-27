"""CPU3D Combined Renderer 1.0. One GLB entry point, no model changes."""
from __future__ import annotations
import argparse, os, sys, math, ctypes as ct, json, time, subprocess, shutil, tempfile, multiprocessing as mp
from pathlib import Path
HERE=Path(__file__).resolve().parent
ROOT=HERE.parent

def parse():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("model",type=Path)
    p.add_argument("--stable",type=Path,default=os.environ.get("CPU3D_STABLE"),required=not os.environ.get("CPU3D_STABLE"),help="Frozen modeling skill scripts/stable directory")
    p.add_argument("--out",type=Path,required=True,help="PNG, or MP4 with --camera-path")
    p.add_argument("--mode",choices=["auto","quality","materials","fast","adaptive"],default="auto")
    p.add_argument("--size",type=int,nargs=2,default=[1280,720])
    p.add_argument("--workers",type=int,default=8)
    p.add_argument("--environment",choices=["forest","bar"],default="forest",help="Outdoor or studio lighting for materials mode")
    p.add_argument("--camera",type=float,nargs=7,metavar=("EX","EY","EZ","TX","TY","TZ","VFOV"))
    p.add_argument("--camera-path",type=Path,help="JSON rows [seconds,glTF eye,glTF target,vertical FOV]")
    p.add_argument("--fps",type=int,default=24)
    p.add_argument("--archived-flight",action="store_true",help="Path uses original scaled Z-up flight coordinates, horizontal FOV and original sway")
    p.add_argument("--scale",type=float,help="SIMD internal scene scale; default 24 / largest model span")
    p.add_argument("--z-offset",type=float,default=0,help="SIMD normalized Z-up vertical offset")
    p.add_argument("--fog",type=float,help="SIMD fog strength; default 0 for ordinary cameras, .024 for archived flight")
    p.add_argument("--no-shadows",action="store_true")
    p.add_argument("--no-cull",action="store_true")
    p.add_argument("--infer-old-bar-glass",action="store_true",help="Explicit historical-bar-only glass overrides; never automatic")
    a=p.parse_args()
    if not a.stable.is_dir():p.error("Provide the skill scripts/stable directory.")
    if not 1<=a.workers<=8 or not 1<=a.fps<=120:p.error("workers 1..8, fps 1..120")
    if not all(1<=x<=8192 for x in a.size):p.error("size 1..8192")
    if a.camera_path and a.camera:p.error("Use either --camera or --camera-path")
    if a.camera_path and (a.out.suffix.lower()!=".mp4" or any(x%2 for x in a.size)):p.error("Video requires MP4 and even dimensions")
    if not a.camera_path and a.out.suffix.lower()!=".png":p.error("Still output must be PNG")
    if a.archived_flight and not a.camera_path:p.error("--archived-flight requires --camera-path")
    if a.scale is not None and (not math.isfinite(a.scale) or a.scale<=0):p.error("scale must be positive finite")
    if not math.isfinite(a.z_offset):p.error("z-offset must be finite")
    if a.fog is not None and (not math.isfinite(a.fog) or a.fog<0):p.error("fog must be nonnegative finite")
    if a.infer_old_bar_glass and a.environment!="bar":p.error("glass inference is only for the historical bar")
    if a.infer_old_bar_glass and a.mode not in ("auto","materials"):p.error("glass inference requires materials mode")
    if a.model.resolve()==a.out.resolve():p.error("Never overwrite model")
    return a

def simd_available():
    # The validated kernel is Linux x86-64 AVX2/FMA/SSE3. Other systems use native materials.
    if not sys.platform.startswith("linux"):return False
    try:flags=set(Path("/proc/cpuinfo").read_text().split("flags",1)[1].splitlines()[0].split())
    except (OSError,IndexError):return False
    return {"avx2","fma"}.issubset(flags) and (HERE/"perspective.so").exists()

def supported_simd(scene):
    return not scene.images and not scene.ignored_optional_material_extensions and bool(np.all(scene.alpha>=1)) and all(
        not any(q["material"].get("emissiveFactor",[0,0,0])) and q["material"].get("alphaMode","OPAQUE")=="OPAQUE"
        for q in scene.parts)

def normalize(v):
    v=np.asarray(v,float);n=np.linalg.norm(v)
    if n<=1e-12:raise ValueError("Zero-length camera direction")
    return v/n

def convert(v):
    a=np.asarray(v);return a[..., [0,2,1]]*np.asarray([1,-1,1],dtype=a.dtype)

class SimdView:
    """Existing fast tiled renderer plus tested 2048 shadow map, full SSE PCF by default."""
    def __init__(self,s,a,mode):
        self.w,self.h=a.size;self.mode=mode;self.threads=1 if a.camera_path else a.workers
        self.fog=a.fog if a.fog is not None else (.024 if a.archived_flight else 0.)
        span=float(np.ptp(s.p,axis=0).max())
        if not math.isfinite(span) or span<=0:raise ValueError("Degenerate bounds")
        scale=a.scale or 24/span
        if not math.isfinite(scale) or scale<=0:raise ValueError("Degenerate bounds")
        self.scale=scale;self.offset=np.array([0,0,a.z_offset],"f4")
        P=np.ascontiguousarray(convert(s.p)*scale+self.offset,"f4");self.pos=np.ascontiguousarray(P.T,"f4")
        self.n=np.ascontiguousarray(convert(s.n),"f4");self.f=np.ascontiguousarray(s.f,"u4")
        sun=normalize([-.55,-.75,.92]).astype("f4");fill=normalize([.6,.3,.85]).astype("f4")
        # Match the original float32 normalization and color processing.
        sun=np.array([-.55,-.75,.92],"f4");sun/=np.linalg.norm(sun)
        fill=np.array([.6,.3,.85],"f4");fill/=np.linalg.norm(fill)
        shade=.61+.31*np.maximum(self.n@sun,0)+.13*np.maximum(self.n@fill,0)
        self.color=np.ascontiguousarray(np.clip(s.c*shade[:,None],0,255),"f4") if mode=="fast" else np.ascontiguousarray(np.clip(s.c/255,0,1)**2.2,"f4")
        self.mt=np.empty(len(P),"u1");mp_rows=[];lookup={};ranges=[];bounds=[];v=f=0
        for q in s.parts:
            n=len(q["p"]);nf=len(q["f"]);b=q["material"].get("pbrMetallicRoughness",{})
            rough=float(np.clip(b.get("roughnessFactor",1),.055,1));metal=float(b.get("metallicFactor",1));key=(rough,metal)
            if key not in lookup:
                if len(lookup)>=256:raise ValueError("SIMD supports at most 256 unique roughness/metallic pairs")
                lookup[key]=len(lookup);mp_rows.append([.035+.24*(1-rough)**2+.43*metal,float(np.clip(2/(rough*rough)-2,4,256))])
            self.mt[v:v+n]=lookup[key];ranges.append([v,v+n,f,f+nf]);pts=P[v:v+n];bounds.append(np.r_[pts.min(0),pts.max(0)]);v+=n;f+=nf
        self.mp=np.ascontiguousarray(mp_rows,"f4")
        if a.no_cull:ranges=[[0,len(P),0,len(self.f)]];bounds=[np.r_[P.min(0),P.max(0)]]
        self.ranges=np.ascontiguousarray(ranges,"i4");self.bounds=np.ascontiguousarray(bounds,"f4")
        self.shadow_size=0;self.sp=np.zeros(12,"f4");self.shadow=np.zeros(1,"f4")
        if mode!="fast" and not a.no_shadows:
            matrix,center,sc,depth,num=cpu3d.shadow_pass((P.astype("f8"),self.f.astype("i8")),sun.astype("f8")/np.linalg.norm(sun.astype("f8")),2048,"native")
            self.sp=np.ascontiguousarray(np.r_[matrix.T.ravel(),center,sc],"f4");self.shadow=np.ascontiguousarray(depth,"f4");self.shadow_size=num
        self.lib=ct.CDLL(str(HERE/"perspective.so"));ptr=ct.c_void_p
        base=[ct.c_int]*4+[ptr]*5+[ct.c_float]*3+[ptr]*2+[ct.c_int]
        self.fn=self.lib.perspective_fast if mode=="fast" else self.lib.perspective_priority
        self.fn.argtypes=base if mode=="fast" else base+[ptr]*3+[ct.c_int]+[ptr]*2+[ct.c_int]+[ptr]*2+[ct.c_int,ct.c_float,ct.c_float]
        self.fn.restype=ct.c_int
        self.im=np.empty((self.h,self.w,3),"u1");self.depth=np.empty((self.h,self.w),"f4")
    def frame(self,cam):
        if "_flight" in cam:
            eye,axes,hfov=cam["_flight"];focal=self.w/(2*math.tan(math.radians(hfov)/2))
        else:
            eye=convert(np.asarray(cam["position"],"f4"))*self.scale+self.offset
            target=convert(np.asarray(cam["target"],"f4"))*self.scale+self.offset
            up=convert(np.asarray(cam.get("up",[0,1,0]),"f4"));f=normalize(target-eye);right=normalize(np.cross(f,up));down=np.cross(f,right)
            axes=np.stack([right,down,f]);focal=self.h/(2*math.tan(math.radians(cam["fov"])/2))
        eye=np.ascontiguousarray(eye,"f4");axes=np.ascontiguousarray(axes,"f4")
        arg=(self.w,self.h,self.pos.shape[1],len(self.f),self.pos.ctypes.data,self.f.ctypes.data,self.color.ctypes.data,eye.ctypes.data,axes.ctypes.data,focal,.075,self.fog,self.im.ctypes.data,self.depth.ctypes.data,self.threads)
        if self.mode=="fast":self.fn(*arg)
        else:self.fn(*arg,self.n.ctypes.data,self.mt.ctypes.data,self.mp.ctypes.data,self.shadow_size,self.sp.ctypes.data,self.shadow.ctypes.data,len(self.ranges),self.ranges.ctypes.data,self.bounds.ctypes.data,int(self.mode=="adaptive"),7.,14.)
        return self.im

def make_view(scene,a):
    capable=simd_available() and supported_simd(scene)
    mode=a.mode
    if mode=="auto":mode="quality" if capable and a.environment=="forest" and not a.infer_old_bar_glass and float(np.max(scene.metal))<=.1 else "materials"
    if mode!="materials":
        if not capable:raise ValueError("Requested SIMD mode requires supported opaque GLB and compiled AVX2 kernel; use --mode materials")
        return SimdView(scene,a,mode),mode
    u=Unified(scene,*a.size,a.environment,glass=a.infer_old_bar_glass,shadows=not a.no_shadows)
    v=u if a.no_cull else CulledView(u)
    class MaterialAdapter:
        def frame(self,cam):return v.frame(cam)[0]
    return MaterialAdapter(),mode

def camera_at_path(keys,t,a):
    ts,eye,look,fov=keys
    ep=eye(t);target=look(t);angle=float(fov(t))
    if a.archived_flight:
        ep=ep+np.array([.018*math.sin(t*2.15),.014*math.sin(t*1.48+.8),.026*math.sin(t*2.35)])
        f=normalize(target-ep);right=normalize(np.cross(f,[0,0,1]));down=np.cross(f,right)
        roll=math.radians(1.1*math.sin(t*.68)+.35*math.sin(t*1.46));r1=right*math.cos(roll)+down*math.sin(roll);d1=-right*math.sin(roll)+down*math.cos(roll)
        return {"_flight":(ep,np.stack([r1,d1,f]),angle)}
    return {"position":ep.tolist(),"target":target.tolist(),"fov":angle,"up":[0,1,0],"near":.001,"far":100000.}

def load_path(path):
    raw=json.loads(path.read_text());ts=np.array([q[0] for q in raw],float);eye=np.array([q[1] for q in raw],float);look=np.array([q[2] for q in raw],float);fov=np.array([q[3] for q in raw],float)
    if len(ts)<2 or eye.shape!=(len(ts),3) or look.shape!=eye.shape or not all(np.isfinite(x).all() for x in (ts,eye,look,fov)) or np.any(np.diff(ts)<=0) or np.any((fov<=0)|(fov>=179)):raise ValueError("Invalid camera path")
    return ts,PchipInterpolator(ts,eye,axis=0),PchipInterpolator(ts,look,axis=0),PchipInterpolator(ts,fov)

def init_worker(counter,cores):
    with counter.get_lock():i=counter.value;counter.value+=1
    if cores:os.sched_setaffinity(0,[cores[i]])

def segment(job):
    index,first,last,folder,n,keys,a=job
    w,h=a.size;output=Path(folder)/f"part{index:04d}.mp4"
    ff=subprocess.Popen(["ffmpeg","-v","error","-y","-f","rawvideo","-pixel_format","rgb24","-video_size",f"{w}x{h}","-framerate",str(a.fps),"-i","-","-c:v","libx264","-preset","veryfast","-threads","1","-crf","19","-pix_fmt","yuv420p",str(output)],stdin=subprocess.PIPE)
    try:
        for k in range(first,last):
            t=keys[0][0]+(keys[0][-1]-keys[0][0])*k/max(1,n-1)
            im=VIEW.frame(camera_at_path(keys,t,a));ff.stdin.write(np.ascontiguousarray(im).tobytes())
        ff.stdin.close()
        if ff.wait():raise RuntimeError("FFmpeg failed")
    finally:
        if ff.poll() is None:ff.kill();ff.wait()
    return last-first

def run_video(a):
    keys=load_path(a.camera_path);n=max(1,round((keys[0][-1]-keys[0][0])*a.fps))
    if a.archived_flight and not isinstance(VIEW,SimdView):raise ValueError("Archived normalized flight paths require an opaque SIMD mode")
    if not shutil.which("ffmpeg"):raise RuntimeError("FFmpeg not installed")
    if "fork" not in mp.get_all_start_methods():raise RuntimeError("Parallel video requires Linux fork; still rendering remains available")
    with tempfile.TemporaryDirectory(dir=a.out.parent) as folder:
        ctx=mp.get_context("fork");p=min(a.workers,n);parts=min(n,4*p);edges=np.linspace(0,n,parts+1,dtype=int)
        cores=sorted(os.sched_getaffinity(0))[:p] if hasattr(os,"sched_getaffinity") and len(os.sched_getaffinity(0))>=p else []
        jobs=[(i,int(edges[i]),int(edges[i+1]),folder,n,keys,a) for i in range(parts)]
        with ctx.Pool(p,initializer=init_worker,initargs=(ctx.Value("i",0),cores)) as pool:
            count=0
            for k in pool.imap_unordered(segment,jobs,chunksize=1):
                count+=k;print(f"{count}/{n} frames",flush=True)
        lst=Path(folder)/"concat.txt";lst.write_text("".join(f"file 'part{i:04d}.mp4'\n" for i in range(parts)))
        output=Path(folder)/"finished.mp4"
        subprocess.run(["ffmpeg","-v","error","-y","-f","concat","-safe","0","-i",str(lst),"-c","copy","-movflags","+faststart",str(output)],check=True)
        os.replace(output,a.out)
    return n

def main():
    global np,cpu3d,Unified,CulledView,PchipInterpolator,VIEW
    a=parse()
    # Establish one native worker per video process before importing the engine.
    os.environ["OMP_NUM_THREADS"]="1" if a.camera_path else str(a.workers)
    os.environ["OPENBLAS_NUM_THREADS"]="1";os.environ["OMP_WAIT_POLICY"]="PASSIVE";os.environ["GOMP_SPINCOUNT"]="0"
    sys.path.insert(0,str(ROOT));sys.path.insert(0,str(a.stable.resolve()))
    import numpy as np
    import cpu3d
    from PIL import Image
    from scipy.interpolate import PchipInterpolator
    from shared_scene import SharedScene
    from materials_view import Unified,CulledView
    from inspect_views import whole_view
    start=time.perf_counter();s=SharedScene(a.model);VIEW,mode=make_view(s,a);setup=time.perf_counter()-start
    a.out.parent.mkdir(parents=True,exist_ok=True)
    start=time.perf_counter()
    if a.camera_path:n=run_video(a)
    else:
        cam=whole_view(s.p.min(0),s.p.max(0),"hero",a.size[0]/a.size[1])
        if a.camera:cam.update(position=a.camera[:3],target=a.camera[3:6],fov=a.camera[6],up=[0,1,0],near=.001,far=100000.)
        if not 0<cam["fov"]<179:raise ValueError("FOV must be within (0,179)")
        Image.fromarray(VIEW.frame(cam)).save(a.out);n=1
    print(json.dumps(dict(version="1.0",mode=mode,sha256=s.sha,triangles=len(s.f),ignored_optional_material_extensions=s.ignored_optional_material_extensions,legacy_glass_inference=a.infer_old_bar_glass,workers=a.workers,frames=n,setup_seconds=setup,render_encode_seconds=time.perf_counter()-start,shadows=not a.no_shadows and mode!="fast"),indent=2))
if __name__=="__main__":main()
