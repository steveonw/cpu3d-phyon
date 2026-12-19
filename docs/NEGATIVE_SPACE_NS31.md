# Negative space NS.31 — Recover curvature from independently calibrated lighting

Read-only kit research, not a runtime renderer or production asset change.

80 synthetic scenes / 160 matched arms. Unknown normals/albedo solved from eight calibrated linear radiance observations on a registered 33² grid; six distinct light directions, conditioning and physical Lambert fit checks. Complete valid fields alone enter sparse edge-height integration; curl and gradient residual gates; relative rim gauge and planar rim detrending. Sparse simulated independent range is checked after optical inference, never used to fit. No source/target normals passed to predictor.

Independent-light arm: 40 correct relative relief classes (16 bump, 8 dent, 4 mixed, 12 flat/tilted), 24 incomplete/ill-conditioned/no-depth, 8 nonintegrable/no-depth, 8 false optical bump hypotheses on truly flat normal-map controls. Normal MAE 0.01565 degrees and mean relative height RMSE 0.0001296 on the 40 correct complete hypotheses; synthetic units, exact correspondence, calibrated lights and low noise, not real performance. All same-light camera arms abstain. Nonintegrable and unreported rotated-light controls pass local photometric fit but fail curl gates across all eight scenes.

24 optical twin checks identical; normal-mapped flat surface optically equals real bump, four honest range conflicts vs four corrupt range agreements. Novel optical score cannot disambiguate. Depth translation 0.42 units invisible to directional light; only relative relief recovered. No edits authorized, Kai unchanged. Same-environment 160 input/prediction pairs, seals, score and 20 atlases exact.

Next NS.32 guarded brush integration: independent geometric corroboration, world-coordinate scope, topology, preserved rays, no out-of-region modifications, exact rollback; include shared-false counterexample. Then temporary end-to-end skill and blind new-prompt trial, exporting original/repaired meshes, turntables, renders, maps, receipts, metrics and archive. 10A.1 separate.

Public kit protocol and results: https://github.com/steveonw/text-and-jpeg-reffence-to-3d-model/blob/975d8909b6a81a19971aef53b55e5c33de361283/docs/round2/STEP_NS31.md
