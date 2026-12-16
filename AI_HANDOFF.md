# CPU3D Python handoff

**Plan v1.5 · 15 December 2026** · [One-page PDF](docs/cpu3d-ai-handoff.pdf) · [Roadmap](docs/ROADMAP.md#first-work-queue) · [Specification](docs/SPECIFICATION.md#identity-depth-and-visibility) · [Plan and spec PDF](docs/cpu3d-plan-and-spec.pdf)

**Next is Step 04, near and far clipping.** Both Python camera paths currently reject a near-plane crossing. Clip before perspective division, carry interpolated attributes and preserve the source object and local face of every generated piece. Static Chess is the regression baseline. Castle and animated Chess follow clipping.

## Prompt to paste into another AI

> Read https://github.com/steveonw/cpu3d-phyon/blob/main/AI_HANDOFF.md and the linked Step 03, 03A and 03B guides. Review the current Python code and the pinned JavaScript rasterizer. Propose a focused Step 04 patch with tests for near and far clipping in both Python renderers. Preserve the original source ID, submission order, depth rule and shared edges. If you have GitHub read access only, give a proposed diff and commands. Separate tests you ran from tests you recommend. Keep the experimental shaders and shadow cache separate and leave saved evidence intact.

## What passed

| Step | Result | Regression evidence |
|---|---|---|
| 01 · Comparison | Orbit reports the view and channel. Exit codes are 0 for equality, 1 for differences and 2 for invalid inputs. Reject empty comparisons and trailing bytes. | [Tests](test_orbit.py) and [results](tests/orbit-01.json) cover independent corruptions and nearest-rank p95 with 4, 36 and 120 poses. |
| 02 · Depth | Native and NumPy matched all 12 box winners and depths. Both matched JS fast depth at all 14,155,776 Chess positions. | [Tests](test_depth.py) and [results](tests/depth-02.json) cover the 1,024-face split, ties, shared edges, preclipped fans and signed shadow depth. |
| 03 · Identity | All 109 Chess objects appeared in each of 36 views. Preview and shaded face maps agreed everywhere. Both retained IDs through shared recipes and edits. | [Tests](test_identity.py), [live check](tests/check_identity.py) and [results](tests/identity-03.json) include ten box masks, 24 steep camera angles and two sky cases. |

## Step 03B decision

**Keep the stock shadow pass.** The [robot experiment](docs/SHADOWS.md) compares full redraw, a full-size split and a regional update. Both candidates matched full shadow depth, projection, RGB, inverse depth, faces and stable IDs at 12 recorded poses and four seeks. The regional path passed 21 edit and fallback checks. Deliberately using the previous shadow caused 7,794 RGB errors across 11 transitions.

With eight workers allowed, regional updates reduced median shadow time from 2.337 to 0.708 ms. Including mesh construction and shading, the median fell from 11.319 to 10.381 ms while the worst p95 rose from 14.277 to 15.524 ms. Each cache keeps 16 MiB of depth buffers. This small robot uses recorded poses. The benchmark excludes animation evaluation, cold starts and file I/O.

Use the [runner](tests/robot/README.md), [unit tests](test_robot.py), [full trace](tests/robot/results/workers-8.json) and [summary](tests/robot/results/summary.json). The [cache](tests/robot/regional.py) relies on fixed objects preceding the robot and a stable light projection. It restores old footprints, redraws the new rectangle and shades the whole image. Preserve the full fallback. After clipping, check two-sided Castle flags, larger areas and moving Chess objects before considering adoption.

## Step 03A decision

The default shader is unchanged. Astra’s last-face cache reduced shaded Chess frame time by 0.91% to 2.67%. The paired SIMD trial saved 0.73% to 4.06% on Chess. The last-face cache slowed the dense cylinder scene by up to 1.71%. Keep the [six experiments](tests/astra/README.md) isolated. The [report](docs/ASTRA.md) compares [first](tests/astra/results/summary.json) and [reverse](tests/astra/reverse/summary.json) runs and links the raw times.

All 18,432 candidate draws matched. Reusing pixels helped most on a fixed camera with shadows off. With moving shadows, 3,478 stationary pixel observations changed color even though the winning face stayed the same. Compare against full shading whenever lighting might change. The motion tests use prebuilt poses and exclude setup and shadow construction.

**When the rasterizer changes**, retain the pinned benchmark and results. A new Step 04 experiment will need a reviewed C signature and source hash. Keep the mapping from clipped pieces to source faces distinct from draw rank and material slot.

### Start with these files

- [Scene records](scene_records.py) and [examples](docs/IDENTITY.md) explain `prepare`, `edit_copy`, `frame_with_ids`, picking, bounds and reports. An ID identifies an object. The packed face index orders the current draw. Material slots can shift when a piece is hidden.
- [Shaded projection and NumPy](cpu3d.py), [preview setup](preview.py), [native interface](native_backend.py) and [C loops](render_cpu.c) are the integration points. Use the pinned [upstream rasterizer](https://github.com/alparn/cpu3d/blob/122de8a48c802065fd8a606f075f2939429d155e/src/raster.js) as the reference.
- Compare unrounded inverse depth to the stored float32 using strict `>`. Round only after a successful write. Deliberately using reverse IDs for rank got 21,594 owners wrong in 59,049 sequences even though every depth matched. Keep source identity separate from emitted triangle order.
- Check 0, 1, 2 and 3 vertices outside each plane, both windings, shared edges, fans crossing batch boundaries, fully clipped scenes and near-plane camera motion. Require finite output, no cracks, correct IDs and unchanged unclipped orbits. Keep signed light-space shadows separate.

## Run the checks

Use Linux, Python 3.12 and GCC with OpenMP. Rebuild and restart Python when upgrading from before Step 03. The preview C interface changed.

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

All 50 tests passed on serial C and OpenMP at one and eight workers. Without C, eight native tests skip. The saved-results tests do not compile the experimental shaders. Use [these instructions](tests/astra/README.md) for live draws. For fresh JS comparisons use the [Step 03 commands](docs/IDENTITY.md#reproduce-the-checks) with [JavaScript 122de8a](https://github.com/alparn/cpu3d/tree/122de8a48c802065fd8a606f075f2939429d155e).

## Limits and next decisions

Both views clamp camera pitch to ±89°. The new shaded sky matches preview truncation. Foreground RGB stayed identical to Step 02 on Chess. Preview RGB and depth matched JS fast. JavaScript high shading uses additional effects. The [two timing series](docs/IDENTITY.md#timing-and-limits) show occasional p95 misses. The [original cache trial](tests/last_face/README.md) used the Step 02 baseline.

Only Chess currently builds completely out of 16 gallery scenes. After clipping, build Castle’s 156 objects and 4,703 triangles. Verify all four flag IDs, motion, two-sided shadows, individual removals and backward seeks. Then animate Chess and compare any reused frame to a full draw. End-to-end animated performance remains unmeasured.
