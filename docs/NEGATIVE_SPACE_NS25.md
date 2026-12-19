# NS.25 — Read-only artwork transfer triage

19 December 2026 | Plan v1.77 research supplement | Public synthetic controls only

[Kit protocol](https://github.com/steveonw/text-and-jpeg-reffence-to-3d-model/blob/423d9072db4622271f0eeca03b75bd837a5abe4f/docs/round2/STEP_NS25.md) | [Synthetic measurements](https://github.com/steveonw/text-and-jpeg-reffence-to-3d-model/blob/423d9072db4622271f0eeca03b75bd837a5abe4f/results/round2/ns25/measurements.json)

15 new unit tests; 1,199 kit tests passed. Eight deterministic image-space controls: a 99-pixel extra or missing patch leaves 35 core rays at radius 2, and 3 at radius 4. Ambiguous or unavailable mask regions do not create core disagreements. A single-pixel translation is suppressed at radius 1. Appearance-only RGB error 100 is not geometry. Coordinated false masks yield the same 35 core rays as a genuine disagreement; stability is not ground truth.

Use a pinned source and supplied camera, separately identify original artwork, reconstructed masks/depth and independent target measurements. Compare multiple hypothetical mask variants, withhold uncertainty and report a tolerance sensitivity sweep. Count opposed views as one axis. Pixel witnesses can identify an existing source point via its z-buffer but cannot locate a missing target surface along a ray. RGB differences on common interior rays remain appearance diagnostics, never evidence of depth by themselves. Existing NS.21–24 independent calibration, mask, protected topology and range gates remain unchanged.

No runtime changes, generated target depth, autonomous authorization or geometry edits. No private character assets or metrics published. NS.26 proposed bounded independent read-only operator evaluation; NS.27 consolidation; 10A.1 separate.
