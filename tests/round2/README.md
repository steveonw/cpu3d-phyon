# Second review experiments

[Findings](../../docs/ROUND2.md) · [Acceptance criteria](../../docs/SPECIFICATION.md#comparison-and-depth-tests) · [Handoff](../../AI_HANDOFF.md)

The [saved JSON](results/) describes [the Python renderer at 391c296](https://github.com/steveonw/cpu3d-phyon/tree/391c296e60079396b9d8d7b311362656769a55f9) and [the JavaScript reference at 122de8a](https://github.com/alparn/cpu3d/tree/122de8a48c802065fd8a606f075f2939429d155e). Run commands from the Python repository root. Keep the scripts in this revision. The older Python commit predates this test directory.

## Inspect the evidence

```sh
python tests/round2/verify.py
```

This checks the saved measurements with the Python standard library. Keep assertions enabled. **A pass means the historical results are consistent, including known bugs.** No renderer runs during this check.

| Probe | Saved result | What to inspect |
|---|---|---|
| [Comparison](compare.py) | [Exit codes and p95](results/compare.json) | Temporary copies of view 7 with one RGB or depth error each. Timing samples are synthetic. |
| [Depth](depth.py) and [JS boxes](reference.mjs) | [One worker](results/depth-1.json) and [eight](results/depth-8.json) | Center pixel, six offset pairs, both draw orders. Check winner and depth together. |
| [Bounds](bounds.mjs) | [16 scenes](results/bounds.json) | Five region sizes over 120 transitions per scene. Zero misses includes full-frame fallback on Plush, Neon and Seagrass. |
| [Encoding](png.py) | [PNG medians](results/png.json) and [rerun](results/png-rerun.json) | 72 encodes per path and method with decoded RGB checks. Rendering and file I/O are excluded. |
| [Horizontal runs](runs.py) | [Run lengths](results/runs.json) | Consecutive pixels owned by the same triangle in 36 shaded Chess views. |

## Reproduce the baseline

The scripts ran on Linux with Python 3.12, GCC 14.2 with OpenMP and Node 24.24.0. Use a fresh virtual environment and allow about 108 MiB for raw buffers. These commands use an independent worktree so newer renderer changes cannot affect the historical experiment. Choose unused sibling directories.

```sh
git clone https://github.com/alparn/cpu3d.git ../cpu3d-reference
git -C ../cpu3d-reference checkout --detach 122de8a48c802065fd8a606f075f2939429d155e
git worktree add --detach ../cpu3d-baseline 391c296e60079396b9d8d7b311362656769a55f9
cp -R tests/round2 ../cpu3d-baseline/tests/
(
  cd ../cpu3d-baseline
  python -m pip install -r requirements.txt
  sh tests/round2/reproduce.sh ../cpu3d-reference
)
```

[reproduce.sh](reproduce.sh) builds the native backend, runs the unit suite and uses the [project reference script](../../reference.mjs) to generate the 36-view buffers. It prints the temporary directory containing the new JSON and buffers. It leaves the saved results intact. The bounds survey takes the longest. Expect host-dependent encoding times and file sizes.

## Testing a fix

Use the current project checkout and the same upstream reference. Run the commands below after installing the project dependencies. The comparison probe prints each subprocess exit code in its JSON. The probe itself can exit successfully when a comparison failed. Compare its output with the [item 01 result](../orbit-01.json) from the corrected command. The [original result](results/compare.json) remains unchanged. The [unit tests](../../test_orbit.py) cover missing or malformed files and empty workloads too.

```sh
python build_native.py
python -m unittest -v
out=$(mktemp -d)
node reference.mjs ../cpu3d-reference "$out/buffers"
python tests/round2/compare.py . "$out/buffers" > "$out/compare.json"
diff -u tests/orbit-01.json "$out/compare.json"
for n in 1 8
do
  OMP_DYNAMIC=FALSE OMP_NUM_THREADS=$n python orbit.py --preview-only --reference "$out/buffers"
  OMP_DYNAMIC=FALSE OMP_NUM_THREADS=$n python tests/round2/depth.py . ../cpu3d-reference > "$out/depth-$n.json"
done
OMP_NUM_THREADS=8 OMP_DYNAMIC=FALSE python tests/check_depth.py "$out" > "$out/depth-02.json"
diff -u tests/depth-02.json "$out/depth-02.json"
echo "$out"
```

1. Require zero differences and success on both clean orbits. The two corrupted comparisons must identify view 7, name the affected channel and exit nonzero.
2. Require p95 values of 16, 139 and 462 ms for 4, 36 and 120 synthetic poses. Test an empty workload separately.
3. The [depth checker](../check_depth.py) validates all twelve box winners and depths against both JavaScript modes, then compares both shaded camera passes to the 36 fresh fast depth buffers. It also compares Python triangle indices. The [unit tests](../../test_depth.py) exercise the NumPy batch boundary and the hybrid renderer. Keep the saved fixtures unchanged.

## Item 02 measurements

The [corrected results](../depth-02.json) summarize the two worker limits and the 36-view check. The original shaded paths each chose six wrong winners. The new paths matched all twelve. Shaded color models still differ from JavaScript.

[Paired timings](../timing-02.json) used the same Linux host, portable builds, fixed geometry and the commands above. At each worker limit, three pairs ran before/after, after/before and before/after. The table gives the median of three preview medians and the slowest p95. All comparisons matched RGB and depth.

| Workers | Before median | After median | Before worst p95 | After worst p95 |
|---|---:|---:|---:|---:|
| 1 | 3.35 ms | 3.47 ms | 7.71 ms | 5.26 ms |
| 8 | 1.18 ms | 1.18 ms | 2.28 ms | 1.56 ms |

In a separate run of `python benchmark.py` at eight workers, shaded medians changed from 16.33 to 16.63 ms in C, 350.50 to 365.13 ms in NumPy and 163.59 to 159.23 ms in hybrid mode. Each build had identical RGB across the three Python backends. These host-specific samples establish correctness and record timing variability. They do not establish a speedup.
