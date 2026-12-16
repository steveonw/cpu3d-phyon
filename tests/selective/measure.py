"""One process, one renderer revision, fixed cameras. Called by run.py."""
from hashlib import sha256
import json
from pathlib import Path
import platform
import sys
from time import perf_counter_ns
import tracemalloc

import numpy as np

HERE = Path(__file__).resolve().parent
ROOT = Path(sys.argv[1]).resolve()
sys.path[:0] = [str(ROOT), str(HERE.parent / "clipping")]
import cpu3d
from preview import Preview
from clip_cases import close_cameras
from fixtures import offscreen


def digest(*arrays):
    h = sha256()
    for value in arrays:
        h.update(value)
    return h.hexdigest()


def sample(p, cams, ref):
    hashes = []
    for cam in cams:
        rgb, ids = p.frame_with_ids(cam)
        hashes.append(digest(rgb, p.depth, ids.faces))
        if ref and hashes[-1] != ref:
            raise ValueError("Off-screen fixture changed RGB, depth or ownership")
        before = digest(rgb, p.depth)
        if digest(p.frame(cam), p.depth) != before:
            raise ValueError("Winner capture changed the render")
    for i in range(10):
        p.frame(cams[i % len(cams)])
    times = []
    for i in range(50):
        cam = cams[i % len(cams)]
        start = perf_counter_ns()
        p.frame(cam)
        times.append(perf_counter_ns()-start)
    # Measure traced allocation separately, outside the timed sequence.
    tracemalloc.start()
    for cam in cams:
        p.frame(cam)
    peak = tracemalloc.get_traced_memory()[1]
    tracemalloc.stop()
    extra = 0
    if hasattr(p, "_buffer"):
        b = p._buffer
        extra = b.codes.nbytes + b.source.nbytes + b.starts.nbytes
        extra += (len(b.grid)-len(p._vertices))*48
    return dict(checks=hashes, faces=len(p._faces), vertices=len(p._vertices),
                samples_ns=times, peak_bytes=peak, retained_array_bytes=extra)


def main():
    if cpu3d.native.threads() != int(sys.argv[2]):
        raise ValueError("Wrong worker limit")
    doc = json.loads((ROOT/"chess.json").read_text())
    ordinary = Preview(doc)
    fixed = sample(ordinary, [None], None)
    ref = fixed["checks"][0]
    rows = dict(chess=fixed)
    for key in ("inside", "unused", "crossing", "rejected"):
        rows[key] = sample(offscreen(doc, key, crossing=int(key == "crossing")), [None], ref)
    for count in (0, 1, 41, 410, 2048, 4096):
        rows[f"batch-{count}"] = sample(offscreen(doc, "batch", 4096, count), [None], ref)
    rows["close"] = sample(Preview(doc, 256, 160), close_cameras(), None)
    files = ["render_cpu.c", "preview.py", "cpu3d.py", "clipping.py", "scene_records.py",
             "native_backend.py", "chess.json", "build_native.py"]
    if (ROOT/"validation.py").exists():
        files.append("validation.py")
    hashes = {f: digest((ROOT/f).read_bytes()) for f in files}
    hashes["binary"] = digest(cpu3d.native._PATH.read_bytes())
    print(json.dumps(dict(python=platform.python_version(), numpy=np.__version__,
                          hashes=hashes, rows=rows)))


if __name__ == "__main__":
    main()
