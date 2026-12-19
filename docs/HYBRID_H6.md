# Hybrid H.6 — Separate camera alignment from repair
2026-12-19

See [kit H.6 implementation and evidence summary](https://github.com/steveonw/text-and-jpeg-reffence-to-3d-model/blob/main/docs/STEP_H6.md).
This is an opt-in kit experiment, not a change to the CPU3D engine renderer
or a new certified camera calibration or repair algorithm.

H.6 repeatedly uses the existing CPU rasterizer to render the current mesh
at a bounded six-parameter orthographic camera hypothesis. Only fixed
protected head/feet regions are optimized; the complete possible local edit
stripe is excluded. A separate body check, per-anchor score guards,
sampled ambiguity and camera bounds can veto the hypothesis. Require
meaningful local residuals from consistent nonparallel directions before
handing images to the H.5 bounded brush. Opposing directions are counted once.

Six controlled packets based on a previously generated 74,138-vertex mesh
matched their intended route after joint refinement. Camera-only local
fit IoU 65.6793% → 99.8954%, with zero vertices changed by H.6; raw H.5-style
nominal-camera brush moved 2,128 vertices. On mixed simulated camera and
gripper damage, four independently rendered known-pose validation local
IoU: 89.321% source, 88.508% raw, 90.800% registered. Local RMSE decreased
but maximum point error increased; partial recovery, not an exact repair.
In the no-camera-error local damage case the brush outputs were identical.
All five genuine generated reference fits were withheld; original model
unchanged. These controlled scores are neither physical nor generated-art
ground truth. First coordinate-only pass had a false route; joint
refinement retained all pre-existing thresholds and fixed that case.

Next H.7: validate independently cached, image-derived surface-relief
hypotheses with protected registration, negative-space gates and matched
fresh validation. Inferred relief is never independent metric depth. No
automatic promotion, engine-core or skill-default changes in H.6.

## Continuation handoff and private evidence

See [H.6 handoff and Library filename index](H6_HANDOFF.md) and the [one-page handoff sheet](cpu3d-h6-handoff.pdf). Full private evidence is in the owner's authorized ChatGPT Library, not committed here.

## Completed successor

H.7 is now complete. Continue with [H.7 handoff and private Library index](H7_HANDOFF.md).
