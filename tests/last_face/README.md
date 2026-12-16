# Last-face shader experiment

The [saved summary](summary.json) describes a separate experiment on [Step 02](https://github.com/steveonw/cpu3d-phyon/tree/16b745eebc93b6066a2a15cc8fc8daf006a4550f). The production renderer does not use this cache. It remembers triangle indices, edge and depth constants and the material pointer while consecutive pixels in a row share the same face. It resets on background and at each row.

In each run the [benchmark](bench.py) switches only the native shade function. It alternates the draw order of the two variants per camera and reverses that order for the second series. Every paired RGB frame must match. One warmup lap precedes eight timed laps of 36 Chess views at 768 × 512 with reused shadows. Timings include creation of the Pillow image. Limits refer to configured workers.

Across 1,152 measured pairs there were zero RGB differences. The median paired lap improvement was 1.29% with one worker and 1.04% with eight. These small differences warrant another scene and a moving workload before adoption.

## Repeat the comparison on Linux

Run from the current project root. The commands modify only temporary copies and require a checkout with the original commit in its history. The variant generator checks the baseline source hash.

```sh
set -eu
out=$(mktemp -d)
mkdir "$out/stock"
git archive 16b745eebc93b6066a2a15cc8fc8daf006a4550f > "$out/stock.tar"
tar -xf "$out/stock.tar" -C "$out/stock"
cp -R "$out/stock" "$out/variant"
python tests/last_face/make_variant.py "$out/variant"
export OPENBLAS_NUM_THREADS=1 OMP_DYNAMIC=FALSE
for src in stock variant
do
  (cd "$out/$src" && python build_native.py && python -m unittest -q)
done
for n in 1 8
do
  export OMP_NUM_THREADS=$n
  python tests/last_face/bench.py "$out/stock" "$out/variant" > "$out/bench-$n.json"
  python tests/last_face/bench.py "$out/stock" "$out/variant" reverse > "$out/reverse-$n.json"
done
python tests/last_face/summarize.py "$out"
```
