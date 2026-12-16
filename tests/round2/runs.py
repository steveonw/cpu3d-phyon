"""Count horizontal runs of one visible triangle ID in native shaded Chess."""
import json,sys
from pathlib import Path
import numpy as np

root=Path(sys.argv[1]).resolve()
sys.path.insert(0,str(root))
import cpu3d
doc=json.loads((root/'chess.json').read_text())
mesh=cpu3d.build(doc)
counts=np.zeros(769,np.int64)
means=[]
for i in range(36):
    cam=dict(doc['camera'],yaw=doc['camera']['yaw']+i*10)
    owners=cpu3d.camera_pass(mesh,cam,768,512,'native')[-1].reshape(512,768)
    # Separate rows with explicit background pixels.
    stream=np.pad(owners,((0,0),(1,1)),constant_values=-1).ravel()
    edges=np.flatnonzero(stream[1:]!=stream[:-1])+1
    lengths=np.diff(edges)[stream[edges[:-1]]>=0]
    assert lengths.sum()==(owners>=0).sum()
    counts+=np.bincount(lengths,minlength=len(counts))
    means.append(float(lengths.mean()))
pixels=counts*np.arange(len(counts))
data={'totalRuns':int(counts.sum()),'visiblePixels':int(pixels.sum()),
      'medianOfViewMeans':float(np.median(means)), 'histogram':{}}
for low,hi in [(1,1),(2,2),(3,4),(5,8),(9,16),(17,32),(33,768)]:
    data['histogram'][f'{low}-{hi}']={
      'percentRuns':100*float(counts[low:hi+1].sum()/counts.sum()),
      'percentPixels':100*float(pixels[low:hi+1].sum()/pixels.sum())}
print(json.dumps(data,indent=2))
