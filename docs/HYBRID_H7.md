# Hybrid H.7 — Interior image relief after protected registration
2026-12-19

See [kit H.7 technical summary](https://github.com/steveonw/text-and-jpeg-reffence-to-3d-model/blob/main/docs/STEP_H7.md).
This is an opt-in kit experiment using the existing renderer; no CPU3D
engine-core or installed-skill-default change.

H.7 compares signed compact local mesh moves by CPU-rendering clay
intensity, under declared lighting, on fixed visible interior pixels.
H.6 camera registration is performed first. Per-view caches preserve
image/mask, registered camera, illumination, source, crop, algorithm and
candidate scores; opposite signs, weak/occluded votes, failed protected
photometry and covered-gap/topology/contact guards can withhold.
A candidate is an inferred proposal, not a depth observation.

Eight controlled packets on a prior 74,138-vertex mesh: clean, dent,
bump, shifted-camera dent, single-view paint imitation, contradictory
signs, wrong light and coherent photo spoof. Identical 108-candidate
budget cap; H.6 contour and silhouette-only bank retained all sources.
Two dent cases selected the same 568-coordinate bounded candidate.
Five new controlled cameras and light: local RMSE 0.00203522 ->
0.00100861 normalized height (50.44% down), clay MAE 4.13180 -> 2.55663
(38.12% down), max error down 45.42%. All heldout silhouette scores
100%, zero covered-gap pixels. Bump withheld with one vote. Clean,
single-view paint, conflicting cues and wrong light retained.
Intentionally identical fit images for an unchanged spoof target still
generated the same dent proposal, increasing true error. No physical
truth or automatic promotion. Original generated art: four anchor
disagreements, one ambiguity; unknown lighting/material; unchanged.

32 cache uses: 17 unique, 15 hits; one exact view-score replay and a
one-image edit rebuilt only that record. 33 focused tests. H.8 should
explicitly separate lighting/material alternatives from actual surface
relief, test on textured geometry and new independently relit controlled
observations, and preserve the original on unresolved evidence.

## Handoff and Library index
See [H.7 handoff and private evidence index](H7_HANDOFF.md) and the
[one-page PDF](cpu3d-h7-handoff.pdf). Full private source, images,
data, caches, model and replay artifacts remain in the owner's Library;
the public repository contains only generic code and numeric findings.

All 1,521 full kit tests passed (33 new H.7 tests); no renderer-code
changes. The initial missing dependency was restored and the full suite
rerun.
