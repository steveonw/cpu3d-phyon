# Step 03 · Object identity and visibility

[Plan](ROADMAP.md#first-work-queue) · [Spec](SPECIFICATION.md#identity-depth-and-visibility) · [Handoff](../AI_HANDOFF.md) · [Live checker](../tests/check_identity.py) · [Saved results](../tests/identity-03.json)

## Pick a piece and follow it through an edit

Run this example from the repository root after building the native library. Both views can use the same prepared scene.

```python
import json
from pathlib import Path
import cpu3d
from preview import Preview

scene = cpu3d.prepare(json.loads(Path("chess.json").read_text()))
fast = Preview(scene)
shaded = cpu3d.StaticView(scene)
pixels, visible = fast.frame_with_ids()
image, shaded_ids = shaded.frame_with_ids()
piece = visible.at(384, 256)
print(piece, visible.report().get(piece))

edit = scene.edit_copy()
edit["objects"][0]["visible"] = False
updated = cpu3d.prepare(edit, previous=scene)
_, current = Preview(updated).frame_with_ids()
removed_from_view = scene.instances[0].object_id
print(current.report()[removed_from_view])
print(updated.instances[0].previous_bounds)
```

Use `frame()` whenever the image alone is enough. Preview RGB and `depth` belong to the renderer and are overwritten on the next draw. Copy them to keep them. The shaded image and both visibility maps survive later draws. Keep a separate view for each concurrent caller.

| Question | API and meaning |
|---|---|
| Which piece won a pixel? | `visible.at(x, y)` returns the scene ID or `None`. The origin is the upper left. Out-of-bounds coordinates raise `IndexError`. |
| Which triangle? | `visible.faces[y, x]` is the submitted face index, with −1 for background. For a hit, `scene.source(face)` returns the scene ID and zero-based face within its local mesh. |
| How much of each object is visible? | `visible.report()` gives a dictionary keyed by ID. Each entry has the scene's `visible` flag, a `pixels` count and a `bbox` in (left, top, right, bottom) order, excluding the right and bottom limits. Hidden, occluded and off-screen objects have zero pixels and `None` for the box. The flag distinguishes a hidden object from one with no hits. |
| How do I export JSON? | Use `json.dumps(visible.report_rows())`. Each row has a typed `id` field so `1` and `"1"` stay distinct. |
| How do I compare masks? | `visible.object_ids()` expands to an H × W object array on demand. For a single pick, `at` avoids allocating this array. Each captured int32 face map occupies 1.5 MiB at 768 × 512. |

**Step 05A compatibility.** The [extrusion order](../tests/castle/README.md#what-changed) now matches JavaScript. Regenerate saved local face numbers for extruded objects, including the Chess knights. Scene IDs are unchanged. The [close Chess check](../tests/clipping/check_chess.py) also translates today’s ranks back to Step 04 and tests each old winner hash.

## What stays stable

- Give each object a unique nonempty string or integer ID. Zero is valid. Missing or null IDs get an unused `obj_N` on a private copy. Begin edits with `edit_copy()` to preserve generated IDs. A new anonymous input has no reliable identity to match. Pass `previous=` to retain history. Deletions appear once in `removed` with the last bounds and retire the ID for the rest of that chain. Use visibility for temporary removal.
- A geometry ID hashes the sorted JSON shape recipe. A material ID hashes the material recipe. Equal recipes share resources. Different spellings of equivalent defaults can produce different keys. Local meshes are read-only and can be reused across successive snapshots. Hidden instances retain their IDs and transforms with empty vertex and face ranges and no current bounds.
- An instance stores position, rotation, scale, half-open ranges, world-space minimum and maximum coordinates, previous bounds and a revision starting at one. `changes` distinguishes `added`, `transform`, `geometry`, `visibility`, `material` and `emission`. The revision increments once per changed snapshot. Scene changes track the ID sequence, camera and environment. Local and packed geometry buffers are marked read-only. The document and material properties return defensive copies. Use `edit_copy()` for edits. Recreate both views after editing. The static transform includes the initial phase of local swing. Playback and incremental redraw remain open.
- `build()` still unpacks to five arrays. The fourth indexes the packed materials in the fifth. Hiding the first Chess object shifts all 108 other material slots. The scene IDs stay fixed. The packed face index records submission order for this build. The original object ID is resolved only after depth selection. Never sort submissions by object or resource ID.

## Why check the winner as well as depth?

At yaw 30° the red box won 76 pixels and green won 210. Reversing their order exchanged those counts. A [negative control](../test_depth.py) substituted reverse-numbered IDs for draw ranks in 59,049 five-draw sequences. Stored depths still matched, while **21,594 owners were wrong**. Keeping the ranks produced zero errors even with shuffled candidates inside one batch.

The [JavaScript helper](../tests/identity.mjs) disables the ground and shadows for two emissive boxes. It derives foreground owners from the dominant color and background from zero depth. The [Python checker](../tests/check_identity.py) checks every pixel against both JS owner masks and checks depth against JS fast. It also verifies the displayed color winner independently of the reported ID. It checks ten coincident-box views, 24 pitch cases, an empty scene and an all-hidden scene.

For Chess, JavaScript supplies fast RGB and inverse depth. The two Python views compare actual face indices at all 14,155,776 positions. The depth checker separately compares native and NumPy camera passes. All 109 Chess objects had visible pixels at every view. This does not establish general JavaScript high-mode RGB parity.

Both Python views now clamp pitch to ±89° and truncate the sky gradient like JavaScript. Against [Step 02](https://github.com/steveonw/cpu3d-phyon/tree/16b745eebc93b6066a2a15cc8fc8daf006a4550f), the 36 shaded Chess frames changed at 4,146,912 background pixels by at most one channel level. No foreground pixel or winning triangle changed. Empty draws return the sky, zero inverse depth and no winner. Empty shadow buffers use negative infinity. NumPy treats a shadow lookup outside the filter region as lit.

## Reproduce the checks

Use a separate [reference checkout](https://github.com/alparn/cpu3d/tree/122de8a48c802065fd8a606f075f2939429d155e) at `../cpu3d-reference`. On Linux with GCC, Python and Node, run from the Python repository root. The generated buffers stay in a temporary directory. Restart Python after rebuilding.

```sh
set -eu
export OPENBLAS_NUM_THREADS=1 OMP_DYNAMIC=FALSE
out=$(mktemp -d)
ref=../cpu3d-reference
node reference.mjs "$ref" "$out/buffers"
python build_native.py --serial
python -m unittest -q
OMP_NUM_THREADS=1 python tests/check_identity.py "$ref" "$out/buffers" --workers 1 > "$out/serial.json"
python build_native.py
for n in 1 8
do
  export OMP_NUM_THREADS=$n
  python -m unittest -q
  python tests/round2/depth.py . "$ref" > "$out/depth-$n.json"
  python tests/check_identity.py "$ref" "$out/buffers" --workers "$n" > "$out/omp-$n.json"
done
diff -u "$out/serial.json" "$out/omp-1.json"
python tests/check_depth.py "$out" > "$out/depth-02.json"
diff -u tests/depth-02.json "$out/depth-02.json"
python tests/round2/compare.py . "$out/buffers" > "$out/orbit-01.json"
diff -u tests/orbit-01.json "$out/orbit-01.json"
python orbit.py --reference "$out/buffers"
echo "$out"
```

The live checker fails if the requested native worker limit is unavailable. The [saved summary](../tests/identity-03.json) combines the identical box and Chess results for the three configurations. In a fresh checkout without a native build, 30 tests passed and five native tests were skipped. All 35 passed in each native configuration. The historical review verifiers test their own saved evidence.

## Timing and limits

[Raw timings](../tests/timing-03.json) cover two series on one Linux AMD EPYC 9V74 host. Build Step 02 in a separate checkout, then run `python tests/time_identity.py ../path-to-step-02` twice. Each series rotates the order of three modes across three runs. Each run times 108 frames after one warmup orbit. Pairs below are the median of run medians and the slowest p95 in milliseconds. Capture includes the face map. It excludes `report()` and `object_ids()`.

| Mode and worker limit | Step 02 | Step 03 | Step 03 with IDs |
|---|---:|---:|---:|
| Preview 1, series 1 | 3.456 / 5.583 | 3.322 / 5.530 | 3.580 / 4.682 |
| Preview 1, series 2 | 3.460 / 4.893 | 3.517 / 8.303 | 3.652 / 7.508 |
| Preview 8, series 1 | 1.164 / 1.333 | 1.212 / 4.160 | 1.269 / 1.510 |
| Preview 8, series 2 | 1.176 / 1.622 | 1.204 / 1.404 | 1.301 / 2.107 |
| Cached shading 8, series 1 | 11.180 / 15.258 | 10.830 / 17.601 | 10.598 / 13.786 |
| Cached shading 8, series 2 | 10.997 / 19.064 | 10.802 / 15.731 | 10.574 / 13.628 |

The worst ordinary p95 exceeded the proposed 6 ms, 3 ms and 16.7 ms budgets respectively. The misses varied by series. Profile on the target host before claiming a speed change. The separate [last-face experiment](../tests/last_face/README.md) remains outside the production renderer.

**Step 04 completed.** [Camera clipping](CLIPPING.md) preserves each original face and scene ID, assigns each piece its own draw rank and interpolates attributes before division.
