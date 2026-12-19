# NS.3 — Evidence-bounded scale brush

18 December 2026 · Independent reconstruction research addendum to plan v1.56.1. [NS.2](NEGATIVE_SPACE_NS2.md) · [Kit implementation/protocol](https://github.com/steveonw/text-and-jpeg-reffence-to-3d-model/blob/94784a090d500e4fd09abee87da12d2c571bc752/docs/round2/STEP_NS3.md) · [Measurements](https://github.com/steveonw/text-and-jpeg-reffence-to-3d-model/blob/94784a090d500e4fd09abee87da12d2c571bc752/results/round2/ns3/measurements.json) · [Extra acquisition](https://github.com/steveonw/text-and-jpeg-reffence-to-3d-model/blob/94784a090d500e4fd09abee87da12d2c571bc752/results/round2/ns3/acquisition.json).

Remove-only scratch transactions operate at four nested radii (3, 6, 9, 10.5 cells), with limits of 192 cells per stroke, 2,048 overall, and 24 attempts. Recheck train foreground, solid 6-connectivity and witnessed through-paths. The transaction binds prior/evidence/result hash and exact ordered cells. Preview-only inferred geometry remains separate. Unknown class may still permit directly witnessed empty cells. Opposing cameras count as one direction. Shape alternatives are a small taper/slope/asymmetry bank, not a general free-form fit.

Two fresh 34-case batches: 58 accurate-mask fixtures, 8 deliberately corrupted train acquisitions, 2 inconsistent holdouts excluded from quantitative geometry scoring. All 340 transactions frozen before private scoring and rolled back exactly.

| Policy | True removals, accurate train masks | False removals, accurate masks | False removals, corrupted masks |
|---|---:|---:|---:|
| No edit | 0 | 0 | 0 |
| Hypothesis | 11,240 | 384 | 3,280 |
| Direct-one | 9,727 | 0 | 3,936 |
| Direct-two | 7,097 | 0 | 2,188 |
| Guided-one | 7,476 | 0 | 3,280 |

These counts follow the ordinary held-out foreground-veto check. Coherent false masks can agree. The separate simulated near-axis acquisition (two fixed, accurate calibrated masks) vetoed four wrong cuts per edit arm. The two-direction and guided arm then had zero erroneous removals on this finite fixture set, but single-direction still had 656 false removals hidden in partial cut geometry and the hypothesis arm still removed 384 correct cells in accurate-mask cases. The strict extra-ray whole-transaction gate vetoed all proposed edits, including every valid cut. Better acquisition alone does not establish continuous 3D shape. All 14 identical observation cases had identical transactions and no edits. Only one optional shape refinement won; no new free-form case was exactly recovered.

509 complete kit suite tests passed, plus three extra-acquisition tests in a separate run; 31 new tests. First final batch's public-only repeat reproduced frozen prediction and receipt bytes. All changes in this repository are documentation only. No new Kai repair or real-photo validation. Historical PDFs kept intact; current Library NS.3 supplement.

## Next NS.4

Use an equal-budget, evidence-driven acquisition selection among candidate views or calibrated surface depth/range observations. Re-open a new frozen proposal only from newly acquired evidence, split into smaller directly confirmed regions, and reserve separate holdout. Never use held-out truth to repair a frozen transaction. Test correlated source failures and unavailable views; blind cavities require more than silhouettes. No automatic production editing. 10A.1 remains independently queued.
