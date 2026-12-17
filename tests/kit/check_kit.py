"""Run both kit renderers in scratch and compare every pixel and camera."""
import argparse
from hashlib import sha1, sha256
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
from tempfile import TemporaryDirectory

import numpy as np
from PIL import Image

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(HERE.parent/"castle"))
from check_castle import pinned, PIN, cpu3d

ARCHIVES = {"round1": "results/round1/kai_round1.obj.gz",
            "small": "results/round2/kai_r2_round1kit.obj.gz",
            "full": "results/round2/kai_r2_final.obj.gz"}
BLOBS = {ARCHIVES["round1"]: "a28986a2a4f37247f6b790d2630063e8705e1273",
         ARCHIVES["small"]: "5f829255659df18d77f36b7834fd20d096786fb5",
         ARCHIVES["full"]: "f9ec3d4e243449b4518ceef31909429c2148618d",
         "kit/gt.mjs": "c86944995754c8f407392950dc5ec1743a406e60",
         "kit/kai_render.mjs": "fd00eb07fbaeb6dcd10729137dabefa8b82d2c6e",
         "kit/r2_render.mjs": "9e228facb18592aba5b7b6f56607280e5c420c45",
         "data/round2/cameras.json": "5ad43c2439ca5f3a2aaeff4964367138b89f3cc8"}


def require(ok, *detail):
    if not ok:
        raise AssertionError(detail)


def check_sources(kit, upstream):
    pinned(upstream)
    for name, blob in BLOBS.items():
        data = (kit/name).read_bytes()
        require(sha1(b"blob %d\0" % len(data)+data).hexdigest() == blob, "kit source", name)


def decode_reference(q):
    """Signed orthographic depth in height units, relative to the calibration origin."""
    if q.dtype != np.uint16:
        raise ValueError("Expected the kit's uint16 reference PNG")
    return np.where(q > 0, (q.astype(float)-32768)/54500, np.nan)


def png_control(kit):
    with Image.open(kit/"data/round2/depth/R2-01.png") as im:
        q = np.asarray(im, dtype=np.uint16)
    depth = decode_reference(q)
    valid = np.isfinite(depth)
    require(q.shape == (1280, 1280) and valid.any() and not valid.all(), "reference image")
    np.testing.assert_array_equal(np.rint(depth[valid]*54500+32768), q[valid])
    return dict(size=list(q.shape), valid=int(valid.sum()), min=float(np.nanmin(depth)),
                max=float(np.nanmax(depth)), roundtrip_errors=0)


def run(case, work, kit, upstream, python, installed):
    work.mkdir(parents=True)
    shutil.copytree(kit/"kit", work/"kit", ignore=shutil.ignore_patterns("__pycache__"))
    (work/"data").symlink_to(kit/"data", target_is_directory=True)
    env = dict(os.environ, CPU3D=str(upstream), CPU3D_PYTHON=str(ROOT))
    if installed:
        env.pop("CPU3D_PYTHON", None)
        env.pop("PYTHONPATH", None)
        if python:
            env.pop("CPU3D", None)
            env["PATH"] = str(work)
    if case == "mug":
        cmd = ["kit/render.py", "mug"]
        sub = "out/mug/gt/views"
    elif case == "round1":
        cmd = ["kit/kai_view.py", "test", "--archive", kit/ARCHIVES[case]]
        sub = "out/round1/render_test"
    else:
        cmd = ["kit/r2_shots.py", kit/ARCHIVES[case], "out",
               ",".join(map(str, range(1, 27))), "--turn", "72"]
        sub = "out"
    if python:
        cmd.append("--buffers")
    else:
        cmd.extend(["--renderer", "node"])
        # Observe the original Node renderer without replacing its rendering.
        env.update(NODE_OPTIONS="--import="+(HERE/"observe.mjs").as_uri(),
                   KIT_OBSERVATIONS=str(work))
    subprocess.run([sys.executable, *cmd], cwd=work, env=env, check=True)
    return work/sub


def image(path):
    with Image.open(path) as im:
        return np.array(im)


def compare_mug(a, b):
    ca, cb = [json.loads((p.parent/"cameras.json").read_text()) for p in (a, b)]
    require(len(ca) == len(cb) == 12, "mug cameras")
    for x, y in zip(ca, cb):
        np.testing.assert_allclose(x.pop("position"), y.pop("position"), atol=1e-14, rtol=0)
        require(x == y, "mug metadata")
    def obj(path, label):
        lines = (path.parent/"mug.obj").read_text().splitlines()
        return np.array([s.split()[1:] for s in lines if s.startswith(label)], float)
    np.testing.assert_array_equal(obj(a, "f "), obj(b, "f "))
    av, bv = obj(a, "v "), obj(b, "v ")
    np.testing.assert_allclose(av, bv, atol=1e-14, rtol=0)
    return float(np.abs(av-bv).max())


def compare(case, tmp, kit, upstream, installed):
    ref = run(case, tmp/"node", kit, upstream, False, installed)
    py = run(case, tmp/"python", kit, upstream, True, installed)
    records = [json.loads(s) for s in (tmp/"node/frames.jsonl").read_text().splitlines()]
    matrices = json.loads((py/"matrices.json").read_text())
    w, h, count = {"round1": (512, 640, 82), "mug": (384, 384, 12)}.get(case, (640, 640, 98))
    names = {p.stem for p in ref.glob("*.png")}
    require(len(records) == len(matrices) == count and set(matrices) == names, case, "names")
    summary = dict(size=[w, h], vertices=sum(records[0]["vertices"]),
                   triangles=sum(records[0]["triangles"]), pixels=w*h*count)
    if case == "mug":
        summary["obj_max_error"] = compare_mug(ref, py)
    if case == "round1":
        for end in ("face", "compare"):
            np.testing.assert_array_equal(*(image(p.parent/f"test_{end}.png") for p in (ref, py)))
    if case in ("small", "full"):
        job = json.loads((py/"job.json").read_text())
        require(job == json.loads((ref/"job.json").read_text()), "round 2 jobs")
        top = job["shots"][17]
        require(top["name"] == "R2-18" and top["pos"][2] != top["target"][2], "top tilt")
    rows = {}
    for i, (name, cam) in enumerate(matrices.items()):
        color, actual = (image(p/(name+".png")) for p in (ref, py))
        require(color.shape == actual.shape == (h, w, 4), case, name, "RGBA")
        d = np.fromfile(tmp/"node"/f"{i}.depth", "<f4").reshape(h, w)
        z = np.fromfile(py/(name+".depth"), "<f4").reshape(h, w)
        if case == "mug":
            np.testing.assert_array_equal(d.ravel(), np.fromfile(ref/(name+".depth"), "<f4"))
        mask = image(py/(name+".mask.png"))
        require(mask.shape == d.shape and np.isfinite(z).all() and np.all(z >= 0), name)
        np.testing.assert_array_equal(mask, (z > 0).astype("uint8")*255)
        est = {k: float(np.max(np.abs(np.subtract(cam[k], records[i][k]))))
               for k in ("view", "projection")}
        row = dict(covered=int((d > 0).sum()), matrix_max_error=est,
                   color_pixels=int((color != actual).any(2).sum()), depth_pixels=int((d != z).sum()),
                   mask_pixels=int(((d > 0) != (mask > 0)).sum()),
                   rgba_depth_sha256=sha256(actual.tobytes()+z.tobytes()).hexdigest())
        rows[name] = row
        require(row["covered"] and max(est.values()) <= 1e-13 and
                row["color_pixels"] == row["depth_pixels"] == row["mask_pixels"] == 0,
                case, name, row)
    print(case, count, summary, flush=True)
    return dict(**summary, views=rows)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("upstream", type=Path)
    parser.add_argument("kit", type=Path)
    parser.add_argument("--workers", type=int, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--installed", action="store_true",
                        help="Use the installed wheel with an empty executable search path for Python jobs")
    args = parser.parse_args()
    kit, upstream = args.kit.resolve(), args.upstream.resolve()
    if args.installed:
        probe = "from cpu3d import native; print(native.threads())"
        workers = int(subprocess.check_output([sys.executable, "-I", "-c", probe]))
    else:
        workers = cpu3d.native.threads()
    require(args.workers > 0 and workers == args.workers, "native workers")
    check_sources(kit, upstream)
    report = dict(cpu3d=PIN, inputs=BLOBS, reference_png=png_control(kit), cases={})
    for case in ("mug", *ARCHIVES):
        with TemporaryDirectory() as folder:
            report["cases"][case] = compare(case, Path(folder), kit, upstream, args.installed)
    args.output.write_text(json.dumps(report, indent=2)+"\n")


if __name__ == "__main__":
    main()
