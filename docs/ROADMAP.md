# CPU3D Python development plan

**Proposal v1.32 · 17 December 2026** · [Technical specification](SPECIFICATION.md) · [Combined PDF](cpu3d-plan-and-spec.pdf) · [Round 2](ROUND2.md) · [Astra results](ASTRA.md) · [Robot results](SHADOWS.md) · [AI handoff](../AI_HANDOFF.md)

## From Chess to a moving scene

**Steps 01–08D are complete.** All 16 gallery scenes load. A Python agent can now [frame a moving subject](../tests/framing/README.md) and measure its visibility. Animators can [stabilize the shadows](../tests/stability/README.md). The [model kit](../tests/kit/README.md) uses Python by default. The [shaded renderer](../tests/textures/README.md) projects PNGs in four ways. Agents can [save and replay datasets](../tests/dataset/README.md). Next, profile playback.

| Fast preview | Shaded view, supersampled |
|---|---|
| ![Fast chess view](../fast-view.png) | ![Shaded chess view](../cpu3d-chess.png) |

### What works today

| Check | Verified result | What it establishes |
|---|---|---|
| Chess preview | 36 camera angles, zero RGB or depth differences | Exact agreement with the reference fast mode for this static scene. |
| Object identity | 109 instances, 13 geometry recipes and 8 materials | Both Python views chose the same face at 14,155,776 pixel positions. All 109 objects appeared in every view. |
| Eight workers | Ordinary preview at 1.205 ms median and 1.918 ms worst p95 | The [04B orbit](../tests/selective/orbit.json) met the 3 ms p95 goal. At one worker, 5.456 ms met the 6 ms goal. |
| [Gallery audit](../tests/gallery/README.md) | All 2,126 objects prepare intact. | All 16 scenes match their authored face counts. |
| [Animation](../tests/gallery/results/audit.json) | All 846 tracks match at 26 samples each. | Ten camera paths, six fixed cameras and 49 wind tracks pass. |

### What counts as success

Python matched JavaScript fast at 122 times on [Chess and Castle](../tests/motion/README.md), [Station](../tests/station/README.md), [City](../tests/city/README.md), [Phone](../tests/phone/README.md), [Desk](../tests/desk/README.md) and [Fair](../tests/fair/README.md). The Phone movie adds a separate screen experiment.

**Shaded playback.** [Chess](../tests/playback/README.md) fell from 39.16 to 24.90 ms median with eight workers. Chess and Castle missed the 33.3 ms p95 target. [Kai](../tests/kai/README.md) matched JS fast on 36 views of both meshes.

**Baseline.** [Python 30e043a](https://github.com/steveonw/cpu3d-phyon/tree/30e043a1d5d1c7ce833e5c359021a1539dc02296) supplies the stock shader. [JavaScript 122de8a](https://github.com/alparn/cpu3d/tree/122de8a48c802065fd8a606f075f2939429d155e) supplies the preview comparison. See the [handoff](../AI_HANDOFF.md).

## What changed after testing

All 494 tests passed in three native configurations. NumPy passed 387 with 107 native-only skips. See [the test matrix](../tests/dataset/results/suite.json), [shadow tests](../test_shadow_cache.py) and [selective clipping](../tests/selective/README.md).

| Priority | Evidence | Decision |
|---|---|---|
| M1 · Compare | The [new run](../tests/orbit-01.json) identified view 7 and returned 1 for each corruption. Clean runs returned 0 at one and eight workers. | Complete. The 4, 36 and 120 pose timing tests pass. Missing and malformed files return 2. |
| M1 · Depth | Each shaded path went from 6 to 12 correct winners out of 12. Both matched all stored depths. | Complete. Preserve submission order across batches. See the [results](../tests/depth-02.json). |
| M1 · Identity | Substituting reverse IDs for draw order changed 21,594 of 59,049 winners with zero depth changes. | Complete. Use draw order to resolve ties and the source map to recover IDs. Test both color and ownership. |
| M2 · Visibility | At the saved 960 × 540 camera, hiding all four flags changed 150 pixels. The largest channel mean was only 0.0336 out of 255. | Check expected objects and local errors along with the global limit of 3. |
| M4 · Redraw | At 16 × 16, selecting only moving objects missed 1,497,704 changed pixel observations over 1,920 transitions. | Include stationary objects that change brightness. Compare every update to a full redraw. |

### Performance decisions

| Experiment | Measured result | Adoption rule |
|---|---|---|
| Robot shadows | Regional updates cut median shadow time by 69.71% at eight workers. Using the old map caused 7,794 RGB errors. | Keep full shading. [Retest](../tests/robot/README.md) with larger movers, two-sided flags and variable light. Check memory and p95. |
| Last-face cache | On Chess the median paired lap reduction ranged from 0.91% to 2.67%. | Keep the [shader trials](ASTRA.md) separate. Repeat on Castle after Step 05. |
| Local compiler target | With `-march=native`, one worker went from 3.481 to 3.006 ms and eight went from 1.175 to 1.024 ms. | Offer an opt-in local build after the 36-view checks. Preserve the portable default and disable floating-point contraction. |
| PNG level 1 | Median encoding fell from 22.46 to 10.98 ms. Median file size rose from 81,178 to 102,662 bytes. Decoded pixels matched. | Evaluate interactive requests with actual transfer costs. Keep compression configurable and time rendering separately. |

With a fixed camera and shadows off, reusing pixel colors cut moving-box frame times by 72.33% to 87.19%. With shadows on, we saw 3,478 color changes on stationary faces. Check shadow receivers before reusing colors.

**Sources.** [Build tests](../tests/review/results/checks.json), [flag controls](../tests/review/results/flags.json), [motion survey](../tests/review/results/motion.json) and [PNG results](../tests/round2/results/png.json). The motion survey used fixed cameras and full JavaScript renders.

### Remaining risks

Bound NumPy memory by generated fragments. Keep each span’s interpolation origin. Test moving flags against fresh shadow maps. Profile preview and shading latency on the target CPU.

## Milestones and effort

These are the original planning ranges for one experienced full-time developer reusing the native code and browser editor. M1 through M3 are complete. Estimate shaded rendering work separately. Optional performance experiments have no time allocation yet.

| Stage | Work and dependency | Evidence required to finish | Effort |
|---|---|---|---|
| M1 · Complete | Comparison failures, depth ties, clipping and stable object records. | Errors identify the view. All 12 winners agree. Near-plane crossings stay valid. Chess still matches. | 1-2 weeks |
| M2 · Complete | After M1. Build Castle and add swing, two-sided faces, fog and moving shadows. Exercise Chess orbit. | All four flags pass identity and angle checks. Removing one fails. Seek and shadow tests match fresh draws. | 1-2 weeks |
| M3 · Complete | Gallery geometry, seeded scatter and wind. | All 16 scenes build. Compare counts, bounds, shared meshes and seeded geometry. | 3-5 weeks |
| M4 · Scale | After M3. Finish motion, profile large scenes and compare direct drawing with ordered bands. | Deterministic seeking, camera paths and measured frame budgets. Any reuse matches a full redraw. | 3-5 weeks |
| M5 · Image quality | After M4. Add textures, patterns, materials, occlusion and filtering. Keep the 07J lighting checks. | Fixed-view image checks and motion review pass under matched settings. | 3-5 weeks |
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

Run [the gallery checks](../tests/gallery/README.md) for each feature, then verify completed scenes with color, depth and face IDs. Preserve [Kai](kai-mesh-test.mp4), [identity](../tests/identity-03.json) and [clipping](../tests/selective/README.md).

| Item | Change | Acceptance test |
|---|---|---|
| 01 · Complete | `orbit.py` reports RGB and depth failures and calculates p95 from the sample count. | Passed both corruption tests, 4, 36 and 120 poses and clean orbits on one and eight workers. |
| 02 · Complete | C and NumPy use the reference camera depth rule. Shadow depth stays signed. | Passed all 12 cases, batch splits, shared edges, preclipped faces and the 36-view depth check. |
| 03 · Complete | Shared records retain scene IDs, transforms, ranges, bounds and revisions. Both renderers capture the winner during the draw. | Passed shared-material, hide, delete, reorder, empty-scene and 36-view Chess tests. |
| 03A · Complete | Tested six shading strategies on Chess and five generated workloads. | 18,432 matching candidate draws. Keep the default. Recheck with animated shadows. |
| 03B · Complete | Compared full, split and regional shadows on a 22-part robot. | Exact depth, RGB and IDs for 12 poses and four seeks. All 21 edits passed. [Results](SHADOWS.md). |
| 04 · Complete | Clip camera crossings and preserve source IDs in both views. | [17 synthetic and 10 close Chess views](CLIPPING.md) matched. Edges, fans, empty views and the original orbit passed. |
| 04A · Complete | Validate scene data, guard snapshots and test each backend. | [Four configurations](../tests/safeguards/results.json) passed. The cap probe found 1,527 outward normals. |
| 04B · Complete | Reuse direct projections. Cut mixed faces in source order. | [108 Castle projections](../tests/selective/castle.json) matched full camera depth and face IDs. |
| 05A · Complete | Load Castle unchanged. Add the plane and 41 cones. Match wall and cap order. | 156 objects, 4,703 faces and 455 zero-area tip faces. [Gate and flag masks](../tests/castle/README.md) passed. |
| 05B · Complete | Light flat faces and two-sided flags. Cast both windings. | [Exact fast RGB without fog](../tests/castle/lighting.json) across 108 views. Both shadow windings passed. |
| 05C · Complete | Blend fog by eye distance after tone mapping. | [Exact preview RGB](../tests/castle/fog.json) in 108 views with fog on and off. Depth and faces unchanged. |
| 05D · Complete | Sample local swing in seconds and seek backward. | [123 frames](../tests/castle/motion.json) matched JS fast. All 28 removals and seven full redraws passed. |
| 05E · Complete | Compare full, split and regional shadows. | [Exact maps and images](../tests/castle/shadows/checks.json) for 123 poses, 28 removals and 23 editing checks. |
| 06 · Complete | Turn 108 Chess objects. Test both scenes. | [122 poses each](../tests/motion/README.md). Images, IDs, shadows, 90° turn and backward seek passed. |
| 06A · Complete | Group shared rotations and lighting. | [Chess preview](../tests/profile/README.md) fell 61.0% at eight workers. Both sweeps passed. |
| 06B · Complete | Retain shaded meshes. Test scheduling and Kai. | [Exact playback](../tests/playback/README.md) at both worker limits. The p95 goal remains open. |
| 07A · Complete | Build Station, sample bob and pulse, and preserve mesh colors. | [37 objects and 18,876 faces](../tests/station/README.md). All 158 frames matched JS fast. |
| 07B · Complete | Build City and follow the blimp and camera keys. | [319 objects and 17,694 faces](../tests/city/README.md). All 162 views matched JS fast. |
| 07C · Complete | Load Phone and test the display separately. | [65 objects and 25,188 faces](../tests/phone/README.md). All 162 fast views matched. |
| 07C.1 · Complete | Compare shapes, motion, cameras and rejected fields. | [2,126 objects](../tests/gallery/results/audit.json), 21,996 current pose samples and 416 camera samples. |
| 07D · Complete | Desk straps, spin, pivots and fast pattern color. | [49 objects and 28,308 faces](../tests/desk/README.md). All 166 fast views matched. |
| 07E · Complete | Position, target, up and vertical field of view. | [34 views on each Kai mesh](../tests/camera/README.md). Exact fast RGB, depth and face IDs. |
| 07F · Complete | Fair tubes, partial revolutions and flow. | [339 objects, 202 moving](../tests/fair/README.md). All 16 gondolas stay upright. |
| 07G · Complete | Outlines, holes and world-pivot swing. | [847 views](../tests/profiles/README.md). Every face ID matches. |
| 07H · Complete | Terrain plus surface displacement. | [480 exact views](../tests/noise/README.md) across three scenes. |
| 07I · Complete | Blades, seeded scatter and wind. | [168 exact views](../tests/seagrass/README.md) and 14 reference shadow maps. |
| 07J · Complete | Water, haze and shadowed beams. | [22 matched captures](../tests/atmosphere/README.md) and full-frame timings. |
| 08A · Complete | Fit a subject and verify visibility. | [180 shots](../tests/framing/README.md) at two sizes, plus occlusion and clipping controls. |
| 08A.1 · Complete | Stabilize shadows for live and planned shots. | [195 samples](../tests/stability/README.md). Zero false changes on the globe. The panel still casts a moving shadow. |
| 08B · Complete | Render kit jobs from Python. | [290 views](../tests/kit/README.md). Color, inverse depth and masks matched Node. |
| 08B.1 · Complete | Install and render without Node. | [Two clean installs](../tests/install/README.md), faster loading and 290 matching views. |
| 08C · Complete | Project PNGs on shaded models. | [12 views](../tests/textures/README.md). Native and NumPy matched. |
| 08D · Complete | Export aligned datasets. | [19 frames](../tests/dataset/README.md). All 469 files replayed exactly. |
| 09 · Next | Profile motion and shadows. | Measure p95, memory and pixel differences on four scenes. |

## After Step 08D

**The camera helper is ready for Python callers.** Supply stable IDs or one unique name. Check the returned status before using a shot. An obstructed subject can still be centered in the picture. [Examples](../tests/framing/README.md) · [Camera checks](../AI_HANDOFF.md#step-08a-checks)

### What the first camera checks showed

All 16 Fair bodies, an opposite pair and the moving kelp passed at both sizes. The [two-angle example](framing-search.png) shows why each part needs its own check. Keep calibrated kit cameras fixed during reference comparisons.

### What the orrery revealed

[Live and fixed shadows](../tests/stability/README.md) both stopped the globe flicker. Study fine lines on still surfaces separately. For overlapping transits, consider a query for objects behind the nearest blocker. Preserve the current one-owner pixel counts.

### Reconstruction and image quality

**08B and 08B.1 · Complete.** The [kit](../tests/install/README.md) installs the Python renderer with pip. Node is optional. The [290 comparisons](../tests/kit/results/views.json) matched on one and eight workers.

**08C · Complete.** [Four PNG projections](../tests/textures/README.md) passed on Phone, Neon and Pilot. All 474,217 texture samples were within one 8-bit level of the reference before lighting. Fast preview keeps the average tint.

**08D · Complete.** The [exporter](../tests/dataset/README.md) saves color, axial and inverse depth, masks, IDs and camera data. All 1,510,144 covered pixels projected back to their centers within 0.000001 pixel. Seeded replay matched at one and eight workers.

**09 · [Performance](../AI_HANDOFF.md#step-09-checks).** Profile posing, shadow fitting and rasterization. Seagrass at 960 × 540 took 154 ms median even with atmosphere off and 169 ms with high mode at eight workers. Report median and p95 times, memory and image differences on the same machine. Revisit the 33.3 ms shaded p95 goal. Keep movie generators and stills in Git. Distribute new movie files separately.

### How to accept a new feature

Load the pinned JavaScript scene with defaults and preload textures. Compare geometry and motion before whole frames. Preserve [08D](../tests/dataset/README.md), [08C](../tests/textures/README.md), [08B.1](../tests/install/README.md), [08B](../tests/kit/README.md), [08A.1](../tests/stability/README.md), [08A](../tests/framing/README.md), [07J](../tests/atmosphere/README.md), [07I](../tests/seagrass/README.md), [07H](../tests/noise/README.md), [07G pixel exceptions](../tests/profiles/results/differences.json), Fair and both Kai meshes. Reject unsupported fields explicitly.

### A motion test with a known answer

Each flag swings 14 degrees about a base Y rotation of -30 degrees every 1.5 seconds. These reference Y angles are rounded to two decimals. Seeking back to 0.375 s matched a fresh render, including the full shadow map.

| Time (s) | obj_61 | obj_66 | obj_71 | obj_76 |
|---:|---:|---:|---:|---:|
| 0.000 | -30.00 | -16.11 | -33.48 | -43.02 |
| 0.375 | -16.00 | -31.75 | -43.56 | -24.85 |
| 0.750 | -30.00 | -43.89 | -26.52 | -16.98 |
| 1.125 | -44.00 | -28.25 | -16.44 | -35.15 |

**Keep** [Castle](https://github.com/alparn/cpu3d/blob/122de8a48c802065fd8a606f075f2939429d155e/examples/castle.json) and its [evaluator](https://github.com/alparn/cpu3d/blob/122de8a48c802065fd8a606f075f2939429d155e/src/scene.js). Check a full cycle at 1.5 s and two cycles at 3 s. Keep raw buffers outside Git.
