# Step 10A.0 — Engineering maintenance (18 December 2026)

Independent user-provided patch review on renderer 65c4856 and kit 89f82d5. Applied the two contributed patches and added the missing grouped-orbit guard and regression; no mesh, renderer default selection, camera or rig geometry changed.

## Renderer

- Accept zero, flat and negative/mirrored scales in fast Preview. Smooth normals use the existing inverse-transpose for nonsingular scales; exactly singular transforms use a zero normal. Flat-shaded materials retain their existing world-triangle normal path.
- Independent agent reproduced the remaining grouped-orbit divide-by-zero when two or more smooth objects share an orbit. Route exactly singular scales through the existing individual path, leaving eligible nonsingular objects batched. The new regression exercises flat and all-zero scales with two other batched instances, forward/backward/repeated seeks, finite attributes and byte-equal color/depth against fresh draws. Three native-only tests added to the explicit NumPy skip allowlist.
- Supplied fixture: eight pinned upstream RGB/depth hash cases plus repeated grow-from-zero seeks. All pass locally. Three test methods pass in serial/OpenMP-1/OpenMP-8 within a 45-test focused suite per build. The contributor reported 244/256 matched on a broader trial, 256/256 depth; 12 rounding-sensitive singular RGB differences not independently replayed here. Extreme subnormal/tiny scales can still trigger numeric warnings or rejection; no broad claim of all finite magnitudes.
- Full renderer CI is the separate four-configuration gate.

## Kit

The test path setup in 20 affected modules is now independent of discovery order; README includes the test dependency scikit-image. Installed scikit-image 0.26.0; 442 tests pass from a source staging tree verified against the public repository, without PYTHONPATH. Independent agent compared 35 local modules in fresh processes: 15 imported before, 35 after; six representative one-module checks went from import failure to 55 passing tests. Use unittest discover with a filename pattern for modules without unittest.main.

## Renderer pin gate

Re-rendered 192 available archived public views (82 round 1, 98 round 2 image-only, 12 mug) at one and eight OpenMP workers. Compared exact RGBA+depth digests to existing Step 08B upstream-equivalent hashes, mask/coverage and finite depth. All 192/192 matched at each worker count. The large calibrated archive (98 additional views) could not be retrieved through the available connector. This was a frozen-hash replay, not a fresh Node comparison or fresh external camera-matrix comparison. **Retain the existing kit renderer pin dac133f.** Re-run all 290 with the original archived inputs before upgrading it. See [frozen comparator](../tests/kit/check_frozen.py) and [partial results](maintenance-10a0/frozen-1.json).

## Documentation policy

README news refreshed. Keep existing public PDF snapshots and commit history intact; update public Markdown each step, save current full PDFs in Library, and refresh GitHub PDF files at milestones instead of every research step. No history rewriting. No new private character assets or private measurements published.

Next: Step 10A.1 local joint-deformation stabilization, with matched LBS and controlled alternatives, attachment isolation and sampled strain/overlap checks. Continue to block unrestricted gait and articulated hands.


**Hosted pin follow-up (18 December 2026):** [GitHub Actions](https://github.com/steveonw/text-and-jpeg-reffence-to-3d-model/actions/runs/50250400664) retrieved the complete archived public kit and passed all 290/290 frozen RGBA/depth, mask and coverage checks at both one and eight OpenMP workers. Both jobs installed and verified the exact candidate archive. The [kit pin was promoted](https://github.com/steveonw/text-and-jpeg-reffence-to-3d-model/commit/aa0a401e4de45755070ce84760cab874a2c273c3) from dac133f to 8f327ec after both gates passed. The partial local 192-view result above remains historical. This was a frozen-reference comparison, not a fresh live Node or camera-matrix check; no new performance claim or geometry change. Next: 10A.1.
