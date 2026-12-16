"""Compare two pinned colored OBJ files against the upstream JS fast renderer."""
import argparse
import gzip
from hashlib import sha1, sha256
import json
import os
from pathlib import Path
import platform
import resource
import subprocess
import sys
from tempfile import TemporaryDirectory
from time import perf_counter_ns as clock

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent/"castle"))
from check_castle import PIN, ROOT, SIZE, cpu3d, pinned
import preview
from scene_records import prepare_scene

KAI = "f9df5f8c6984ce4cc0b0965e3bb4317f70a2948b"
MODELS = {
    "small": ("kai_r2_round1kit.obj.gz", "5f829255659df18d77f36b7834fd20d096786fb5", 55550, 111084),
    "full": ("kai_r2_final.obj.gz", "f9ec3d4e243449b4518ceef31909429c2148618d", 334644, 668896),
}


def load(directory, model):
    """Only these two verified files have this simple vertex / triangle layout."""
    name, expected, nv, nf = MODELS[model]
    raw = (directory/name).read_bytes()
    if sha1(b"blob "+str(len(raw)).encode()+b"\0"+raw).hexdigest() != expected:
        raise ValueError(f"Use {name} from Kai {KAI}")
    vertices, faces = gzip.decompress(raw).split(b"\nf ", 1)
    values = b" ".join(line[2:] for line in vertices.splitlines() if line.startswith(b"v "))
    data = np.fromstring(values, dtype="f4", sep=" ").reshape(nv, 6)
    triangles = np.fromstring(faces.replace(b"\nf ", b" "), dtype="i8", sep=" ").reshape(nf, 3)-1
    colors = data[:, 3:]
    if not np.isfinite(data).all() or colors.min() < 0 or colors.max() > 1:
        raise ValueError("Invalid vertex or color")
    if triangles.min() < 0 or triangles.max() >= nv:
        raise ValueError("Invalid face")
    return data[:, :3].copy(), triangles, colors.copy()


def scene():
    # A single valid object slot. The factory below supplies all geometry.
    return dict(camera=dict(yaw=0, pitch=3., distance=1.17, target=[0, .503, 0]),
                objects=[dict(id="kai", shape={"type": "box"},
                              material=dict(doubleSided=True, color="#ffffff", specular=.04, shininess=24))],
                environment=dict(light=dict(direction=[.3, .6, .8], color="#ffffff", intensity=.8),
                                 background=dict(top="#cfdbe5", bottom="#f7f6f0"), ground=False, fog=None))


class ColoredPreview(preview.Preview):
    """Benchmark adapter for a single fixed, two-sided mesh with sRGB vertex colors."""
    def __init__(self, model, width=960, height=540):
        vertices, indices, self.colors = model
        records = prepare_scene(scene(), None, lambda _: (vertices, indices), cpu3d.rotation)
        super().__init__(records, width, height)

    def _block(self, records, obj):
        v, faces, attrs = super()._block(records, obj)
        colors = np.floor(self.colors.astype(float)*255+.5)/255
        _, direction, energy, fog, two = self._lighting
        if fog or not two or attrs.shape != (len(colors), 16):
            raise ValueError("Check the benchmark's two-sided vertex layout")
        specular = self._materials[obj.material_id]["specular"]
        for sign, col in ((1, 6), (-1, 12)):
            base, spec = preview._vertex_light(sign*attrs[:, 3:6], colors, 0, specular, direction, energy)
            attrs[:, col:col+3] = base
            attrs[:, col+3:col+4] = spec
        return v, faces, attrs


def run(args, model, tmp):
    start = clock()
    arrays = load(args.models, model)
    load_ns = clock()-start
    for arr, dtype, name in zip(arrays, ("<f4", "<u4", "<f4"), ("positions", "indices", "colors"), strict=True):
        arr.astype(dtype).tofile(tmp/name)
    config = scene()
    (tmp/"config.json").write_text(json.dumps(config))
    subprocess.run(["node", HERE/"reference.mjs", args.upstream.resolve(), str(args.workers)],
                   cwd=tmp, check=True)
    js = json.loads((tmp/"js.json").read_text())
    start = clock()
    player = ColoredPreview(arrays)
    setup = clock()-start
    digest, covered, trials = sha256(), [], []
    for lap in range(-1, 3):
        times = []
        for i in range(36):
            start = clock()
            rgb = player.frame(dict(config["camera"], yaw=i*10))
            times.append(clock()-start)
            if lap < 0:
                rgba = np.fromfile(tmp/f"{i}.rgba", "u1").reshape(*SIZE[::-1], 4)
                depth = np.fromfile(tmp/f"{i}.depth", "<f4").reshape(SIZE[::-1])
                for label, a, b in (("RGB", rgb, rgba[:, :, :3]), ("depth", player.depth, depth)):
                    if not np.array_equal(a, b):
                        raise AssertionError((model, i*10, label, np.count_nonzero(a != b)))
                    digest.update(a)
                covered.append(int(np.count_nonzero(depth)))
        if lap >= 0:
            trials.append(times)
    if min(covered) < 10000:
        raise AssertionError("Unexpectedly little visible geometry")
    paths = ["preview.py", "render_cpu.c", "native_backend.py", "tests/kai/run_kai.py", "tests/kai/reference.mjs"]
    return dict(model=model, vertices=len(arrays[0]), triangles=len(arrays[1]), blob=MODELS[model][1],
                workers=args.workers, size=SIZE, views=36, errors=0, rgb_depth_sha256=digest.hexdigest(),
                coverage=covered, kai=KAI, upstream=PIN, python=platform.python_version(), node=js["node"],
                numpy=np.__version__, affinity=sorted(os.sched_getaffinity(0)),
                load_ns=load_ns, setup_ns=setup, js_ns=js["times"], preview_ns=trials,
                peak_kib=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss,
                native_sha256=sha256(cpu3d.native._PATH.read_bytes()).hexdigest(),
                sources={p: sha256((ROOT/p).read_bytes()).hexdigest() for p in paths})


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("upstream", type=Path, help="alparn/cpu3d checkout")
    p.add_argument("models", type=Path, help="Kai results/round2 folder")
    p.add_argument("output", type=Path)
    p.add_argument("--workers", type=int, choices=[1, 8], required=True)
    args = p.parse_args()
    if args.workers != cpu3d.native.threads():
        p.error("Build with OpenMP and set OMP_NUM_THREADS to match --workers")
    pinned(args.upstream)
    args.output.mkdir(parents=True, exist_ok=True)
    for model in MODELS:
        target = args.output/f"{model}-{args.workers}.json"
        if target.exists():
            p.error("Choose a fresh output directory")
        with TemporaryDirectory() as tmp:
            result = run(args, model, Path(tmp))
        with target.open("x") as f:
            json.dump(result, f, indent=2)
            f.write("\n")
        print(model, args.workers, "36 views matched", flush=True)


if __name__ == "__main__":
    main()
