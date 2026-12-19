# NS.20 - Bounded paired-interface negative space

19 December 2026 · Plan v1.72 research supplement

[Kit protocol and reproduction](https://github.com/steveonw/text-and-jpeg-reffence-to-3d-model/blob/37167a938471173ee739f4186612f97884aef7c6/docs/round2/STEP_NS20.md) · [Synthetic results](https://github.com/steveonw/text-and-jpeg-reffence-to-3d-model/blob/37167a938471173ee739f4186612f97884aef7c6/results/round2/ns20/measurements.json)

46 synthetic sources, 64 journals; 10 honest correct unapproved previews (6 through-openings, 4 blind pockets), zero honest wrong; 28 guards, 14 overlays, 4 sampled no-edit decisions, 8 shared-false wrong previews and 36 exact rollbacks. Dense sources: 122,496 and 547,596 triangles. 280 paired wall segments across 18 previews, 468 refreshed original normals, 672,252 outside-scope face normal records exact. 2,792 independent honest holdout rays, zero hit/clear disagreement; max hit range error 4.30e-07 local units. No real depth, arbitrary Boolean, wall texture rebake, automated loop discovery, authorized edit or renderer runtime change.

1,074 kit tests passed (37 new); frozen replay exact.

## Decision

On a closed indexed source, use two explicitly provided matched convex opposite disk boundaries. Compare three hypotheses: existing surface, a blind pocket with a supplied floor depth and one stitched wall ring, or a through-opening with walls connecting the two rims. Require full-scene swept-column clearance, exact retained geometry/attributes, scoped area-weighted normal refresh, manifold edge and vertex links, unchanged component count, and the expected Euler change (0 for pocket, -2 for through). Compare the same common paired rays for all hypotheses. A no-surface clear observation is distinct from an unavailable value. Opposite directions share a lineage, two nonparallel families must each independently select one hypothesis; uncertainty or contradictory observations withhold the preview. An invisible hidden cavity remains unresolved; two shared-false simulated families still pass wrong unapproved previews. No target depth, real image/light evidence, generic Boolean, UV rebake, automatic interface discovery or apply command.

NS.21 proposed: read-only candidate rim/paired interface discovery and reference-mask cues, explicitly distinguish observed background from unavailable pixels, prefer requests for missing depth over unsupported edits. 10A.1 independently queued.

Renderer runtime, release 0.8.5 and defaults unchanged.
