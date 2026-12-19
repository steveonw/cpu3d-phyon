# NS.23 - Calibrating negative-space observations

19 December 2026 | Plan v1.75 research supplement | Synthetic fixtures only

[Kit protocol](https://github.com/steveonw/text-and-jpeg-reffence-to-3d-model/blob/08d9cdbead1d39b573ab860285baeb1030f5b491/docs/round2/STEP_NS23.md) | [Synthetic measurements](https://github.com/steveonw/text-and-jpeg-reffence-to-3d-model/blob/08d9cdbead1d39b573ab860285baeb1030f5b491/results/round2/ns23/measurements.json)

72 synthetic conditions across two seeds, each with matched raw/registered arms. Correct unapproved previews 16 → 26, range-supported no-edits 6 → 10; 12 unreliable calibrations withheld. Both arms have two deliberately coordinated-false wrong previews; two consistent false mark sets admitted but yielded no preview. Registered correct previews: 5,096 independent local holdout rays, no state disagreements; maximum range error 1.017e-7 local units. No authorization or source edit.

1161 kit tests passed (22 new); both frozen runs replay exactly.

## Decision

Use independent marks to establish a unique integer translation in each native orthographic view, with all four mark intervals supporting the offset and bounded to four pixels. Correct both camera masks separately before mirroring, keeping lost pixels unknown. No interpolation, no fit to a candidate hole. Preserve the original NS.21 discovery and NS.22 range gates. Missing/ambiguous marks, injected scale and half-pixel misalignment are withheld; the method does not estimate arbitrary pose or physical range calibration. Bounded simulated range noise passed; larger declared uncertainty and two types of deliberately displaced/bias range observations were withheld. No new real-image claim, no geometry merge, no apply and no renderer runtime change.

Proposed NS.24: safe composition of separately verified local candidates with disjoint edit and incident-normal scopes; require independent combined verification and explicitly test overlaps/protection/conflicts. NS.25–NS.27 are provisional private transfer, AI operator and consolidation gates. 10A.1 remains separately queued.
