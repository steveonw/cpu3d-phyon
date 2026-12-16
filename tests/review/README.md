# Reproduce the CPU3D review

The [review](../../docs/REVIEW.md) explains the findings. The five probes here are separate from the 11 unit tests in the reviewed build. They record observations, including failures. The verifier checks those observations and can enforce the proposed behavior separately.

## Inspect saved measurements

From the project root, use Python 3.12 with no third-party packages for this step. These commands read JSON. They do not run the renderer.

```sh
python tests/review/verify.py
python tests/review/verify.py --strict
```

The first command checks the evidence and lists open problems. The second returns **1** for the two unresolved defects in this snapshot. Invalid or incomplete evidence returns **2**. The Castle check demonstrates a limitation of whole-image averages. The current Python port cannot yet draw Castle.

| Probe | Recorded evidence | What to inspect |
|---|---|---|
| [checks.py](checks.py) | [Original](results/checks.json) and [repeat](results/checks-rerun.json) | Six Chess configurations, RGB and depth mismatches, PNG time and bytes, object visibility, and one corrupted red channel in a temporary copy. |
| [ties.py](ties.py) and [ties.mjs](ties.mjs) | [Python](results/ties.json) and [JavaScript](results/reference-ties.json) | The center pixel of coincident red and green boxes. Compare which object wins. Lighting differs across the engines. |
| [flags.mjs](flags.mjs) | [Castle controls](results/flags.json) | Four times in two modes. At time zero, repeat the intact render and remove each flag separately in fast mode. High mode uses eight samples. |
| [motion.mjs](motion.mjs) | [All 16 scenes](results/motion.json) | RGB, inverse depth, their union, affected rows and 16 × 16 tiles for 120 steps at 60 Hz. Check the return to time zero. |

The repeat run produced byte-identical motion, flag and two-box JSON files. Only the timings changed. Each build name in the timing files ends with its worker limit. For example, `restart328` means the 32-column interpolation experiment on eight workers. That probe restarts interpolation within a row and does not implement tiled rendering.

## Reproduce from a clean checkout

Use the [reviewed Python source](https://github.com/steveonw/cpu3d-phyon/tree/5b76f47bd354f9335be9fa53a1feabf5a1d7fc37) with its review scripts. The worktree below pins the matching C source and scripts together, because the compiler probe checks the source hash. For current code, use the [live tests](../round2/README.md#testing-a-fix). Tested on Linux x86-64 with Python 3.12, GCC 14.2, OpenMP, Node 24.24 and the packages below. Upstream requires Node 18.17 or newer. Allow eight workers and about 108 MiB for reference buffers.

```sh
python -m pip install -r requirements.txt
git clone https://github.com/alparn/cpu3d.git ../cpu3d-reference
git -C ../cpu3d-reference checkout --detach 122de8a48c802065fd8a606f075f2939429d155e
git worktree add --detach ../cpu3d-first-review 391c296e60079396b9d8d7b311362656769a55f9
(cd ../cpu3d-first-review && sh tests/review/reproduce.sh ../cpu3d-reference)
```

If the pinned reference is already available, supply its path to the last command. The [runner](reproduce.sh) checks the revision for a Git checkout, rebuilds the project's optional native library, runs the unit tests, generates fresh reference buffers, performs the probes and checks their output. An unpacked source snapshot must match the pinned revision. Keep Python assertions enabled. Use a clean checkout because building replaces the local compiled library.

The runner prints a new temporary results directory. It leaves the tracked evidence unchanged. To enforce the two proposed fixes against fresh results, pass that directory to `python tests/review/verify.py --strict /path/to/results`. Timing values vary and have no pass threshold. The motion sweep can emit texture-loader warnings for Phone and Neon. Use it only for fast-mode comparisons with a fixed camera.

## Testing changes to the renderer

The compiler experiment checks the exact source hash before modifying temporary copies of [render_cpu.c](../../render_cpu.c). Use the normal unit tests and [36-view comparison](../../README.md#reproduce-the-comparison) for a different kernel. Run the two-box probes directly after rebuilding your changed code.

```sh
python build_native.py
python -m unittest -v
out=$(mktemp -d)
python tests/review/ties.py . > "$out/ties.json"
node tests/review/ties.mjs ../cpu3d-reference "$out/ties.json" > "$out/reference-ties.json"
cat "$out/ties.json" "$out/reference-ties.json"
```

For the supplied order the center should show the first object, red, at 0.25. In the reviewed version native shading selects green. A corrected implementation must also handle reversed order and nearly equal depths. Add live regression tests for the fixes. Keep recorded evidence separate from measurements of new code.
