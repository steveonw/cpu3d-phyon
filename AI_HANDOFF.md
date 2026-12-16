# CPU3D Python handoff

**Plan v1.10 · 16 December 2026** · [One-page PDF](docs/cpu3d-ai-handoff.pdf) · [Roadmap](docs/ROADMAP.md#first-work-queue) · [Specification](docs/SPECIFICATION.md#step-05c-castle-fog) · [Plan and spec PDF](docs/cpu3d-plan-and-spec.pdf)

**Next is Step 05D, flag motion.** [Castle](castle.json) now matches JavaScript fast RGB and face selection at time zero in 108 views with fog on and off. Begin with the [reference angles](docs/ROADMAP.md#a-motion-test-with-a-known-answer), [fog checks](tests/castle/README.md#step-05c-fog) and [scene records](scene_records.py). Keep shadow reuse separate for 05E.

## Prompt to paste into another AI

> Read https://github.com/steveonw/cpu3d-phyon/blob/main/AI_HANDOFF.md and the Castle tests. Review 05C and propose Step 05D against alparn/cpu3d at 122de8a. Evaluate each flag’s local swing from the original pose at explicit times. Test 0, 0.375, 0.750, 1.125, 1.5 and 3 seconds, then seek back to 0.375. Check individual flag removals, unchanged geometry, time-zero color with fog on and off, identity, depth and Chess. Use fresh shadow draws. With read-only access, return a proposed diff, commands and checks you ran.

## Step 05C findings

- The [fogged preview](docs/castle-fog.png) matches all 55,987,200 RGB pixels in the original JS sweep. The explicit clear copy retains the [05B hashes](tests/castle/lighting.json). Toggling fog changes 15,998,689 pixels across 108 views, with no changes to the sky, source faces, object IDs or camera depth. Four depths differ from JavaScript by one float32 step, as before. See the [signed exceptions and hashes](tests/castle/fog.json).
- [Preview](preview.py) uses eye distance at the vertex or original flat centroid. [C](render_cpu.c) blends in display space after tone mapping and before clipping. Smooth colors round to float32 before interpolation. Flat colors preserve the unrounded blend. The [shaded view](docs/castle-shaded-fog.png) uses per-pixel distance. All three Python backends matched at the saved view.
- [Regression tests](test_fog.py) check the original 108-view RGB, depth and face hashes, eleven JavaScript probe frames and edited environments. Both command-line renderers support `--no-fog`. Use separate scene copies to compare modes without altering the upstream file.

## Step 05B findings

- [Fast lighting](preview.py) selects the front or reverse diffuse and specular contribution before interpolation. Flat faces use the original centroid. [Shaded lighting](cpu3d.py) uses a constant source normal on flat faces, with per-pixel view and shadow lookup. [The shaded Castle image](docs/castle-shaded.png) matched NumPy in every channel. JavaScript high-quality shading has its own model.
- [Source material bits](scene_records.py) follow each clipped piece. Snap before deciding winding. Preserve corner zero and the original face rank. All 36 flat objects appeared, along with all eight local faces on each flag. [The tests](test_lighting.py) include a back-facing fan with twelve rejected source faces ahead of it.
- The [108-view comparison](tests/castle/check_castle.py) found zero RGB differences without fog and zero source-face or object errors. An explicit one-sided scene still reproduces the five historical differences. Four depths still differ by one float32 step. Keep their coordinates and signs.
- Every caster draws both windings unless `castShadow` is false. Reversing the Castle triangles or merging separate flag and background maps reproduced every depth in the 1024 × 1024 full redraw. Disabling the flag casters changed ten texels. An off-camera caster changed 324 visible pixels. Animated reuse remains untested.

## Step 05A findings

- [The loader](cpu3d.py) builds all 156 objects from 22 recipes. Exact comparisons cover 5,538 local vertices and 4,703 ordered triangles, including 455 zero-area cone faces. Extrusions submit walls, front cap, then back cap. Recompute any cached local IDs for extrusions. The [Chess check](tests/clipping/check_chess.py) still verifies the old winners by converting ranks.
- [Scene records](scene_records.py) preserve the original transform and store an initial local swing rotation for time zero. Apply this before scale to geometry and before inverse scale to normals. The flag angles start at −30.00°, −16.11°, −33.48° and −43.02°. World pivots and playback are pending.
- At the saved camera, every depth and source face matched JavaScript. The [four flag masks and gate](tests/castle/README.md#saved-camera-at-time-zero) contain 23, 57, 20, 50 and 960 pixels. Hiding each object changed exactly its mask. Hiding all four flags changed only 150 pixels. Preserve the individual checks.
- Preserve [the 05A baseline](tests/castle/results.json) including its five flag differences. The [05B comparison](tests/castle/lighting.json) checks the historical control explicitly.

## Steps 04A and 04B

- [Scene safeguards](tests/safeguards/README.md) apply to hidden recipes too. Use real booleans and integer segment counts. Edit an independent `edit_copy()` and export `visible.report_rows()` to preserve integer and string IDs in JSON. See [validation](validation.py), [unit tests](test_safeguards.py) and [the workflow](.github/workflows/tests.yml).
- [Selective preview](tests/selective/README.md) reuses valid grid and inverse depth values from C. Classify actual vertex codes per object. Inspect every face in a mixed range. Append cut polygons in global order. A flat object has its own expanded vertex offsets. Never read stale grid slots for an outside vertex. The full Step 04 shaded camera remains the comparison. [Regression tests](test_selective.py) include six-plane cuts and an unused outside vertex.
- [Paired timings](tests/selective/summary.json) at eight workers improved from 9.42 to 2.33 ms for one extra crossing face and from 7.92 to 2.34 ms for close Chess. Fixed Chess rose from 1.23 to 1.35 ms. The [36-view orbit](tests/selective/orbit.json) improved from 1.37 to 1.21 ms. These are medians on one machine. Tail latency varied.

## Next Castle checks

1. **05D transforms.** Evaluate the initial local axis rotation from a fresh angle at the requested time. Use the [reference evaluator](https://github.com/alparn/cpu3d/blob/122de8a48c802065fd8a606f075f2939429d155e/src/scene.js) and original phase offsets. Apply the turn before scale. Update normals, bounds and revisions with the geometry.
2. **05D checks.** Verify the four [quarter-cycle poses](docs/ROADMAP.md#a-motion-test-with-a-known-answer), one and two full cycles and a backward seek. Compare with fresh draws and hide each flag independently. Preserve the existing default time of zero and the Chess orbit checks.
3. **05E shadows.** Compare reused maps against full redraws at identical times. Restore old footprints, include off-camera casters and rebuild when light or projection changes. Measure memory and latency separately.

## Step 04 results and constraints

- Read [how clipping works](docs/CLIPPING.md), [unit tests](test_clipping.py), [live checks](tests/clipping/README.md) and the saved [box](tests/clipping/verified.json) and [close-up Chess](tests/clipping/close-chess.json) results. Fast RGB and camera depth matched JavaScript at all 600,391 new positions per worker setting. The 36-view orbit also matched. Shaded RGB comparisons are between Python backends.
- [clipping.py](clipping.py) clips before division. Both the original material and source face survive the cut. `camera_pass` still unpacks into five outputs. Its last output indexes the original source. Internal shaders need `result.draw_mesh` and `result.pieces`. Use `result.sources` to map emitted ranks to original faces, with `None` for direct draws. Never index a clipped mesh with the public face map.
- [Preview](preview.py) uses the new [C interface](render_cpu.c). The [shaded paths](cpu3d.py) and preview fallback share the same clipping rules. Keep the whole mesh in the light pass. Off-camera geometry can still cast a visible shadow.
- The historical [ordinary](tests/timing-04.json) and [close-up](tests/clipping/close-8.json) times predate the paired Step 04B trials. Use matching revisions and workloads for speed comparisons.

## Earlier regression evidence

| Step | Result | Regression evidence |
|---|---|---|
| 01 · Comparison | Orbit reports the view and channel. Exit codes are 0 for equality, 1 for differences and 2 for invalid inputs. Reject empty comparisons and trailing bytes. | [Tests](test_orbit.py) and [results](tests/orbit-01.json) cover independent corruptions and nearest-rank p95 with 4, 36 and 120 poses. |
| 02 · Depth | Native and NumPy matched all 12 box winners and depths. Both matched JS fast depth at all 14,155,776 Chess positions. | [Tests](test_depth.py) and [results](tests/depth-02.json) cover the 1,024-face split, ties, shared edges, preclipped fans and signed shadow depth. |
| 03 · Identity | All 109 Chess objects appeared in each of 36 views. Preview and shaded face maps agreed everywhere. Both retained IDs through shared recipes and edits. | [Tests](test_identity.py), [live check](tests/check_identity.py) and [results](tests/identity-03.json) include ten box masks, 24 steep camera angles and two sky cases. |

## Step 03B decision

**Keep the stock shadow pass.** The [robot experiment](docs/SHADOWS.md) compares full redraw, a full-size split and a regional update. Both candidates matched full shadow depth, projection, RGB, inverse depth, faces and stable IDs at 12 recorded poses and four seeks. The regional path passed 21 edit and fallback checks. Deliberately using the previous shadow caused 7,794 RGB errors across 11 transitions.

With eight workers allowed, regional updates reduced median shadow time from 2.337 to 0.708 ms. Including mesh construction and shading, the median fell from 11.319 to 10.381 ms while the worst p95 rose from 14.277 to 15.524 ms. Each cache keeps 16 MiB of depth buffers. This small robot uses recorded poses. The benchmark excludes animation evaluation, cold starts and file I/O.

Use the [runner](tests/robot/README.md), [unit tests](test_robot.py), [full trace](tests/robot/results/workers-8.json) and [summary](tests/robot/results/summary.json). The [cache](tests/robot/regional.py) relies on fixed objects preceding the robot and a stable light projection. It restores old footprints, redraws the new rectangle and shades the whole image. Preserve the full fallback. Check moving two-sided flags, larger areas and animated Chess before considering adoption. Scenes with disabled casters currently fall back to a full redraw.

## Step 03A decision

The experimental caches remain disabled. Astra’s last-face cache reduced shaded Chess frame time by 0.91% to 2.67%. The paired SIMD trial saved 0.73% to 4.06% on Chess. The last-face cache slowed the dense cylinder scene by up to 1.71%. Keep the [six experiments](tests/astra/README.md) isolated. The [report](docs/ASTRA.md) compares [first](tests/astra/results/summary.json) and [reverse](tests/astra/reverse/summary.json) runs and links the raw times.

All 18,432 candidate draws matched. Reusing pixels helped most on a fixed camera with shadows off. With moving shadows, 3,478 stationary pixel observations changed color even though the winning face stayed the same. Compare against full shading whenever lighting might change. The motion tests use prebuilt poses and exclude setup and shadow construction.

The Step 05C Astra runner checks the reviewed C source hash and extracts the revised shader signature and lighting block. The experiment requires a direct face map and rejects clipped frames. The recorded Step 03A results keep their original pin.

### Start with these files

- [Scene records](scene_records.py) and [examples](docs/IDENTITY.md) explain `prepare`, `edit_copy`, `frame_with_ids`, picking, bounds and reports. An ID identifies an object. The packed face index orders the current draw. Material slots can shift when a piece is hidden.
- [Shaded projection and NumPy](cpu3d.py), [preview setup](preview.py), [native interface](native_backend.py) and [C loops](render_cpu.c) are the integration points. Use the pinned [upstream rasterizer](https://github.com/alparn/cpu3d/blob/122de8a48c802065fd8a606f075f2939429d155e/src/raster.js) as the reference.
- Compare unrounded inverse depth to the stored float32 using strict `>`. Round only after a successful write. Deliberately using reverse IDs for rank got 21,594 owners wrong in 59,049 sequences even though every depth matched. Keep source identity separate from emitted triangle order.
- For Castle, check obj_61, obj_66, obj_71 and obj_76 at 0, 0.375, 0.750 and 1.125 s. Hide each in turn. Check front and back views, moving shadows and a seek back to 0.375 s. The old whole-image average missed the removal of all four flags.

## Run the checks

Use Linux, Python 3.12 and GCC with OpenMP. Rebuild and restart Python for Step 05C. The shader takes a fog buffer. Preview requires `preview_v6` and `preview_projected_v5`.

```sh
python -m pip install -r requirements.txt
python build_native.py
export OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=8 OMP_DYNAMIC=FALSE
python check_suite.py --workers 8
python preview.py castle.json --width 960 --height 540 -o preview-castle.png
python preview.py castle.json --width 960 --height 540 --no-fog -o preview-clear.png
python tests/selective/report.py tests/selective/results.json --check tests/selective/summary.json
python tests/robot/verify.py
python tests/robot/report_robot.py tests/robot/results --check
python tests/astra/summarize.py tests/astra/results --check
python tests/astra/summarize.py tests/astra/reverse --check
```

All 111 tests passed on serial C and OpenMP at one and eight workers. Without C, 95 passed with exactly 16 native skips. [GitHub Actions](https://github.com/steveonw/cpu3d-phyon/actions/workflows/tests.yml) runs this matrix. Run the [live Castle comparisons](tests/castle/README.md#reproduce) separately. The saved-results tests do not compile the experimental shaders. The [Astra smoke checks](tests/astra/README.md) and both recorded summaries passed. Follow the [Step 04 guide](tests/clipping/README.md) for live clipping comparisons. For fresh JS comparisons use the [Step 03 commands](docs/IDENTITY.md#reproduce-the-checks) with [JavaScript 122de8a](https://github.com/alparn/cpu3d/tree/122de8a48c802065fd8a606f075f2939429d155e).

## Limits and next decisions

Both views clamp camera pitch to ±89°. The new shaded sky matches preview truncation. Foreground RGB stayed identical to Step 02 on Chess. Preview RGB and depth matched JS fast. JavaScript high shading uses additional effects. The [two timing series](docs/IDENTITY.md#timing-and-limits) show occasional p95 misses. The [original cache trial](tests/last_face/README.md) used the Step 02 baseline.

Two of 16 gallery scenes build completely. [The audit](tests/castle/gallery.json) counts 1,465 successful object recipes out of 2,126. Finish Castle motion, then animate Chess. End-to-end animated performance remains unmeasured.
