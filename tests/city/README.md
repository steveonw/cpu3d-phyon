# Step 07B · City

[24-second flight](../../docs/city.mp4) · [Scene JSON](../../city.json) · [All 162 samples](results/city.json) · [Unit tests](../../test_city.py) · [Four builds](results/suite.json)

![City from the opening camera](../../docs/city.png)

The unchanged City scene builds **319 objects, 15,378 vertices and 17,694 triangles**. The 319 instances share 173 geometry recipes and 26 materials. The opening camera sees 240 objects. All 319 appear across the full sweep.

## The two missing parts

![City blimp from behind with all four fins visible](../../docs/city-blimp.png)

The hull, band, fins and gondola share nine position and rotation keys. All four move together from the opening at (27, 29, 0) through (0, 29, 21) at six seconds. Twenty-eight beacons pulse independently. Each seek samples the authored channels at absolute time, including a return from 24 to 6 seconds. The signed rotation keys are interpolated as written.

| Part | Original object ID | Source triangles, zero-based inclusive | Pixels in close1 |
|---|---|---|---:|
| Four fins | obj_318 | 13774–16909, 784 per fin | 5,639 + 1,012 + 4,430 + 3,178 |
| Gondola | obj_319 | 16910–17693 | 1,213 |

The fins are four copies of a rounded box, starting at 45 degrees. The gondola uses a single smooth copy with an offset. Repeated copies keep one parent ID. [Removal tests](../../test_city.py) hide each parent independently and check the affected pixels and new owners. The [live checker](check_city.py) adds ten synthetic comparisons with JavaScript for different segment counts, rounding, axes, negative partial sweeps and nested transforms.

## What matched

The [shared checker](../motion/check_gallery.py) compares the Python preview with the original [JavaScript fast renderer](https://github.com/alparn/cpu3d/tree/122de8a48c802065fd8a606f075f2939429d155e) at 960 × 540. One and eight workers each covered **83,980,800 pixel positions**. The normal JS render supplies RGB and depth. A second pass tags faces and checks depth again. Every winning face maps to an original object and local triangle.

| Check | Samples per worker setting | Result |
|---|---:|---|
| Opening pose, 10-degree yaw steps | 36 | Exact RGB, float32 depth and source face IDs |
| Blimp close-ups | 4 | Exact same three buffers, with separate counts for each fin |
| Camera spline and moving objects | 120 + endpoint + backward seek | Exact cameras and all three buffers |
| Retained shaded mesh against a fresh build | 122 | Same geometry, normals, modes, material IDs and values |
| Retained shaded frames against fresh Python shading | 6 | Exact RGB and matching source faces |

Both new parts match JS local positions, ordered indices and normals exactly. The only tolerance for local positions is 1e-15 on the near-zero Z coordinates of six-segment cylinder cap centers. World vertices and bounds use 1e-12 and transformed normals use 1e-10, with no relative tolerance. **Pixel comparisons are exact.** JavaScript high-quality shading and sustained frame speed are outside this comparison.

[Results](results/city.json) include camera, time, SHA-256 digests, fin counts and a pixel count per object in scene order. At Step 07B, gallery coverage rose from 1,610 to 1,895 of 2,126 recipes. See the [current audit](../castle/gallery.json) and [Phone results](../phone/README.md) for the next 11. The separate [Kai reruns](results/kai/) reproduced [both original model digests](../kai/results/) at one and eight workers. Timings from this shared machine are diagnostic.

## Reproduce

From the project root on Linux, use Python, GCC with OpenMP and Node.js. Allow about 1 GiB of temporary storage for each live check. Running the unit suite and rendering the movie require no JS checkout.

```sh
python -m pip install -r requirements.txt
python build_native.py
export OPENBLAS_NUM_THREADS=1 OMP_DYNAMIC=FALSE OMP_WAIT_POLICY=PASSIVE
work=$(mktemp -d)
git clone https://github.com/alparn/cpu3d.git "$work/js"
git -C "$work/js" checkout --detach 122de8a48c802065fd8a606f075f2939429d155e
for n in 1 8
do
    export OMP_NUM_THREADS=$n
    python check_suite.py --workers "$n"
    python tests/city/check_city.py "$work/js" --workers "$n"
    python tests/station/check_station.py "$work/js" --workers "$n"
done
```

Use `--output` with a new directory to inspect a fresh report and both PNGs. See [motion](../motion/README.md), [Castle](../castle/README.md), [clipping](../clipping/README.md), [Astra](../astra/README.md) and [Kai](../kai/README.md) for the other live checks. The separate Castle 108-view comparison still has four one-step depth differences, with matching RGB and face IDs.

## Render locally

```sh
python preview.py city.json --camera-path --time 12 --width 960 --height 540 -o city-midpoint.png
python cpu3d.py city.json --camera-path --time 12 --width 960 --height 540 -o city-shaded.png
python tests/city/animate.py city-flight.mp4
```

Omit `--camera-path` to hold the scene camera fixed while the objects move. Explicit CLI overrides such as `--yaw` take priority. Python callers can use `cam = cpu3d.camera_at(records, t)` with `preview.frame(cam, time=t)` or `player.frame(t, cam)` on an AnimatedView. The [movie generator](animate.py) uses Python for camera and object sampling. FFmpeg downsamples 720 frames from 1920 × 1080 to 960 × 540 at 30 fps. The movie omits the duplicate endpoint and uses lossy encoding. Use the raw buffers for correctness checks.
