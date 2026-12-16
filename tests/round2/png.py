"""Compare lossless RGB encoding paths, starting with identical contiguous uint8 arrays."""
import io, json, platform, struct, sys, zlib
from pathlib import Path
from statistics import median
from time import perf_counter_ns
import PIL
from PIL import Image
import numpy as np

project=Path(sys.argv[1]).resolve()
sys.path.insert(0,str(project))
import cpu3d
from preview import Preview

def chunk(kind,data):
    return struct.pack('>I',len(data))+kind+data+struct.pack('>I',zlib.crc32(data,zlib.crc32(kind)))

def direct(a,sub=False):
    h,w,_=a.shape
    lines=np.empty((h,1+3*w),np.uint8)
    lines[:,0]=int(sub)
    lines[:,1:]=a.reshape(h,-1)
    if sub:
        np.subtract(a[:,1:],a[:,:-1],out=lines[:,4:].reshape(h,w-1,3))
    ihdr=struct.pack('>IIBBBBB',w,h,8,2,0,0,0)
    return (b'\x89PNG\r\n\x1a\n'+chunk(b'IHDR',ihdr)+
            chunk(b'IDAT',zlib.compress(lines,1))+chunk(b'IEND',b''))

def pillow(a,**kw):
    f=io.BytesIO()
    Image.fromarray(a).save(f,format='PNG',**kw)
    return f.getvalue()

methods={'pillow_default':pillow, 'pillow_1':lambda a:pillow(a,compress_level=1),
         'filter0_1':direct, 'sub_1':lambda a:direct(a,True)}
doc=json.loads((project/'chess.json').read_text())
poses=[dict(doc['camera'],yaw=doc['camera']['yaw']+10*i) for i in range(36)]
report=dict(python=platform.python_version(),pillow=PIL.__version__,numpy=np.__version__,
            zlib=zlib.ZLIB_RUNTIME_VERSION)
for key,view in [('preview',Preview(doc)),('shaded',cpu3d.StaticView(doc,backend='native'))]:
    frames=[np.array(view.frame(pose),copy=True,order='C') for pose in poses]
    times={k:[] for k in methods}
    sizes={k:[] for k in methods}
    for i in range(-4,2*len(poses)):
        a=frames[i%len(poses)]
        seq=list(methods)
        start=(i+i//len(poses))%len(seq)
        for k in seq[start:]+seq[:start]:
            t=perf_counter_ns()
            encoded=methods[k](a)
            ms=(perf_counter_ns()-t)/1e6
            if i>=0:
                times[k].append(ms)
                sizes[k].append(len(encoded))
            with Image.open(io.BytesIO(encoded)) as im:
                assert im.mode=='RGB' and im.tobytes()==a.tobytes()
    report[key]={k:dict(median_ms=median(times[k]),median_bytes=median(sizes[k]),n=len(times[k]))
                 for k in methods}
print(json.dumps(report,indent=2))
