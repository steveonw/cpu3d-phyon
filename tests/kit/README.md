# Step 08B · Reconstruction kit

[Renderer](../../kit_render.py) · [Model kit](https://github.com/steveonw/text-and-jpeg-reffence-to-3d-model) · [17 tests](../../test_kit.py) · [Per-view results](results/views.json) · [Builds](results/suite.json) · [Demo generator](animate.py)

![Kai and mug comparisons](../../docs/kit.png)

## Run a job

Use Python 3.10 or newer and a GCC-compatible compiler. See [installation checks](../install/README.md). The examples below use the native CPU preview. They need no JavaScript installation or depth network.

```sh
# In cpu3d-phyon
python -m pip install .
cpu3d-kit mug out/mug/gt --buffers
git clone https://github.com/steveonw/text-and-jpeg-reffence-to-3d-model ../kit
cd ../kit
python kit/kai_view.py replay --archive results/round1/kai_round1.obj.gz
python kit/r2_shots.py results/round2/kai_r2_final.obj.gz out/demo 1,10,18 --turn 72 --buffers
python kit/render.py mug
```

As of Step 08B.1, the kit uses the installed Python package by default. Developers can set `CPU3D_PYTHON` to a built source checkout. Use `--renderer node` without `--buffers` for the original scripts with Node and a checkout of alparn/cpu3d. The kit also accepts the original NPZ files. A kit NPZ contains V, F and C. It reverses the second and third triangle indices on JSON export. The colored OBJ archives already use render order. Their published vertex precision may differ from a fresh reconstruction.

For existing jobs use these commands from the directory where the job was created. Model and output paths are relative to the working directory.

```sh
cpu3d-kit round1 out/round1/replay_model.json out/other
cpu3d-kit round2 out/demo/job.json --buffers
```

## Data contract

- Each model JSON has flat `positions`, `indices` and `colors` arrays. Supply XYZ positions, zero-based triangle indices and one RGB triple per vertex in [0, 1]. The Round 2 job has `model`, `out`, integer `W` and `H`, plus `shots`. Each shot uses a simple filename stem in `name`, an eye in `pos`, a `target` and a vertical `fov` in degrees.
- Round 1 uses 512 × 640, near 1, far 30 and a 7.4° lens. Round 2 uses the job dimensions, near 1 and far 200. Keep the kit's calibrated perspective approximation, including the tiny Z offset at R2-18 that fixes the top view's roll. See the [original camera checks](../camera/README.md).
- Both Kai paths use a white, two-sided vertex-colored mesh, Gouraud shading, separate lights for each round and no fog. The mug uses a hollow lathed body and swept handle with per-face color, near 0.1 and far 20. Its output includes `mug.obj`, `cameras.json` and 12 pairs of RGBA PNGs and depth files in `views/`.
- `--buffers` also writes a column-major view and projection matrix for each camera in `matrices.json`, a white-on-black `.mask.png` and little-endian float32 `.depth` files alongside the images. Reshape the raw depth as (height, width). Zero means background. Divide one by a positive sample to get forward distance along the camera axis. The masks come from the winning faces and are checked independently against the depth buffer.

```python
import numpy as np
from PIL import Image

inverse = np.fromfile("out/demo/R2-10.depth", "<f4").reshape(640, 640)
distance = np.divide(1, inverse, where=inverse > 0, out=np.full_like(inverse, np.nan))
mask = np.asarray(Image.open("out/demo/R2-10.mask.png")) > 0
assert np.array_equal(mask, inverse > 0)
```

**Reference depth.** The kit's original 1280 × 1280 orthographic PNGs use unsigned 16-bit codes. Zero is background. For other pixels `(float(q) - 32768) / 54500` gives signed distance toward the camera relative to that view's origin, in Kai height units. The R2-01 check round-tripped all 222,151 foreground codes. Keep these files for the original surface scoring pipeline. A 640 × 640 perspective depth buffer has different coordinates and units.

## Results

Each row was checked at both one and eight Python workers. The [observer](observe.mjs) recorded Node matrices and raw depth after each original draw. The [comparison](check_kit.py) decoded the actual output images, compared masks against Node depth greater than zero, and checked that Python's winning faces and depth agreed.

| Model | Triangles | Views | Positions per run | Changed RGBA / depth / mask pixels |
|---|---:|---:|---:|---:|
| Round 1 archive | 99,124 | 82 | 26,869,760 | 0 / 0 / 0 |
| Round 2 image-only reconstruction | 111,084 | 98 | 40,140,800 | 0 / 0 / 0 |
| Round 2 calibrated reconstruction | 668,896 | 98 | 40,140,800 | 0 / 0 / 0 |
| Mug | 10,940 | 12 | 1,769,472 | 0 / 0 / 0 |
| **Total** | | **290** | **108,920,832** | **0 / 0 / 0** |

Round 1 includes eight input angles, two new angles and a 72-frame turntable. Each Round 2 model uses 26 camera entries, including repeated clay angles, and 72 turntable views. The largest absolute camera matrix error was 2.84 × 10⁻¹⁴ against a 1 × 10⁻¹³ tolerance. The mug OBJ has identical triangle indices and a maximum coordinate difference below 6 × 10⁻¹⁸. The Round 1 comparison and face sheets matched as well. These checks establish agreement on the same input meshes. They do not measure speed or improve the kit's reconstruction scores.

A separate small NPZ exercise compared the original kit at [f9df5f8](https://github.com/steveonw/text-and-jpeg-reffence-to-3d-model/tree/f9df5f8c6984ce4cc0b0965e3bb4317f70a2948b), the explicit Node option and the Python default. Both paths matched the original 95 outputs, including 92 decoded PNGs. The [kit tests](https://github.com/steveonw/text-and-jpeg-reffence-to-3d-model/blob/main/tests/test_render.py) check NPZ conversion, color filling, archives, cameras and selection.

## Reproduce

Use the kit checkout above and the pinned JavaScript sources below. Run from the Python renderer root on a POSIX system with Node supporting `--import` (tested with Node 24). The live comparison uses temporary kit directories. It leaves existing kit renders alone.

```sh
git clone https://github.com/alparn/cpu3d ../upstream
git -C ../upstream checkout 122de8a48c802065fd8a606f075f2939429d155e
export OPENBLAS_NUM_THREADS=1 OMP_DYNAMIC=FALSE OMP_WAIT_POLICY=PASSIVE
python build_native.py  # for the source-tree unit tests
python -m unittest -v test_kit
for n in 1 8
do
  OMP_NUM_THREADS=$n python tests/kit/check_kit.py ../upstream ../kit --workers "$n" --installed --output "views-$n.json"
done
cmp views-1.json views-8.json
# Install SciPy for the kit's NPZ color-fill test
python -m unittest discover -s ../kit/tests -v
# Optional demo with FFmpeg, libx264 and DejaVu Sans
python tests/kit/animate.py ../kit cpu3d-08b.mp4 --poster kit.png
```

The 18-second demo adds an orbit around the mug outside the 12 verification views. Its depth colors show camera distance normalized over foreground pixels per frame. The raw files retain their original reciprocal depth values.

[Other 36-angle Kai checks](results/kai) · [Original gallery](../gallery/results/audit.json) · [Shadow stability](../stability/README.md) · [Next step](../../AI_HANDOFF.md#step-08c-checks)

### Frozen-reference alternative

With the exact archived inputs and a built native renderer, compare the Python RGBA/depth hashes against the preserved Step 08B reference; no live Node checkout is required. This is a buffer regression check, not a new upstream-render or independent camera-matrix comparison. The default requires all 290 views; use explicit `--cases` for a labeled partial run (never advance the dependency pin solely from a partial run).

```sh
OMP_NUM_THREADS=8 OPENBLAS_NUM_THREADS=1 python tests/kit/check_frozen.py ../kit --output frozen-8.json
```
