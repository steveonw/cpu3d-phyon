# CPU3D Hybrid v1.1 — production modeling boundary

2026-12-25 | Four-method modeling approved by the project creator. The CPU3D Python engine runtime, original Studio preview raster and experimental renderer research remain unchanged.

The default artistic asset route is reference-guided named parts, continuous cross-section lofts, FastCut 2.5D profiles/cavities and original local SDF carving for difficult genuinely 3D shapes. Select per module, use only the needed techniques, assemble in a common coordinate frame, export actual named GLB meshes, inspect with the original Studio CPU raster and make one bounded correction. At least one relevant inspected visual reference is required for each new artistic model/scene (technical fixtures exempt). Preserve accepted source and original assets.

- [Current stable workflow and measured trials](https://github.com/steveonw/text-and-jpeg-reffence-to-3d-model/blob/main/docs/CPU3D_HYBRID_V1_1.md)
- [Portable helpers and validation](https://github.com/steveonw/text-and-jpeg-reffence-to-3d-model/tree/main/kit/hybrid_v1)
- [Historical v1.0 checkpoint](CPU3D_HYBRID_V1.md)
- [Separate lighting and matrix worker-scaling experiments](CPU_RENDERER_EXPERIMENTS_2026_12_21.md)

The dragon trial combined 415 pieces in 24 named modules, 340,380 triangles, 1.057 s local geometry execution after human/AI design and authoring. Original Studio raster preview measured 42.1 ms/frame at 640x400 (single native render worker; actual GLB loaded); no matched whole-dragon baseline. Two targeted smoke tests passed, including the previous 55,528-triangle parts/carve fixture. This does not establish general renderer speedup, autonomous modeling, metric reconstruction, rigging, printing, or a global watertight union.

No original engine source, NS/H evidence protocol, raster core, renderer defaults, historical measurements, or experimental lighting code changed. Maintain the original as recommended if a required evidence gate fails. Artistic acceptance remains distinct from measured reconstruction. Private input references and meshes stay private.
