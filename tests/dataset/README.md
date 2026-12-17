# Step 08D · Dataset export and replay

Use CPU3D Python 0.8.3 to save the color, geometry, object labels and camera for every frame of a scene. An agent can pick an object, measure how much is visible and recover the world point beneath a pixel without rendering again. Node is optional for live reference comparisons.

![Pilot with matching depth and object IDs at the same pixel](../../docs/dataset.png)

## Make a batch

Run these commands from the renderer checkout with NumPy and Pillow. The [native build](../../README.md#build-the-fast-preview-in-a-development-checkout) speeds up shaded rendering. Use `cpu3d-dataset` in place of `python dataset.py` after [installation](../install/README.md).

```sh
python dataset.py export examples/painted.json pilot-batch --width 416 --height 416 --views 12 --seed 8104 --instance-masks
python dataset.py verify pilot-batch --redraw
python dataset.py replay pilot-batch pilot-copy
python dataset.py export tests/dataset/occlusion.json transit --width 480 --height 320 --times 0 0.5 1 1.5 2 0
```

Each output must be a new folder. Export builds in temporary storage beside the destination and renames the finished batch. Keep the whole directory together. The source includes a normalized scene and local copies of the PNGs used by enabled objects. The CLI resolves input textures relative to the scene. For the Python API, pass its parent as `texture_root`.

- Frames follow the supplied absolute times in seconds, including repeats and backward seeks. Each time has `views` frames. The first follows the authored camera path or a fixed `--camera camera.json` override. The default is one view at time zero.
- Additional views orbit the target around world Y. The integer seed shifts their angular spacing relative to the first view by a fixed fraction of one sector. The same offset applies at each time. With one view the seed has no effect. The sampler does not ensure the subject stays visible.
- Shaded rendering defaults to shadows on and atmosphere off. Try `--backend numpy`, `--no-shadows` or `--atmosphere high`. Fast `--renderer preview` requires native code and uses its existing lighting and PNG averages. It does not render shadows or atmosphere.
- For large batches, keep the default compact ID image and reconstruct masks on demand. `--instance-masks` adds a full-resolution file for every object that wins pixels.

## Read one pixel

Use the installed package outside the renderer checkout. Inside the checkout, import the two names from `dataset`.

```python
from cpu3d import Dataset, export_dataset

batch = Dataset("pilot-batch")
frame = batch[0]
x, y = 208, 208
print(frame.object_at(x, y), frame.depth[y, x], frame.world_at(x, y))
print(frame.mask_for("chest").sum())  # 12068 at the first camera
print(batch.verify(redraw=True))
```

The example reports the chest at about 6.7988 scene units along the camera axis. In the transit scene, `object_at(240, 160)` changes from the string `"7"` to the integer `7` by 0.5 seconds. Both stay in the table even when completely occluded. `mask_for` returns an empty mask for a known invisible object and raises `KeyError` for an unknown ID. A pixel has one nearest owner. These labels describe geometry even in fog or dark lighting.

## Orthographic and unlit batches

Version 0.8.4 also accepts orthographic cameras, `--renderer unlit` and optional `--depth-png`. These features use [dataset v2](../ortho/README.md#projection-and-depth). The following v1 rules continue to apply to perspective jobs with their original settings.

## File contract

The top-level `manifest.json` identifies `cpu3d-dataset-v1`. It stores render options, raster conventions, source hashes, an ordered array of objects and one SHA-256 digest per frame record. Each object has a one-based code, original typed ID, enabled flag and half-open source face range. Codes are stable across the batch, including disabled objects. Reordering a scene can change the codes. Use original IDs for comparisons between scenes.

Each `frames/000000/` directory holds the following files. Arrays are little-endian, height by width, with no pickle data. Load with `np.load(path, allow_pickle=False)`.

| File | Meaning |
|---|---|
| `rgb.png` | 8-bit RGB from the same draw as the depth and labels. |
| `inverse_depth.npy` | The original float32 reciprocal camera depth, in inverse scene units. |
| `depth.npy` | Positive float32 camera depth along −Z in scene units. Both depths use zero for sky. |
| `ids.npy` | uint32 object codes. Code zero indicates ground or sky. |
| `faces.npy` | int32 original zero-based triangle index, including after clipping. Ground and sky use −1. |
| `mask.png` | White for authored objects where `ids > 0`. |
| `coverage.png` | White wherever depth is positive. Ground has coverage and no object mask. |
| `masks/000001.png` | Optional white pixels for the specified code. All masks use 0 and 255. |
| `frame.json` | Time, view index, orbit offset in degrees, calibration, file hashes, surface and object counts, plus code, pixel count and bounds for each visible object. Bounds are left, top, right, bottom with exclusive upper limits. |

**Calibration.** Coordinates start at the top left. The center of pixel `(x, y)` is `(x+0.5, y+0.5)`. Camera space is right-handed, with X right, Y up and −Z forward. The vertical field of view is in degrees. The record includes the eye, near and far planes, focal lengths and principal point in pixels. Reshape `view` and `projection` to 4 × 4 with `order="F"`. Multiply column vectors as `projection @ view @ world`, divide by clip W and expect NDC Z in the range −1 through 1. For positive depth d, the camera point is `((x+0.5-cx)*d/fx, (cy-y-0.5)*d/fy, -d)`. Apply the inverse view matrix, or use `frame.world_at(x, y)`. Sky returns `None`.

**Validation and portability.** Opening checks inputs and the object table. Reading a frame checks its camera, files, arrays, face ownership, both masks, bounds and counts. Verification reads every frame. Redraw also compares RGB, inverse depth, faces and codes against a new render. Replay uses the stored inputs, seed and resolved backend. Native redraw needs that backend. Exact byte matches below apply to the tested builds and encoders. Hashes check consistency against the manifest, which must come from a trusted source. The separate [kit scoring format](../kit/README.md#data-contract) is unchanged.

## Reproduce the checks

Use a fresh output path for each run and an OpenMP build. Run from the repository root.

```sh
python build_native.py
python -m unittest -v test_dataset
for n in 1 8; do
  OMP_NUM_THREADS=$n OPENBLAS_NUM_THREADS=1 python tests/dataset/check_dataset.py "../sample-$n" --workers "$n" --output "../report-$n.json"
done
cmp ../report-1.json ../report-8.json
diff -qr ../sample-1 ../sample-8
python tests/dataset/viewer.py ../sample-8 ../inspector.html
```

Open the generated HTML locally in a current browser with JavaScript and DecompressionStream. Select a scene and move over any panel. Click to pin a pixel and change frames to follow its owner. **Show mask** isolates that object's visible pixels. The browser colors depth over a fixed range per scene. The ZIP or source folders retain the full depth arrays. The viewer is an optional example for these three fixtures.

| Example | Frames | Pixel positions | Object pixels | Covered pixels | Masks | Files |
|---|---:|---:|---:|---:|---:|---:|
| [Pilot](../../examples/painted.json) | 12 | 2,076,672 | 917,102 | 917,102 | 298 | 399 |
| [Occlusion](occlusion.json) | 6 | 921,600 | 151,824 | 505,019 | 9 | 59 |
| [Clipping](clipped.json) | 1 | 153,600 | 88,023 | 88,023 | 1 | 11 |
| **Total** | **19** | **3,151,872** | **1,156,949** | **1,510,144** | **308** | **469** |

[The comparison](check_dataset.py) reproduced every file byte for byte with one and eight workers. Native shaded RGB, inverse depth, source faces and typed IDs matched a separate NumPy render of the original inputs. Preview agreed on inverse depth and faces. Both triangles from the near-plane cut mapped to face zero. Back-projecting every covered pixel and applying the saved matrices gave a maximum pixel error of 1.71 × 10⁻¹³. This measures projection consistency. Float32 depth still limits the precision of reconstructed points.

[Frame results](results/frames.json) · [16 tests](../../test_dataset.py) · [Build matrix](results/suite.json) · [OpenMP install](results/openmp.json) · [Serial install](results/fallback.json) · [Kai](results/kai) · [Plan](../../docs/ROADMAP.md#after-step-08g) · [Specification](../../docs/SPECIFICATION.md#step-08d-dataset-export) · [Step 08E](../ortho/README.md)
