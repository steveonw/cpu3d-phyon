# NS.5 — Sparse range and review coverage

18 December 2026 | Research addendum, plan v1.57.1. The original combined PDF is a historical snapshot; this addendum and the live handoff/roadmap/specification supersede its research status only. No renderer code, pinned runtime, production geometry, or deformation queue changed.

**NS.5 · Sparse range targeting and matched-cost review (18 December 2026).** [Kit protocol](https://github.com/steveonw/text-and-jpeg-reffence-to-3d-model/blob/35aafe726093678c7de555d387872a02ccd40c42/docs/round2/STEP_NS5.md) · [66-case results](https://github.com/steveonw/text-and-jpeg-reffence-to-3d-model/blob/35aafe726093678c7de555d387872a02ccd40c42/results/round2/ns5/measurements.json). At 144 total sampled rays (including review), spread/static/adaptive recovered 495/4,791/4,941 valid cells of 13,816. At 72 rays: 149/3,449/3,693. Feedback gives modest additional benefit over strong static targeting. Sparse review left 26 false removals across two coherently shifted spread-72 cases; no other arm retained wrong cells in these fixtures. All six blocked openings remained unresolved. All 575 tests passed (30 new); 396 transactions rolled back exactly; public-only repeat byte-identical. Known cube registration/scale, synthetic range only; no production changes. Next NS.6: coverage-aware independent review with selective acceptance. 10A.1 remains separate.

The matched-budget experiment uses a known registered cube with unknown opening face, shape and depth. Actual evidence is a simulated inclusive first-hit traversal interval; only the empty prefix is eligible, two distinct directions required, possible hit cells protected. Three policies share acquisition and review counts (2Q acquisition, Q review). Each request and transaction is frozen before replies/hidden scoring. The independent review is another sparse simulated measurement, not a physical sensor or independent AI.

| Total rays | Spread valid | Static targeted valid | Adaptive targeted valid | Wrong remaining (spread/static/adaptive) |
|---:|---:|---:|---:|---:|
| 72 | 149 | 3,449 | 3,693 | 26 / 0 / 0 |
| 144 | 495 | 4,791 | 4,941 | 0 / 0 / 0 |

At 144 rays, adaptive recovers 35.76% of target cells in the 58 non-corrupt cases; 8,875 remain. The 24 visible pocket/groove cases have 5,496 target cells, of which adaptive recovers 2,332. Across eight corrupted-source cases, adaptive-48 initially proposes 1,248 false removals and independent review vetoes them; spread-24 still retains 20 + 6 in two coherent-shift controls. This is evidence that sparse review can miss small wrong cuts. A clean sampled check is not a certificate for unseen geometry. Four identical-observation pairs yield identical, unchanged outputs. No real photo or Kai transfer.

## Next NS.6

Compare a whole-transaction veto to independently witnessed selective acceptance of empty prefixes, holding total acquisition/review budget constant. Track coverage per proposed cell, including contradicted, unobserved and confirmed states; design adversarial tests of coherent calibration shifts and small false removals. Require honest abdication of authority for unreachable or unmeasured cells. Keep exterior pose and metric sensor validation separate. The independent 10A.1 deformation work remains queued.

[Kit protocol and private archive replay instructions](https://github.com/steveonw/text-and-jpeg-reffence-to-3d-model/blob/35aafe726093678c7de555d387872a02ccd40c42/docs/round2/STEP_NS5.md) · [Public aggregate measurements](https://github.com/steveonw/text-and-jpeg-reffence-to-3d-model/blob/35aafe726093678c7de555d387872a02ccd40c42/results/round2/ns5/measurements.json).
