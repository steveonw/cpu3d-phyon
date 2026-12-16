# Step 04B · Selective preview clipping

A single outside vertex used to trigger a second projection and a rebuild of the entire preview mesh. The new [native loop](../../render_cpu.c) writes a six-bit code alongside its projection. [PreviewBuffer](../../clipping.py) keeps the usable results, checks individual faces only in mixed object ranges and appends the cut polygons. Face submission order is unchanged. The shaded camera keeps the Step 04 algorithm as a reference. The shadow pass still sees the original mesh.

## What changed on Chess

Each entry shows **median / worst trial p95 in milliseconds** for an already prepared preview. The [raw samples and hashes](results.json), [calculated summary](summary.json) and [orbit runs](orbit.json) are from one AMD EPYC 9V74 Linux host. The speed ratio uses the four-decimal medians in the summary.

| Camera or added geometry | Workers | Step 04 | Step 04B | Median ratio |
|---|---:|---:|---:|---:|
| One crossing face | 1 | 9.625 / 16.975 | 4.228 / 8.337 | 2.28× |
| One crossing face | 8 | 9.418 / 35.792 | 2.334 / 3.099 | 4.04× |
| Entire extra face rejected | 8 | 9.255 / 34.828 | 2.415 / 3.752 | 3.83× |
| Unused outside vertex | 8 | 9.187 / 20.609 | 1.353 / 2.245 | 6.79× |
| All 4,096 added faces crossing | 8 | 13.132 / 19.630 | 6.493 / 9.004 | 2.02× |
| Ten close views | 1 | 7.797 / 11.613 | 3.161 / 7.418 | 2.47× |
| Ten close views | 8 | 7.916 / 14.154 | 2.336 / 11.534 | 3.39× |
| Ordinary fixed camera | 8 | 1.228 / 8.841 | 1.346 / 5.166 | 0.91× |
| Ordinary 36-view orbit | 1 | 3.706 / 4.910 | 3.563 / 5.456 | 1.04× |
| Ordinary 36-view orbit | 8 | 1.372 / 2.300 | 1.205 / 1.918 | 1.14× |

**Decision.** Use selective clipping for native preview. The 8-worker fixed camera lost 0.118 ms at the median while the ordinary orbit improved. Slow frames still vary. One worker with 41 of 4,096 added faces crossing saw worst p95 rise from 18.197 to 28.306 ms. The clipped results provide no speed estimate for full shading, Castle animation or other CPUs.

### What the tests hold constant

- [Fixtures](fixtures.py) add a triangle outside the visible image but inside the side guards. Move its vertices between just inside, crossing and fully beyond the far plane. A separate case leaves one outside vertex unreferenced. In the larger fixture, 0, 1, 41, 410, 2,048 or 4,096 of 4,096 added triangles cross. These fractions apply to the extra object. The original 40,224 Chess faces stay in place.
- Fixed views use 768 × 512. The [ten close cameras](../clipping/clip_cases.py) use 256 × 160. Before timing, compare SHA-256 over RGB, float32 depth and int32 original-face IDs for each view across builds, worker limits and processes. All off-screen additions also matched ordinary Chess. Repeat without ownership capture to check ordinary RGB and depth. [Unit tests](../../test_selective.py) compare referenced grids, depths, colors and source ranks directly, including unused, fully rejected, mixed and dense inputs.
- Four pairs of fresh processes per worker limit alternate the build order. Each case has ten warmups and 50 timed calls to `frame`. Report the median of four trial medians and the highest nearest-rank p95, sample 48 of 50. The separate orbit uses three trials, each with one warmup lap and 108 timed frames. Preparation, ID capture, image encoding, tracing and file access are outside the timed calls.
- Single-host timings use Python 3.12.16, NumPy 2.3.5, Pillow 13.0.0 and GCC 14.2 with the default portable build. OpenMP worker counts are limits. The runtime waiting policy stays at its default.

### Where the time and memory went

[Step 04](profile-04.json) and [Step 04B](profile-04b.json) profiles time the Python fallback separately. For one crossing face the median time inside the polygon cuts was 0.187 and 0.153 ms. The remainder of the fallback fell from 8.438 to 0.579 ms. These instrumented runs explain the change. Use the uninstrumented table to compare whole frames. The old fallback covers `project` before grid conversion. The new one covers `PreviewBuffer.clip` including grid conversion.

For the same 8-worker case the highest warm `tracemalloc` peak dropped from 6.48 to 1.85 MiB. The new view also retains about 338 KiB in extra arrays. For close Chess those peaks were 6.65 and 2.01 MiB with 458 KiB retained. Retained bytes count vertex codes, source ranks, range starts and extra space for grid coordinates, depth and colors at the largest cut so far. Warm peaks exclude existing buffers. Neither measure represents full process memory. A scene with many tiny mixed objects still warrants profiling.

## Reproduce

From the project root on Linux with GCC and the dependencies installed, build the baseline in a separate checkout. The benchmark uses a fresh output path and leaves the saved measurements in place.

```sh
set -eu
out=$(mktemp -d)
old="$out/step04"
git clone https://github.com/steveonw/cpu3d-phyon.git "$old"
git -C "$old" checkout --detach 4256c28789d0bc97b0a31a1aee24156a5493e85c
python "$old/build_native.py"
python build_native.py
export OPENBLAS_NUM_THREADS=1 OMP_DYNAMIC=FALSE OMP_NUM_THREADS=8
python check_suite.py --workers 8
python tests/selective/report.py tests/selective/results.json --check tests/selective/summary.json
python tests/selective/run.py "$old" "$out/results.json"
python tests/selective/report.py "$out/results.json" > "$out/summary.json"
python tests/time_identity.py "$old" > "$out/orbit.json"
python tests/selective/profile_stages.py "$old" > "$out/profile-04.json"
python tests/selective/profile_stages.py . > "$out/profile-04b.json"
echo "$out"
```

## Castle projection check

[The probe](check_castle.py) imports geometry and time-zero matrices from the pinned upstream JavaScript through [this exporter](castle.mjs). It bypasses Python shape loading, uses neutral colors and compares native preview with the full Step 04 camera algorithm. At three distances and 36 yaw angles per distance, all 108 depth and source-face maps matched. Every view contained crossing faces. At the saved camera, 149 objects were fully inside, four shared an outside plane and three needed face tests. Of 4,703 faces, 4,566 passed directly, 120 were rejected and 17 needed individual clipping.

A separate orientation check used 47 cylinder recipes and 41 cones modeled as zero-top cylinders. All 1,527 cap normals pointed outward. Preserve the 455 zero-area cone faces for indexing. The subsequent [Step 05A comparison](../castle/README.md) loads Castle directly in Python and checks face order against JavaScript. [Step 05B](../castle/lighting.json) checks lighting without fog. [Step 05C](../castle/fog.json) verifies both fog settings. [Step 05D](../castle/motion.json) verifies moving flags and backward seeking. [Saved counts](castle.json).

Use Node and the checkout from the [live reference guide](../clipping/README.md), with `ref` pointing to the pinned upstream repository.

```sh
for n in 1 8
do
    OMP_NUM_THREADS=$n python tests/selective/check_castle.py "$ref" > "$out/castle-$n.json"
    cmp "$out/castle-$n.json" tests/selective/castle.json
done
```
