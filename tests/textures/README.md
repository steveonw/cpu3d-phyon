# Step 08C · Shaded PNG textures

[Python projections](../../textures.py) · [Native sampling](../../render_cpu.c) · [16 offline tests](../../test_textures.py) · [Per-view evidence](results/views.json) · [Builds](results/suite.json)

![Phone display, Neon and the painted Pilot robot](../../docs/textures.png)

## Try it

Run at the renderer root with NumPy and Pillow. For native shading, first run `python build_native.py` or install the package with `python -m pip install .`. Package 0.8.2 includes the three charts and the [Pilot scene](../../examples/painted.json).

```sh
python cpu3d.py phone.json --width 960 --height 540 --supersample -o phone-screen.png
python cpu3d.py neon.json --width 960 --height 540 --supersample -o neon-street.png
python cpu3d.py examples/painted.json --width 720 --height 720 --supersample -o pilot.png
```

An installed Python program can load the same example from outside the checkout.

```python
import json
from pathlib import Path
import cpu3d

root = Path(cpu3d.__file__).parent / "examples"
doc = json.loads((root / "painted.json").read_bytes())
view = cpu3d.StaticView(doc, 720, 720, texture_root=root)
image, visibility = view.frame_with_ids()
image.save("pilot.png")
```

The CLI resolves images relative to the scene file. In Python, `StaticView`, `AnimatedView`, `render` and `ShadowCache.render` accept `texture_root`. It defaults to the renderer directory. Players load each referenced PNG once when constructed. Recreate a view after editing a file. A hidden object needs no image. Paths must stay inside the root. Images must be PNG files of at most 16,777,216 pixels. The renderer reads RGB even for transparent pixels.

## Choose a projection

Set fields on the object's material. White preserves the PNG colors before lighting. Scalar repeat applies to both axes and a pair selects each independently. Values range from 0.01 to 1000. Null or omitted values select planar mapping and a single tile.

```json
{
  "color": "#ffffff",
  "texture": "textures/dial.png",
  "mapping": "sphere",
  "repeat": [2, 1]
}
```

| Projection | Local coordinates and filtering | Pilot example |
|---|---|---|
| Planar | Project along the thinnest extent. Prefer Z, then Y, then X on a tie. On a Z face right is +X and up is +Y. On Y, up is −Z. On X, right is −Z. Clamp a single tile. | Face |
| Box | Divide by the largest extent, project from three directions and blend by the fourth power of the local normal components. Skip weights at or below 1% of the total while retaining the full denominator. | Both boots |
| Cylinder | Center the longitude on the bounds around local Y. Use the vertical extent for V. The front at +Z is the image center. | Chest |
| Sphere | Use the same longitude and the polar angle from +Y. Compute both from the interpolated local point so a triangle can cross the seam. | Both shoulders |

Object scale, spin, pivots and orbit leave the local paint coordinates attached to the mesh. Box projection transforms the normal back with the transpose of the model matrix. Clip local coordinates alongside other attributes and divide by the interpolated inverse depth. Sample four neighboring sRGB texels around pixel centers. Repeated planar mapping and all other modes wrap both axes, including across image boundaries. To avoid a visible seam on the asset, design matching opposite edges. Fractional repeats need extra care around a cylinder or sphere.

The shader multiplies the linear base color by the linearized sample before lighting. Existing interpolated vertex colors take precedence over a uniform tint. Fast preview still uses the original mean PNG color and pattern priority. General procedural relief, authored UV arrays, data URLs, alpha blending, mipmaps and the complete JavaScript lighting model are outside this step. Supersampling helps with fine detail.

## Results

Each view uses the same 480 × 270 camera on both sides. The pinned JavaScript renderer supplies its high-quality surface colors before lighting. Python converts its linear albedo back to sRGB, removes inverse-gamma roundoff at integer boundaries and truncates to eight bits. Every differing channel was one level apart. All 1,555,200 inverse-depth values matched. The two Python backends produced identical final RGB on these views with shadows disabled. The test also checks fast and shaded source faces and proves that removing the PNGs changes only textured pixels.

| Scene | Views | Textured pixels | Pixels with a one-level difference |
|---|---:|---:|---:|
| Phone | 3 | 63,079 | 5,267 |
| Neon | 3 | 220,078 | 15,377 |
| Pilot | 5 | 127,924 | 10,500 |
| Near-plane triangle | 1 | 63,136 | 6,057 |
| **Total per worker setting** | **12** | **474,217** | **37,201** |

The one- and eight-worker [reports](results/views.json) matched byte for byte. The near plane splits one face into two triangles. The original face remains the owner. Offline tests cover the poles, seam, unequal scales, tilted surfaces, RGB vertex tints, shadows, hidden images, repeat validation, backward seek and shared images. The [fixture builder](painted.py) recreates the calibrated charts and a 33-part robot with 26,428 triangles.

**Declared image changes.** The [Phone](../phone/results/phone.json) and [Neon](../profiles/results/neon.json) reports now include textured shaded checkpoints. The [previous revision](https://github.com/steveonw/cpu3d-phyon/tree/dba82e202a00ead2c2b4fd604a4adc87351966bd/tests) keeps the old hashes. The 162 Phone and 169 Neon fast views retained their original RGB, depth and picking checks, including the known [Neon differences](../profiles/results/differences.json).

**Other checks.** The installed [OpenMP](results/openmp.json) and [serial fallback](results/fallback.json) builds pass outside the checkout without Node on PATH. The [kit](../kit/results/views.json) preserves all 290 views. See also [Kai](results/kai), [gallery](../gallery/README.md), [camera framing](../framing/README.md), [shadows](../stability/README.md), [Seagrass](../seagrass/README.md) and [underwater lighting](../atmosphere/README.md).

## Reproduce the live comparison

The [reference reader](reference.mjs) imports an unmodified upstream checkout. Only these live comparisons need Node. The optional 16-second movie generator uses FFmpeg with libx264 and DejaVu Sans. It renders each pair using the same camera and lights, first with the PNG fields removed and then with them enabled.

```sh
python build_native.py
python -m unittest -v test_textures
git clone https://github.com/alparn/cpu3d ../upstream
git -C ../upstream checkout --detach 122de8a48c802065fd8a606f075f2939429d155e
export OPENBLAS_NUM_THREADS=1 OMP_DYNAMIC=FALSE OMP_WAIT_POLICY=PASSIVE
for n in 1 8
do
    export OMP_NUM_THREADS=$n
    python tests/textures/check_textures.py ../upstream --workers "$n" --output "textures-$n.json"
    cmp "textures-$n.json" tests/textures/results/views.json
    python tests/phone/check_phone.py ../upstream --workers "$n"
    python tests/profiles/check_profiles.py ../upstream --workers "$n" --scene neon
done
python tests/textures/animate.py --poster textures.png --movie cpu3d-08c.mp4
```

[Plan](../../docs/ROADMAP.md#after-step-08d) · [Specification](../../docs/SPECIFICATION.md#step-08c-shaded-textures) · [Export textures with a dataset](../dataset/README.md)
