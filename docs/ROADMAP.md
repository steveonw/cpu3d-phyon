# CPU3D Python development plan

**Proposal v1.1 · 15 December 2026** · [Technical specification](SPECIFICATION.md) · [Combined PDF](cpu3d-plan-and-spec.pdf) · [Evidence](REVIEW.md) · [Tests](../tests/review/README.md)

## From Chess to a moving scene

**Start with two correctness fixes.** The comparison reports success after a pixel mismatch, and shaded rendering picks the wrong surface in a depth tie. Keep Chess as the baseline. Next, preserve object IDs and build Castle, where four swinging flags test motion, visibility and shadows.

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

A Python script should load Castle unchanged, move its camera and show all four flags at the expected angles. Include animated Chess as a second motion test. Its 108 moving objects put a different load on the renderer.

**Version 1.1.** The [review](REVIEW.md) and [reproducible tests](../tests/review/README.md) move correctness, object identity and visibility ahead of gallery expansion. Partial redraw remains an experiment. The renderer still handles static scenes only.

**Baseline.** The [reviewed Python code](https://github.com/steveonw/cpu3d-phyon/tree/5b76f47bd354f9335be9fa53a1feabf5a1d7fc37) and [JavaScript reference](https://github.com/alparn/cpu3d/tree/122de8a48c802065fd8a606f075f2939429d155e) pin the comparison. The table above records the original benchmark.

## What changed after testing

All 11 existing tests passed. Separate probes found two renderer defects and a blind spot in the proposed image-quality check. Confirm each fix independently before using performance to judge a change.

| Priority | Evidence | Decision |
|---|---|---|
| M1 · Exit status | One modified red value in view 0 produced one reported mismatch and exit code 0. | Fail on RGB or depth errors. Preserve the affected view, channel and totals. |
| M1 · Depth | At depth 0.25 the reference and Python preview showed the first box. Native shading showed the second. | Match the reference depth test and write precision. Check both orders in both Python paths. |
| M2 · Visibility | Hiding four flags changed 351 pixels in Castle at time zero. The worst channel mean was only 0.037 out of 255. | Require per-object and local checks alongside the global limit of 3. Record visible pixels for each flag. |
| M4 · Redraw | Median change in reference fast mode was 0.032% of Castle pixels per step versus 26.761% for Chess and 48.035% for Seagrass. | Test a full redraw against selective updates. Include bookkeeping time. Keep a full fallback. |

### Two optimizations to evaluate

| Experiment | Measured result on Chess | Adoption rule |
|---|---|---|
| Local compiler target | With `-march=native`, one worker went from 3.481 to 3.006 ms and eight went from 1.175 to 1.024 ms. | Offer an opt-in local build after the 36-view checks. Preserve the portable default and disable floating-point contraction. |
| PNG level 1 | Median encoding fell from 22.46 to 10.98 ms. Median file size rose from 81,178 to 102,662 bytes. Decoded pixels matched. | Evaluate interactive requests with actual transfer costs. Keep compression configurable and time rendering separately. |

The compiler results are medians of three run medians on one Linux AMD EPYC host. A [second run](../tests/review/results/checks-rerun.json) cut preview time by 5.2% and 4.6%, versus 13.6% and 12.9% initially. PNG encoding fell from 19.69 to 10.66 ms on the rerun. Retest both options on the target machine.

**Sources.** Read the [measured results](../tests/review/results/checks.json), [flag controls](../tests/review/results/flags.json) and [motion survey](../tests/review/results/motion.json). The survey measured differences after full JavaScript renders with fixed cameras. It cannot predict an equivalent time saving.

## Milestones and effort

These are the original planning ranges for one experienced full-time developer reusing the native code and browser editor. Re-estimate after M1, after Castle and after the first dense animation. Optional performance experiments have no time allocation yet.

| Stage | Work and dependency | Evidence required to finish | Effort |
|---|---|---|---|
| M1 · Correctness | Start with comparison failures, depth ties, clipping and stable object records. | Mismatches fail by view. Both tie orders agree. Near-plane crossings stay valid. Chess still matches. | 1-2 weeks |
| M2 · Motion | After M1. Build Castle and add swing, two-sided faces, fog and moving shadows. Exercise Chess orbit. | All four flags pass identity and angle checks. Removing one fails. Seek and shadow tests match fresh draws. | 1-2 weeks |
| M3 · Gallery | After M2. Add the remaining ten types, nested recipes, paths and modifiers. | All 16 scenes build. Compare counts, bounds, shared meshes and seeded geometry. | 3-5 weeks |
| M4 · Scale | After M3. Finish motion, profile large scenes and compare direct drawing with ordered bands. | Deterministic seeking, camera paths and measured frame budgets. Any reuse matches a full redraw. | 3-5 weeks |
| M5 · Image quality | After M4. Add textures, patterns, materials, occlusion, atmosphere and filtering. | Fixed-view image checks and motion review pass under matched settings. | 3-5 weeks |
| M6 · Tools | After M4. Finish after M5. Add scene history, exports, HTTP and MCP. | All 19 tools pass contract tests. An agent edits, renders and undoes a scene. | 2-4 weeks |
| M7 · Delivery | After M5 and M6. Connect the browser editor, package and test installs. | A clean install passes the end-to-end editor and agent exercise. Publish results per platform. | 2-4 weeks |

### Choose the stopping point

| Deliverable | Cumulative effort | Primary use |
|---|---|---|
| M1-M2 | 2-4 developer-weeks | Demonstrate Castle and Chess motion. |
| M1-M4 | 8-14 developer-weeks | Render the gallery and animate scenes from Python. |
| M1-M7 | 15-27 developer-weeks | Deliver the proposed editor and agent workflow. |

Have a second person review the image comparisons and try a clean install. A new desktop editor, a GPU backend and features absent from the pinned upstream release are outside these estimates.

## First work queue

Each item can be a separate pull request. Start with the [review tests](../tests/review/README.md). Keep the original measurements intact and attach fresh results to each proposed fix.

| Item | Change | Acceptance test |
|---|---|---|
| 01 · Compare | In `orbit.py`, make RGB or depth mismatches fail the command. | Corrupt color and depth separately in temporary copies. Report the view, fail both, then pass clean runs with one and eight workers. |
| 02 · Depth | Align the native and NumPy depth tests with upstream. Preserve submission order. | Reverse the two boxes. Check exact and near ties, batch boundaries and shared edges. |
| 03 · Records | Retain IDs, local meshes, ranges, transforms, bounds and material references before flattening. | All 109 Chess objects map to the correct IDs. Hiding an object or sharing a material preserves other IDs. |
| 04 · Clip | Clip near and far crossings before division. Interpolate attributes and retain the top-left fill rule. | Test zero, one, two and three vertices outside a plane. No cracks, invalid values or frame abort. |
| 05 · Castle | Add plane and cone, then two-sided faces, fog and swing. Separate static and moving shadow casters. | Build 156 objects and 4,703 triangles. Test all flags, their shadow updates and deliberate removal. |
| 06 · Motion | Compare full and reused draws in Castle and animated Chess. Record time and memory separately. | Seek back after motion. Check object IDs, color and depth. At 15 s Chess should have turned 90 degrees. |

### A motion test with a known answer

Each flag swings 14 degrees about a base Y rotation of -30 degrees every 1.5 seconds. These reference Y angles are rounded to two decimals. Seek back to 0.375 seconds and compare with a fresh render.

| Time (s) | obj_61 | obj_66 | obj_71 | obj_76 |
|---:|---:|---:|---:|---:|
| 0.000 | -30.00 | -16.11 | -33.48 | -43.02 |
| 0.375 | -16.00 | -31.75 | -43.56 | -24.85 |
| 0.750 | -30.00 | -43.89 | -26.52 | -16.98 |
| 1.125 | -44.00 | -28.25 | -16.44 | -35.15 |

**Where to start.** Use the [Castle scene](https://github.com/alparn/cpu3d/blob/122de8a48c802065fd8a606f075f2939429d155e/examples/castle.json) and [animation evaluator](https://github.com/alparn/cpu3d/blob/122de8a48c802065fd8a606f075f2939429d155e/src/scene.js) from the same revision. Keep raw frame buffers outside Git.
