# CPU3D Python development plan

**Proposal v1.59.1 · 18 December 2026** · [Technical specification](SPECIFICATION.md) · [Combined PDF](cpu3d-plan-and-spec.pdf) · [Round 2](ROUND2.md) · [Astra results](ASTRA.md) · [Robot results](SHADOWS.md) · [AI handoff](../AI_HANDOFF.md)

**NS.7 · Source-family provenance and calibration (18 December 2026).** [Research addendum](NEGATIVE_SPACE_NS7.md) · [Kit protocol](https://github.com/steveonw/text-and-jpeg-reffence-to-3d-model/blob/be6ca885c1beb0a1c81b3a167498fdcc4ff2d539/docs/round2/STEP_NS7.md) · [94-case results](https://github.com/steveonw/text-and-jpeg-reffence-to-3d-model/blob/be6ca885c1beb0a1c81b3a167498fdcc4ff2d539/results/round2/ns7/measurements.json) · [NS.6 source-exchange replay](https://github.com/steveonw/text-and-jpeg-reffence-to-3d-model/blob/be6ca885c1beb0a1c81b3a167498fdcc4ff2d539/results/round2/ns7/ns6-replay.json). At equal review budgets, replacing the shared erroneous review with simulated truthful external range retains 319 correct and zero wrong removals in two prior controls (367 wrong in NS.6). Fresh two-family confirmation eliminates wrong cuts in the concealed A/B controls but leaves 172 wrong when all three sources share their error. Calibration fixes modeled shifts, not dishonest markers; dark foreground cannot establish cavity depth. No renderer/runtime or Kai change. Next: NS.8 conflict-aware source escalation and provenance/trust verification. Live Markdown is current; existing combined PDF is a historical snapshot, supplemented by the NS.7 Library handoff.

**NS.6 · Coverage-aware independent review (18 December 2026).** [Research addendum](NEGATIVE_SPACE_NS6.md) · [Kit protocol](https://github.com/steveonw/text-and-jpeg-reffence-to-3d-model/blob/93e0cb187bbef8d41922c4b46f9c7ba207ca7f01/docs/round2/STEP_NS6.md) · [86-case results](https://github.com/steveonw/text-and-jpeg-reffence-to-3d-model/blob/93e0cb187bbef8d41922c4b46f9c7ba207ca7f01/results/round2/ns6/measurements.json) · [66-case historical replay](https://github.com/steveonw/text-and-jpeg-reffence-to-3d-model/blob/93e0cb187bbef8d41922c4b46f9c7ba207ca7f01/results/round2/ns6/ns5-replay.json). Selective empty-prefix confirmation rejects all 26 previous false removals with no extra rays; adaptive-48 retains 4,561 of 4,941 previous correct cells. In fresh 84 independent-review cases all selective variants retain zero wrong cells; legacy robust selective adaptive-48 retains 5,762 valid vs 5,819 whole veto. Coverage-aware review salvages 530 valid mixed-error cells vs none with whole veto, but is not generally better than legacy targeting. Two deliberately shared wrong-source cases still yield 367 false adaptive-48 coverage removals. All 599 kit tests passed (24 new); 2,064 fresh reviewed journals restored prior bytes. Synthetic known registration/scale only, no production edit. Next NS.7 source-family provenance and calibration; 10A.1 remains separate.

**NS.5 · Sparse range targeting and matched-cost review (18 December 2026).** [Research addendum](NEGATIVE_SPACE_NS5.md) · [Kit protocol](https://github.com/steveonw/text-and-jpeg-reffence-to-3d-model/blob/35aafe726093678c7de555d387872a02ccd40c42/docs/round2/STEP_NS5.md) · [66-case results](https://github.com/steveonw/text-and-jpeg-reffence-to-3d-model/blob/35aafe726093678c7de555d387872a02ccd40c42/results/round2/ns5/measurements.json). At 144 total sampled rays (including review), spread/static/adaptive recovered 495/4,791/4,941 valid cells of 13,816. At 72 rays: 149/3,449/3,693. Feedback gives modest additional benefit over strong static targeting. Sparse review left 26 false removals across two coherently shifted spread-72 cases; no other arm retained wrong cells in these fixtures. All six blocked openings remained unresolved. All 575 tests passed (30 new); 396 transactions rolled back exactly; public-only repeat byte-identical. Known cube registration/scale, synthetic range only; no production changes. Next NS.6: coverage-aware independent review with selective acceptance. 10A.1 remains separate.

**NS.4 · Intelligent observation and calibrated range (18 December 2026).** [Research addendum](NEGATIVE_SPACE_NS4.md) · [Kit protocol](https://github.com/steveonw/text-and-jpeg-reffence-to-3d-model/blob/a8020d6197cd8b2e7ab576374c774fa425b70bad/docs/round2/STEP_NS4.md) · [62-case results](https://github.com/steveonw/text-and-jpeg-reffence-to-3d-model/blob/a8020d6197cd8b2e7ab576374c774fa425b70bad/results/round2/ns4/measurements.json). Two equal-budget requests per active arm, then independent held-out range review. Fixed and adaptive masks recovered 7,965 and 8,117 intended cells; ideal first-hit range recovered 18,563 and 18,396 (including 8,285 and 8,118 blind-recess cells). Adaptive range did not beat fixed near-top views. Corrupt geometry/calibration still generated wrong cuts before accurate holdout veto. All 545 kit tests passed (33 new), all 372 transactions rolled back exactly, repeat frozen requests and predictions byte-identical. No production geometry or runtime change. Next NS.5: varied opening orientation, blocked views and sparse targeted range. 10A.1 remains separate.

**NS.3 · Evidence-bounded scale brush (18 December 2026).** [Research addendum](NEGATIVE_SPACE_NS3.md) · [Kit protocol](https://github.com/steveonw/text-and-jpeg-reffence-to-3d-model/blob/94784a090d500e4fd09abee87da12d2c571bc752/docs/round2/STEP_NS3.md) · [68-case results](https://github.com/steveonw/text-and-jpeg-reffence-to-3d-model/blob/94784a090d500e4fd09abee87da12d2c571bc752/results/round2/ns3/measurements.json) · [Extra acquisition](https://github.com/steveonw/text-and-jpeg-reffence-to-3d-model/blob/94784a090d500e4fd09abee87da12d2c571bc752/results/round2/ns3/acquisition.json). Direct-one removed 9,727 intended cells with zero errors under accurate masks; coherent wrong masks defeated ordinary holdout. Two-direction plus two additional accurate near-axis reviews left zero false removals across the tested fixtures (7,097 intended cells recovered); whole-transaction independent-ray confirmation rejected every edit. All 340 transactions rolled back exactly; 509 kit tests and 3 separate acquisition tests passed. No production edits, renderer source or pin change. Next NS.4: evidence-driven new acquisition and smaller independently corroborated transactions. 10A.1 remains separate.

**NS.2 · Negative space and cast shadows (18 December 2026).** [Research addendum](NEGATIVE_SPACE_NS2.md) · [Kit protocol](https://github.com/steveonw/text-and-jpeg-reffence-to-3d-model/blob/110e83980c8a9305e816c8f2f006570c14598a68/docs/round2/STEP_NS2.md) · [Synthetic measurements](https://github.com/steveonw/text-and-jpeg-reffence-to-3d-model/blob/110e83980c8a9305e816c8f2f006570c14598a68/results/round2/ns2/measurements.json). The matched 694-candidate full arm accepted 23 correct classes, abstained 27 times, and accepted no wrong class across 50 fresh registered voxel fixtures; masks alone accepted 6, RGB without cast shadows accepted 8. Class is not geometry: complete candidate cuts would falsely remove 553 actual material cells. No edits applied. All 481 local kit tests passed, including 23 new tests; the first full-arm batch's public-only repeat is byte-identical. NS.3: evidence-bounded scale brush and rollback. 10A.1 remains separately queued. Renderer source, pin, model assets and defaults are unchanged.

**NS.1 · Negative-space safety (18 December 2026).** [Independent research addendum](NEGATIVE_SPACE_NS1.md) · [Kit protocol](https://github.com/steveonw/text-and-jpeg-reffence-to-3d-model/blob/d07aa1a128a8dc06f1d588bbdc9363ae830b6a88/docs/round2/STEP_NS1.md) · [Synthetic evidence](https://github.com/steveonw/text-and-jpeg-reffence-to-3d-model/blob/d07aa1a128a8dc06f1d588bbdc9363ae830b6a88/results/round2/ns1/measurements.json). Original carving remains the default; controlled flat-render proposals and explicitly supplied binary masks are opt-in. RGB resemblance does not certify empty space, and unavailable or out-of-frame rays abstain. All 458 local kit tests passed (26 new), synthetic replay byte-identical. No renderer code, pin or production asset changed. Next in this separate track: NS.2 competing local shadow/shape hypotheses. 10A.1 joint-deformation stabilization remains independently queued.

## From Chess to a moving scene

**Steps 01–09 and 09A.0–09A.17 are complete.** All 16 gallery scenes load. Agents can [frame subjects](../tests/framing/README.md), [stabilize shadows](../tests/stability/README.md) and [export datasets](../tests/dataset/README.md). The [model kit](../tests/ortho/README.md) now renders calibrated orthographic views in Python. [Eight held-out angles](../tests/holdout/README.md) now measure [signed carving and two closed exports](../tests/carving/README.md). [Playback profiling](../tests/speed/README.md) found the largest gains on Seagrass and the full Kai mesh.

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

All 535 tests passed in three native configurations. NumPy passed 420 with 115 native-only skips. See [the test matrix](../tests/speed/results/suite.json), [shadow tests](../test_shadow_cache.py) and [selective clipping](../tests/selective/README.md).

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
| 08E · Complete | Match orthographic cameras. | [18 views](../tests/ortho/README.md). Every reference depth code recovered. |
| 08F · Complete | Score reconstructions. | [Eight held-out views](../tests/holdout/README.md). Triangle depth error averaged 0.439% of height. |
| 08G · Complete | Test carving and mesh repair. | [14 comparisons](../tests/carving/README.md) and one closed 50k GLB. |
| 09 · Complete | [Profile motion and shadows](../tests/speed/README.md). | 13 workloads, 1,638 exact comparisons. Heavy scenes still miss budget. |
| 09A.0 · Complete | [Pair depth and outline support](https://github.com/steveonw/text-and-jpeg-reffence-to-3d-model/blob/c4f9fe8643038a39cd5147ac36d63592b99dcddf/docs/round2/STEP_09A_0.md). | 64 order checks passed. Historical models preserved. |
| 09A.1 · Complete | [Build controlled fixtures](https://github.com/steveonw/text-and-jpeg-reffence-to-3d-model/blob/2b776e91b0839d923e800e33d51fec58025b6504/docs/round2/STEP_09A_1.md). | Four matching controls, two visible hand errors and six ambiguous plate errors. |
| 09A.2 · Complete | [Trace observations](https://github.com/steveonw/text-and-jpeg-reffence-to-3d-model/blob/aa4324741a510f5cce641795a116e6e5ab666d63/docs/round2/STEP_09A_2.md). | 64 bridge cells localized. Missing depth and hidden plate errors remained unresolved. |
| 09A.3 · Complete | [Measure local clearance](https://github.com/steveonw/text-and-jpeg-reffence-to-3d-model/blob/6e50ffd3c59bffeee374ffe8a3958cd52b9697bd/docs/round2/STEP_09A_3.md). | All 15 profiles verified per seed; a hidden one-cell web remained unresolved. |
| 09A.4 · Complete | [Compare competing explanations](https://github.com/steveonw/text-and-jpeg-reffence-to-3d-model/blob/3328009b50d79c36c55888c10f38bc70c4a6238f/docs/round2/STEP_09A_4.md). | 39/39 requests reduced the mask-compatible set across three seeds; zero edits. |
| 09A.5 · Complete | [Reversible evidence-supported edits](https://github.com/steveonw/text-and-jpeg-reffence-to-3d-model/blob/7276feaf904f840a2b73171a1dea8d72faaa8432/docs/round2/STEP_09A_5.md). | 15 exact corrections and 126 rejected harmful probes across three seeds. |
| 09A.6 · Pilot complete | [Paired agent comparison](https://github.com/steveonw/text-and-jpeg-reffence-to-3d-model/blob/2dedef8763381684faef626f98c5bee61034ca27/docs/round2/STEP_09A_6.md). | 2 wins, 16 ties; unequal actual requests; identical matched-evidence geometry. |
| 09A.7 · Pilot complete | [Matched single-observation audit](https://github.com/steveonw/text-and-jpeg-reffence-to-3d-model/blob/d803f8939886ec869366b17f7d1d9862c3f8b35e/docs/round2/STEP_09A_7.md) | Legacy better total correction; no harmed cells. |
| 09A.8 · Pilot complete | [Sparse exact range](https://github.com/steveonw/text-and-jpeg-reffence-to-3d-model/blob/b2efaedbb8ced7a030d8f6d5a754daa2672b84f5/docs/round2/STEP_09A_8.md) | Adaptive leads sparse quotas; full-view fallback. |
| 09A.9 · Pilot complete | [Artist-inspired visual diagnostics](https://github.com/steveonw/text-and-jpeg-reffence-to-3d-model/blob/7110c4d8538d34a8825de512ff955a9f48ee3799/docs/round2/STEP_09A_9.md) | Outline tracing and visual guidance improve inspection; no edit authority. |
| 09A.10 · Pilot complete | [Adaptive comparative scale brush](https://github.com/steveonw/text-and-jpeg-reffence-to-3d-model/blob/62d9babcb3ba1cad79bb6a2fa8e393d846fa501c/docs/round2/STEP_09A_10.md) | Evidence-only wins; raw and inferred proposals can damage intentional geometry. |
| 09A.11 · Pilot complete | [Ambiguity-driven brush selection](https://github.com/steveonw/text-and-jpeg-reffence-to-3d-model/blob/de615bad6993e51391c858e3cb41f99103543586/docs/round2/STEP_09A_11.md) | Weighted disagreement modestly leads; staged acquisition loses evidence coverage. |
| 09A.12 · Pilot complete | [Distinguish then certify](https://github.com/steveonw/text-and-jpeg-reffence-to-3d-model/blob/c9ec6412983891b1d143c766a643989ed90e021f/docs/round2/STEP_09A_12.md) | Certification improves verified corrections; topology rejects whole batches on mixed repairs. |
| 09A.13 · Pilot complete | [Support-aware connected subsets](https://github.com/steveonw/text-and-jpeg-reffence-to-3d-model/blob/6d6db0fce6e345e335321b9a7985433e5d1d5608/docs/round2/STEP_09A_13.md) | 438 extra correct cells from spatial splitting with unchanged gate and identical measurements. |
| 09A.14 · Pilot complete | [Action-aware acquisition](https://github.com/steveonw/text-and-jpeg-reffence-to-3d-model/blob/ef53ff2d42c1d99fe074f2613781a7338e489fd6/docs/round2/STEP_09A_14.md) | Matched 16-ray comparison, fixed selective brush. |
| 09A.15 · Pilot complete | [Response-adaptive acquisition](https://github.com/steveonw/text-and-jpeg-reffence-to-3d-model/blob/9f33df9c1648b7593837f870148dbca77a10c0ce/docs/round2/STEP_09A_15.md) | +16 corrected cells for sequential vs frozen at the same 16-ray budget. |
| 09A.16 · Pilot complete | [Practical transfer gate](https://github.com/steveonw/text-and-jpeg-reffence-to-3d-model/blob/2839cdba6246358852fdc496b1d50b6025b500da/docs/round2/STEP_09A_16.md) | Fixed 84 vs sequential 79 cells corrected; no harm. |
| 09A.17 · Bridge complete | [Local mesh appearance tools](https://github.com/steveonw/text-and-jpeg-reffence-to-3d-model/blob/418947bbfdb03cca33eb72dccb6f5e67116386cf/docs/round2/STEP_09A_17.md) | Opt-in refinement and RGB brush; no geometry inference. |
| 10A · Pilot | Controlled skinning and source-preserving skinned GLB export. | [Procedural tube results](https://github.com/steveonw/text-and-jpeg-reffence-to-3d-model/blob/89f82d5dc0f10ccaa3a122ac912f181e399d8bbd/docs/round2/STEP_10A.md); private evaluation retained in Library; production promotion blocked. |
| 10A.0 · Maintenance | Apply independent patches, singular orbit guard, and clean test imports. | [Verification](MAINTENANCE_10A_0.md); 442 kit tests; hosted gate later passed 290/290 at both counts; [pin promoted](https://github.com/steveonw/text-and-jpeg-reffence-to-3d-model/commit/aa0a401e4de45755070ce84760cab874a2c273c3). |
| 10A.1 · Next | Local joint-deformation stabilization. | Matched bends, explicit attachment protection, strain and independent overlap checks; no larger animation scope without passing gates. |
| 10 · Proposed | Pose a skinned Kai. | Verify joint motion, weights and a rigged GLB. |

## After Step 09

**Cameras and reconstruction.** Use [fixed inputs](../tests/ortho/README.md) for comparisons. A framing search changes the camera. Keep it separate from the calibration checks.

### What to preserve

- [08A](../tests/framing/README.md) measures visible pixels per object. The [orrery](../tests/stability/README.md) showed why a single winner cannot identify every obscured object. Live and fixed shadow fits both stopped the tested flicker.
- [08B and 08B.1](../tests/install/README.md) install the kit renderer without Node. All 290 legacy perspectives matched the JavaScript reference. Keep the [four PNG projections](../tests/textures/README.md) and preview tints.
- [08D](../tests/dataset/README.md) reproduced 469 files at one and eight workers. [08E](../tests/ortho/results/cameras.json) verified 18 orthographic views and 6,566,362 reference depths. Preserve v1 batches alongside the new v2 features.

- [08F](../tests/holdout/README.md) measured 96.24% outline overlap and 0.439% mean absolute depth error with triangles. Keep these cameras out of fitting. Track the 18 colors and eight paired clay images separately.

- [08G](../tests/carving/README.md) reached 96.48% overlap with the corrected signed version, which still has open edges. Keep the default voxel carver and the original controls. Use the separate sealed 50k GLB for render tests. Its overlap was 94.85%.

- [09](../tests/speed/README.md) paired each build on 120 poses. Seagrass preview took 59.9% less time and shaded took 38.4% less. Preserve the original full redraw, buffer checks and separate timing of high atmosphere. Revisit the Seagrass camera pass and Fair pose updates before claiming real-time performance.

- [09A.0](https://github.com/steveonw/text-and-jpeg-reffence-to-3d-model/blob/c4f9fe8643038a39cd5147ac36d63592b99dcddf/docs/round2/STEP_09A_0.md) fixed point-order dependence in the kit. Retain the [measured comparison](https://github.com/steveonw/text-and-jpeg-reffence-to-3d-model/blob/c4f9fe8643038a39cd5147ac36d63592b99dcddf/results/round2/09a0/measurements.json) including unchanged padded voxel results and the open edges on the trimmed signed meshes.

- [09A.1](https://github.com/steveonw/text-and-jpeg-reffence-to-3d-model/blob/2b776e91b0839d923e800e33d51fec58025b6504/docs/round2/STEP_09A_1.md) produced three sets of identical inputs with different correct answers. Preserve the [fixed observations](https://github.com/steveonw/text-and-jpeg-reffence-to-3d-model/blob/2b776e91b0839d923e800e33d51fec58025b6504/results/round2/09a1/measurements.json), blind controls, local clearance and [independent triangle checks](https://github.com/steveonw/text-and-jpeg-reffence-to-3d-model/blob/2b776e91b0839d923e800e33d51fec58025b6504/results/round2/09a1/benchmark.json). Keep labels outside inspection.

- [09A.2](https://github.com/steveonw/text-and-jpeg-reffence-to-3d-model/blob/aa4324741a510f5cce641795a116e6e5ab666d63/docs/round2/STEP_09A_2.md) follows camera pixels to candidate cells. Preserve the [frozen results](https://github.com/steveonw/text-and-jpeg-reffence-to-3d-model/blob/aa4324741a510f5cce641795a116e6e5ab666d63/results/round2/09a2/measurements.json), one count per mirrored pair and explicit uncertainty. Use the [offline viewer](https://github.com/steveonw/text-and-jpeg-reffence-to-3d-model/blob/aa4324741a510f5cce641795a116e6e5ab666d63/results/round2/09a2/inspect.html) to inspect a ray from both ends.

- [09A.3](https://github.com/steveonw/text-and-jpeg-reffence-to-3d-model/blob/6e50ffd3c59bffeee374ffe8a3958cd52b9697bd/docs/round2/STEP_09A_3.md) freezes candidate-only sections and a confined gauge atlas before the reviewer reveals probe positions. Three seeds verified all 15 profiles per seed. Never equate candidate blockage with a source defect; keep the hidden web and plate worlds unresolved.

- [09A.4](https://github.com/steveonw/text-and-jpeg-reffence-to-3d-model/blob/3328009b50d79c36c55888c10f38bc70c4a6238f/docs/round2/STEP_09A_4.md) freezes competing occupancy hypotheses and ranks source camera groups before private scoring. Three seeds, 68 hypotheses and 13 requests each; all requests reduced the compatible set, including cases outside all proposed shapes. [Public numeric review](https://github.com/steveonw/text-and-jpeg-reffence-to-3d-model/blob/3328009b50d79c36c55888c10f38bc70c4a6238f/results/round2/09a4/summary.html).

- [09A.5](https://github.com/steveonw/text-and-jpeg-reffence-to-3d-model/blob/7276feaf904f840a2b73171a1dea8d72faaa8432/docs/round2/STEP_09A_5.md) demonstrated five exact local corrections and five exact rollbacks per seed, with six clean and ten unresolved cases retained. 42/42 harmful probes and both wrong-depth thumb alternatives were rejected per seed. [Public review](https://github.com/steveonw/text-and-jpeg-reffence-to-3d-model/blob/7276feaf904f840a2b73171a1dea8d72faaa8432/results/round2/09a5/summary.html).

### Next work

| Stage | Experiment | Check before continuing |
|---|---|---|
| 09A.6 · Pilot complete | [Agent comparison](https://github.com/steveonw/text-and-jpeg-reffence-to-3d-model/blob/2dedef8763381684faef626f98c5bee61034ca27/docs/round2/STEP_09A_6.md) | 2 wins, 16 ties; no harmed cells. |
| 09A.7 · Pilot complete | [Matched single-observation audit](https://github.com/steveonw/text-and-jpeg-reffence-to-3d-model/blob/d803f8939886ec869366b17f7d1d9862c3f8b35e/docs/round2/STEP_09A_7.md) | Legacy better total correction; no harmed cells. |
| 09A.8 · Pilot complete | [Sparse exact range](https://github.com/steveonw/text-and-jpeg-reffence-to-3d-model/blob/b2efaedbb8ced7a030d8f6d5a754daa2672b84f5/docs/round2/STEP_09A_8.md) | Adaptive leads sparse quotas; full-view fallback. |
| 09A.9 · Pilot complete | [Artist-inspired visual diagnostics](https://github.com/steveonw/text-and-jpeg-reffence-to-3d-model/blob/7110c4d8538d34a8825de512ff955a9f48ee3799/docs/round2/STEP_09A_9.md) | Outline tracing and visual guidance improve inspection; no edit authority. |
| 09A.10 · Pilot complete | [Adaptive comparative scale brush](https://github.com/steveonw/text-and-jpeg-reffence-to-3d-model/blob/62d9babcb3ba1cad79bb6a2fa8e393d846fa501c/docs/round2/STEP_09A_10.md) | Evidence-only wins; raw and inferred proposals can damage intentional geometry. |
| 09A.11 · Pilot complete | [Ambiguity-driven brush selection](https://github.com/steveonw/text-and-jpeg-reffence-to-3d-model/blob/de615bad6993e51391c858e3cb41f99103543586/docs/round2/STEP_09A_11.md) | Weighted disagreement modestly leads; staged acquisition loses evidence coverage. |
| 09A.12 · Pilot complete | [Distinguish then certify](https://github.com/steveonw/text-and-jpeg-reffence-to-3d-model/blob/c9ec6412983891b1d143c766a643989ed90e021f/docs/round2/STEP_09A_12.md) | Certification improves verified corrections; topology rejects whole batches on mixed repairs. |
| 09A.13 · Pilot complete | [Support-aware connected subsets](https://github.com/steveonw/text-and-jpeg-reffence-to-3d-model/blob/6d6db0fce6e345e335321b9a7985433e5d1d5608/docs/round2/STEP_09A_13.md) | 438 extra correct cells from spatial splitting with unchanged gate and identical measurements. |
| 09A.14 · Pilot complete | [Action-aware acquisition](https://github.com/steveonw/text-and-jpeg-reffence-to-3d-model/blob/ef53ff2d42c1d99fe074f2613781a7338e489fd6/docs/round2/STEP_09A_14.md) | Matched 16-ray comparison, fixed selective brush. |
| 09A.15 · Pilot complete | [Response-adaptive acquisition](https://github.com/steveonw/text-and-jpeg-reffence-to-3d-model/blob/9f33df9c1648b7593837f870148dbca77a10c0ce/docs/round2/STEP_09A_15.md) | +16 corrected cells for sequential vs frozen at the same 16-ray budget. |
| 09A.16 · Pilot complete | [Practical transfer gate](https://github.com/steveonw/text-and-jpeg-reffence-to-3d-model/blob/2839cdba6246358852fdc496b1d50b6025b500da/docs/round2/STEP_09A_16.md) | Fixed 84 vs sequential 79 cells corrected; no harm. |
| 10A · Pilot | Controlled skinning and source-preserving skinned GLB export. | [Procedural tube results](https://github.com/steveonw/text-and-jpeg-reffence-to-3d-model/blob/89f82d5dc0f10ccaa3a122ac912f181e399d8bbd/docs/round2/STEP_10A.md); private evaluation retained in Library; production promotion blocked. |
| 10A.0 · Maintenance | Apply independent patches, singular orbit guard, and clean test imports. | [Verification](MAINTENANCE_10A_0.md); 442 kit tests; hosted gate later passed 290/290 at both counts; [pin promoted](https://github.com/steveonw/text-and-jpeg-reffence-to-3d-model/commit/aa0a401e4de45755070ce84760cab874a2c273c3). |
| 10A.1 · Next | Local joint-deformation stabilization. | Matched bends, explicit attachment protection, strain and independent overlap checks; no larger animation scope without passing gates. |

**10 · Proposed.** Try a skeleton and weighted skinning on Kai after validating a lighter mesh. Current robot tests move rigid parts.

### How to accept a new feature

Use the pinned JavaScript defaults and textures. Compare geometry and motion before pixels. Keep [07J](../tests/atmosphere/README.md), [07I](../tests/seagrass/README.md), [07H](../tests/noise/README.md), [07G exceptions](../tests/profiles/results/differences.json), Fair and both Kai meshes. Reject unsupported settings explicitly.

### A motion test with a known answer

Each flag swings 14 degrees about a base Y rotation of -30 degrees every 1.5 seconds. These reference Y angles are rounded to two decimals. Seeking back to 0.375 s matched a fresh render, including the full shadow map.

| Time (s) | obj_61 | obj_66 | obj_71 | obj_76 |
|---:|---:|---:|---:|---:|
| 0.000 | -30.00 | -16.11 | -33.48 | -43.02 |
| 0.375 | -16.00 | -31.75 | -43.56 | -24.85 |
| 0.750 | -30.00 | -43.89 | -26.52 | -16.98 |
| 1.125 | -44.00 | -28.25 | -16.44 | -35.15 |

**Keep** [Castle](https://github.com/alparn/cpu3d/blob/122de8a48c802065fd8a606f075f2939429d155e/examples/castle.json) and its [evaluator](https://github.com/alparn/cpu3d/blob/122de8a48c802065fd8a606f075f2939429d155e/src/scene.js). Check a full cycle at 1.5 s and two cycles at 3 s. Keep raw buffers outside Git.

### 09A.6 pilot finding and next decision

One actual cooperative AI agent and a rule-based control received identical anonymous inputs and the same maximum of one source observation and one typed edit per case. On 18 fresh synthetic cases, initial true errors were 3,029 for each; control ended at 1,553, agent at 1,457. Control improved 6 cases (4 exact), agent 8 (5 exact); 2 wins, 16 ties, no losses. Requests were 7 (6 mask, 1 ideal range) versus 13 (10 mask, 3 ideal range). Neither harmed any previously correct cell or changed a clean control; all 14 committed edits rolled back exactly. Posthoc, unchanged deterministic menu selection on the agent-acquired evidence reproduced all 16 group choices and all 18 final grids. The gain came from where to look and extra observations, not superior editing.

One pilot, cooperative separation (no conversation history, shared workspace; not OS-isolated), unequal actual source costs, no exact token/compute accounting or generalization. Exact synthetic first-hit range is not natural-image depth. Nine new private tests, 123 loadable kit tests passed, 11 historical blocked by missing scikit-image; four public policy smoke tests. Recorded decisions replayed both seals and numeric score byte for byte; not a second AI inference. The private Library archive contains the complete fixture/evaluation/reviewer and results; public repo includes policy harness, aggregate review and numeric results. No production geometry/carver/export default changed.

Proposed 09A.7: preregister matched actual mask/range cost and stopping rules; improve deterministic active-view selection on separate development fixtures, then freeze and evaluate new sealed cases over multiple independent agent runs/seeds. Include noisy/calibrated masks, contradictions and unobservable regions. Report benefit per observation/cost, unnecessary requests, worst-region/axis errors, correct abstention, safety and rollback. Keep procedural CAD, negative space and adaptive resolution separate; do not advance to rigging unresolved anatomy.

### 09A.7 finding and next decision

Matched single-observation pilot: 28 synthetic cases, 22 distinct public-input groups; 26 cases/20 groups per sensor quota. Incremental cells over no-observation edit: legacy 4,756 mask / 4,913 range; AI and new CPU 1,965 / 3,256; evaluator-only best 4,864 / 5,974. AI and new CPU produced identical final grids under each sensor. New ranker/AI improved 13 range cases vs legacy 11, but missed large rounded through-hole opportunities. No previously correct cell harmed among 184 frozen outcomes. Keep legacy as baseline.

Separate experimental witness preflight allowed an exact two-cell atomic replacement rejected by static singleton protection; negative controls passed. Old gate remains in trial/defaults. 10 new tests; 133 loadable kit tests passed, 11 historical blocked by absent scikit-image. Replayed all choice/source/outcome seals and numeric score byte for byte. One cooperative blinded AI run, shared workspace not OS isolated, correlated template families, controlled exact synthetic range, no measured inter-sensor prices or sequential-optimality claim. Public aggregates only; private Library evidence archive includes full source/answer key.

09A.8: compare sparse spot-range measurements at matched sample quotas, broaden candidate hypothesis coverage including curved/rounded passages; keep evidence and inferred geometry separate. 09A.9: artist-inspired outline/filters, local surface and triangle cues, source consistency. 09A.10: develop the user-proposed adaptive scale brush for additive/subtractive bounded proposals, using surrounding proportions, taper and depth, with gated verification, separately labeled inferred variants and exact rollback. Stage labels beyond 09A.7 were provisional at this point; see completed 09A.10 below.

### 09A.8 finding and next decision

34 synthetic cases / 27 public groups; 32 cases / 25 groups available. At 16 pixels per case: spread 57, random 7, targeted same-camera 309, adaptive signed-camera 761 additional corrected cells. Full legacy/adaptive camera comparators: 3,593 / 4,389. Adaptive uses 0.39% of pixels and recovers 17.3% of its full-frame gain. No correct cells harmed in 646 frozen outcomes. Same-axis range reveals recessed surfaces; solid rounded bore and reverse-side recess missed. Full-frame fallback remains necessary.

Separate measurement-only caliper: centers, widths, thicknesses, gap, bounded interpolation across comparable candidate donor sections. Four development sections: gap MAE 0.30 vs 0.50 cells using constant donor. This is an inferred estimate, not source evidence. Zero edits; no brush implementation.

18 new tests; 151 loadable passed, 11 historical tests blocked by absent scikit-image. Request and outcome freezes and scores replayed byte for byte; corrected an overly strict identical-input audit assertion (different observed replies may differ), without changing frozen requests/outcomes. Exact synthetic range, one seed, correlated templates; no measured sensor cost, AI arm, optimality or real-image claim. Old gate unchanged; full range comparator has no separate full mask constraint.

09A.9: isolate artist-inspired aligned outline overlays, contrast/color/shading filters, mesh/triangle outliers, and inconsistent-reference controls. Test false positives from genuine seams, folds and stylization; keep silhouette, shading, range and candidate-only hypotheses distinct. 09A.10: compare fixed-radius brush, adaptive proportional brush and no-change/evidence-only controls; measure along-length taper and independent depth, retain original gate, reversible inferred variants and exact rollback.

### 09A.9 finding and next decision

64 synthetic cases / 59 public groups / 128 signed views. True first-hit differences: 5,948 pixels. Raw RGB 2,245 true / 35,664 false; aligned RGB 2,017 / 11,553; outline 1,209 / 112; outline + filtered cues 1,628 / 2,192. All false outline flags occurred with unreliable references. Eight unregistered views, 280 conflicting world-plane rays suppressed. Visual-guided pixel requests at matched 16 quota found 306 true first-hit mismatches vs candidate-only 76 (2,048 requests per arm); 4 quota 107 vs 16. These are not cell corrections. Hidden cavity and identical-normal recess remained unresolved in neutral views.

Wireframe control: same square can contain sliver triangles (0.00231 quality); shifted wrong-depth square keeps good quality (0.866). Triangle and candidate-only depth-jump signals are inspection cues, never geometry authority.

25 new public tests; 176 loadable passed, 11 historical scorer tests blocked by missing scikit-image. Fresh freeze and score replay byte-for-byte. Synthetic depth-gradient RGB, supplied external fiducial correspondences (not detected automatically), simple scale/translation, controlled ternary masks and JPEG/lighting variation; one seed, correlated shapes, no AI arm, no geometry edits. Original geometry verifier unchanged. Private evidence includes full inputs/maps, evaluator-only truth and offline viewer.

09A.10: test the user-proposed adaptive scale brush for bounded additive and subtractive hypotheses. Compare no-change/evidence-only, fixed size/depth, local comparative caliper and fitted centerline/taper. Use measured-free and measured-hit constraints only for verified edits; make separately labeled inferred reversible variants where evidence is incomplete. Test intentional webs/contact, missing tips, asymmetry, taper and changing thickness, visible and hidden cavities, unreliable references, rollback and independently scored harm. Do not force an inferred gap or manufacture depth from shading. Keep 09A.8 sparse measurement and 09A.9 visual diagnostics as inspection helpers.

### 09A.10 finding and next decision

48 synthetic cases / 40 public groups / 768 shared signed exact first-hit samples. Raw fixed 5,361 corrected / 7,029 harmed; comparative caliper 5,229 / 6,853; fitted 5,087 / 7,595. Mask + 16 verified: evidence-only 1,169 corrected, fixed 1,148, caliper 1,113, fitted 1,079; all zero harm. Mask-only evidence 992, fixed 992, caliper 932, fitted 902; zero harm.

Sparse inferred previews each correct 754 and harm 490 cells; all harm in two intentional enclosed cavities with identical first-hit evidence to unwanted cavities. Missing-tip cases have no bracketed donors, so abstain. Conflicts block editing. Experimental CLI exports separate NPY/OBJ variants and verifies exact rollback. Explicit stroke/part count supplied, one synthetic seed, no AI, no actual image-derived depth. 30 new tests, 206 loadable tests passed; 11 historical tests blocked by missing scikit-image. Frozen score replay byte-identical. No production geometry default changes.

09A.11: compare conservative candidate variants (including no change) and use their predicted first-hit disagreement to prioritize actual calibrated observations at matched quotas. Test held-out donor cross-sections, fresh seeds and families, intentional geometry, contradictions and unobservable sealed cavities. Do not infer depth from RGB or treat candidate-only fit as source authority. If obtainable evidence cannot distinguish proposals, abstain or request different evidence. Keep verified and reversible inferred variants separate, retain the original verifier, compare against evidence-only.

### 09A.11 finding and next decision

48 synthetic cases / 38 public groups / two seeds / four new families. Each policy uses 4 and 16 signed exact first-hit measurements per case. Mask only 510 corrected. At 16: legacy 681, candidate-only 538, disagreement 700, donor-weighted 719, staged 598; zero verified harm across 528 outcomes. Weighted vs legacy: 5 wins, 4 losses, 39 ties; +38 cells. Weighted vs staged: 121 more corrections, same first four. Staged vs weighted 1 win, 9 losses, 38 ties.

Caliper held-out donor union error 2.87%, fixed 3.56%, fitted 5.59% across 136 sections per method. After four replies: 13 no range-compatible variants, 26 one, nine two; staged frequently lost disagreement priority before sufficient certification. Four unwanted sealed cavities remain invisible to all signed first hits. One compatible variant is not proof; masks alone had three sole-compatible wrong variants. 29 new tests, 235 loadable passed (11 historical blocked); freeze replay byte-identical. Synthetic calibrated ranges, supplied stroke/part count, no AI arm or natural-image depth. All verified outputs use unchanged evidence-only gate; raw hypotheses never committed. CLI and private reviewer show calibrated requests and compatible alternatives.

09A.12: distinguish, then certify. Split the observation objective into information gain (which of the candidate alternatives survives?) and direct evidence acquisition (which occupied/free cells can be verified?). Reserve a matched-budget certification phase after agreement collapses or all proposals are contradicted; retain an explicit unknown option and use conservative residual-guided priorities. On new families and seeds compare legacy, donor-weighted static, staged disagreement and two-phase certification at matched quotas. Score useful new certified cells, corrected cells, harm, abstention, inaccessible geometry and exact rollback. No unsupported edit or inference of depth from RGB; first-hit invisible interiors require different evidence or expressed intent.

### 09A.12 finding and next decision

48 paired synthetic cases / 38 public groups / 12 families / two fresh seeds. At 4 rays: legacy 657; weighted, staged and both certifiers 735 correct cells. At 16: masks 613, legacy 815, weighted 940, staged 786, certify 983, no-extra-ghost 983. Zero verified harm across 528 outcomes; all 24 controls unchanged. Certify vs weighted: 9 wins, 2 losses, 37 ties. Certify vs staged: 11 wins, 2 losses, 35 ties. Extra ghost weighting ties the no-extra-weight arm in all 48 cases.

New direct cell support vs masks: legacy 375, weighted 416, staged 251, certify 766, no-extra-ghost 767. In twisted ribbons, certification finds 240 new direct cell supports but corrects only 3 cells vs 190 by weighted; the unchanged topology gate rejects whole batches that create disconnected components. Two defects hidden from all six signed views; three hidden from available views. Initial 7018 wrong cells, 6035 remain after certification; 18 cases have no compatible raw alternative. 25 new tests passed, 260 loadable tests passed (11 historical scorer tests blocked by missing scikit-image); exact frozen replay. Synthetic exact range, supplied stroke/part count, no AI arm or actual photo depth. Ghost ledger partitions, never commits inferred geometry.

09A.13: support-aware connected subsets. Use the simpler certifier without extra ghost weighting as acquisition baseline; compare original batch verifier with deterministic, bounded evidence-only connected subset search. Respect the original gate: no new disconnected components, no source regression, protected witnesses, exact rollback and no unauthorized additions or removals. Test split-patch and mixed add/subtract cases, intentional controls and hidden geometry on fresh seeds. Score useful committed cells as well as new support, harm, abstention and compute. Calibrated brush size/depth or chisel remains a proposal, not proof.

### 09A.13 finding and next decision

48 paired cases / 42 public groups / 12 families / two fresh seeds. Identical 0, 4 and 16 source-ray budgets. Corrected cells at 0: 1460 all; at 4: batch 1562, connected and split 1565; at 16: batch 1790, connected 1937, split 2228. Same 2255 directly eligible cells at 16; split commits 98.8%, batch 79.4%. Split vs batch +438 cells, 8 wins, 40 ties, 0 losses; vs connected +291, 3 wins, 45 ties. Zero verified harm in 432 outcomes and 24 controls unchanged.

Preserve the old batch result as seed. Six-connected groups, deterministic largest-first; re-label longest-axis split children after rejection. Each accepted increment and final aggregate pass the unchanged gate; cap 48 extra attempts and 4096 cumulative cells. At 16 rays: 163 extra gate checks, 59 accepted groups, 20 split steps, max 34 attempts; no cap hit. Fresh ribbon 2 vs 159 corrections, 161 eligible. 8293 starting wrong cells, 6065 remain; 27 directly eligible but uncommitted. Two exact corrections; three invisible to available views. 30 new tests, 290 loadable passed (11 historical scorer tests blocked by missing scikit-image); byte-identical frozen replay. Synthetic exact rays and supplied stroke/parts; no live photo depth or autonomous AI. Greedy not globally optimal; component count is not manifold/rigging proof. No production default change.

09A.14: action-aware acquisition. Hold selective repair fixed; compare existing 09A.12 no-extra-ghost certification against matched-budget source ray selection that prioritizes evidence for connected repairs, missing attachment contacts and completing support groups. Do not invent hidden depth or weaken topology, original witness, no-regression or rollback rules. Test new geometry, paired controls, conflicts and camera limits. Score verified corrections, directly eligible and newly supported cells, residual blocked support, harm and compute. If source rays cannot distinguish alternatives, ask for additional calibrated measurements/views or explicit intent; do not fill the unknown.

### 09A.14 finding and next decision

48 paired cases / 44 public groups / 12 families / two fresh seeds. Identical four calibrated first-hit readings, then 12 selected readings per arm. Fixed selective split brush; corrected cells at masks 1,703, four rays 1,845, and 16 rays: baseline 2,913, contact 2,830, bounded action lookahead 2,868. Contact vs baseline: 2 wins, 32 ties, 14 losses. Action vs baseline: 3 wins, 34 ties, 11 losses. Zero verified harm across 240 outcomes; all 24 controls unchanged.

Action lookahead ran 2,234 hypothetical single-ray dry runs, with 1,262 extra subset gate checks; max 72 dry runs per case and four subset attempts per simulation. Hypotheses rank requests only. Final search uses independently verified actual replies, unchanged topology, witnesses, 48 extra attempts and 4096-cell cap. The best aggregate arm (certify_no_ghost) leaves 7,187 wrong cells and 30 directly eligible cells uncommitted. 3 defects invisible to available range cameras. Exact synthetic signed first-hit samples; supplied stroke and part count. Heuristic scenario weights are not calibrated probabilities. Greedy search is not globally optimal, not photo-depth or autonomous AI. 28 new tests; 318 loadable passed, with 11 historical scorer tests blocked by missing scikit-image. Frozen replay byte-identical. No production change.

09A.15: response-adaptive acquisition. Test four waves of four calibrated readings (4+4+4+4) against 4+12, keeping the same 16-ray ceiling and selective brush, using certify_no_ghost as the aggregate pilot reference. Recompute actual supported/blocked contacts from each new reply batch; no hypothetical values as authority. Pre-register fresh holdouts, matched controls, conflicts and camera limits. Measure correction, unresolved support, paired wins/losses, harmful edits, and added compute; compare both sample and evaluation cost. Do not infer invisible depth or fill ambiguous geometry.

### 09A.15 finding and next decision

48 paired cases / 44 distinct public groups / 12 families / two fresh seeds. Identical first eight signed first-hit observations; 16 actual readings per arm. Frozen 4+12 vs sequential 4+4+4+4, same no-ghost certification priority and unchanged selective split brush. Corrected cells at masks 1,711, 4 rays 1,866, 8 rays 2,191; 12 rays frozen 2,396 vs sequential 2,405; 16 rays frozen 2,521 vs sequential 2,537 (+16). Sequential vs frozen at 16: 8 wins, 39 ties, 1 loss. Zero verified harm in 384 audited outcomes; all 24 intentional controls unchanged.

Sequential ranking recomputes eligible and known-free/occupied support, scenario weights and spatial penalties after each four actual readings. It uses the original candidate and variants, not speculative or previously edited geometry. First follow-up uses the same certification ranker; unrequested tail estimates are discarded. Final repair cap 48 extra attempts / 4096 cumulative cells. At 16 rays, directly eligible 2,549 frozen and 2,570 sequential; uncommitted 28 vs 33. The sequential arm leaves 6,059 wrong cells. 3 defects hidden from available first-hit cameras. Sequential needs three follow-up ranking passes rather than one (48 vs 144 total calls, 576 vs 960 prospective ranking slots); final subset gate checks 178 vs 245. Exact calibrated 64-cube synthetic grids and supplied strokes/parts; no autonomous AI, RGB depth, or complete topology guarantee. Post-hoc checkpoint comparison: two earlier corrected cells restored to original in each arm (8 to 12) and two more for sequential (12 to 16); no case lost net corrections between checkpoints. Keep intermediate previews provisional. The gain is a modest pilot result, not a general superiority claim. 42 new tests passed, 360 total loadable tests passed, 11 historical scorer tests blocked by missing scikit-image. All 11 stage seals and score reproduced byte-for-byte; 14 tamper checks rejected modified artifacts. Retain both strategies as experimental options; no production change.

09A.16: practical transfer gate on existing Kai and Kestrel reconstruction assets. Preserve original images and meshes, freeze cameras and candidate versions. Test the evidence-only selective brush and both frozen/sequential acquisitions as experimental references; characterize actual calibrated source availability. For a known-mesh rendered surrogate, use independently generated calibrated signed first-hit observations, withheld views and paired clean/damaged regions. For artist/image-only reference, separate observable mask/appearance discrepancies from uncertain depth, report occluded geometry as unresolved, request genuine additional reference/calibration or explicit intent, never manufacture depth. Compare pre/post on held-out views and inspect hands, silhouette, seams, attachment, and mesh topology; verify rollback and distinguish verified edits from hypotheses. If practical gate passes, prepare lighter Kai mesh for Step 10 skeleton/weighted skinning. Do not enable an autonomous default on image-only evidence.

### 09A.16 finding and next decision

Known-mesh practical pilot: eight deliberately damaged regions of a 64³ voxelized archived sealed Kai reconstruction, eight matched clean controls; 202 incorrect cells total. Corrected cells at masks/4/8 rays: 51/52/65. At 12 rays frozen 76 vs sequential 75; at 16 frozen 84 vs sequential 79, leaving 118/123 incorrect cells. Both final arms improved seven of eight damaged cases, exactly corrected three, caused zero harmful edits and preserved all clean controls. Sequential vs frozen: 1 win, 14 ties, 1 loss. Held-out signed first-hit disagreements 73→53, outline disagreements 58→42 in both arms; no newly wrong held-out rays. A 36-cell hidden cavity remained untouched. All 128 outcomes audited, all rollbacks exact; 22 intentional tamper attempts rejected. Whole trial and source preparation replays were byte-identical. 20 new tests; 380 loadable passed (11 historical blocked by missing scikit-image).

Sealed Kai: 438,352 triangles; compact: 50,000 (88.6% fewer). Both original triangle meshes have one connected component, no boundary or non-manifold edges; 64³ grid has four components and is a coarse surrogate, not a physical character scan or mesh repair proof. Compact and sealed voxel sets differ by three cells. Source masks and signed first-hit measurements are exact on the frozen surrogate only; a whole independent camera axis is held out. Source and calibration hashes bind declared provenance, not independently authenticated measurements. Image-only Kestrel screenshot outline IoU front/side/rear 95.02/93.65/94.70%; threshold/alignment sensitive and not a repeat of the original calibrated score. Kai supplied reference and close-up cannot be directly compared; retain archival outline findings separately. No missing-depth inference, no image-only geometry changes and no production edits. Do not claim autonomous AI, full topology preservation or verified natural-photo depth. Retain both acquisition strategies as research tools; fixed performed slightly better here.

Step 10A: mesh readiness and controlled skeleton/skin pilot. Start from the archived original 50,000-triangle compact Kai mesh, not the coarse repaired voxel surrogate. Preserve source bytes and baseline renders; audit neutral pose, units, topology, seams, attachments and joint placement. Build a minimal explicit skeleton and nonnegative finite normalized weights, then test isolated and combined elbow/knee/shoulder/hip bends, hands/feet and attachment deformation. Compare neutral-pose geometry and controlled bends; inspect collapses, pinches, intersections, detached parts and weight leakage. Record errors, withheld views and exact rollback. Use procedural rigging as a preview, not approval of anatomy; never replace the original GLB or enable automatic repair based on 2D agreement. Keep experimental exports separate. If readiness or deformation fails, stop and report the blocking regions before broadening the animation scope.

### 09A.17 appearance bridge: findings and limits

09A.17 is an optional bridge to 10A: conforming local triangle refinement plus explicit image-guided RGB painting, not geometry reconstruction. Three analytic closed-box color fields reduced held-out same-plane RGB MAE by 66.31–74.04% relative to the coarse representation, with unchanged planar surface and outline. All original vertex positions retained; paint changes only colors; both array edits roll back exactly. Masks, occlusion, grazing, conflicts and invalid inputs abstain. 17 new focused tests passed, all 397 loadable suite tests passed (one historical module blocked by missing scikit-image); fresh synthetic measurements and preview reproduced byte for byte. Private character results and art stay private. No automatic camera registration, full self-intersection or natural-image geometry proof, material/UV/normal/rig transfer or renderer default change. [Protocol](https://github.com/steveonw/text-and-jpeg-reffence-to-3d-model/blob/418947bbfdb03cca33eb72dccb6f5e67116386cf/docs/round2/STEP_09A_17.md). [Measurements](https://github.com/steveonw/text-and-jpeg-reffence-to-3d-model/blob/418947bbfdb03cca33eb72dccb6f5e67116386cf/results/round2/09a17/measurements.json).

**Step 10A · Controlled skinning pilot (public procedural arm).** [Code and protocol](https://github.com/steveonw/text-and-jpeg-reffence-to-3d-model/blob/89f82d5dc0f10ccaa3a122ac912f181e399d8bbd/docs/round2/STEP_10A.md) · [Synthetic measurements](https://github.com/steveonw/text-and-jpeg-reffence-to-3d-model/blob/89f82d5dc0f10ccaa3a122ac912f181e399d8bbd/results/round2/10a/synthetic-tube.json). Generic, opt-in joint transforms, finite normalized skin weights, region constraints and GLB skin/clip append preserve source geometry buffers. A procedural 338-vertex / 672-triangle two-joint closed tube passed sampled 0°, 15°, 30°, 60°, 90° bend checks, with rigid-anchor error at most 1.12e-16 and zero severe edge, collapsed triangle or normal-flip proxy warnings. Fresh synthetic report and GLB replay byte-identical. 30 focused tests passed; 427 loadable suite tests passed, one historical module blocked by missing scikit-image. Private character findings and exports remain in Library. Not a global collision or continuous deformation guarantee; no renderer defaults or production assets changed.

**Next: 10A.1.** Compare linear blend skinning against a controlled alternative (e.g. dual-quaternion skinning) and/or local corrective weighting. Freeze matched moderate bend trajectories and explicit attachment constraints; validate neutral pose, region isolation, strain and independent nonincident overlap checks on sampled times. Retain blocked and passing variants; increase range only if the gates pass. No production promotion, full gait or finger articulation before stabilization.

Public PDF snapshot policy: Markdown is current (v1.56); update GitHub PDFs at milestones without rewriting history. Current full PDFs are kept in Library.


**Hosted pin follow-up (18 December 2026):** [GitHub Actions](https://github.com/steveonw/text-and-jpeg-reffence-to-3d-model/actions/runs/50250400664) retrieved the complete archived public kit and passed all 290/290 frozen RGBA/depth, mask and coverage checks at both one and eight OpenMP workers. Both jobs installed and verified the exact candidate archive. The [kit pin was promoted](https://github.com/steveonw/text-and-jpeg-reffence-to-3d-model/commit/aa0a401e4de45755070ce84760cab874a2c273c3) from dac133f to 8f327ec after both gates passed. The partial local 192-view result above remains historical. This was a frozen-reference comparison, not a fresh live Node or camera-matrix check; no new performance claim or geometry change. Next: 10A.1.
