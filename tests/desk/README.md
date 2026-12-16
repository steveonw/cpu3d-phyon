# Step 07D · Desk

[Original scene](../../desk.json) · [Live comparison](check_desk.py) · [Per-view results](results/desk.json) · [Unit tests](../../test_desk.py) · [Build matrix](results/suite.json) · [Movie script](animate.py)

| Fast preview at the opening | Shaded Python frame at 3 seconds |
|---|---|
| ![Opening view of the camera, notebook and coffee](../../docs/desk.png) | ![Shaded frame with cast shadows](../../docs/desk-shaded.png) |
| ![Left strap](../../docs/desk-strap.png) | ![Shutter dial and index](../../docs/desk-dial.png) |

## Results

At **960 × 540**, one and eight workers each matched upstream JavaScript fast RGB, float32 inverse depth and winning source face IDs at **86,054,400 pixel positions**. The 166 comparisons include 36 orbit angles, four details, 122 samples of the original camera and motion, and four extra checks across the first tick and a backward seek.

The original file loads unchanged. Its 49 objects use 47 distinct recipes and 35 materials, with 18,325 vertices and 28,308 triangles. The 47 objects visible across the standard views include both straps. The front glass hides the inner element and inner ring. Rendering them separately matched JavaScript color and depth at 36,237 and 11,372 foreground pixels, respectively.

| Source object | Vertices | Triangles | Zero-based face IDs | Opening pixels |
|---|---:|---:|---|---:|
| Shutter dial · obj_20 | 258 | 256 | 15,684–15,939 | 354 |
| Dial index · obj_21 | 24 | 12 | 15,940–15,951 | 5 |
| Strap · obj_30 | 226 | 336 | 20,032–20,367 | 1,365 |
| Strap · obj_31 | 226 | 336 | 20,368–20,703 | 2,280 |

## How to check a change

- **Sweeps.** Preserve all six path points and the 28-point rounded rectangle. Project the previous normal into each new tangent plane. Transport both axes, duplicate the two end rims, add the cap centers and orient the capped solid by signed volume. Per strap, 280 wall triangles precede 56 cap triangles. Ordered indices, local vertices and smooth normals match exactly on both. Only five scalar coordinates at unrelated cylinder cap centers need 1e-15 absolute tolerance.
- **Spin.** Sample absolute seconds from the authored pose. The shutter dial turns locally at 22.5° per second in two-second steps. Its red index uses the world pivot [0.4, 0.85, 0.02]. At the fixed close-up, 14 samples show all eight orientations. Check 1.999, 2 and 2.001 seconds, the return at 16 and a seek back to 2 and 0. A moving camera alone could conceal a stationary dial.
- **Materials.** Upstream fast mode uses the mean of the first two sRGB colors before lookup. A third color is validated and retained. Disabling all 30 Desk patterns changed 277,662 opening pixels, all owned by patterned surfaces. Depth and face IDs stayed fixed. The [fixed-camera controls](controls.mjs) also compare the unpatterned image against JavaScript.
- **Playback.** Retained meshes match fresh Python builds at all 126 timed samples. Six native shaded checkpoints also match fresh Python shading. The shaded path and movie use the same single tint for patterned surfaces. Procedural grain, relief and full JavaScript high-quality lighting remain open.

The [gallery audit](../gallery/README.md) covers all 72 open sweeps, 72 pattern tints and 716 supported animation tracks. Of 175 objects using spin, four also use unsupported flow. World-pivot swing, flow, wind, tubes and closed sweeps still report errors.

## Reproduce

From the project root, use Python, GCC with OpenMP, Node for the reference and FFmpeg for the optional movie. The movie samples the original 16-second camera spline at 30 fps and filters 1920 × 1080 frames down to 960 × 540. The repository includes stills and the generator so a clone does not need a new copy of the video.

```sh
python -m pip install -r requirements.txt
python build_native.py
export OMP_NUM_THREADS=8 OPENBLAS_NUM_THREADS=1 OMP_DYNAMIC=FALSE
python -m unittest test_desk test_gallery
python tests/gallery/audit.py
python preview.py desk.json --width 960 --height 540 -o opening.png
python cpu3d.py desk.json --camera-path --time 3 --width 960 --height 540 --supersample --backend native -o shaded.png
python tests/desk/animate.py desk.mp4
python tests/desk/animate.py desk-fast.mp4 --fast
```

```sh
work=$(mktemp -d)
git clone https://github.com/alparn/cpu3d.git "$work/js"
git -C "$work/js" checkout --detach 122de8a48c802065fd8a606f075f2939429d155e
python tests/gallery/audit.py --upstream "$work/js"
for n in 1 8; do
  OMP_NUM_THREADS=$n python tests/desk/check_desk.py "$work/js" --workers "$n"
done
```

To inspect fresh evidence, add `--output` followed by a new directory to the Desk command. [Kai results](results/kai/) preserve both colored mesh benchmarks and the earlier reference digests.
