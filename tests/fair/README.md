# Step 07F · Fair

The [unchanged Fair scene](../../fair.json) has 339 objects, 62,738 vertices and 98,046 triangles. Its 202 moving objects include the Ferris wheel, carousel, coaster cars, rockets, fireworks and rising balloons. The camera follows a 24-second spline.

![Python shaded Fair frame at 16 seconds](../../docs/fair-shaded.png)

[Opening preview](../../docs/fair.png) · [Wheel](../../docs/fair-wheel.png) · [Canopy](../../docs/fair-canopy.png) · [Rails](../../docs/fair-rails.png) · [Raw comparisons](results/fair.json) · [Tests](../../test_fair.py) · [Build results](results/suite.json)

## What matched

At **one and eight workers**, all 318 fast preview views matched the original JavaScript RGB, float32 inverse depth and original face IDs exactly. Each run checked 164,851,200 pixel positions at 960 × 540. All 339 objects won pixels in at least one view. The [reference readout](../castle/reference.mjs) uses three color bytes in a separate pass so IDs above 65,535 survive. Tagging must preserve the normal pass's depth.

| Views | Count | Purpose |
|---|---:|---|
| Orbit and details | 40 | 36 ten-degree steps, plus wheel, balloons, canopy and rails |
| Camera path | 122 | 120 evenly spaced times, the 24-second endpoint and a seek back to six seconds |
| Extra key times | 138 | Cover all 157 distinct object key times, including the ones already in the path run |
| Fixed cameras | 18 | Eight wheel views and ten balloon samples, including a reverse seek and a 12-second wrap |

[Playback](check_fair.py) compares vertices, ordered faces, normals, materials and modes to fresh Python builds at all 278 timed samples. Six shaded checkpoints compare native playback with fresh Python draws and the fast face map. The movie uses Python shading with cast shadows. JavaScript high-quality lighting remains a separate target.

## Geometry and motion controls

- **Carousel.** Each canopy object contains 12 copies of a 15° lathe section. Three angular intervals require four columns. Separate vertices close both cuts. Each canopy has 360 vertices and 360 triangles. The two colors alternate around the canopy.
- **Coaster.** Transport the section along 240 points. On returning to the start, distribute the residual roll over the loop and connect the last rim to the first. Each six-sided rail has 2,880 triangles. The eight-sided spine has 3,840. Verify winding and the seam in [the tests](../../test_fair.py).
- **Wheel.** Check all 16 four-part gondolas against their expected world positions. A +15°/s orbit and −15°/s local spin cancel. The remaining sway has a 3° amplitude and a three-second period. Test both tilt directions, quarter turns, a complete turn and a backward seek from a fixed camera.
- **Balloons.** Each travels 32 units in 12 seconds. Apply world translation after orbit and bob. Compute smoothstep gain at each end of the path. Multiply the authored or keyed scale by at least 0.001 and let emission reach zero. Preserve the taller Y scale. The first balloon covers 0, 49 and 189 pixels in the fixed view at 0, 0.72 and 1.44 s.
- **Precision.** Triangle order is exact. Local positions are exact except for cylinder cap center rounding within 1e-15. Two spoke meshes allow local normal differences up to 1e-14. World positions and bounds use 1e-12, world normals 1e-10. Pixel checks have no tolerance.

The [gallery audit](../gallery/README.md) checks all 58 tubes, seven partial revolutions and 51 flow tracks. Engine now builds as well. Its full rendered frames still need an independent comparison. The [Kai orbit results](results/kai/) retained both earlier color and depth hashes. Timing during these checks is unsuitable for speed claims.

## Reproduce

Use Python, GCC with OpenMP and the pinned Node checkout. FFmpeg is optional. The [movie script](animate.py) renders 720 frames at 30 fps, filtering 1920 × 1080 down to 960 × 540. Git contains stills and the generator to keep clones small.

```sh
python -m pip install -r requirements.txt
python build_native.py
export OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=8 OMP_DYNAMIC=FALSE
python -m unittest test_fair test_gallery
python tests/gallery/audit.py
python preview.py fair.json --width 960 --height 540 -o preview-fair.png
python cpu3d.py fair.json --camera-path --time 16 --supersample --width 960 --height 540 --backend native -o shaded-fair.png
python tests/fair/animate.py fair.mp4
```

For the live reference, allow about 2 GiB of temporary disk space. Both runs must reproduce the same saved results. To inspect a candidate separately, use `--output` with a new directory.

```sh
work=$(mktemp -d)
git clone https://github.com/alparn/cpu3d.git "$work/js"
git -C "$work/js" checkout --detach 122de8a48c802065fd8a606f075f2939429d155e
for n in 1 8; do
    OMP_NUM_THREADS="$n" python tests/fair/check_fair.py "$work/js" --workers "$n"
done
```
