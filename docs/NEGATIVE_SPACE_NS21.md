# NS.21 - Read-only paired-rim discovery

19 December 2026 | Plan v1.73 research supplement | Synthetic fixtures only

[Kit protocol and reproduction](https://github.com/steveonw/text-and-jpeg-reffence-to-3d-model/blob/2e429795f5e21b4bebd4e1a075101568b64c1efe/docs/round2/STEP_NS21.md) | [Synthetic measurements](https://github.com/steveonw/text-and-jpeg-reffence-to-3d-model/blob/2e429795f5e21b4bebd4e1a075101568b64c1efe/results/round2/ns21/measurements.json)

50 synthetic cases; 20 read-only paired-rim candidates (14 background-supported, 6 appearance-only). 14 of 24 intended pairs recovered exactly; 10 withheld/missed under unavailable, cropped, low-resolution or low-contrast observations. Four paint/shadow candidates and two shared-false mask candidates are not repairs. No previews or authorizations.

1,112 kit tests passed (38 new); frozen score replay exact. Six identical-input groups reproduced identical decisions.

## Decision

Given an externally supplied orthographic camera frame and calibrated three-state masks, trace enclosed source/target background discrepancies and distinct foreground appearance cues to visible source face sets. Opposite cameras have one lineage. Background, foreground and unavailable are separate. Relative darkness is an inspection priority, not empty space. Candidate face disks must have matched opposite convex projected rims, full-scene clearance, protected scope checks and adequate pixel coverage. Only records with paired_rim_candidate status contain geometry candidates; kind is the cue class, not a depth or authority claim. No floor inferred, no preview, no application. The trial's target masks use independent analytic polygon crossings, scripted grayscale and randomized indexed source faces. No real images, depth estimation, free-form rim resampling, perspective or generalized registration.

Proposed NS.22: submit discovered candidates to the separate NS.20 hypothesis and independent simulated range gate. Hold out paint, shadows, shared-false masks, wrong depth and dense cases. 10A.1 remains independently queued.

Renderer runtime and release 0.8.5 unchanged.
