# Hybrid H.5: render-guided iterative scale brush
2026-12-19

See the companion [kit H.5 description](https://github.com/steveonw/text-and-jpeg-reffence-to-3d-model/blob/main/docs/STEP_H5.md).

H.5 adds an opt-in CPU image-to-mesh comparison loop to the reconstruction
kit. It uses existing Studio C++ rasterization, not a change to the CPU3D
engine's core implementation. Reference masks and projected ROI are fixed;
visible contour residuals suggest compact, bounded mesh displacement;
the complete proposed mesh is rerendered at all fit cameras, then scored.
Each accepted step must preserve declared scope, per-view gap constraints,
whole/local overlap guards, and scoped contact safety. Final actual
export and fresh heldout design-consistency screen remain separate.
No inferred depth is authorized as a metric observation.

Real output trial: 74,138 vertices, 148,276 triangles, 1254×1254
silhouette/depth at five views per proposal. 228 proposals across two
fit-only passes, second pass selected before two fresh nominal generated
holdouts. 180 proposals in 28.40 s (900 complete-fit renders, 17.81 s
render/projection time, 50.5 views/s mean during those calls). 3 accepted;
972 coordinates moved. Fit local IoU 83.6410% → 83.6759%, covered gap
pixels 984 → 940. Heldout local IoU 61.8426% → 61.8416%; no meaningful
benefit. Baseline retained, candidate review-only. Seven of eight
H.4 acceptance gates pass. Exact protected geometry/attributes and
unchanged connectivity; no new scoped contacts. No physical repair or
printability claim. Timing is specific to this host and rasterization
path, not an engine backend benchmark.

Next: local view registration, better shape-edit proposals, matched
independently rendered validation. Do not default to automatic repair
on arbitrary generated art.
