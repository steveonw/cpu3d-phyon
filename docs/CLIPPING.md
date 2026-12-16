# Step 04 · Camera clipping

A camera can now move through a scene. Triangles that cross a camera plane keep their visible portion. Objects entirely behind the camera or beyond the far plane leave the sky or other visible geometry intact. This runs by default in preview, native, hybrid and NumPy rendering.

![Four fast preview frames moving from the end of the Chess board between the pieces](close-chess.png)

Four of the ten [close-up Chess views](../tests/clipping/close-chess.json), at camera distances 6, 3.92, 2.45 and 0.6. All ten exercised clipping. Rebuild with `python build_native.py` and restart Python before using the new preview.

## What passed

| Test | Compared positions per worker setting | Result |
|---|---:|---|
| [17 synthetic views](../tests/clipping/verified.json) at 129 × 87 | 190,791 | Preview RGB, inverse camera depth and object IDs matched JavaScript fast. Python source faces and shaded RGB agreed across the applicable paths. |
| [10 close Chess views](../tests/clipping/close-chess.json) at 256 × 160 | 409,600 | Preview RGB and camera depth matched JavaScript fast. Preview, native and NumPy chose the same source face. |
| [36 ordinary Chess views](../tests/identity-03.json) at 768 × 512 | 14,155,776 | Fresh comparison repeated the original result. Preview RGB and depth matched JavaScript fast. All 109 instances remained visible at every angle. |

Both the one- and eight-worker runs matched, including all **600,391** new pixel positions per run. The reference was [alparn/cpu3d at 122de8a](https://github.com/alparn/cpu3d/tree/122de8a48c802065fd8a606f075f2939429d155e). The shaded comparison checks Python implementations against one another. Upstream high mode uses a different lighting model.

![The tilted cyan box crosses the camera plane and reveals the orange box behind it](clipping.png)

The cyan box crosses the near plane. Its surviving fragments keep their original face and object ID. The orange box behind it becomes visible as the nearer surfaces disappear. The cut is open, with no new cap surface.

## How it works

1. [Camera setup](../cpu3d.py) follows the scene camera. For orbit distance `d`, use `max(0.01, d/500)` for near and `max(200, 20*d)` for far. Both boundaries are inclusive. The vertical field of view defaults to 55 degrees. [Position cameras](../tests/camera/README.md) default to near 0.1 and far 200. Either mode accepts explicit clip distances and vertical FOV.
2. [Clipping](../clipping.py) works on undivided coordinates. A triangle completely inside passes through. A shared outside bit rejects it. Crossing edges are cut in near, far, left, right, bottom and top order. The side guard is eight times the normalized view extent, as in the reference. The rasterizer handles the viewport edges.
3. A shared edge uses the same endpoint order in both directions. A vertex on a plane is kept once. Each surviving polygon becomes an ordered triangle fan. Divide by depth and snap to the 1/16-pixel grid only after the cut.
4. The [native preview](../render_cpu.c) lights the original vertices. Uncut frames stay in C. As of [Step 04B](../tests/selective/README.md), outside vertices trigger a range check. Only crossing faces enter the shared polygon cutter. Valid projections stay in place. Shaded paths interpolate world positions and normals, then do perspective correction in the pixel shader. The light still sees the full original mesh.
5. The emitted triangle index decides submission order. The material comes from the original face. `frame_with_ids` returns the original face for picking. Background is −1. `records.source(face)` still resolves the stable object ID and local face.

The low-level `camera_pass` retains its five outputs. The fifth is a source-face map. If you supply a cut frame to an internal shader, use `result.draw_mesh` with `result.pieces` and the returned grid and inverse depths. `result.sources` maps each emitted piece to its original face, or is `None` for the direct path.

## Measured cost

Historical Step 04 measurements in milliseconds per prepared frame. See [the paired Step 04B comparison](../tests/selective/README.md) for current results. Each entry is the median of three trial medians followed by the highest trial p95. The original orbit is a regression check. The close-ups have different dimensions, coverage and geometry in view, so the two workloads cannot isolate the cost of clipping.

| Scene and mode | Worker limit | Step 03B median / p95 | Step 04 median / p95 |
|---|---:|---:|---:|
| Ordinary preview | 1 | 3.748 / 7.150 | 3.805 / 6.757 |
| Ordinary preview | 8 | 1.234 / 1.701 | 1.184 / 1.291 |
| Ordinary shaded | 8 | 10.528 / 14.092 | 10.927 / 15.034 |
| Close preview | 1 | — | 7.404 / 12.869 |
| Close preview | 8 | — | 9.203 / 16.877 |
| Close shaded | 1 | — | 14.296 / 20.139 |
| Close shaded | 8 | — | 11.170 / 17.914 |

At eight workers the ordinary preview stayed within the proposed 3 ms p95 budget in these trials. At one worker it exceeded the 6 ms target. The shaded median rose by 0.399 ms at eight workers. On the close path, one worker gave the lowest preview median. More OpenMP workers cannot parallelize the NumPy clipping stage. Step 04B subsequently reduced this work by reusing the native projections. These single-host timings do not establish a general speedup.

[Raw orbit timings](../tests/timing-04.json) · [Close timing, one worker](../tests/clipping/close-1.json) · [Close timing, eight workers](../tests/clipping/close-8.json) · [Reproduction guide](../tests/clipping/README.md)

## What comes next

[Step 05A](../tests/castle/README.md) verified Castle geometry and the gate and flag masks. [Step 05B](../tests/castle/lighting.json) verified flat lighting, clipped back faces and both shadow windings. [Step 05C](../tests/castle/fog.json) verified fog before interpolation for flat and smooth clipped triangles. [Step 05D](../tests/castle/motion.json) verified motion and backward seeking. [Step 05E](../tests/castle/shadows/checks.json) compared moving shadows to fresh draws, including off-camera casters.
