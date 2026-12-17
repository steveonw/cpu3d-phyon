"""Verify an installed wheel outside the checkout with no Node or JS checkout."""
import argparse
from hashlib import sha256
import json
from pathlib import Path
import shutil
import subprocess
import sys
from tempfile import TemporaryDirectory

from PIL import Image

HERE = Path(__file__).resolve().parent


def verify(kit, temp):
    # Only copy the Python entry points and their inputs. Do not use developer
    # path overrides, the source checkout, the shell or system executables.
    scripts = temp/"kit"
    scripts.mkdir()
    for file in ("render.py", "kai_view.py", "r2_shots.py"):
        shutil.copyfile(kit/"kit"/file, scripts/file)
    data = temp/"data/round2"
    data.mkdir(parents=True)
    shutil.copyfile(kit/"data/round2/cameras.json", data/"cameras.json")
    exe = Path(sys.executable)
    env = dict(PATH=str(exe.parent), OMP_NUM_THREADS="8", OMP_DYNAMIC="FALSE",
               OMP_WAIT_POLICY="PASSIVE", OPENBLAS_NUM_THREADS="1")
    if any(shutil.which(n, path=env["PATH"]) for n in ("node", "nodejs")):
        raise ValueError("Run with an isolated virtual environment")
    probe = """
from pathlib import Path
import importlib.metadata as md
import json, sys
import cpu3d
from cpu3d import Preview, Framer, ShadowCache, StaticView, Dataset, export_dataset
root = Path(cpu3d.__file__).resolve().parent
assert root.is_relative_to(Path(sys.prefix).resolve())
assert cpu3d.native.threads() > 0
assert not list(root.rglob('*.js')) and not list(root.rglob('*.mjs'))
scenes = list(root.glob('*.json'))
assert len(scenes) == 16
for scene in ('phone', 'neon'):
    doc = json.loads((root/(scene+'.json')).read_bytes())
    assert Preview(doc, 96, 64).frame().shape == (64,96,3)
sample = root/"examples"
painted = json.loads((sample/"painted.json").read_bytes())
view = StaticView(painted, 112, 104, False, texture_root=sample)
assert len(view._textures.assets) == 6
assert view.frame().tobytes() == StaticView(painted, 112, 104, False, "numpy", texture_root=sample).frame().tobytes()
batch = export_dataset(painted, "api", width=112, height=104, shadows=False, texture_root=sample)
assert Dataset("api")[0].rgb.tobytes() == view.frame().tobytes()
print(json.dumps(dict(painted_surfaces=6, version=md.version('cpu3d-phyon'), workers=cpu3d.native.threads(),
                      scenes=len(scenes), node_on_path=False)))
"""
    def run(*args):
        return subprocess.check_output(args, env=env, cwd=temp, text=True)

    result = json.loads(run(exe, "-I", "-c", probe))
    run("cpu3d", "--width", "160", "--height", "90", "-o", "chess.png")
    with Image.open(temp/"chess.png") as im:
        assert im.size == (160, 90)
    run("cpu3d-frame", "--help")
    run("cpu3d-kit", "--help")
    source = run(exe, "-I", "-c", "import cpu3d, pathlib; print(pathlib.Path(cpu3d.__file__).parent / 'examples/painted.json')").strip()
    run("cpu3d-dataset", "export", source, "pilot", "--width", "112", "--height", "104",
        "--views", "3", "--seed", "107", "--instance-masks")
    run("cpu3d-dataset", "replay", "pilot", "copy")
    for batch in ("pilot", "copy"):
        verified = json.loads(run("cpu3d-dataset", "verify", batch, "--redraw"))
        assert verified["frames"] == 3 and verified["pixels"] == 3*112*104
    assert (temp/"pilot/manifest.json").read_bytes() == (temp/"copy/manifest.json").read_bytes()
    result["dataset_frames"] = verified["frames"]
    run(exe, "kit/render.py", "mug", "--buffers")
    run(exe, "kit/r2_shots.py", kit/"results/round2/kai_r2_final.obj.gz", "kai",
        "1,10,18", "--buffers")
    run(exe, "kit/r2_shots.py", kit/"results/round2/kai_r2_final.obj.gz", "ortho",
        "1,10,14,18", "--unlit", "--depth-png", "--buffers")
    controls = json.loads((HERE.parent/"ortho/results/cameras.json").read_bytes())
    names = ("R2-01", "R2-10", "R2-14", "R2-18")
    for name in names:
        with Image.open(temp/f"ortho/{name}.png") as im:
            assert im.size == (1280, 1280) and sha256(im.convert("RGB").tobytes()).hexdigest() == controls[name]["unlit"]
        with Image.open(temp/f"ortho/{name}.depth.png") as im:
            assert im.mode == "I;16" and sha256(im.tobytes()).hexdigest() == controls[name]["depth_png"]
        saved = (temp/f"ortho/{name}.depth").read_bytes()
        assert sha256(saved).hexdigest() == controls[name]["inverse_depth"]
    result["orthographic_views"] = len(names)
    reference = json.loads((HERE.parent/"kit/results/views.json").read_bytes())["cases"]
    count = 0
    for case, folder, names in (("mug", temp/"out/mug/gt/views", [f"{i:02d}" for i in range(12)]),
                                ("full", temp/"kai", ["R2-01", "R2-10", "R2-18"])):
        for name in names:
            with Image.open(folder/(name+".png")) as im:
                actual = sha256(im.tobytes()+(folder/(name+".depth")).read_bytes()).hexdigest()
            if actual != reference[case]["views"][name]["rgba_depth_sha256"]:
                raise AssertionError((case, name, actual))
            count += 1
    result.update(verified_views=count, commands=["cpu3d", "cpu3d-frame", "cpu3d-kit", "cpu3d-dataset"])
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("kit", type=Path)
    args = parser.parse_args()
    with TemporaryDirectory() as tmp:
        print(json.dumps(verify(args.kit.resolve(), Path(tmp)), indent=2))
