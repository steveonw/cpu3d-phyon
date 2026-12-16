"""Reproduce defects in the current orbit command. Work on private copies of the edited files."""
from pathlib import Path
import json, os, subprocess, sys, tempfile
import numpy as np

repo=Path(sys.argv[1]).resolve()
refs=Path(sys.argv[2]).resolve()
sys.path.insert(0,str(repo))
import orbit
results={}
for count in (4,36,120):
    # All synthetic timing samples have duration 1,2,3,... ms with a reset between calls.
    values=iter(v for k in range(4*count) for v in (0.,(k+1)/1000))
    orbit.perf_counter=lambda:next(values)
    import math
    expected=count+math.ceil(.95*3*count)
    try:
        text=orbit.time_orbit(range(count),lambda c:None)
    except IndexError as exc:
        text=repr(exc)
    results[str(count)]={'expectedP95ms':expected,'reported':text}
with tempfile.TemporaryDirectory() as tmp:
    for field in ('clean','rgba','depth'):
        dst=Path(tmp)/field
        dst.mkdir()
        for i in range(36):
            for ext in ('rgba','depth'):
                path=refs/f'{i}.{ext}'
                target=dst/path.name
                if i==7 and field==ext:
                    if ext=='rgba':
                        a=bytearray(path.read_bytes())
                        a[0]^=1
                        target.write_bytes(a)
                    else:
                        a=np.fromfile(path,dtype='f4')
                        a[len(a)//2+384]+=np.float32(0.01)
                        a.tofile(target)
                else:
                    target.symlink_to(path)
        check=subprocess.run([sys.executable,str(repo/'orbit.py'),'--preview-only','--reference',str(dst)],
                              capture_output=True,text=True,env=dict(os.environ,OMP_NUM_THREADS='1'))
        if check.stderr: print(check.stderr,file=sys.stderr)
        results[field]={'exit':check.returncode, 'lines':check.stdout.strip().splitlines()[2:]}
print(json.dumps(results,indent=2))
