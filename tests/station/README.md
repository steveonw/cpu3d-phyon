# Step 07A · Station

[45-second movie](../../docs/station.mp4) · [Original scene](../../station.json) · [Per-view results](results/station.json) · [Gallery audit](../castle/gallery.json) · [Test matrix](results/suite.json)

![Station at the original opening camera](../../docs/station.png)

The unchanged example builds **37 objects, 11,313 vertices and 18,876 triangles** from 19 geometry recipes and 10 materials. Two spheres form the hub and planet. Four tori form the rings. One indexed mesh holds 400 individual stars. In all, 1,610 of 2,126 gallery object recipes build, up from 1,465. Chess, Castle and Station now build completely. City is next at 317 of 319.

## What matched

At 960 × 540 with one and eight OpenMP workers, the [live checker](check_station.py) compared the fast preview with [JavaScript 122de8a](https://github.com/alparn/cpu3d/tree/122de8a48c802065fd8a606f075f2939429d155e). It checks the upstream sources, all gallery JSON files and the bundled Station file before rendering.

| Test | Samples per worker setting | Result |
|---|---:|---|
| Camera orbit at time zero | 36 | Exact RGB, float32 depth and original face IDs |
| Animated scene with camera spline | 120 + endpoint + backward seek | Exact RGB, depth and IDs |
| Object coverage | 158 × 37 | Pixel count per instance matches the JavaScript owner map |
| Retained shaded playback | 122 | Fresh positions, indices, normals, materials, flags and flat normals match |
| Full shaded draws with shadows | 6 | Exact Python RGB versus fresh shading, exact owners versus JS fast |

Each worker setting covers 81,907,200 pixel positions. All 37 objects are visible in the opening view. The [report](results/station.json) records the camera, time, SHA-256 digests and visible pixel counts in original object order for every sample. The fast pass compares color and depth to an untouched JavaScript draw. A separate tagged pass checks original face IDs and must preserve depth.

**Geometry tolerance.** Local positions and ordered indices match exactly apart from the X coordinates of two cylinder cap centers on the existing spine. The residual from averaging a ring was 1.11 × 10⁻¹⁷ units. Only those two coordinates allow 10⁻¹⁵. Local smooth normals match exactly. The absolute limits are 10⁻¹² for transformed positions and bounds, and 10⁻¹⁰ for transformed normals. Pixel comparisons allow no differences.

**Camera and motion.** Python evaluates the object's orbit, bob and pulse at an absolute time. Bob translates along a normalized world axis after orbit. Pulse scales the authored emission per instance. The shared material stays unchanged. The test and [movie generator](station.py) call the upstream `cameraAt` for the spline and pass explicit cameras to Python. The Python renderer still needs a general camera keyframe evaluator. The 45-second movie uses 1,350 Python previews at 1920 × 1080, downsampled to 960 × 540 at 30 fps. Playback speed is independent of rendering speed.

## Mesh contract

- `sphere` defaults to radius 0.5, 32 segments and 16 rings. Keep both pole rims and the original face order.
- `torus` lies in XZ. Defaults are radius 0.5, tube radius 0.15, 48 segments and 16 sides. Join both seams and preserve outward winding.
- `mesh` requires flat xyz `positions` and zero-based triangle `indices`. Keep input order, unused vertices and shared corners. Require nonempty triples, finite float32-compatible positions, integer indices in range, at most 1,000,000 triangles and at most 3,000,000 vertices. Check hidden objects too.
- The optional `colors` array extends the Python JSON recipe. It contains one flat sRGB triple in [0, 1] per vertex. The upstream JSON recipe takes positions and indices only. Its lower-level Geometry API supports colors, as tested by [Kai](../kai/README.md). Station's stars use a material. The fast path lights quantized colors before clipping. The shaded path clips linear colors and uses perspective-correct interpolation. Both keep original face and object IDs.

The [unit suite](../../test_station.py) covers invalid recipes, seams, winding, backward seeks, clipping, picking, shared meshes, supplied colors, animated emissions and the native and NumPy paths. Both Kai models use the shared preview lighting code. Their [new checks](results/kai/) matched the [Step 06B RGB and depth digests](../kai/results/) across all 36 angles at one and eight workers. Treat the timings as diagnostic. These runs shared the host with other tests.

## Reproduce

Run from the project root with GCC and OpenMP, Node.js and Git. Live Station comparisons use about 1 GiB of temporary storage. The local unit tests need no upstream checkout. FFmpeg is needed only for the movie.

```sh
set -eu
python -m pip install -r requirements.txt
python build_native.py
work=$(mktemp -d)
git clone https://github.com/alparn/cpu3d.git "$work/js"
git -C "$work/js" checkout --detach 122de8a48c802065fd8a606f075f2939429d155e
export OPENBLAS_NUM_THREADS=1 OMP_DYNAMIC=FALSE OMP_WAIT_POLICY=PASSIVE
for n in 1 8; do
    export OMP_NUM_THREADS=$n
    python -m unittest test_station
    python tests/station/check_station.py "$work/js" --workers "$n"
    python tests/motion/check_motion_scenes.py "$work/js" --workers "$n"
    python tests/castle/check_shadows.py --workers "$n"
    python tests/castle/check_castle.py "$work/js" --workers "$n"
done
python tests/station/station.py "$work/js" "$work/station.mp4"
```

To inspect new results, pass `--output` with a new directory to the live Station checker. For the dense mesh rerun follow the [Kai instructions](../kai/README.md). For a still without Node.js run `python preview.py station.json --width 960 --height 540 -o preview-station.png`.
