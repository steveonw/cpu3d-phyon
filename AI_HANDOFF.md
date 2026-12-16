# CPU3D Python handoff

**Plan v1.6 · 15 December 2026** · [One-page PDF](docs/cpu3d-ai-handoff.pdf) · [Roadmap](docs/ROADMAP.md#first-work-queue) · [Specification](docs/SPECIFICATION.md#step-04-camera-clipping) · [Plan and spec PDF](docs/cpu3d-plan-and-spec.pdf)

**Step 04 is complete. Step 05 is Castle.** Build the [upstream Castle scene](https://github.com/alparn/cpu3d/blob/122de8a48c802065fd8a606f075f2939429d155e/examples/castle.json) unchanged. Of 156 object recipes, 114 build independently today. Add plane and cone support and check the 4,703-triangle total before changing motion or lighting. Then implement two-sided surfaces, fog and flag swing. [These four flag poses](docs/ROADMAP.md#a-motion-test-with-a-known-answer) and the [missing-object test](docs/SPECIFICATION.md#required-missing-object-control-for-castle) define acceptance.

## Prompt to paste into another AI

> Read https://github.com/steveonw/cpu3d-phyon/blob/main/AI_HANDOFF.md and its linked tests. Work on Step 05. Compare the pinned upstream Castle recipes with the Python geometry builder. Add plane and cone support first. Test all 156 objects and 4,703 triangles, then two-sided flags, fog, swing, flag removal and a backward seek. Preserve camera clipping, stable IDs and the original Chess comparisons. Keep full shadow redraws as the baseline. With GitHub read-only access, provide a proposed diff and commands. Distinguish checks you ran from remaining work.

## Step 04 results and constraints

- Read [how clipping works](docs/CLIPPING.md), [unit tests](test_clipping.py), [live checks](tests/clipping/README.md) and the saved [box](tests/clipping/verified.json) and [close-up Chess](tests/clipping/close-chess.json) results. Fast RGB and camera depth matched JavaScript at all 600,391 new positions per worker setting. The 36-view orbit also matched. Shaded RGB comparisons are between Python backends.
- [clipping.py](clipping.py) clips before division. Both the original material and source face survive the cut. `camera_pass` still unpacks into five outputs. Its last output indexes the original source. Internal shaders need `result.draw_mesh` and `result.pieces`. Use `result.sources` to map emitted ranks to original faces, with `None` for direct draws. Never index a clipped mesh with the public face map.
- [Preview](preview.py) uses the new [C interface](render_cpu.c). The [shaded paths](cpu3d.py) and preview fallback share the same clipping rules. Keep the whole mesh in the light pass. Off-camera geometry can still cast a visible shadow.
- [Ordinary preview](tests/timing-04.json) at eight workers took 1.184 ms median. [Close preview](tests/clipping/close-8.json) took 9.203 ms at eight workers and [7.404 ms at one](tests/clipping/close-1.json). Profile the shared NumPy work before optimizing. These workloads have different sizes and geometry in view.

## Earlier regression evidence

| Step | Result | Regression evidence |
|---|---|---|
| 01 · Comparison | Orbit reports the view and channel. Exit codes are 0 for equality, 1 for differences and 2 for invalid inputs. Reject empty comparisons and trailing bytes. | [Tests](test_orbit.py) and [results](tests/orbit-01.json) cover independent corruptions and nearest-rank p95 with 4, 36 and 120 poses. |
| 02 · Depth | Native and NumPy matched all 12 box winners and depths. Both matched JS fast depth at all 14,155,776 Chess positions. | [Tests](test_depth.py) and [results](tests/depth-02.json) cover the 1,024-face split, ties, shared edges, preclipped fans and signed shadow depth. |
| 03 · Identity | All 109 Chess objects appeared in each of 36 views. Preview and shaded face maps agreed everywhere. Both retained IDs through shared recipes and edits. | [Tests](test_identity.py), [live check](tests/check_identity.py) and [results](tests/identity-03.json) include ten box masks, 24 steep camera angles and two sky cases. |

## Step 03B decision

**Keep the stock shadow pass.** The [robot experiment](docs/SHADOWS.md) compares full redraw, a full-size split and a regional update. Both candidates matched full shadow depth, projection, RGB, inverse depth, faces and stable IDs at 12 recorded poses and four seeks. The regional path passed 21 edit and fallback checks. Deliberately using the previous shadow caused 7,794 RGB errors across 11 transitions.

With eight workers allowed, regional updates reduced median shadow time from 2.337 to 0.708 ms. Including mesh construction and shading, the median fell from 11.319 to 10.381 ms while the worst p95 rose from 14.277 to 15.524 ms. Each cache keeps 16 MiB of depth buffers. This small robot uses recorded poses. The benchmark excludes animation evaluation, cold starts and file I/O.

Use the [runner](tests/robot/README.md), [unit tests](test_robot.py), [full trace](tests/robot/results/workers-8.json) and [summary](tests/robot/results/summary.json). The [cache](tests/robot/regional.py) relies on fixed objects preceding the robot and a stable light projection. It restores old footprints, redraws the new rectangle and shades the whole image. Preserve the full fallback. In Step 05, check two-sided Castle flags, larger areas and moving Chess objects before considering adoption.

## Step 03A decision

The default shader is unchanged. Astra’s last-face cache reduced shaded Chess frame time by 0.91% to 2.67%. The paired SIMD trial saved 0.73% to 4.06% on Chess. The last-face cache slowed the dense cylinder scene by up to 1.71%. Keep the [six experiments](tests/astra/README.md) isolated. The [report](docs/ASTRA.md) compares [first](tests/astra/results/summary.json) and [reverse](tests/astra/reverse/summary.json) runs and links the raw times.

All 18,432 candidate draws matched. Reusing pixels helped most on a fixed camera with shadows off. With moving shadows, 3,478 stationary pixel observations changed color even though the winning face stayed the same. Compare against full shading whenever lighting might change. The motion tests use prebuilt poses and exclude setup and shadow construction.

The Step 04 Astra runner checks the reviewed C source hash. Its shader interface and lighting block stayed unchanged. The experiment requires a direct face map and rejects clipped frames. The recorded Step 03A results keep their original pin.

### Start with these files

- [Scene records](scene_records.py) and [examples](docs/IDENTITY.md) explain `prepare`, `edit_copy`, `frame_with_ids`, picking, bounds and reports. An ID identifies an object. The packed face index orders the current draw. Material slots can shift when a piece is hidden.
- [Shaded projection and NumPy](cpu3d.py), [preview setup](preview.py), [native interface](native_backend.py) and [C loops](render_cpu.c) are the integration points. Use the pinned [upstream rasterizer](https://github.com/alparn/cpu3d/blob/122de8a48c802065fd8a606f075f2939429d155e/src/raster.js) as the reference.
- Compare unrounded inverse depth to the stored float32 using strict `>`. Round only after a successful write. Deliberately using reverse IDs for rank got 21,594 owners wrong in 59,049 sequences even though every depth matched. Keep source identity separate from emitted triangle order.
- For Castle, check obj_61, obj_66, obj_71 and obj_76 at 0, 0.375, 0.750 and 1.125 s. Hide each in turn. Check front and back views, moving shadows and a seek back to 0.375 s. The old whole-image average missed the removal of all four flags.

## Run the checks

Use Linux, Python 3.12 and GCC with OpenMP. Rebuild and restart Python after upgrading to Step 04. The preview now requires `preview_v3` and `preview_projected`.

```sh
python -m pip install -r requirements.txt
python build_native.py
export OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=8 OMP_DYNAMIC=FALSE
python -m unittest -v
python tests/robot/verify.py
python tests/robot/report_robot.py tests/robot/results --check
python tests/astra/summarize.py tests/astra/results --check
python tests/astra/summarize.py tests/astra/reverse --check
```

All 59 tests passed on serial C and OpenMP at one and eight workers. Without C, eight native tests skip. The saved-results tests do not compile the experimental shaders. The [Astra smoke checks](tests/astra/README.md) and both recorded summaries passed. Follow the [Step 04 guide](tests/clipping/README.md) for live clipping comparisons. For fresh JS comparisons use the [Step 03 commands](docs/IDENTITY.md#reproduce-the-checks) with [JavaScript 122de8a](https://github.com/alparn/cpu3d/tree/122de8a48c802065fd8a606f075f2939429d155e).

## Limits and next decisions

Both views clamp camera pitch to ±89°. The new shaded sky matches preview truncation. Foreground RGB stayed identical to Step 02 on Chess. Preview RGB and depth matched JS fast. JavaScript high shading uses additional effects. The [two timing series](docs/IDENTITY.md#timing-and-limits) show occasional p95 misses. The [original cache trial](tests/last_face/README.md) used the Step 02 baseline.

Only Chess currently builds completely out of 16 gallery scenes. Step 05 must build Castle’s 156 objects and 4,703 triangles. Verify all four flag IDs, motion, two-sided shadows, individual removals and backward seeks. Then animate Chess and compare any reused frame to a full draw. End-to-end animated performance remains unmeasured.
