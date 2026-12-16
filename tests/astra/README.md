# Step 03A · Reproduce the shader trials

[Findings](../../docs/ASTRA.md) · [Summary](results/summary.json) · [Build record](results/build.json) · [One worker](results/workers-1.json) · [Eight workers](results/workers-8.json) · [Earlier prototype](../last_face/README.md)

Use the repository root for every command. The saved measurements target the [Step 03 renderer](https://github.com/steveonw/cpu3d-phyon/tree/30e043a1d5d1c7ce833e5c359021a1539dc02296). It does not change the normal native library or enable an optimization in the application.

The current runner uses the Step 05C shader signature and extracts the lighting block with source normals, two-sided lighting and per-pixel fog. The historical timings still describe Step 03. Clipped frames are excluded because the reuse strategy needs the original draw indices. For an exact replay of the historical setup, use the [Step 03A checkout](https://github.com/steveonw/cpu3d-phyon/tree/6412974b026300c414cd91c6b69541237f6e2657).

## Verify the saved numbers

```sh
python -m unittest -v test_astra
python tests/astra/summarize.py tests/astra/results --check
python tests/astra/summarize.py tests/astra/reverse --check
```

The first command includes negative controls for incorrect RGB, depth, face indices, scene IDs, worker disagreement and malformed timing samples. The second recalculates the summary from the raw timing rows. Historical data alone cannot validate a new shader.

## Render fresh frames

Use Linux x86-64, GCC with OpenMP, Python 3.12 and the dependencies in [requirements.txt](../../requirements.txt). Run on an idle machine for timing. The runner compiles the stock renderer and six separate experimental shared libraries under a temporary directory. It checks the reviewed Step 04B C source hash before extracting the exact lighting code and signature. If the ABI changes, review the harness against the new source before updating the pin.

```sh
python -m pip install -r requirements.txt
out=$(mktemp -d)
python tests/astra/run.py "$out/smoke" --smoke
python tests/astra/run.py "$out/full"
python tests/astra/run.py "$out/reverse" --reverse
python tests/astra/summarize.py "$out/full" --check
python tests/astra/summarize.py "$out/reverse" --check
echo "$out"
```

Smoke mode draws three poses per workload at 129 × 87, exercising odd row widths and scalar tails. It then checks 13 edits and boundary cases including camera changes, lighting, emission, visibility, reordering, empty scenes and 1 × 1 output. The full runs create the timing reports. The [repeat](reverse/summary.json) reverses every timed group of seven draws. The two series use identical binaries. Each run needs a new or empty output folder. Both worker limits run in their own subprocesses with dynamic OpenMP teams disabled and OpenBLAS restricted to one thread. Limits are checked through the native library. Active team participation is not instrumented.

## What is timed

1. [scenes.py](scenes.py) prepares static views and creates one independent snapshot per moving pose. The two motion sequences have the same geometry and cameras. Only their shadow setting differs.
2. [run.py](run.py) compiles [kernels.c](kernels.c) and the stock library under the same compiler flags. All cases use the stock projection, rasterization, depth rule and shadow maps. Only the native shaded color stage varies. A temporary Python wrapper supplies validated input lengths and optional history to the experimental functions. Its overhead is included.
3. [bench.py](bench.py) runs one complete verification lap, followed by seven measured laps. It times `StaticView.frame_with_ids` from call to return in nanoseconds, including the Pillow RGB image and visibility map. It excludes scene preparation, shadow-map building, file I/O, hashing and statistics. The verification lap records scene-ID dictionaries with per-pixel instance slots, RGB, float32 depth and int32 face hashes. Timed draws recheck RGB, depth, faces and the identity of the prepared records. A mismatch raises an exception.
4. For each pose the mode order rotates one position per lap, so every mode runs in every position exactly once. The previous-frame strategy retains only its own history within each lap. Its first pose always starts cold. Prepared scenes, cameras and outputs are treated as immutable.
5. [summarize.py](summarize.py) checks the dimensions, sample counts, timings, control cases and agreement of output fingerprints across worker limits. `times_ns[mode][lap][pose]` contains every elapsed time. The median and nearest-rank p95 pool individual frames. The paired gain is the median of seven values of `100 * (1 - candidate_lap_median / stock_lap_median)`. A positive gain means the candidate took less time. The pooled medians need not give the same percentage.

## Limits

The benchmark uses CPU shading. SIMD operates on two pixels of interpolation at a time, leaving lighting scalar. The material cache stores the six constants for a packed material slot. Equal recipes in distinct slots do not automatically hit. The triangle table includes allocation, preparation and release in the measured time. The frame history path always draws fresh depth and coverage. It copies color only for an unchanged face still winning the same pixel, with an unchanged camera, environment and output size. Any different snapshot with shadows enabled disables this reuse. A blank sky is always redrawn.

The runner assumes one caller per process and restores the native symbol after each draw. These test hooks are unsuitable for concurrent renderers. The measurements cover one CPU and compiler. Use fresh repeated trials on other hosts before changing defaults.
