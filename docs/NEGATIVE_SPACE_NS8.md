# NS.8 — reusable local repair proposals

18 December 2026 · Synthetic-only checkpoint · Plan v1.60

**NS.8 · Reusable local repair proposals (18 December 2026).** [Kit protocol](https://github.com/steveonw/text-and-jpeg-reffence-to-3d-model/blob/446381e26cf3e4cdd038e31ec081c3315551c809/docs/round2/STEP_NS8.md) · [66-case measurements](https://github.com/steveonw/text-and-jpeg-reffence-to-3d-model/blob/446381e26cf3e4cdd038e31ec081c3315551c809/results/round2/ns8/measurements.json). Canonical voxel-grid proposal-only add/remove/reconcile/paint/semantic-add tools export hash-bound journals, independent mask review, unapproved previews and exact rollback. Across 282 frozen journals, deterministic selection retained 4,236 correct additions and 288 correct removals; wrong additions fell from 3,360 to 816, all in six deliberately same-color-backing controls; no wrong cuts or protected/out-of-scope edits. All 659 kit tests passed (32 new); fresh replay reproduced scores and freeze digest. No repair authority, actual AI trial, mesh adapter, calibrated range or renderer changes. This limited bridge does not close the NS.7 provenance/trust work. Next: NS.9 targeted independent calibrated range for ambiguous additions; retain conflict/unknown and provenance gates before mesh integration. Existing combined PDF remains a historical snapshot; current Markdown and NS.8 Library handoff supplement it.

## Interface and boundaries

The reconstruction kit owns the new Python modules and CLI; the renderer API, native backends, package versions and renderer pin are unchanged. Input is an explicitly registered canonical Boolean voxel grid with RGB, editable ROI, protected cells and independent directional observations. Opposed views form one axis; contrary masks quarantine rays; unavailable data are not background. The caller can preview proposals to new files, verify the frozen journal and invert changes. No automatic application command. Material-region cues may generate hypotheses but cannot prove depth; external masks may veto but never authorize. Declared source families are not authenticated. All tests use ideal synthetic fixtures.

## Evidence and next gate

| Mode | Correct additions | Wrong additions | Correct removals | Wrong removals |
|---|---:|---:|---:|---:|
| Strict | 4236 | 3360 | 288 | 0 |
| Deterministic selection | 4236 | 816 | 288 | 0 |

Ordinary handles: semantic guidance removed all 1680 wrong proposed fills without losing 1560 correct additions. Six adversarial same-color controls retained 816 wrong proposals and defeated mask-only external review. Conflicting, hidden, or protected cells remain unresolved rather than guessed. No edits authorized; all 282 exact rollbacks. Frozen digest: `11e7bb313ff7026e5621c61b8a4076fa616585ef22ce00b50e8f9349b8af68e7`.

NS.9 should target independently calibrated first-hit range requests to differentiate observed surface and proven empty prefixes, while retaining unresolved depth, shared-source uncertainty and conflicting measurements. Follow with a mesh adapter and an independent actual agent experiment only after appropriate gates. Do not use NS.8 previews to edit production geometry.
