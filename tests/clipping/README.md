# Reproduce Step 04 camera clipping

[Results](../../docs/CLIPPING.md) · [Unit tests](../../test_clipping.py) · [Source](../../clipping.py) · [Synthetic references](verified.json) · [Close Chess references](close-chess.json)

Use the repository root. The recorded runs used Linux x86-64, an AMD EPYC 9V74, Python 3.12.16, NumPy 2.3.5, Pillow 13.0.0, GCC 14.2 and Node 24.24.0. Native preview now requires `preview_v6` and `preview_projected_v5`. Rebuild, then restart Python. See the [Step 04B comparison](../selective/README.md) for current clipping timings.

**Step 05A compatibility.** The four knight heads are extrusions. Their corrected triangle order changes only the face hashes in [the current trace](close-chess.json). [The live check](check_chess.py) compares Python backends in the new order and converts the winning ranks back to [Step 04 numbering](close-chess-04.json) for a second check. All ten earlier face hashes still match after the conversion. Preview RGB, shaded RGB and depth hashes stayed unchanged.

## Without JavaScript

```sh
python -m pip install -r requirements.txt
python build_native.py
export OPENBLAS_NUM_THREADS=1 OMP_DYNAMIC=FALSE OMP_NUM_THREADS=8
python -m unittest -v test_clipping
python -m unittest -q
```

The saved hashes let the test suite check the 17 cases without Node. With no native library the NumPy tests still run. For serial C, build with `python build_native.py --serial`. Rebuild the default library before the two-worker-limit checks.

The suite independently constructs triangles with 0, 1, 2 and 3 vertices outside each depth plane. It checks both windings, points on a boundary, the eye plane, three-piece cuts across both planes, a wide guard crossing, empty outputs and a fan spanning emitted ranks 1023 and 1024. Two different diagonals of a cut rectangle must cover each expected pixel exactly once. A hand-cut triangle checks interpolated normals, material slots and shading with and without shadows. The light uses the original mesh.

## Fresh comparison with JavaScript

Use a checkout of [the reference revision](https://github.com/alparn/cpu3d/tree/122de8a48c802065fd8a606f075f2939429d155e). The commands below use a temporary folder for both source and generated buffers. The scripts check the upstream scene and rasterizer hashes.

```sh
set -eu
out=$(mktemp -d)
ref="$out/cpu3d"
git clone https://github.com/alparn/cpu3d.git "$ref"
git -C "$ref" checkout --detach 122de8a48c802065fd8a606f075f2939429d155e
export OPENBLAS_NUM_THREADS=1 OMP_DYNAMIC=FALSE
node reference.mjs "$ref" "$out/buffers"
for n in 1 8
do
    export OMP_NUM_THREADS=$n
    python tests/clipping/check_clipping.py "$ref" --workers "$n" --strip "$out/boxes-$n.png" > "$out/boxes-$n.json"
    python tests/clipping/check_chess.py "$ref" --workers "$n" --strip "$out/chess-$n.png" > "$out/chess-$n.json"
    cmp "$out/boxes-$n.json" tests/clipping/verified.json
    cmp "$out/chess-$n.json" tests/clipping/close-chess.json
    python tests/check_identity.py "$ref" "$out/buffers" --workers "$n" > "$out/identity-$n.json"
done
echo "$out"
```

- [clip_cases.py](clip_cases.py) defines 17 box views and the ten-camera Chess path. The same near box moves through the camera plane by changing the target, then returns to a previous view. The other cases include flat shading, the default and distance-scaled far plane, simultaneous near and far objects, a side guard crossing, and complete rejection.
- [reference.mjs](reference.mjs) renders boxes directly through the upstream scene builder. A second render assigns primary colors to object slots to obtain an independent ID mask. [check_clipping.py](check_clipping.py) compares every pixel before writing SHA-256 hashes. The camera depth comparison uses exact float32 values. Slot −1 means sky. Original face indices are compared between Python paths.
- [chess.mjs](chess.mjs) uses a fresh upstream Chess document. [check_chess.py](check_chess.py) compares fast RGB, depth and Python source faces for ten close cameras. The shaded RGB hash records the native result with cached shadows. The separate [identity check](../check_identity.py) covers all 36 ordinary views and the overlap and sky controls. No JavaScript high-mode color equivalence is assumed.

## Timing

```sh
export OPENBLAS_NUM_THREADS=1 OMP_DYNAMIC=FALSE
for n in 1 8
do
    OMP_NUM_THREADS=$n python tests/clipping/time_close.py --workers "$n"
done
```

[time_close.py](time_close.py) measures prepared `frame` calls at 256 × 160 using the exact ten-camera sequence. Each of three trials warms up for one lap and measures five more, checking every RGB hash after the timer. Report the median of trial medians and the worst nearest-rank p95 (48th of 50). The [one-worker](close-1.json) and [eight-worker](close-8.json) records include nanoseconds per frame. The worker limit is checked through OpenMP. Thread participation was not measured.

For the [ordinary orbit timings](../timing-04.json), build a separate checkout of [Step 03B](https://github.com/steveonw/cpu3d-phyon/tree/d8790cbc09374f45faccbad03a0beeb889ca1116) with the same compiler. Pass its root to `python tests/time_identity.py /path/to/built-step03b`. The harness rotates the old, new and new-with-IDs draws over three trials per worker limit. Each trial uses a warmup and three timed 36-frame laps. Capture includes the face map but excludes object-ID expansion. In this historical test only the ordinary orbit supports a before/after comparison.
