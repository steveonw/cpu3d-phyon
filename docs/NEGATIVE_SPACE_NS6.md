# NS.6 — Coverage-aware review and source provenance

18 December 2026 | Plan v1.58.1 research supplement. The existing combined PDF is historical; the live Markdown roadmap/specification/handoff updates research status. No renderer code, runtime pin, production geometry or 10A.1 deformation work changed.

**NS.6 · Coverage-aware independent review (18 December 2026).** [Kit protocol](https://github.com/steveonw/text-and-jpeg-reffence-to-3d-model/blob/93e0cb187bbef8d41922c4b46f9c7ba207ca7f01/docs/round2/STEP_NS6.md) · [86-case results](https://github.com/steveonw/text-and-jpeg-reffence-to-3d-model/blob/93e0cb187bbef8d41922c4b46f9c7ba207ca7f01/results/round2/ns6/measurements.json) · [66-case historical replay](https://github.com/steveonw/text-and-jpeg-reffence-to-3d-model/blob/93e0cb187bbef8d41922c4b46f9c7ba207ca7f01/results/round2/ns6/ns5-replay.json). Selective empty-prefix confirmation rejects all 26 previous false removals with no extra rays; adaptive-48 retains 4,561 of 4,941 previous correct cells. In fresh 84 independent-review cases all selective variants retain zero wrong cells; legacy robust selective adaptive-48 retains 5,762 valid vs 5,819 whole veto. Coverage-aware review salvages 530 valid mixed-error cells vs none with whole veto, but is not generally better than legacy targeting. Two deliberately shared wrong-source cases still yield 367 false adaptive-48 coverage removals. All 599 kit tests passed (24 new); 2,064 fresh reviewed journals restored prior bytes. Synthetic known registration/scale only, no production edit. Next NS.7 source-family provenance and calibration; 10A.1 remains separate.

Each frozen NS.5 brush proposal is independently reviewed by two sparse ray views under the same 72/144-ray total cost. A possible first-hit interval protects cells; a declared coordinate bound requires an intersection of possible empty prefixes and union of possible hits. Unobserved cells stay unresolved. Selective confirmation cannot expand the edit; all previous foreground/connectivity guards and exact rollback still apply. Nominal comparison intentionally ignores the declared review pixel offset; robust arms do not.

| Adaptive-48 review policy | Independent-review valid cells / 18,026 | Independent wrong | Shared-source wrong |
|---|---:|---:|---:|
| Whole veto | 5,819 | 0 | 429 |
| Select nominal | 5,920 | 0 | 390 |
| Select robust | 5,762 | 0 | 390 |
| Cover robust | 5,724 | 0 | 367 |

The 86 fresh cases contain 84 accurate/bounded independent-review cases and two deliberately shared false sources. The historical replay uses exactly the prior samples and no extra rays. The selective gate fixes 26 previous wrong cuts; it also withholds 39 old spread-24 valid removals with insufficient new confirmation. In the fresh 20 corrupted-acquisition independent-review cases all selective arms reject wrong cells; the two spread whole-veto arms retained 24 and 10 respectively. The four declared +/-1 pixel cases demonstrate how conservative robust intersections are: nominal adaptive-48 keeps 158 correct cells, robust keeps none. No observed nominal wrong-cut failure in that group; do not infer universal safety. Coverage-aware targeting is not a proven improvement: legacy selective recovers 38 more valid cells overall at 144-ray adaptive. A shared wrong source can directly confirm false space despite multiple directions.

## NS.7

Test independently calibrated source families rather than relying on the same erroneous geometry from multiple camera angles. Match view/ray budgets, stress shared errors and bounded cross-registration, compare true diverse evidence with repeated same-family support, and track per-cell abstentions, valid salvage, wrong removals, and authority. No production automation until those gates pass. Real pose/depth/sensor transfer and 10A.1 remain separate.
