# CPU3D Python development plan

**Proposal v1.0 · 15 December 2026** · [Technical specification](SPECIFICATION.md) · [Combined PDF](cpu3d-plan-and-spec.pdf)

## From chess to a moving scene

**Build Castle next.** It needs one plane and 41 cones. The renderer already builds the other 114 objects individually. Four swinging flags then give us a small, repeatable test of motion, visibility and moving shadows before we tackle a whole fairground.

| Fast preview | Shaded view, supersampled |
|---|---|
| ![Fast chess view](../fast-view.png) | ![Shaded chess view](../cpu3d-chess.png) |

### What works today

| Check | Verified result | What it establishes |
|---|---|---|
| Chess preview | 36 camera angles, zero RGB or depth differences | Exact agreement with the reference fast mode for this static scene. |
| One worker | 3.42 ms vs 10.13 ms in JavaScript | The preview already meets the speed goal on this workload. |
| Eight workers | 1.17 ms preview, 11.84 ms shaded with cached shadows | These are median render times. They exclude setup, encoding and display. |
| Gallery audit | 1 of 16 scenes builds. 1,368 of 2,126 object recipes build separately. | Geometry coverage is the first constraint. A successful build says nothing about lighting or motion. |

### What counts as success

The first release should let a Python script load Castle, move the camera through it and render the four flags at a requested time. Keep chess as the regression test. The longer-term goal is a CPU renderer that reads the original scene files, supports animation and works with the original editor and agent tools.

**Decision point.** Stop after M2 for a two-scene motion demo. Continue to M4 for a reusable animated renderer. M5 through M7 add visual fidelity, agent access and the editor workflow. Plan for 2-4 weeks for the first two milestones.

**Baseline.** [Python 0d6d1b1](https://github.com/steveonw/cpu3d-phyon/tree/0d6d1b1c2d23254d4bafe00ae53bd2bf2374dfe3) and [upstream 122de8a](https://github.com/alparn/cpu3d/tree/122de8a48c802065fd8a606f075f2939429d155e) are the fixed comparison points. All milestones, targets and effort ranges below are proposals.

## Milestones and effort

These estimates assume one experienced developer working full time, reusing the native renderer and the existing browser editor. They include implementation and tests. Re-estimate after Castle and after the first dense, animated scene.

| Stage | Work and dependency | Evidence required to finish | Effort |
|---|---|---|---|
| M1 · Baseline | Start now. Pin fixtures, automate comparisons and make clipping safe. | Chess passes. A mismatch fails the check. Crossing the near plane keeps the frame valid. | 1-2 weeks |
| M2 · Castle | After M1. Add plane, cone, two-sided faces, fog and swing. | All 156 objects build. Four flags move and leave no stale shadows. | 1-2 weeks |
| M3 · Gallery | After M2. Add the remaining ten types, nested recipes, paths and modifiers. | All 16 scenes build. Compare object counts, triangles, bounds and seeded geometry. | 3-5 weeks |
| M4 · Motion | After M3. Complete animation, update only changed objects and profile large scenes. | Deterministic seeking, camera paths, moving shadows and measured frame budgets. | 3-5 weeks |
| M5 · Image quality | After M4. Add textures, patterns, materials, occlusion, atmosphere and filtering. | Fixed-view image checks and motion review pass under matched settings. | 3-5 weeks |
| M6 · Tools | After M4. Finish after M5. Add scene history, exports, HTTP and MCP. | All 19 tools pass contract tests. An agent edits, renders and undoes a scene. | 2-4 weeks |
| M7 · Delivery | After M5 and M6. Connect the browser editor, package and test installs. | A clean install passes the end-to-end editor and agent exercise. Publish results per platform. | 2-4 weeks |

### Choose the stopping point

| Deliverable | Cumulative effort | Primary use |
|---|---|---|
| M1-M2 | 2-4 developer-weeks | Animate a scene from a Python script. |
| M1-M4 | 8-14 developer-weeks | Render the gallery and animate scenes from Python. |
| M1-M7 | 15-27 developer-weeks | Deliver the proposed editor and agent workflow. |

The developer owns implementation and test evidence. Ask a second person to review the image comparisons and try the clean install. A new desktop editor, a GPU backend and features absent from the pinned upstream release are outside these estimates.

## First work queue

Take these in order. Each row can become a pull request. The first ten working days cover the low end of M1 and M2. Allow up to ten more days if clipping, geometry or moving shadows need another iteration.

| ID | Change | Acceptance test |
|---|---|---|
| 01 · Days 1-2 | In `orbit.py`, turn reported image differences into a failing exit status. Add a reproducible gallery audit and pin the upstream revision. | Run all 11 existing tests. Corrupt one pixel in a temporary reference copy. The comparison must fail and report the angle. |
| 02 · Days 3-4 | Clip near and far intersections before division in preview and shaded paths. Preserve interpolated attributes and the top-left fill rule. | Test triangles inside, outside and crossing the plane with one or two vertices beyond it. No cracks, NaNs or whole-frame abort. |
| 03 · Day 5 | Add `plane` and `cone` in `cpu3d.py`. Reuse cylinder sides with a zero top radius. Match cap winding. | Build Castle unchanged. Count 156 objects and 4,703 triangles. Compare the ground face and roof silhouettes against JavaScript. |
| 04 · Days 6-7 | Respect two-sided materials and fog. Keep per-object vertex ranges and apply time-based swing to the flags. | At a fixed camera, compare front and back views. Only the four flag transforms vary as time changes. |
| 05 · Days 8-9 | Separate static and moving shadow casters. Restore the static depth map before adding the moving casters. | At four times, compare reused and fully rebuilt shadows. Moving a flag back must remove its previous shadow. |
| 06 · Day 10 | Repeat the chess orbit, run Castle at fixed times and record failures, memory, median and 95th-percentile time. | Attach the comparison report. Keep M2 open if either scene loses geometry or cached images differ from rebuilt images. |

### A motion test with a known answer

All four flags start with a base Y rotation of -30 degrees. They swing by 14 degrees with a 1.5 second period and different phases. The reference evaluator gives these final Y angles in degrees, rounded to two decimals. Seek back to 0.375 seconds and compare with a fresh render.

| Time (s) | obj_61 | obj_66 | obj_71 | obj_76 |
|---:|---:|---:|---:|---:|
| 0.000 | -30.00 | -16.11 | -33.48 | -43.02 |
| 0.375 | -16.00 | -31.75 | -43.56 | -24.85 |
| 0.750 | -30.00 | -43.89 | -26.52 | -16.98 |
| 1.125 | -44.00 | -28.25 | -16.44 | -35.15 |

**Where to start.** Use the [Castle scene](https://github.com/alparn/cpu3d/blob/122de8a48c802065fd8a606f075f2939429d155e/examples/castle.json) and [animation evaluator](https://github.com/alparn/cpu3d/blob/122de8a48c802065fd8a606f075f2939429d155e/src/scene.js) from the same revision. Keep raw frame buffers outside Git.
