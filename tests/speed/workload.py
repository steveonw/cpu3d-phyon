"""Step 09. Fixed CPU3D camera paths and two versions of Kai."""
import hashlib
import json
from pathlib import Path
import sys

import numpy as np

SIZE = (960, 540)
COUNT = 120
SCENES = ('castle', 'chess', 'fair', 'seagrass')
KAI = {'kai-full': 'kai_r2_final.obj.gz', 'kai-compact': '08g/kai-compact.obj.gz'}
CASES = [(s, m) for s in (*SCENES, *KAI) for m in ('preview', 'shaded')] + [('seagrass', 'high')]
# Backward seek, endpoint and first pose, a long seek, fractional time and a repeat.
EXTRA = (17, 120, 0, 117, 2.5, 2.5)
ROOT = Path(__file__).resolve().parents[2]


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def engine(folder):
    sys.path.insert(0, str(folder.resolve()))
    import cpu3d as c
    import preview
    import kit_render
    if Path(c.__file__).resolve().parent != folder.resolve() or c.native.threads() != 8:
        raise RuntimeError('Use a clean process with an eight-worker native build')
    return c, preview, kit_render


class Workload:
    def __init__(self, root, kit, scene, mode):
        self.c, self.preview, adapter = engine(root)
        self.scene, self.mode = scene, mode
        self.static = scene in KAI
        if self.static:
            sys.path.insert(0, str((kit/'kit').resolve()))
            from render import read_archive
            path = kit/'results/round2'/KAI[scene]
            self.base = adapter.kai_scene(None, arrays=read_archive(path))
            self.duration = 12.
        else:
            path = root/(scene+'.json')
            doc = json.loads(path.read_bytes())
            self.base = self.c.prepare(doc)
            self.duration = doc['animation']['duration']
        self.path = path

    def time(self, slot):
        return self.duration * slot / COUNT

    def camera(self, t):
        if self.static:
            return dict(yaw=t*360/self.duration, pitch=3., distance=1.17, target=[0., .503, 0.])
        return self.c.camera_at(self.base, t)

    def player(self, fresh_time=None):
        if self.mode == 'preview':
            return self.preview.Preview(self.base, *SIZE, time=fresh_time,
                                        optimize_orbit=fresh_time is None)
        kwargs = dict(backend='native', atmosphere='high' if self.mode == 'high' else 'off')
        if self.static or fresh_time is not None:
            return self.c.StaticView(self.base, *SIZE, time=fresh_time, **kwargs)
        return self.c.AnimatedView(self.base, *SIZE, **kwargs)

    def draw(self, view, t, *, buffers=False, fresh=False):
        cam = self.camera(t)
        frame = view.frame_with_buffers if buffers else view.frame
        if self.static or fresh:
            return frame(cam)
        if self.mode == 'preview':
            return frame(cam, time=t)
        return frame(t, cam)

    def manifest(self):
        times = [self.time(i) for i in range(COUNT)]
        return dict(scene=self.scene, mode=self.mode, duration=self.duration, size=SIZE,
                    triangles=len(self.base.faces), workers=self.c.native.threads(),
                    input_sha256=sha(self.path), times=times,
                    cameras=[self.camera(t) for t in times])
