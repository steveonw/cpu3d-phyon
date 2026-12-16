# Gallery checks · Updated for Step 07F

[Run the audit](audit.py) · [JavaScript reference](reference.mjs) · [Object IDs by missing feature](results/audit.json) · [18 regression tests](../../test_gallery.py) · [Build results](../fair/results/suite.json)

From the project root, install the [Python dependencies](../../requirements.txt) and run the following commands. The audit reads a [compressed reference](results/reference.json.xz) and works offline with NumPy. All four GitHub builds run it through test discovery.

```sh
python tests/gallery/audit.py
python -m unittest test_gallery
```

## What passes

Eight scenes load unchanged. Across all 16 scenes, Python matches **2,043 local meshes** and separately prepares **2,017 whole objects**. Preparation checks the authored shape, transform, animation and material together. It does not resolve PNG files or prove pixel agreement. For example, Neon still needs its texture files for preview.

The motion column counts tracks whose transforms and emissive values match JS at all 26 samples. Tests use the original animation on four reference points, so an object can pass motion while its shape or pattern is still missing.

| Scene | Shapes / objects | Whole objects prepared | Motion matched / animated |
|---|---:|---:|---:|
| Castle | 156 / 156 | 156 | 4 / 4 |
| Chess | 109 / 109 | 109 | 108 / 108 |
| City | 319 / 319 | 319 | 32 / 32 |
| Desk | 49 / 49 | 49 | 2 / 2 |
| Phone | 65 / 65 | 65 | 64 / 64 |
| Station | 37 / 37 | 37 | 13 / 13 |
| Engine | 69 / 69 | 69 | 40 / 40 |
| Fair | 339 / 339 | 339 | 202 / 202 |
| Garage | 131 / 131 | 128 | 10 / 13 |
| Garden | 82 / 83 | 82 | 62 / 62 |
| Lighthouse | 10 / 11 | 8 | 1 / 3 |
| Neon | 462 / 462 | 448 | 157 / 171 |
| Plush | 54 / 62 | 51 | 51 / 54 |
| Seagrass | 2 / 55 | 2 | 4 / 53 |
| Showcase | 8 / 9 | 8 | 6 / 6 |
| Watch | 151 / 170 | 147 | 11 / 19 |
| **Total** | **2,043 / 2,126** | **2,017** | **767 / 846** |

## What changed in Step 07F

- [Fair](../fair/README.md) and Engine both load with all object motions. Fair also passed 318 rendered comparisons. Engine’s image checks are still pending.
- All 58 tubes, 72 sweeps and seven partial revolutions match. Check closed seams, transported frames, cut caps and ordered face indices. Preserve the 72 pattern tints.
- All 51 flow tracks match, including four with spin. The 79 blocked tracks comprise 49 wind tracks and 30 world-pivot swings. Reject unknown fields even on hidden objects.
- The [report](results/audit.json) lists the first geometry gap per object and separately lists motion gaps. All 131 Garage and 462 Neon shapes now match. Both still need world-pivot swing. Watch has nine shapes with holes and Showcase needs a star outline on obj_4.
- [Tests](../../test_gallery.py) corrupt vertices, triangle order, normals, transforms, emission, camera targets and IDs. They also check for accidental acceptance, an unrelated rejection, damage to a snapshot and overwriting an output file.

## Comparison contract

1. Load each original scene through upstream `SceneDocument`. Check the gallery's object and triangle totals. Store position, index and normal arrays once per requested recipe per scene. The reference uses little-endian float32 and uint32 buffers encoded as base64 inside XZ-compressed JSON.
2. Prepare each supported shape separately in Python. Match ordered indices exactly. Compare local positions with absolute tolerance 1e-15 and smooth normals with 1e-10. Signed zeros compare equal. All vertices matched exactly for 1,880 objects here. Tiny rounding differences on the other 163 were within tolerance.
3. Apply the JavaScript `animatedMatrix` to the origin and three unit axes. Compare Python's transformed points and sampled brightness with that matrix and `animatedEmissive` at 24 distinct times, then seek back to 1.4 and 0 seconds. This gives 19,942 supported object samples. Check all 16 cameras independently with `cameraAt`, including ten paths. All three comparisons use absolute tolerance 1e-12 and reject nonfinite values.
4. Check each unsupported channel in isolation and load each intact object. Reject the wrong error path and unexpected acceptance. Load all scenes intact, checking triangle totals for the eight complete scenes. Keep the [rendered comparisons](../fair/README.md) for final color, depth, occlusion and picking.

## Refresh from upstream

Use Node only for live comparisons. The [pin check](../castle/check_castle.py) verifies the source files and gallery JSON before any upstream JavaScript runs. The reference includes gallery inputs and measurements derived from [alparn/cpu3d](https://github.com/alparn/cpu3d/tree/122de8a48c802065fd8a606f075f2939429d155e) under its [MIT license](../../LICENSE-cpu3d).

```sh
work=$(mktemp -d)
git clone https://github.com/alparn/cpu3d.git "$work/js"
git -C "$work/js" checkout --detach 122de8a48c802065fd8a606f075f2939429d155e
python tests/gallery/audit.py --upstream "$work/js"
python tests/gallery/audit.py --upstream "$work/js" --record "$work/review"
diff -u tests/gallery/results/audit.json "$work/review/audit.json"
```

When adding a feature, narrow the corresponding expected rejection in [audit.py](audit.py). Keep other gaps under test. Use the live command with `--record` and an empty directory to inspect changed IDs and counts before replacing results. Refresh the [geometry census](../castle/gallery.json) when geometry changes. Preserve input validation and replace the specific rejection tests with positive and negative controls. Matrix checks cannot validate material color or wind deformation.
