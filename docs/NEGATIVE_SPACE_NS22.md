# NS.22 - Discovered rim to range hypothesis

19 December 2026 | Plan v1.74 research supplement | Synthetic fixtures only

[Kit protocol](https://github.com/steveonw/text-and-jpeg-reffence-to-3d-model/blob/1b03565748a713ab0bdbed5167471dbf5206d7ab/docs/round2/STEP_NS22.md) | [Synthetic measurements](https://github.com/steveonw/text-and-jpeg-reffence-to-3d-model/blob/1b03565748a713ab0bdbed5167471dbf5206d7ab/results/round2/ns22/measurements.json)

56 primary synthetic cases, 42 journals; 12 correct local through previews, 4 correct pocket previews, 6 sampled no-edit results, 0 honest wrong previews. 4 honest and 14 fault journals withheld; 2 deliberately all-false wrong unapproved previews. New seed: 28 cases, 21 journals, 8 correct honest previews, 0 honest wrong. 4,416 independent honest holdout rays, 0 hit/clear mismatches.

1,139 kit tests passed (27 new). Initial fixed-slice trial: 4 correct previews and 32 coverage guards; after correction 16 correct previews in the primary run. The original NS.20 default request replay remains exact.

## Decision

Use verified NS.21 rim pairs only. A separately pinned axial scout estimates a planar floor when observed upper hits are consistent and lower hits match source, otherwise supplies a source-like/clear control or withholds. A control midpoint is not observed depth. The optional scan slice halfway from the proposed floor to the upper source bound is shared by all three NS.20 hypotheses. Two independent nonparallel oblique families must each select the same unique hypothesis, and the scout must agree. Missing/conflicting observations, false-mask disagreement and unsupported double/slanted pockets are withheld or no-edit. Three deliberately shared-false range cases remain possible wrong unapproved previews. No real range, physics, texture rebake, automatic application or composition of multiple local candidates.

Proposed NS.23: imperfect calibration/mask robustness and separately scoped multi-opening composition. 10A.1 independently queued. Renderer runtime and release 0.8.5 unchanged.
