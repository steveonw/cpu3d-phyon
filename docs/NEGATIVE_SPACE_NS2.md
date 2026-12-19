# NS.2 — Competing negative-space hypotheses

18 December 2026 · Independent research addendum to plan v1.56.1; no changes to the historical combined PDF. [Prior NS.1](NEGATIVE_SPACE_NS1.md) · [Kit implementation and protocol](https://github.com/steveonw/text-and-jpeg-reffence-to-3d-model/blob/110e83980c8a9305e816c8f2f006570c14598a68/docs/round2/STEP_NS2.md) · [Published aggregate](https://github.com/steveonw/text-and-jpeg-reffence-to-3d-model/blob/110e83980c8a9305e816c8f2f006570c14598a68/results/round2/ns2/measurements.json).

The goal is to distinguish paint, a shallow groove, a blind pocket and a through-hole without treating a dark pixel or an external handle as geometric proof. A registered discrete 36×16×36 voxel slab fixture and calibrated orthographic camera/light rigs constrain a 694-hypothesis bank. Equally refined circles and ellipses compete; more complex outlines require a better fit. The full inverse model renders Lambertian RGB and directional cast shadows. A through-hole additionally requires a connected local passage certified by trusted background rays. Holdout only vetoes; it cannot turn an uncertain prediction into a known one.

| Method | Correct accepted | Unknown | Wrong accepted |
|---|---:|---:|---:|
| Masks only | 6 | 44 | 0 |
| RGB without cast shadows | 8 | 42 | 0 |
| RGB with cast shadows | 23 | 27 | 0 |

Two new 25-case synthetic batches, with all predictions frozen before private scoring. All four identical-input groups (14 cases) abstained; two inconsistent acquisitions were vetoed; two unavailable cases abstained. Six through-holes were correctly accepted. No false through claim. All eight accepted circular controls stayed circular.

**Do not authorize edits from class alone.** Exact occupancy in 18 of 23 accepted cases. Complete hypothetical candidate cuts would remove 11,757 intended and 553 real material cells, while missing 326 intended removals. A post-score direct trusted training background-ray audit supports 7,020 of the 12,310 proposed removal cells, with zero false removals in this ideal discrete setup. The other 5,290 are unsupported. No geometry was edited. These results do not establish real-photo safety or continuous-cell emptiness.

An independent CPU3D projection check on boundary meshes matched 15 of 25 DDA masks exactly, mean IoU 99.806%, minimum 99.291%. Projection only, not independent photometric recognition. All 481 local kit tests (23 new) passed; first final full-arm public-only repeat reproduced frozen prediction and receipt bytes. Private evidence retained in Library.

## Next NS.3

Connect the brush to per-cell evidence and reversible bounded actions, compare against a no-edit control, test topology, false removal and rollback, then broaden shapes and light. Shadow-inferred geometry must remain provisional. Keep 10A.1 joint-deformation independently queued. No renderer runtime changes, pin changes, production edits, or new Kai results in NS.2.
