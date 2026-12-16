"""Probe submit order and float32 storage with live reference and Python renders."""
from pathlib import Path
import itertools, json, os, subprocess, sys

import numpy as np

sys.path.insert(0, str(Path(sys.argv[1]).resolve()))
import cpu3d
from preview import Preview

def make_scene(rz, gz, rev):
    objects = []
    for i, (z, color) in enumerate([(rz, '#ff0000'), (gz, '#00ff00')]):
        objects.append(dict(id=f"obj_{i+1}", position=[0, 0, z], rotation=[0,0,0], scale=[1,1,1],
                            visible=True, shape=dict(type="box", width=1, height=1, depth=1),
                            material=dict(color=color, emissive=1, specular=0)))
    return dict(camera=dict(yaw=0, pitch=0, distance=4.5, target=[0,0,0]),
                objects=objects[::-1] if rev else objects)

def record(rgb, depth):
    rgb = [int(i) for i in rgb]
    assert rgb[0]!=rgb[1]
    return dict(rgb=rgb,depth=float(depth),winner='red' if rgb[0]>rgb[1] else 'green')

def ranked(z, index):
    # Only finite, positive camera candidates with positive rounded depth are considered here.
    stored = float(np.float32(z))
    above = z > stored
    return (stored,above,index if above else -index)

def check_reduction():
    # Three rounded depths, each approached from below, at, and above its center.
    vals=[float(x)+e for x in np.array([0.24999998,0.25,0.25000003],dtype='f4') for e in (-1e-10,0,1e-10)]
    tests=bad=0
    for seq in itertools.product(vals,repeat=5):
        winner = -1
        stored = 0
        for i,z in enumerate(seq):
            if z>stored:
                winner=i
                stored=float(np.float32(z))
        if max(range(len(seq)),key=lambda i:ranked(seq[i],i))!=winner:
            bad+=1
        tests+=1
    return dict(sequences=tests,wrong=bad)

positions=[(0.,0.),(-1e-9,-2e-9),(1e-9,2e-9),(1e-9,1e-9),(-1e-9,-1e-9),(0.,5e-7)]
scenes=[make_scene(r,g,rev) for r,g in positions for rev in [False,True]]
js=json.loads(subprocess.check_output(["node",str(Path(__file__).with_name("reference.mjs")),sys.argv[2]],
                                      input=json.dumps(scenes),text=True))
rows=[]
for scene,ref in zip(scenes,js,strict=True):
    view=Preview(scene,64,64)
    sample=record(view.frame()[32,32],view.depth[32,32])
    mesh=cpu3d.build(scene)
    row=dict(order=['red' if o['id']=='obj_1' else 'green' for o in scene['objects']],
             positions=[o['position'][2] for o in scene['objects']],reference=ref,preview=sample)
    for backend in ('native','numpy'):
        _,_,_,z,_=cpu3d.camera_pass(mesh,scene['camera'],64,64,backend)
        image=cpu3d.StaticView(scene,64,64,shadows=False,backend=backend).frame()
        row[backend]=record(image.getpixel((32,32)),z[32*64+32])
    zs=[1/(4-z) for z in row['positions']]
    row['rankedWinner']=row['order'][max(range(2),key=lambda i:ranked(zs[i],i))]
    rows.append(row)
print(json.dumps(dict(workers=cpu3d.native.threads(),reduction=check_reduction(),cases=rows),indent=2))
