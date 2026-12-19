# NS.17 — Local source occupancy and triangle correspondence

18 December 2026 · Plan v1.69

[Kit protocol and reproduction](https://github.com/steveonw/text-and-jpeg-reffence-to-3d-model/blob/c3681a7acb10cc65f84216b7075de3ece0cf3ac6/docs/round2/STEP_NS17.md) · [Synthetic scores](https://github.com/steveonw/text-and-jpeg-reffence-to-3d-model/blob/c3681a7acb10cc65f84216b7075de3ece0cf3ac6/results/round2/ns17/measurements.json)

38 synthetic sources, 76 nested maps, 147,744 cells; center extrapolation contradicts 36,608 sampled cells, 76,786 guarded labels have zero sampled disagreement. 5,348 stable coarse cells and 9,807 mapped parents, no face-ID, band or clipped-area mismatches. Honest simulated ranges flag 48 true disputed source-material center points, shared-false ranges flag 48 false points. All 971 kit tests passed (34 new); frozen replay exact. No physical depth, arbitrary mesh Boolean, global self-intersection proof, authorized edit or renderer runtime change. NS.18 bounded synthetic original boundary ownership and conforming trim/stitch; 10A.1 separate. Live Markdown v1.69; older PDFs historical, Library handoff supplement.

## Research result

The read-only static indexed source adapter checks topology and vertex links, traces full-source signed crossings on three axes, and withholds cells near original triangle boundaries using a conservative padded separating-axis check. Barycentric clipping retains original source face/vertex IDs in both grids; no candidate mesh is exported.

The independent solid-angle winding oracle evaluates centers and corners, not the full volume; these are conditional diagnostics on a valid source, not an exact or globally certified self-intersection test. Both resolutions leave thin walls and narrow gaps unresolved. Matched physical probes return 2,568 known agreements, 398 one-sided unknown, 1,784 both unknown, no opposite known states. The two hidden-target pairs have indistinguishable exterior first hits. Honest/missing/one-false/shared-false simulations show why correspondence and target provenance are separate. Two declared lineages may share a common error. No real acquisition or target-cell volume inferred.

## Next gate

NS.18: deterministic ownership on coplanar/shared cut interfaces, bounded conforming synthetic trim/stitch preserving original boundary and attributes; fail closed on inconsistent mapping, protected seams, clearance, topology, insufficient independent target evidence or failed exact rollback. Do not silently convert arbitrary input meshes into lattices or activate automatic repairs. 10A.1 remains queued independently.

The renderer source, release (0.8.5), defaults, and all asset bytes are unchanged. Private character diagnostics remain in Library.
