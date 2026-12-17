# Step 07H · Terrain and displacement

[Implementation](../../procedural.py) · [Tests](../../test_noise.py) · [Live comparison](check_noise.py) · [Gallery audit](../gallery/README.md) · [Build matrix](results/suite.json) · [Next step](../../AI_HANDOFF.md#step-07i-checks)

**All 480 fast views matched the original JavaScript renderer** in RGB, float32 inverse depth and source face IDs. Each run covered 248,832,000 pixel positions at 960 × 540. The reports and stills were identical with one and eight OpenMP workers.

| Scene and evidence | Objects | Vertices | Triangles | Moving objects | Duration |
|---|---:|---:|---:|---:|---:|
| [Garden](results/garden.json) | 83 | 38,625 | 73,316 | 62 | 12 s |
| [Lighthouse](results/lighthouse.json) | 11 | 26,768 | 52,246 | 3 | 12 s |
| [Plush](results/plush.json) | 62 | 41,976 | 76,990 | 54 | 8 s |

| Garden | Lighthouse | Plush |
|---|---|---|
| ![Garden with terrain](../../docs/garden.png) | ![Island and tower](../../docs/lighthouse.png) | ![Plush and headphones](../../docs/plush.png) |
| ![Sloped ground](../../docs/garden-detail.png) | ![Shore colors](../../docs/lighthouse-detail.png) | ![Displaced fur](../../docs/plush-detail.png) |

## What the tests prove

- The [pinned source](https://github.com/alparn/cpu3d/tree/122de8a48c802065fd8a606f075f2939429d155e) loads the original JSON through `SceneDocument`. The comparison checks the input bytes first. None of these three scenes references a texture. The Phone and Neon checks still load their PNGs before rendering.
- The [offline audit](../gallery/audit.py) checks three terrains, including Seagrass, and eight displaced parts. All eleven have exactly matching vertex positions and ordered triangle indices. Smooth normals must agree within 1e-10. The optional vertex colors must match exactly and must be absent where the reference omits them. A negative test corrupts the island colors.
- Each live comparison checks 36 yaw angles, two detail views, 120 poses, the endpoint and a backward seek to the quarter point. Plush follows its authored camera path. [The shared harness](../motion/check_gallery.py) checks transforms, bounds, normals, materials, source identity and visibility counts. The ground, island and Plush body each win pixels in all 160 views of their scene.
- Each timed sample checks the retained mesh against a fresh Python build. At six checkpoints per scene the shaded image must match a fresh Python render, and picking must match the tagged fast pass. Shaded RGB agreement with JavaScript high quality is untested.
- The [Kai orbit checks](results/kai/) retain the small and full model hashes at 36 angles. Both models also passed the [34-view camera checks](../camera/README.md). These runs measure correctness. Keep the [07G exceptions](../profiles/results/differences.json) and previous timing reports separate.

## Two kinds of noise

Terrain uses the additive 2D hash in [recipes.js](https://github.com/alparn/cpu3d/blob/122de8a48c802065fd8a606f075f2939429d155e/src/recipes.js). Five octaves share a seed. After applying the water level and height, the renderer assigns colors using the stored height and slope. Garden and Seagrass disable this step. Lighthouse uses it.

Surface displacement uses the signed 3D XOR hash in [geometry.js](https://github.com/alparn/cpu3d/blob/122de8a48c802065fd8a606f075f2939429d155e/src/geometry.js). Each octave adds seven to the seed. Average normals across coincident vertices before displacement, then group the displaced positions again. Keep source vertices and triangles separate for picking. Like the upstream constructor, displacement produces a new surface without the input vertex colors.

Python requires integer seeds, resolutions and octave counts. Invalid or unknown fields inside terrain and noise recipes fail before mesh expansion, including hidden objects. The nested triangle budget still applies.

## Reproduce

Run from the repository root with the [dependencies](../../requirements.txt) installed. The first two commands work without Node or a compiler. In a NumPy-only checkout the two native drawing tests skip.

```sh
python tests/gallery/audit.py
python -m unittest test_noise test_gallery
python build_native.py
export OPENBLAS_NUM_THREADS=1 OMP_DYNAMIC=FALSE OMP_WAIT_POLICY=PASSIVE
OMP_NUM_THREADS=8 python check_suite.py --workers 8
```

For a fresh reference comparison, use Node and the exact upstream revision. Running without `--output` also checks the saved hashes and stills. To inspect a change, supply a new output folder for each run.

```sh
work=$(mktemp -d)
git clone https://github.com/alparn/cpu3d.git "$work/js"
git -C "$work/js" checkout --detach 122de8a48c802065fd8a606f075f2939429d155e
python tests/gallery/audit.py --upstream "$work/js"
for n in 1 8
do
  OMP_NUM_THREADS=$n python tests/noise/check_noise.py "$work/js" --workers "$n"
done
```

For a single scene add `--scene garden`, `--scene lighthouse` or `--scene plush`. The [movie generator](animate.py) needs FFmpeg and a new output filename. It renders three eight-second shots at 1920 × 1080, then downsamples to 960 × 540 at 30 fps. Garden and Lighthouse have custom orbits. Plush uses the original track with a 10% shorter camera distance. The movie illustrates Python shading and uses different framing from the comparison stills.

```sh
OMP_NUM_THREADS=8 python tests/noise/animate.py cpu3d-07h.mp4
```

[Seagrass](../gallery/results/audit.json) still has 52 blocked scatter objects. Its seafloor and two fish schools now prepare. Wind moves individual vertices, so a future test must compare the deformed mesh along with the object's transform.
