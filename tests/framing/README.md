# Step 08A · Frame and verify a subject

Use the [orrery](../stability/README.md#visibility) to see why the nearest blocker can hide another transit.

[Python helper](../../framing.py) · [19 regression tests](../../test_framing.py) · [180 shots](results/shots.json) · [Build results](results/suite.json) · [Tracking still](../../docs/framing-fair.png) · [Movie generator](animate.py) · [Next step](../../AI_HANDOFF.md#step-08b-checks)

At 15.75 seconds the red cabin is in frame, but a support hides most of its roof. The first view shows 68.5% of the body and 9.9% of the roof. The second direction shows 100% and 98.7%. Both shots use the same pose and compare each part to its own silhouette at that angle.

![Two views of the same cabin with the counts before and after search](../../docs/framing-search.png)

## Try it

Run from the project root. The Python interface works without compiling. Native preview is recommended for gallery scenes.

```python
import json
from pathlib import Path
import cpu3d
from framing import Framer

scene = cpu3d.prepare(json.loads(Path("fair.json").read_bytes()))
f = Framer(scene, 640, 520)
seed = dict(yaw=170, pitch=3, distance=28, target=[-14, 11.5, -4])
parts = ["obj_29", "obj_30"]
shot = f.frame(parts, time=15.75, margin=99, camera=seed)
print(shot["attempts"], shot["margin"], shot["subjects"])
if shot["ok"]:
    image, owners = cpu3d.AnimatedView(scene, 640, 520).frame_with_ids(shot["time"], shot["camera"])
    image.save("gondola.png")
    print(owners.report()["obj_30"])
```

- Use `cpu3d.frame_subject(scene, "obj_29", time=6, width=480, height=270, margin=27)` for a single request. Use one `Framer` for repeated requests at a fixed size. Create a new one after scene edits. A player belongs to one caller at a time.
- Pass one string or integer ID, a nonempty list or tuple of IDs, or a unique case-sensitive `name`. Integer `1` and string `"1"` are distinct. Duplicate IDs count once. `f.frame(name="Gondola")` returns all 16 matches and asks the caller to choose. An ID selects a whole object, including every copy in one scatter recipe.
- Use `f.inspect(None, parts, time=6)` to check the authored camera path. Pass a camera instead of `None` to check an exact view, including its clipping planes. In `frame`, the optional camera supplies orientation and vertical field of view. Without it, the sampled path supplies both. Time is absolute seconds. Omit it to reuse the original snapshot time.
- Use `search=False` to keep the preferred direction while tracking. This still changes distance and target. Search can jump between angles on consecutive frames. No smoothing or collision-free camera path is implied.

## Reading a report

The helper samples the pose, unions the world bounds and fits their eight corners against the available horizontal and vertical spans. It sets a new near and far range. It checks the first direction, then up to nine horizontal and four vertical alternatives. It returns the first passing shot. When all fail it favors the fewest failed subjects, then the highest worst visible fraction, then the most total pixels. A failed search cannot prove that no other angle exists.

| Field | Meaning |
|---|---|
| `ok`, `reason`, `attempts` | Every selected part must pass. On failure read the first failing reason and the per-part rows. The camera is null for selection failures. Otherwise it describes the best shot tested. |
| `pixels`, `bbox`, `margin` | Count pixels won after the depth test. Bounds are [left, top, right, bottom] with exclusive right and bottom. Margin is the minimum distance to the four edges. Empty results have null bounds and margin. Group totals use the union of visible pixels. |
| `subjects` | For each ID, render the same posed triangles at the same resolution alone, retaining face sidedness. Divide won pixels by `isolated_pixels` for `visible_fraction`. Other selected parts can block this one. Each entry in `blockers` counts lost pixels by winning ID. A null ID indicates the shared ground/background label. |
| Thresholds | Width and height are integers from 1 to 8192. Integer `margin` defaults to 0 and must leave at least one pixel in each dimension. Require `min_pixels` from 1 to the raster area and `min_visible` from 0 to 1, defaulting to 1 pixel and 0.5 per part. Zero pixels always fails. Invalid options raise `ValueError`. |
| Reasons | Selection can fail with `missing`, `ambiguous`, `hidden` or `empty`. A common excluding plane yields `outside`. An empty isolated raster otherwise gives `no_coverage`. A lost silhouette gives `occluded`. For visible targets check `clipped`, `margin`, `too_small`, then `obstructed`. The `planes` list uses the real viewport, even inside the rasterizer's wider safety guard. |

Geometric coverage does not measure visual contrast. In [Seagrass at six seconds](../../docs/framing-kelp.png), water and shadows make the kelp faint. Turning high atmosphere on leaves the face map unchanged.

## Results at each worker setting

The [checker](check_framing.py) asks native preview for a shot, then renders it again with the shaded player. It counts the ID mask directly, rebuilds separate one-object scenes without ground and verifies every count, blocker and group bound. Seagrass uses high atmosphere. Each size uses 0, 6, 12, 18, then 6 seconds. Every backward seek repeated its full report. One and eight workers produced byte-identical JSON. Each run includes 144 distinct requests and 36 repeats.

| Target | Size | Checks | Requested margin | Smallest margin | Fewest group pixels | Lowest part visibility |
|---|---|---:|---:|---:|---:|---:|
| 16 individual bodies | 480 × 270 | 80 | 27 | 51 | 10,332 | 58.2% |
| 16 individual bodies | 960 × 540 | 80 | 54 | 101 | 41,324 | 58.3% |
| Opposite cabins | 480 × 270 | 5 | 27 | 29 | 365 | 55.8% |
| Opposite cabins | 960 × 540 | 5 | 54 | 57 | 1,463 | 55.2% |
| Moving kelp | 480 × 270 | 5 | 27 | 46 | 910 | 82.8% |
| Moving kelp | 960 × 540 | 5 | 54 | 93 | 3,614 | 83.7% |

Both Kai meshes kept their [34 camera views](../camera/README.md) and [36 orbit checks](results/kai/). The [gallery audit](../gallery/README.md), [318 Fair views](../fair/README.md), [168 Seagrass views and 14 shadow maps](../seagrass/README.md) and [22 atmosphere captures](../atmosphere/README.md) passed. Camera selection is a Python feature. JavaScript remains the rendering reference for the earlier checks.

## Reproduce

```sh
python -m pip install -r requirements.txt
python build_native.py
export OPENBLAS_NUM_THREADS=1 OMP_DYNAMIC=FALSE OMP_NUM_THREADS=8
python -m unittest test_framing
python framing.py fair.json --id obj_29 --id obj_61 --time 6 --width 480 --height 270 --margin 27
python framing.py seagrass.json --name Kelp --time 6 --width 960 --height 540 --margin 54
for n in 1 8; do
  OMP_NUM_THREADS=$n python tests/framing/check_framing.py --workers "$n" --output "shots-$n.json"
  cmp "shots-$n.json" tests/framing/results/shots.json
done
python check_suite.py --workers 8
python tests/framing/animate.py cpu3d-08a.mp4 --stills stills
```

The CLI prints JSON. Repeat `--id` for string IDs, use `--integer-id` for numeric IDs or pass `--name` alone. Add `--inspect` to assess the existing shot. Exit status 0 means pass, 1 means no passing shot and 2 means invalid arguments.

The movie needs FFmpeg, DejaVu Sans and DejaVu Sans Mono. A fixed overview marks the selected body and roof on the left. The right side follows them for 24 seconds at 24 fps. With direction changes disabled, the 50% threshold catches 17 obstructed frames out of 576. A four-second replay compares the original and recovered angles. The left marker comes from visible bounds. No scene objects are moved to clear the view.
