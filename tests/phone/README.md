# Step 07C · Phone

[Watch the 24-second turntable](../../docs/phone.mp4) · [Scene](../../phone.json) · [Screen PNG](../../examples/textures/screen.png) · [Per-view evidence](results/phone.json) · [Build matrix](results/suite.json) · [Unit tests](../../test_phone.py)

| Fast preview | Movie with planar screen sampling |
|---|---|
| ![Phone fast preview](../../docs/phone.png) | ![Phone with screen artwork](../../docs/phone-screen.png) |
| ![Fast close-up](../../docs/phone-edge.png) | ![Mapped close-up](../../docs/phone-screen-edge.png) |

## Geometry and visibility

The unchanged scene builds **65 objects, 15,606 vertices and 25,188 triangles** from 19 geometry recipes and 17 materials. All 64 moving objects rotate about Y at 15 degrees per second. The circular floor stays fixed. The opening view sees 42 objects. The front control sees all 65.

| Object | ID | Zero-based source faces, inclusive | Wall triangles | Triangles per cap | Opening pixels |
|---|---|---|---:|---:|---:|
| Display | obj_26 | 8544–8715 | 88 | 42 | 42,365 |
| Camera island | obj_27 | 8716–8883 | 88 | 40 | 554 |

Both parts have 44 outline points and 264 vertices. The [rounded rectangle code](../../cpu3d.py) shares its four arcs with rounded boxes. The display uses smooth corners. On the island the radius equals half the height, so two pairs of endpoints meet. Preserve the four zero-area wall triangles and their original face numbers. Skip collapsed cap triangles during ear clipping. Dropping the walls would renumber the lens assembly. Use the original sequence of wall, front and back faces.

[Ten additional profiles](check_phone.py) compare positions, normals and ordered indices at the segment limits and with clamped, circular and very small shapes. The Phone display and island match all three arrays exactly. Three lens barrels allow 1e-15 absolute error only at the Z coordinates of two cylinder cap centers each. World positions and bounds allow 1e-12 and transformed normals allow 1e-10. The fast pixel comparisons require exact equality.

## What the screen checks measure

The [live checker](check_phone.py) verifies the pinned JS sources, original scene, upstream PNG decoder and both copies of the image. It loads the texture **before** either renderer starts. Python uses Pillow and JavaScript uses its own server decoder.

| Comparison | Evidence at each worker limit |
|---|---|
| Fast mode at 960 × 540 | 36 orbit views, four detail cameras and 122 animation samples. All 83,980,800 pixels matched in RGB, float32 inverse depth and original face ID. |
| Texture on and off | Fast mode uses the mean sRGB of the loaded PNG. The quantized material tint is `#606895`. Removing the image changed all 42,365 visible display pixels, with no change to any other pixel, depth or picking. |
| Object removal | Hide each part at the opening and in the island close-up. Only the hidden part's winning pixels change ownership. |
| Planar screen experiment | Eight views and 698,011 display samples compared with the JS high-mode color buffer before lighting. 59,657 pixels differed by one level in at least one channel. Maximum absolute channel error was 1/255. Everything outside the display stayed identical to fast preview. |
| Shaded playback | Retained meshes matched fresh builds at 122 times. Six shaded checkpoints matched fresh Python shading, including face IDs. |

[Fast preview](../../preview.py) resolves visible relative PNG paths from the scene directory on the command line or the project directory by default in Python. Pass `texture_root` to Preview for another asset directory. Each player reads a texture once. Absolute paths, traversal, links outside the root, unsupported formats and images above 16,777,216 pixels are rejected. An absent texture field uses the material color. A referenced file must exist.

The [movie experiment](screen.py) follows the visible source triangles of the fully emissive white display. It interpolates local UV coordinates with perspective correction and clamps bilinear samples at image borders. The camera island occludes the screen and the artwork disappears behind the phone. The test compares this surface with the original JS texture samples before illumination. As of [Step 08C](../textures/README.md) regular Python shading samples the PNG with four projections and repeat. The saved shaded hashes now include the screen. Full JS lighting and procedural patterns remain open.

## Reproduce

Run from the project root with Python, GCC and OpenMP. Live comparisons additionally require Node.js and about 1 GiB of temporary disk. The movie uses FFmpeg with libx264.

```sh
python -m pip install -r requirements.txt
python build_native.py
export OPENBLAS_NUM_THREADS=1 OMP_DYNAMIC=FALSE OMP_WAIT_POLICY=PASSIVE
work=$(mktemp -d)
git clone https://github.com/alparn/cpu3d.git "$work/js"
git -C "$work/js" checkout --detach 122de8a48c802065fd8a606f075f2939429d155e
for n in 1 8
do
    export OMP_NUM_THREADS=$n
    python check_suite.py --workers "$n"
    python tests/phone/check_phone.py "$work/js" --workers "$n"
    python tests/city/check_city.py "$work/js" --workers "$n"
    python tests/station/check_station.py "$work/js" --workers "$n"
done
```

Use `--output` with a new directory on the Phone checker to inspect a fresh JSON report and four PNGs. The [report](results/phone.json) records timestamps, camera values, pixel counts in scene order and SHA-256 digests. The gallery now builds 1,906 of 2,126 top-level recipes, including all of Phone, five additional Watch objects and four Desk objects.

```sh
python preview.py phone.json --width 960 --height 540 -o preview-phone.png
python tests/phone/animate.py phone-turntable.mp4
python tests/phone/animate.py --fast phone-fast.mp4
```

Both movie commands render 720 frames at 1920 × 1080 and downsample to 960 × 540 at 30 fps. The 24-second endpoint repeats the first pose and is omitted from the movie. The live check includes that endpoint and seeks backward to six seconds. Use raw frames for comparisons. Movie playback does not measure render speed.

For earlier scene checks see [City](../city/README.md), [Station](../station/README.md), [Chess and Castle](../motion/README.md), [shadows](../castle/README.md), [clipping](../clipping/README.md), [Astra](../astra/README.md) and [Kai](../kai/README.md). The [fresh Kai evidence](results/kai/) reproduces both prior RGB and depth digests. The separate 108-view Castle comparison retains four one-step depth differences with exact RGB and face IDs.
