# Step 07E · Kai cameras

For the integrated Round 1, Round 2 and mug commands, use the [Step 08B guide](../kit/README.md). This page records the earlier camera experiment.

The two frames show the same calibrated mesh from the same azimuth. Moving the target from the body to the head and narrowing the lens changes the framing.

| R2-02 · Full body, 2.24248° | R2-10 · Head, 0.45585° |
|---|---|
| ![Full body at 45 degrees](../../docs/kai-body.png) | ![Head at 45 degrees](../../docs/kai-head.png) |

## Render from the kit

Use the [pinned kit](https://github.com/steveonw/text-and-jpeg-reffence-to-3d-model/tree/f9df5f8c6984ce4cc0b0965e3bb4317f70a2948b). The [sample](render_kit.py) only needs its calibration and the requested compressed OBJ. Run these commands from the Python renderer root with a compiler and a fresh output directory.

```sh
work=$(mktemp -d)
git clone https://github.com/steveonw/text-and-jpeg-reffence-to-3d-model.git "$work/kit"
git -C "$work/kit" checkout --detach f9df5f8c6984ce4cc0b0965e3bb4317f70a2948b
python -m pip install -r requirements.txt
python build_native.py
export OMP_NUM_THREADS=8 OPENBLAS_NUM_THREADS=1 OMP_DYNAMIC=FALSE
python tests/camera/render_kit.py "$work/kit" "$work/full" --model full --views 2 10
python tests/camera/render_kit.py "$work/kit" "$work/small" --model small --views 1 14 18
```

This runs without Node. The adapter checks the original calibration and the [two known model hashes](../kai/run_kai.py). It uses the kit's two-sided material, vertex colors, neutral background and hemisphere lighting. General import and reconstruction still belong to the model kit.

### Camera conventions

- The [source calibration](https://github.com/steveonw/text-and-jpeg-reffence-to-3d-model/blob/f9df5f8c6984ce4cc0b0965e3bb4317f70a2948b/data/round2/cameras.json) is orthographic at 1280 × 1280. X points right in front view, Y up and Z toward the front camera. The image Y axis points down. One unit is the full height.
- The kit's [shot builder](https://github.com/steveonw/text-and-jpeg-reffence-to-3d-model/blob/f9df5f8c6984ce4cc0b0965e3bb4317f70a2948b/kit/r2_shots.py) uses a perspective approximation at 640 × 640. For scale `s` and image center `(cx, cy)`, target is `origin + right*(640-cx)/s + down*(640-cy)/s`. Add `30*toward_camera` for position. Vertical FOV in degrees is `2*degrees(atan(640/s/30))`.
- The [kit renderer](https://github.com/steveonw/text-and-jpeg-reffence-to-3d-model/blob/f9df5f8c6984ce4cc0b0965e3bb4317f70a2948b/kit/r2_render.mjs) supplies near 1 and far 200. Pass a kit job shot to either Python renderer as `dict(shot, near=1, far=200)`. The name is metadata. The `pos` field is an alias for `position`. The output depth stores reciprocal view distance. It uses different units from the calibration's signed 16-bit depth PNG.
- The [reference Camera](https://github.com/alparn/cpu3d/blob/122de8a48c802065fd8a606f075f2939429d155e/src/renderer.js) defaults to Y up. Keep the tiny Z component in R2-18. For an exactly overhead shot looking down Y use `up=[0,0,-1]`. Crossing the up and back vectors determines screen right.

## What matched

[34 reference cameras](results/cameras.json) × two meshes at each of one and eight Python workers. The serial JavaScript renderer independently rebuilt the 26 kit shots, including eight repeated clay viewpoints. Eight controls cover 640 × 360 and 360 × 640, camera roll, exact and near-vertical views, and cuts by the near plane, far plane and both planes. Each worker setting checked **24,985,600 pixel positions**. Preview RGB, float32 inverse depth and original face numbers matched exactly.

| Mesh | Triangles | Faces crossing both-plane test slab, counted by the JS clipper | Saved digests |
|---|---:|---:|---|
| Image-only | 111,084 | 4,735 | [Small](results/small.json) |
| Calibrated | 668,896 | 11,925 | [Full](results/full.json) |

The [JS readout](reference.mjs) records the camera matrices, then tags the original triangle in 24 bits on a separate pass. Tagging must preserve depth. The [checker](check_camera.py) compares both matrices at 1e-13 relative and absolute tolerance. It compares the three output arrays without tolerance. On R2-01, R2-10, R2-18, portrait and both-cut, the native and NumPy shaded RGB matched each other with shadows off. Both retained the JS fast face IDs. High-quality JS shading remains a separate target.

The [36-angle orbit runs](results/kai/) kept the [Step 06B](../kai/README.md) color and depth hashes. Timings collected during regression work are unsuitable for speed claims.

## Reproduce the comparison

Use the previous shell variables. Node is needed for the independent reference. Both worker counts must reproduce the same saved results. To collect candidate results separately, add `--output` with a fresh directory.

```sh
git clone https://github.com/alparn/cpu3d.git "$work/js"
git -C "$work/js" checkout --detach 122de8a48c802065fd8a606f075f2939429d155e
for n in 1 8; do
  OMP_NUM_THREADS="$n" python tests/camera/check_camera.py "$work/js" "$work/kit" --workers "$n"
done
python -m unittest test_camera
```

The [offline tests](../../test_camera.py) use the saved matrices and sample frames plus synthetic geometry. They run in the [four build jobs](results/suite.json) without either external checkout. The full mesh comparison is a separate live check.
