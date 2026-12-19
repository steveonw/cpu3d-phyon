# NS.11 — Read-only static GLB scene evidence

18 December 2026 | Plan v1.63

[Kit protocol](https://github.com/steveonw/text-and-jpeg-reffence-to-3d-model/blob/d88e2428ba55691479dfe9112da9ae5bd6387d17/docs/round2/STEP_NS11.md) · [Reproducible synthetic measurements](https://github.com/steveonw/text-and-jpeg-reffence-to-3d-model/blob/d88e2428ba55691479dfe9112da9ae5bd6387d17/results/round2/ns11/measurements.json).

The adapter belongs in the reconstruction kit, not in the renderer raster engine. It reads a bounded static embedded GLB triangle-list scene, recursively composes transforms, retains original node/mesh/primitive/triangle/accessor IDs and raw attributes, and creates only an exact byte-for-byte archival copy or read-only diagnostic maps. Embedded texture bytes and material records are not reserialized. No skinning, animations, morphs, sparse/compressed extensions, external resources, alpha blending/masking or texture rendering. Source topology audit is raw indexed geometry; not a physical solid or global intersection certificate.

The explicit orthographic geometric raster maps pixel centers to model surface depths and triangle IDs. Ties flagged; a specific trace abstains on ambiguous first hits or possible grazing. RGB-derived mask margins are review hypotheses; no physical range, independent mask, occupancy or geometry edit authority. NS.10 voxel and exact-lattice gates remain separate.

24 synthetic scenes incorporate transformed shared mesh instances and signed scales, interleaved attributes and embedded PNG materials. 589,824 analytic pixel rays, 28,636 visible analytical rays, 2,304 sampled identity traces; zero mask, depth or ID errors, 24 exact copies; 775 complete kit tests (49 added). The synthetic public score reproduces byte-for-byte. Private model diagnostics are retained privately. No renderer runtime or default change.

Next NS.12: independent support and local general triangle-mesh preview only on controlled non-lattice synthetic fixtures; protect adjacent boundaries and original attribute/seam identities, test candidate validity, immutable source and exact rollback. No automatic application, private model stage or autonomous agent until these gates pass. 10A.1 remains queued separately.
