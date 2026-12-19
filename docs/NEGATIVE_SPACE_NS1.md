# NS.1 — Negative-space evidence safety

18 December 2026 | Reconstruction research addendum to plan v1.56.1

**NS.1 · Negative-space safety (18 December 2026).** [Kit protocol](https://github.com/steveonw/text-and-jpeg-reffence-to-3d-model/blob/d07aa1a128a8dc06f1d588bbdc9363ae830b6a88/docs/round2/STEP_NS1.md) · [Synthetic evidence](https://github.com/steveonw/text-and-jpeg-reffence-to-3d-model/blob/d07aa1a128a8dc06f1d588bbdc9363ae830b6a88/results/round2/ns1/measurements.json). Original carving remains the default; controlled flat-render proposals and explicitly supplied binary masks are opt-in. RGB resemblance does not certify empty space, and unavailable or out-of-frame rays abstain. All 458 local kit tests passed (26 new), synthetic replay byte-identical. No renderer code, pin or production asset changed. Next in this separate track: NS.2 competing local shadow/shape hypotheses. 10A.1 joint-deformation stabilization remains independently queued.

## Contract

- The renderer remains a source of RGB, matrices, masks and depth; the kit owns reconstruction proposals and their validity. A renderer-generated mask is evidence only if it belongs to an independently justified observation, not a candidate render or hidden scoring key.
- `legacy` is the original candidate cutout. `flat-render` is a conditional, opt-in RGB segmentation hypothesis, not a reliable opening detector. `explicit-mask` consumes a separately supplied binary mask with provenance and no morphological changes.
- Candidate/legacy masks, added/removed pixels and observation labels are separate. RGB-only proposals have no observed labels. Out-of-frame, invalid or unavailable projection coordinates abstain. Silhouette foreground does not locate material along a ray. Model-visible surface is a candidate prediction, not measured solidity. Evidence maps report candidate conflicts without modifying geometry.
- Synthetic cases expose the false-fill risk: a 1,009-pixel near-gray patch is recovered by the optional mode, but both a slightly shifted and noisy true opening of the same size are incorrectly filled; an exact-gray painted patch still looks like an opening. An explicit-mask control classifies these correctly because its test mask is given, not inferred. A cropped-ray fixture preserves all 128 outside cells as unknown, zero as observed empty.

## Verification and boundary

458 local kit tests passed, including 26 new focused unit and actual CLI tests. The synthetic numeric report reproduces byte for byte. Private reference replays and the separately corrected experimental solver are kept in Library. The prior renderer compatibility gate (290 archived views at 1 and 8 workers) remains historical and was not rerun for this documentation-only change; renderer pin 8f327ec remains unchanged. No natural-photo, automatic repair, full character, or animation guarantee.

## Next decision

NS.2: freeze competing local paint/groove/blind-pocket/connected-hole hypotheses; compare equal-refinement circle and free-form rim fits under varied lighting and held-out cameras. Require actual connected empty-path evidence, and keep ambiguous cases unresolved. Consider reversible scale-brush edits and a blinded agent only after local evidence gates pass. Continue 10A.1 joint stabilization independently.
