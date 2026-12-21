# CPU3D renderer experiments — session checkpoint, 21 December 2026

**Status: the bounded experimental run is complete and recorded. Research only, not a release or a replacement renderer.** CPU3D Hybrid v1.0 remains the frozen production skill: parts first, locally carved inserts, named editable modules, original clean Studio CPU rasterizer for previews. The production CPU3D Python engine, original Studio raster, GLB assets and H/NS evidence gates were not modified. No further research or integration is automatically authorized just because this checkpoint exists. The next session should read this page before proposing more tests.

## Why we did this

After the hybrid asset workflow stabilized, steveonw proposed making CPU-only previews look more realistic without a costly brute-force path tracer. The discussion was inspired by the existing CPU LiDAR/ray-sampling project, but **no LiDAR code was integrated**. The user proposed low ray counts, deterministic irrational-number/digit-based rotation, counter feedback, adjustable frequency, field/wave-like reconstruction, progressive sampling, opportunistic CPU work and multiple CPUs doing matrix-like work. ChatGPT implemented and measured isolated prototypes. The goal was to retain visually useful lighting and reduce calculation, not chase a perfect numerical gate or claim a new physical light model.

## Completed experiments, in order

| Experiment | Measured observation / decision |
| --- | --- |
| Eight-ray sparse diffuse GI | Actual BVH rays: on the walled bar, eight samples recovered 99.73% of aggregate indirect energy after upsampling; spatial indirect-luminance NMAE was still 17.80% vs the 256-ray estimate. Sampling 0.099 s vs 2.924 s. Aggregate energy is not spatial accuracy. |
| Golden-angle digit-controlled rotation and accumulation | At 128 cumulative samples, rotated error 3.77% vs IID random 6.85%; at 384 samples 3.42% vs 3.86%. Accumulation reduced post-frame-8 matched static image/probe variation from 26.55% to 0.849% (as normalized in that benchmark). |
| Irrational constants | Seed 198, 384 cumulative rays: reciprocal golden ratio 3.42%, 1/pi 3.17%, pi-3 2.28%, 1/e 3.13%, e-2 3.13%; mixed permutations 2.42–2.86%. Keep fractional pi as a tested candidate, not a universal optimum. |
| +1/-2 counter drift and self feedback | 384-sample errors 2.21% and 2.71% respectively; counter drift at 256 samples 1.99%. Drift visits only four distinct fractional values in 48 frames but accumulates varied rotations; not a random-number-quality claim. |
| Fixed vs sine turn frequency | At seed 198, baseline drift 2.212%, fixed 1.25x 1.758%, sine period 4 1.993% after 384 samples. Seed 731 confirmation: 3.488%, 1.714%, 2.372%. Adopt fixed 1.25x in subsequent experiments. These are fixed-camera indirect errors, not whole-render quality percentages. |
| Moving camera, persistent world-space probe cache | Static walled bar, 16 warmup passes, 48-frame +/-26-degree camera arc. Eight rays 0.482 s/frame; 16 rays 0.515 s/frame in separate runs, with better checkpoint indirect error at 16. Eight-ray cache hit fraction 87.98%; history suppresses matched-anchor change. Cache is not certified for moving objects/lights. |
| Eight-ray “wave”/brightness reconstruction | A Gaussian, confidence-weighted spatial irradiance field lowers checkpoint indirect errors to 3.08%, 8.28%, 5.55%, 2.04% vs 3.61%, 10.55%, 6.86%, 2.22% without field. Field ~4 ms. Raised cosine fixed similar; adaptive cosine slightly better but ~18.5 ms field vs Gaussian ~3.94 ms. Keep Gaussian for price/quality. This is a nonnegative radiance filter, **not electromagnetic wave simulation**, and performs no extra ray transport. |
| Adaptive 1/2/4/8-ray nested prefixes | Average 5.385 actual rays/active anchor, 2,758,786 during motion vs 4,098,560 fixed8 (32.69% fewer); mean frame 0.4033 vs 0.4251 s, same-run eight workers. At frames 1/12/36/48 indirect NMAE 3.259/8.656/6.011/2.949%; combined-light normalized errors 0.396/0.744/0.802/0.359%. Keep adaptive candidate; no missing rays fabricated. |
| Opportunistic ray prefetch while raster works | Synchronous 0.4160 s vs prefetch 0.4133 s (~0.65% time saving), exactly 48 equal beauty frames. 1,458,877 speculative rays discarded, 4,217,663 actual rays vs 2,758,786. Not worth adopting in current form. |
| Four-worker native matrix/tiled raster | Original4 0.600745 s/frame vs optimized4 0.399214 s; primary geometry 0.21333 -> 0.01572 s. Explicit AVX2/FMA vertex transform and tile raster, direct integer triangle IDs, native parallel G-buffer; unchanged lighting/BVH and independent histories. All 48 beauty frames pixel-identical; same ray counts and checkpoint errors. |
| Fresh worker scaling | Same optimized kernel at 4 workers 0.386245 s/frame (2.589 FPS); 8 workers 0.220345 s/frame (4.538 FPS), 1.753x throughput / 42.95% less time. Relative to earlier original4 baseline: 2.726x throughput. All 48 RGB8 images pixel-identical to fresh optimized4 **and** earlier optimized4; 2,758,786 rays and 69,991 persistent anchors in both fresh runs. |

## Current best research candidate (not production)

- Static colored triangle scene with original Studio primary surface pipeline replaced **only in the standalone test** by native AVX2/FMA transform, 32x32 screen tiles retaining triangle-order tie behavior, SIMD horizontal coverage/depth spans and native G-buffer. C++17 + OpenMP, Python orchestration; CPU only. Not turning CPUs into a GPU; parallel software rendering on logical CPU workers.
- BVH triangle rays for visibility/shadows and one diffuse bounce; a 4x4 pixel probe grid, world-space anchor key from 7.5 cm cells, quantized geometric normals and approximate plane position. Persistent actual ray count and radiance/variance history. Screen-space reconstruction with world-distance, normal/plane, neighborhood, direct-light agreement, confidence; Gaussian sigma 0.105 m, cutoff 0.24 m.
- Ray schedule: seed 198, counter n=1 onward, signed cumulative offset initially 0. Compute x=fract((seed+n+offset)*pi); d=1+floor(10*x), sign +1 iff second decimal digit is odd, otherwise -1. Advance common azimuth rotation by sign*1.25*(2*pi*(1-(pi-3)) + 2*pi*(d-1)/10), modulo 2*pi; offset += +1 or -2 according to sign. Radial phase fract((seed+n)*(sqrt(2)-1)). The native probe implementation retains a per-anchor deterministic initial phase and stratified cosine hemisphere directions.
- Nested ray prefixes of [0,4,2,6,1,5,3,7], cycled per anchor and pass. Prior uncertainty sqrt(variance/n)/(.03+max(mean luminance,0)): >.24 -> 8, >.14 -> 4, >.075 -> 2, else 1; minimum budget 8 until 16 historical samples, 4 until 40, 2 until 80; forced 8 when (anchor_id+frame)%8==0. Actual weighted accumulation; no fabricated shortcut samples.
- Benchmark fixture: original private Open-bar-with-bartender.glb (SHA256 c499fb7891ca73ed5e2b52b130b9c03118c21504267570b7873d39be056e0766) plus four matte test quads in memory, 622,388 triangles, 318,617 vertices, 640x400, static geometry and two fixed point lights, 48 frames, +/-26° orthographic sweep, 16 eight-ray warmup passes. The GLB and generated renders are deliberately not published here.
- Fresh 4/8 runs pinned to separate CPU affinities 0–3 / 0–7; eight ran first. Same source, settings, and camera history. Time measured from transformation through tone mapping (first frame omitted from average), excludes model loading, compiler, BVH build, warmup, reference timings, PNG/video output.

| Mean stage | Fresh optimized4 | Fresh optimized8 |
| --- | ---: | ---: |
| Primary geometry | 18.05 ms | 14.16 ms |
| Direct lighting | 206.24 ms | 106.90 ms |
| Indirect probe rays | 104.24 ms | 53.45 ms |
| Cache lookup | 26.12 ms | 23.63 ms |
| Total | 386.25 ms | 220.35 ms |

## Preservation and replay

The [source and results snapshot](../research/renderer-2026-12-21/source-and-results.zip.b64) is a text-encoded ZIP containing 86 actual source, README and measurement files from all 14 experiment directories, including earlier rejected approaches, original Studio preview dependencies, full per-frame results, and the final scaling candidate. It excludes private models, generated images/video, binary builds and intermediate samples. Some historical scripts require regeneration of their prior intermediate arrays; their READMEs document the dependency order. The newest run is self-contained apart from the original scene asset and normal runtime dependencies.

Decode the archive from a checkout (Linux/macOS with Python):
```sh
python -c "import base64,pathlib; p=pathlib.Path('research/renderer-2026-12-21/source-and-results.zip.b64'); pathlib.Path('source-and-results.zip').write_bytes(base64.b64decode(p.read_bytes()))"
unzip source-and-results.zip -d renderer-experiments
cd renderer-experiments
python gi-matrix-scaling/run.py /path/to/Open-bar-with-bartender.glb --studio gi8-rotation/studio --workers 8
python gi-matrix-scaling/run.py /path/to/Open-bar-with-bartender.glb --studio gi8-rotation/studio --workers 4
```
Decoded ZIP SHA256: `61c09babe6fb1453c4eed56f47197ceb44094d0b17198a79bf51c0f0a43c5c86`. Original Studio raster SHA256: `e237c2c0ddc755ed1d596df3468f259b0eb21ee0b7ca0af6abc99dbdc490dcd5`. Linux x86-64, AVX2/FMA, 8 logical CPUs, a C++17/OpenMP compiler, Python NumPy/SciPy/Pillow; FFmpeg/DejaVu for older video tests. [Latest measured JSON](../research/renderer-2026-12-21/eight-worker-matrix-results.json).

## Limitations and next-session decision

These are measurements from a single scene and computing environment, not GPU-comparison or universal speed claims. A 512-ray sparse one-bounce estimate is a finite-sample reference, not full-resolution path-traced ground truth. Latest scaling test compares actual RGB8 pixel identity, not fresh 512-ray reference measurements or guaranteed identity of all internal float buffers. No multi-bounce, PBR reflections, full path tracing, transparent/emissive transport, animation invalidation, dynamic light/geometry or real-time guarantees. Screen-local field smoothing may blur or leak across nearby compatible surfaces. The test is CPU-only and static-object moving-camera; the optimized raster is not the installed production renderer. No new skill or repository runtime integration is authorized.

**Stop point:** retain the tested eight-worker + adaptive Gaussian candidate for future optional preview research; preserve the stable Hybrid v1.0 skill and original production renderer. If the user elects to continue, prioritize profiling direct/indirect BVH ray work, SIMD ray packets or better ray traversal, multi-scene and moveable-light cache invalidation tests, and repeatable matched timing on other machines. Do not automatically reopen H/NS reconstruction gates, expand acceptance criteria, or replace the production renderer. Ask the project creator before choosing the next research direction or promoting the candidate.
