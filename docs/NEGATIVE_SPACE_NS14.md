# NS.14 — Adaptive fixed-boundary original-face regions

18 December 2026 | Live plan v1.66 | No CPU renderer runtime change.

[Kit protocol](https://github.com/steveonw/text-and-jpeg-reffence-to-3d-model/blob/b12de31881dcdb038a2cb0241d66bb0ae0b1d4f2/docs/round2/STEP_NS14.md) · [Frozen synthetic measurements](https://github.com/steveonw/text-and-jpeg-reffence-to-3d-model/blob/b12de31881dcdb038a2cb0241d66bb0ae0b1d4f2/results/round2/ns14/measurements.json).

From an original seed face collect the full incident normal-support halo; construct a bounded local patch with up to three tangent frames, at most 96 examined states per frame, 512 triangles and three halo radii. Batch closure adds original adjacent triangles across nonsupporting boundary edges; a bounded reflex-corner search supplies alternatives. No new topology, no altered tolerances. Unchanged NS.13 convex disk, halo, source-normal/seam, protected scope and scene-wide stationary clearance must all pass. This is stationary eligibility, not physical depth, defect detection or displacement approval. Search exhaustion is not proof of impossibility.

Fresh paired synthetic run: 33 sources; stationary eligibility 8 baseline / 17 adaptive, 9 rescues, no regressions, 16 guards. All eight jittered/Delaunay add/cut variants plus the 547,596-triangle source newly eligible. Two additional stationary eligible regions refused at downstream visibility. Of 21 frozen simulated-range journals, nine correct unapproved previews, ten overlay-only, two deliberately false matching-range previews, all 21 exact rollbacks. Two honest alternate-frame Delaunay displacements were correctly vetoed. 26 new regression tests; frozen replay exact. No production model change, authentic physical range or authorization.

NS.15: local smoothing and direction selection inside certified region; preserve sharp detail, real gaps, fixed boundary, normal halo and unchanged independent-range gate. Do not mistake a region certificate for an edit certificate. 10A.1 separate.
