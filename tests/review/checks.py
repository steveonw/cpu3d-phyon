"""Reproduce CPU3D review checks from an isolated copy. Run with the project and reference-buffers as arguments."""
import hashlib, io, json, math, os, platform, shutil, subprocess, sys, tempfile
from pathlib import Path
from time import perf_counter_ns
from statistics import median

import numpy as np
import PIL
from PIL import Image

def compare(run,refs):
    rgb=depth=0
    for i,camera in enumerate(cams):
        data=run.frame(camera)
        original=np.fromfile(refs/f"{i}.rgba",dtype='u1').reshape(512,768,4)
        z=np.fromfile(refs/f"{i}.depth",dtype='<f4').reshape(512,768)
        rgb+=int(np.any(data!=original[:,:,:3],axis=2).sum())
        depth+=int((run.depth!=z).sum())
    return dict(rgb=rgb,depth=depth)

def elapsed(t0):return (perf_counter_ns()-t0)/1e6

def test(child,refs):
    sys.path.insert(0, str(child))
    import cpu3d
    from preview import Preview
    global cams
    doc=json.loads((child/'chess.json').read_text())
    cams=[dict(doc["camera"],yaw=doc["camera"]["yaw"]+i*10) for i in range(36)]
    run=Preview(doc)
    results={'mismatches':compare(run,refs),'workers':cpu3d.native.threads()}
    for cam in cams:run.frame(cam)
    frame_runs=[]
    for lap in range(3):
        batch=[]
        for _ in range(3):
            for cam in cams:
                t=perf_counter_ns()
                run.frame(cam)
                batch.append(elapsed(t))
        frame_runs.append(median(batch))
    results["medians_ms"]=frame_runs
    if child.name=='stock' and cpu3d.native.threads()==8:
        enc={'default':[],'1':[]}
        for cam in cams[:2]+cams:
            im=Image.fromarray(run.frame(cam))
            for key in (list(enc) if len(enc['default'])%2 else list(enc)[::-1]):
                stream=io.BytesIO()
                kw={} if key=='default' else {'compress_level':1}
                start=perf_counter_ns()
                im.save(stream,format='PNG',**kw)
                t=elapsed(start)
                size=stream.tell()
                stream.seek(0)
                assert Image.open(stream).tobytes()==im.tobytes()
                enc[key].append((t,size))
        results["png"]={key:{'median_ms':median(t[0] for t in seq[2:]),'median_size_bytes':median(t[1] for t in seq[2:])} for key,seq in enc.items()}
        s=cpu3d.StaticView(doc,backend="native")
        owner=[];runs=[]
        scene_handles=[o['id'] for o in doc['objects'] if o.get('visible',True)]
        for cam in cams:
            eye,inv,grid,z,faces=cpu3d.camera_pass(s._mesh,cam,768,512,'native')
            live=faces>=0
            ids=s._mesh[3][faces[live]]
            assert np.all(ids<len(scene_handles))
            owner.append(len(set(ids)))
            grid=faces.reshape(512,768)
            begins=(grid>=0)&(grid!=np.pad(grid[:,:-1],((0,0),(1,0)),constant_values=-1))
            runs.append(float(live.sum()/begins.sum()))
        results["shadedVisibleObjects"]=[min(owner),median(owner),max(owner)]
        results["medianMeanVisibleRun"]=median(runs)
        del run,s
    print(json.dumps(results))

def main(repo,refs):
    with tempfile.TemporaryDirectory() as scratch:
        scratch=Path(scratch)
        result={'python':platform.python_version(),'numpy':np.__version__,'pillow':PIL.__version__,'gcc':subprocess.check_output(['gcc','-dumpfullversion'],text=True).strip()}
        for variant in ['stock','local','restart32']:
            child=scratch/variant
            child.mkdir()
            for f in ['orbit.py','build_native.py','preview.py','cpu3d.py','native_backend.py','render_cpu.c','chess.json']:
                shutil.copyfile(repo/f,child/f)
            file=child/'render_cpu.c'
            src=file.read_text()
            assert hashlib.sha256(src.encode()).hexdigest()=='51278c83a6c2da3024ea6d1314e1fa9a5c258788b82ad11f5ba9f7775956557f'
            if variant=='restart32':
                marker='                    if (z > depth[p]) {'
                reset="""                    I x = p - y*w;
                    if (x!=lo && x%32==0) {
                        r=base[0]+dx[0]*x+dy[0]*y;
                        g=base[1]+dx[1]*x+dy[1]*y;
                        bl=base[2]+dx[2]*x+dy[2]*y;
                        z=base[3]+dx[3]*x+dy[3]*y;
                    }
"""
                assert src.count(marker)==1
                file.write_text(src.replace(marker,reset+marker))
            if variant=='local':
                file=child/'build_native.py'
                file.write_text(file.read_text().replace('"-O3",','"-O3", "-march=native",'))
            subprocess.run([sys.executable,'build_native.py','--cc','gcc'],cwd=child,check=True,stdout=subprocess.DEVNULL)
            for threads in [1,8]:
                env=dict(os.environ,OMP_NUM_THREADS=str(threads),OPENBLAS_NUM_THREADS='1',OMP_DYNAMIC='FALSE')
                rec=json.loads(subprocess.check_output([sys.executable,str(Path(__file__).resolve()),str(child),str(refs),'--child'],cwd=child,env=env,text=True))
                result[variant+str(threads)]=rec
        bad=scratch/'corrupt'
        bad.mkdir()
        for i in range(36):
            for ext in ('.rgba','.depth'):
                f=refs/(str(i)+ext)
                if f.name=='0.rgba':
                    buf=bytearray(f.read_bytes());buf[0]^=1
                    (bad/f.name).write_bytes(buf)
                else:(bad/f.name).symlink_to(f)
        cmd=[sys.executable,'orbit.py','--preview-only','--reference',str(bad)]
        check=subprocess.run(cmd,cwd=scratch/'stock',env=dict(os.environ,OMP_NUM_THREADS='1'),capture_output=True,text=True)
        result['corruptionTest']={'exit':check.returncode,'summary':check.stdout.splitlines()[-1]}
        print(json.dumps(result,indent=2))
if __name__=="__main__":
    repo=Path(sys.argv[1]).resolve()
    refs=Path(sys.argv[2]).resolve()
    if sys.argv[-1]=='--child':test(repo,refs)
    else:main(repo,refs)
