"""Focused public regression: two moving objects, fixed shadow projection, seeks and fallback."""
import os,sys,time,json,unittest
from pathlib import Path
os.environ.setdefault("OMP_NUM_THREADS","8")
os.environ.setdefault("OPENBLAS_NUM_THREADS","1")
sys.path.insert(0,str(Path(__file__).resolve().parent.parent))
import cpu3d
import numpy as np

def scene():
    base=[dict(id="ground",shape=dict(type="box",width=10,height=.2,depth=10),position=[0,-.12,0],material=dict(color="#8e9d76"))]
    for i in range(6):
        base.append(dict(id=f"pillar{i}",shape=dict(type="box",width=.5,height=1.5,depth=.5),position=[-3+i*1.2,.75,2.8],material=dict(color="#b4a999")))
    base.extend([
        dict(id="red",shape=dict(type="sphere",radius=.45,segments=24,rings=16),position=[-1,.6,-.4],material=dict(color="#b94d3f"),animation=dict(orbit=dict(center=[-1.4,.6,-.4],axis=[0,1,0],speed=115))),
        dict(id="blue",shape=dict(type="box",width=.55,height=.7,depth=.55),position=[.8,.35,.1],material=dict(color="#355fba"),animation=dict(orbit=dict(center=[.4,.35,.1],axis=[0,1,0],speed=-82))),
    ])
    return dict(objects=base,camera=dict(position=[4,3.5,-6],target=[0,.4,0],up=[0,1,0],fov=46,near=.05,far=30),environment=dict(ground=False))

class Selective(unittest.TestCase):
    def test_animation(self):
        if cpu3d.native.resolve("auto")!="native":self.skipTest("Native compiler/backend required")
        d=scene();times=[0,.15,.35,.6,1.,1.2,.4,1.5,0,.9]
        fit=cpu3d.fit_shadow(d,times,padding=.1)
        opts=dict(width=640,height=360,backend="native",shadow_fit=fit,shadow_resolution=2048)
        old=cpu3d.AnimatedView(d,**opts)
        new=cpu3d.AnimatedView(d,**opts,shadow_updates="selective")
        rows=[];seen=set()
        for t in times:
            st=time.perf_counter();a,av,ad=old.frame_with_buffers(t);full=time.perf_counter()-st
            st=time.perf_counter();b,bv,bd=new.frame_with_buffers(t);sel=time.perf_counter()-st
            np.testing.assert_array_equal(np.asarray(a),np.asarray(b));np.testing.assert_array_equal(ad,bd)
            # Full shadow map float64 equivalence, including previous footprint restoration.
            mesh=new.mesh_at(t);shadow=cpu3d._shadow_for(mesh,new._env,"native",fit,2048)
            cached=new._shadow_cache.update(mesh,new._env,2048)
            np.testing.assert_array_equal(shadow[3],cached[3])
            path=new._shadow_cache.path;seen.add(path)
            rows.append(dict(t=t,path=path,rgb_equal=True,depth_equal=True,shadow_equal=True,full_seconds=full,selective_seconds=sel,drawn=new._shadow_cache.drawn))
        self.assertIn("region",seen)
        print(json.dumps(dict(frames=len(rows),moving_ids=sorted(new._shadow_cache.moving_ids),rebuilds=new._shadow_cache.rebuilds,rows=rows),indent=2))
    def test_numpy_fallback(self):
        d=scene();a=cpu3d.AnimatedView(d,96,64,backend="numpy",shadow_updates="selective",shadow_resolution=64);b=cpu3d.AnimatedView(d,96,64,backend="numpy",shadow_resolution=64)
        self.assertIsNone(a._shadow_cache);np.testing.assert_array_equal(np.asarray(a.frame(.5)),np.asarray(b.frame(.5)))
    def test_bad_option(self):
        with self.assertRaises(ValueError):cpu3d.AnimatedView(scene(),shadow_updates="wrong")

if __name__=="__main__":unittest.main()
