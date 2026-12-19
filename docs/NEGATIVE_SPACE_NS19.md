# NS.19 - Dense protected trim/stitch normal refresh

18 December 2026 · Plan v1.71

[Kit protocol and reproduction](https://github.com/steveonw/text-and-jpeg-reffence-to-3d-model/blob/00f250642bae1891efea799cc2767f9d7204a908/docs/round2/STEP_NS19.md) · [Synthetic results](https://github.com/steveonw/text-and-jpeg-reffence-to-3d-model/blob/00f250642bae1891efea799cc2767f9d7204a908/results/round2/ns19/measurements.json) · [Independent parent audit](https://github.com/steveonw/text-and-jpeg-reffence-to-3d-model/blob/00f250642bae1891efea799cc2767f9d7204a908/results/round2/ns19/parent-audit.json)

52 synthetic sources, 66 journals; 16 honest correct unapproved previews, zero honest wrong; 30 guards, 16 overlays, 4 shared-false wrong previews, 36 exact rollbacks. Dense curved synthetic meshes: 547,596 triangles each. 318 refreshed and 550,214 unchanged original normal records across 20 previews; 1,099,536 outside-face normal records exact. 882 affected active vertex normal checks; max independent error 1.67e-06 degrees (carried max 11.65 degrees). No normal-map/tangent rebake, global self-intersection certificate, real depth, authorized edit or renderer runtime change.

1037 kit tests passed; NS.18 frozen scores unchanged.

## Decision

Extend NS.18 from 100k to 1M source faces/vertices while carrying original indexed geometry, material and texture data forward. Refresh new cap/cut normals and old active normals only when their complete incident support is within the permitted patch. Protect fixed outer loop, external original normals, original binary and all original nonnormal vertex attributes. Refuse unsupported authored normal changes, tangents, custom attributes, normal maps and near-coincident seams. Independent area-weighted normal and directional diffuse-light error, edge ownership and interpolation checks, plus parent coverage, range and exact rollback guard the result; no generalized photorealistic normal/texture transfer.

NS.20 proposed: compare bounded paired-interface through-opening versus blind pocket, with explicit topology intent, full-scene clearance, local support and independent target evidence. Do not mistake a dark oval for a verified hole. Real asset edits remain blocked by missing target measurements; private preflight and full archive retained in Library. 10A.1 remains independently queued.

Renderer runtime, release 0.8.5 and defaults unchanged.
