# Gallery checks · Updated for Step 07J

[Run the audit](audit.py) · [JavaScript reference](reference.mjs) · [Gallery results](results/audit.json) · [20 regression tests](../../test_gallery.py) · [Build results](../atmosphere/results/suite.json)

From the project root, install the [Python dependencies](../../requirements.txt) and run the following commands. The audit reads a [compressed reference](results/reference.json.xz) and works offline with NumPy. All four GitHub builds run it through test discovery.

```sh
python tests/gallery/audit.py
python -m unittest test_gallery
```

## What passes

All 16 scenes load unchanged. Across all 16 scenes, Python matches **2,126 local meshes** and separately prepares **2,126 whole objects**. Preparation checks the authored shape, transform, animation and material together. It does not resolve PNG files or prove pixel agreement. The [live checks](../profiles/README.md) load the ten Neon textures.

The motion column counts tracks whose transforms and emissive values match JS at all 26 samples. Tests compare rigid transforms on four reference points. Wind also requires a separate comparison on each affected mesh.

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
| Garage | 131 / 131 | 131 | 13 / 13 |
| Garden | 83 / 83 | 83 | 62 / 62 |
| Lighthouse | 11 / 11 | 11 | 3 / 3 |
| Neon | 462 / 462 | 462 | 171 / 171 |
| Plush | 62 / 62 | 62 | 54 / 54 |
| Seagrass | 55 / 55 | 55 | 53 / 53 |
| Showcase | 9 / 9 | 9 | 6 / 6 |
| Watch | 170 / 170 | 170 | 19 / 19 |
| **Total** | **2,126 / 2,126** | **2,126** | **846 / 846** |

## What changed in Step 07I

- [Seagrass](../seagrass/README.md) completes the gallery. All 52 scatter objects pass. The 49 wind tracks each have four additional vertex checks at every sample. All 168 live views match at one and eight workers.
- Keep all 30 world-pivot tracks, the [07G comparisons](../profiles/README.md) and [480 views of Garden, Lighthouse and Plush](../noise/README.md).
- Preserve 58 tubes, 72 sweeps, seven partial revolutions, 51 flow tracks, 72 pattern tints and all 416 camera samples. The original Showcase ground is excluded from authored face counts.
- [Tests](../../test_gallery.py) corrupt positions, ordered triangles, normals, terrain colors, matrices, emission, camera targets and IDs. Live checks verify [the remaining pixel differences](../profiles/results/differences.json) separately.

## Comparison contract

1. Load each original scene through upstream `SceneDocument`. Check the gallery's object and triangle totals. Store position, index, normal and optional sRGB color arrays once per requested recipe per scene. The reference uses little-endian float32 and uint32 buffers encoded as base64 inside XZ-compressed JSON.
2. Prepare each supported shape separately in Python. Match ordered indices and any vertex colors exactly. Compare local positions with absolute tolerance 1e-15 and smooth normals with 1e-10. Signed zeros compare equal. All vertices matched exactly for 1,963 objects here. Tiny rounding differences on the other 163 were within tolerance.
3. Apply the JavaScript `animatedMatrix` to the origin and three unit axes. Compare Python's transformed points and sampled brightness with that matrix and `animatedEmissive` at 24 distinct times, then seek back to 1.4 and 0 seconds. This gives 21,996 object samples. Check all 16 cameras independently with `cameraAt`, including ten paths. All three comparisons use absolute tolerance 1e-12 and reject nonfinite values.
4. Compare 5,096 wind-deformed world positions to JS within 1e-12. Check the first blade’s base, middle and tip plus the last blade’s tip for every wind patch. Load all original objects and all scenes intact and check triangle totals. Use the [live comparison](../seagrass/README.md) for rendered color, depth, picking and every deformed vertex.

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

Keep original inputs and add both positive and rejection tests when changing a feature. Use the live command with `--record` and an empty directory to inspect changed IDs and counts before replacing results. Refresh the [geometry census](../castle/gallery.json) when geometry changes. Preserve input validation and replace the specific rejection tests with positive and negative controls. Matrix checks cannot validate material color or wind deformation.
