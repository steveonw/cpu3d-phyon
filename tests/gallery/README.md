# Step 07C.1 · Gallery checks

[Run the audit](audit.py) · [JavaScript reference](reference.mjs) · [Object IDs by missing feature](results/audit.json) · [18 regression tests](../../test_gallery.py) · [Build results](results/suite.json)

From the project root, install the [Python dependencies](../../requirements.txt) and run the following commands. The audit reads a [compressed reference](results/reference.json.xz) and works offline with NumPy. All four GitHub builds run it through test discovery.

```sh
python tests/gallery/audit.py
python -m unittest test_gallery
```

## What passes

Five scenes load unchanged. Across all 16 scenes, Python matches **1,906 local meshes** and separately prepares **1,625 whole objects**. Preparation checks the authored shape, transform, animation and material together. It does not resolve PNG files or prove pixel agreement. For example, Neon still needs its texture files for preview.

The motion column counts tracks whose transforms and emissive values match JS at all 26 samples. Tests use the original animation on four reference points, so an object can pass motion while its shape or pattern is still missing. A dash means there is no object animation to test.

| Scene | Shapes / objects | Whole objects prepared | Motion matched / animated |
|---|---:|---:|---:|
| Castle | 156 / 156 | 156 | 4 / 4 |
| Chess | 109 / 109 | 109 | 108 / 108 |
| City | 319 / 319 | 319 | 32 / 32 |
| Phone | 65 / 65 | 65 | 64 / 64 |
| Station | 37 / 37 | 37 | 13 / 13 |
| Desk | 47 / 49 | 18 | 0 / 2 |
| Engine | 35 / 69 | 14 | 2 / 40 |
| Fair | 334 / 339 | 243 | 109 / 202 |
| Garage | 118 / 131 | 68 | 1 / 13 |
| Garden | 44 / 83 | 44 | 62 / 62 |
| Lighthouse | 9 / 11 | 7 | 1 / 3 |
| Neon | 429 / 462 | 355 | 96 / 171 |
| Plush | 49 / 62 | 45 | 50 / 54 |
| Seagrass | 2 / 55 | 0 | 0 / 53 |
| Showcase | 5 / 9 | 4 | 2 / 6 |
| Watch | 148 / 170 | 141 | 1 / 19 |
| **Total** | **1,906 / 2,126** | **1,625** | **545 / 846** |

## Why some objects now fail early

The previous loader accepted 1,881 objects individually. Of those, 191 used spin or flow, 68 used patterns and three used both. The new checks reject those 256 distinct objects with a field path. No geometry was removed. For Desk, the dial first ticks at two seconds, so testing only the first frame misses the problem.

- An unsupported animation raises `ValueError` at the named field, including `dial.animation.spin`. Check spin, flow, wind, world-pivot swing, unknown channels and misspelled options even for hidden objects and mixed tracks. Object metadata outside animation is preserved.
- A non-null `material.pattern` raises a field-specific error. An absent or null pattern leaves the ordinary material intact. No renderer silently substitutes a solid color for an authored pattern.
- The [report](results/audit.json) lists the first geometry gap per object and independently lists motion and pattern gaps. Feature totals overlap. For example, Watch obj_31 needs both a tube and a world-pivot swing. Counting geometry alone finds **58 tubes**, including that part.
- New tests corrupt vertices, triangle order, normals, transforms, emission, camera targets and IDs. They also check for accidental acceptance, failure on an unrelated field, edits that could damage an old snapshot and a CLI render that could overwrite an existing file.

## Comparison contract

1. Load each original scene through upstream `SceneDocument`. Check the gallery's object and triangle totals. Store position, index and normal arrays once per requested recipe per scene. The reference uses little-endian float32 and uint32 buffers encoded as base64 inside XZ-compressed JSON.
2. Prepare each supported shape separately in Python. Match ordered indices exactly. Compare local positions with absolute tolerance 1e-15 and smooth normals with 1e-10. Signed zeros compare equal. All vertices matched exactly for 1,781 objects here. Tiny rounding differences on the other 125 were within tolerance.
3. Apply the JavaScript `animatedMatrix` to the origin and three unit axes. Compare Python's transformed points and sampled brightness with that matrix and `animatedEmissive` at 24 distinct times, then seek back to 1.4 and 0 seconds. This gives 14,170 supported object samples. Check all 16 cameras independently with `cameraAt`, including ten paths. All three comparisons use absolute tolerance 1e-12 and reject nonfinite values.
4. Check each unsupported channel in isolation and load each intact object. Reject the wrong error path and unexpected acceptance. Load all scenes intact, checking triangle totals for the five complete scenes. Keep the [rendered comparisons](../phone/README.md) for final color, depth, occlusion and picking.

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

When adding a feature, narrow the corresponding expected rejection in [audit.py](audit.py). Keep other gaps under test. Use the live command with `--record` and an empty directory to inspect changed IDs and counts before replacing results. Refresh the [geometry census](../castle/gallery.json) when geometry changes. Preserve input validation and replace the specific rejection tests with positive and negative controls. For patterns, add a rendered color comparison before lifting the guard. Matrix checks cannot validate material color or wind deformation.
