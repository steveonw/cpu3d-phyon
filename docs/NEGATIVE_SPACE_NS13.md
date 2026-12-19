# NS.13 — Dense local mesh preview

18 December 2026 | Live plan v1.65 | No CPU renderer runtime change.

[Kit implementation and protocol](https://github.com/steveonw/text-and-jpeg-reffence-to-3d-model/blob/7e7cd4e62c8d07e806fa3576e5747318cbdeccbf/docs/round2/STEP_NS13.md) · [Frozen synthetic measurements](https://github.com/steveonw/text-and-jpeg-reffence-to-3d-model/blob/7e7cd4e62c8d07e806fa3576e5747318cbdeccbf/results/round2/ns13/measurements.json).

NS.13 moves the previous static triangle scale-brush experiment beyond the 20,000-face source cap. It retains original indexed face IDs, allows at most a 512-face local convex projected disk and 128 moved interior vertices, and checks the whole scene for possible swept obstacles and ray occluders. The local-scale frame retains strict float32 margins. Only the original packed position rows and complete area-weighted normal support rows may change. Refuse protected support faces, near coincident split vertices, insufficient interior halo, authored nonmatching normals, tangents and normal textures. No skin/pose/topology edits or texture reprojection. Source and unchanged attribute bytes retained.

Frozen synthetic experiment: 11 sources, 14 journals; three correct unapproved previews (including 547,596 triangles), six guards, four overlays, one known false preview caused by matching fraudulent range families, eight exact source rollback transactions. Three honest cases move one vertex each and refresh nine normal vectors; maximum normal-direction error improves from about 10.69 degrees to <0.001 degree against synthetic truth. Original triangle indices retained; 25 new tests passed. No authentic physical ranges, real-model edits or authorization. Declared independence is not authenticated. No global self-intersection proof.

NS.14: adaptive fixed-boundary region formation for irregular triangulation. Exercise deterministic irregular/nonconvex/seamed synthetic controls and read-only private model eligibility before considering a displacement. Do not bypass evidence or normal support guards. Separate 10A.1 remains unchanged.
