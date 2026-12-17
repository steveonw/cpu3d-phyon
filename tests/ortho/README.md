# Step 08E · Orthographic cameras and unlit color

Use an orthographic camera when measuring an object or matching a reference sheet. Width stays constant as the object moves toward the camera. Perspective remains the default for existing scenes and jobs.

![Kai in lit preview, unlit color and signed depth](../../docs/ortho.png)

## Try a camera

From the renderer checkout, run the following with NumPy and Pillow. Use `cpu3d` in place of `python cpu3d.py` after [installing](../install/README.md).

```sh
python cpu3d.py examples/painted.json --ortho-height 4 --width 512 --height 512 --unlit -o pilot.png
python cpu3d.py tests/ortho/ramp.json --width 192 --height 128 --unlit --depth-png ramp.depth.png -o ramp.png
python dataset.py export tests/ortho/ramp.json ramp-batch --renderer unlit --depth-png --width 192 --height 128
python dataset.py verify ramp-batch --redraw
```

Fast preview also accepts `--ortho-height` after a native build. It uses its own lighting. Use the unlit renderer for color samples. The matte appearance preserves any original shading already baked into a picture or a mesh.

## Use the Python API

Run the installed example outside the checkout. For a source checkout, use `import cpu3d` from its root.

```python
import numpy as np
from PIL import Image
import cpu3d

scene = {"objects": [{"id": "ball", "shape": {"type": "sphere", "radius": 0.4},
                      "material": {"color": "#ff8030"}}],
         "environment": {"ground": False}}
camera = {"projection": "orthographic", "ortho_height": 1.2,
          "position": [0, 0, 2], "target": [0, 0, 0]}
view = cpu3d.StaticView(scene, 640, 480, unlit=True)
image, visible, inverse = view.frame_with_buffers(camera)
image.save("ball.png")
codes = cpu3d.reference_depth(inverse, camera)
Image.fromarray(codes).save("ball.depth.png")
signed = cpu3d.decode_reference_depth(codes)
print(np.nanmax(signed), np.count_nonzero(visible.faces >= 0))
```

The same camera works with an orbit, a position and target, `AnimatedView`, `Preview`, `render`, and `Framer`. Keep the supplied camera fixed for calibrated comparisons. Use `Framer.inspect` to measure a fixed shot. Calling `Framer.frame` refits the span. For a cropped view or a camera looking straight down, supply the full orientation.

## Render Kai

Run from the [model kit](https://github.com/steveonw/text-and-jpeg-reffence-to-3d-model) root. Install its pinned engine once. These commands work without Node.

```sh
python3 -m pip install -r requirements-render.txt
python3 kit/r2_shots.py results/round2/kai_r2_final.obj.gz out/ortho 1,10,14,18 --orthographic --unlit --depth-png --buffers
python3 kit/render.py round2 out/ortho/job.json --buffers
```

Open `out/ortho/R2-10.png` for the cropped head view. The job keeps the original camera record, unlit setting and depth PNG selection. Use `--buffers` on replay for the optional masks, raw inverse depths and matrices. `--depth-png` enables orthographic mode. Omit `--unlit` for lit preview. The standard 640 × 640 narrow-lens job stays available for legacy comparisons.

## Projection and depth

| Field | Meaning |
|---|---|
| `ortho_height` | Vertical scene span. Supplying it selects orthographic projection. A positive finite span is required. It conflicts with a perspective FOV. |
| Scale | Both axes use image height divided by span, in pixels per world unit. Aspect ratio sets the horizontal span. |
| `calibrated_camera(record, w, h)` | Pass the original image dimensions. The record contains `origin`, `right`, `down`, `toward_camera`, `centre_px` and `pixels_per_unit`. The target shifts within the image plane to preserve the supplied pixel center. |
| Matrices | Column-major. Multiply projection × view × world. Clip W is 1 in orthographic mode. NDC Z runs from −1 at near to +1 at far. Raster centers are at column + 0.5 and row + 0.5 from the top left. |
| Rasterization | Clip to fixed side planes and near/far. Interpolate positive axial depth, colors and local coordinates linearly in screen space. Preserve the source face through clipping. Keep the original triangle order and coverage rules. |
| Unlit | Preserve base and vertex colors with the existing linear-light interpolation and supported PNG modulation. Skip added lighting, reflections, tone mapping, shadows and fog. Procedural patterns retain their existing approximations. |
| `NAME.depth` | Kit float32 little-endian inverse distance along the camera axis, zero on misses. Both camera types use the same convention. |
| `NAME.depth.png` | Single-channel uint16. Code 0 means no hit. Decode a hit as `(float(q) - 32768) / 54500` toward the eye from the target plane. Code 32768 is a real surface on that plane. The decoder returns NaN for misses. |

**Range.** The PNG encoding is specific to Kai's scale. It rounds to the nearest integer and rejects a hit that would encode below 1 or above 65535. Use the floating-point buffers for larger scenes. A floor is a depth hit. Disable ground when comparing to Kai. The still CLI refuses supersampling with PNG depth to keep the pixel grids identical. Orthographic and unlit views currently require atmosphere off.

**Batches.** [Dataset export](../dataset/README.md) uses `cpu3d-dataset-v2` for orthographic cameras, `renderer="unlit"` or `depth_png=True`. Each orthographic frame records `ortho_height` and `pixels_per_unit`. The optional `depth.png` is verified against the original inverse depth. For orthographic camera coordinates use `X=(x+0.5-cx)/scale`, `Y=(cy-y-0.5)/scale` and `Z=-depth`. The loader's `world_at` handles either projection. Perspective batches with the original settings retain their v1 format and bytes.

## Reproduce the evidence

Start at the renderer root. Place the kit checkout at `../kai`. Use new paths for the outputs. The optional browser inspector uses the saved frames and four additional perspective controls.

```sh
python build_native.py
python -m unittest -v test_ortho
OMP_NUM_THREADS=8 OPENBLAS_NUM_THREADS=1 python tests/ortho/check_kai.py ../kai ../kai-8 --workers 8 --numpy --output ../report8.json
OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 python tests/ortho/check_kai.py ../kai ../kai-1 --workers 1 --output ../report1.json
cmp ../report1.json ../report8.json
diff -qr ../kai-1 ../kai-8
python tests/ortho/viewer.py ../kai ../kai-8 ../camera-lab.html
```

Open the downloaded HTML locally in a modern browser with JavaScript and DecompressionStream. Pick a view, pin a pixel and zoom. **Compare lenses** uses identical mesh colors and the same 1280 × 1280 grid for both lenses. The heat map predicts displacement of the visible orthographic surface under a perspective camera 30 units away. It does not estimate reconstruction error or test whether that surface stays visible through the other lens.

| Check | Measured result |
|---|---|
| 18 distinct reference views | All 6,566,362 foreground depth samples reprojected within 0.000001 pixel and encoded back to their original uint16 values. Clay views 19–26 repeat cameras 1–8. |
| Reconstructed Kai | 668,896 triangles, 29,491,200 pixel positions and 6,406,379 covered pixels. Native and NumPy matched unlit RGB, inverse depth and source faces. Lit preview matched geometry. |
| Workers | All 72 images and the camera file matched byte for byte at one and eight workers on the test host. |
| Independent controls | The [sloped triangle](ramp.json) checks interpolation. The tests also cover intersecting faces, clipping, scale, head offsets, the top view, all 65,536 depth codes, invalid inputs, PNG textures and replay. |

The first row checks calibration using the supplied reference maps. The second checks agreement between renderers on the reconstructed mesh. Keep the reference images separate from generated outputs. Scoring on held-out cameras belongs to [Step 08F](../../AI_HANDOFF.md#step-08f-checks).

[Camera results](results/cameras.json) · [Checks](check_kai.py) · [Unit tests](../../test_ortho.py) · [Builds](results/suite.json) · [OpenMP](results/openmp.json) · [Serial](results/fallback.json) · [Plan](../../docs/ROADMAP.md#after-step-08e) · [Spec](../../docs/SPECIFICATION.md#step-08e-orthographic-cameras)
