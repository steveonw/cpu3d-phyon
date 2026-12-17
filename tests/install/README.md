# Step 08B.1 · Install the Python renderer

Install from a renderer checkout with Python 3.10 or newer and a GCC-compatible compiler. Pip builds the native library and installs NumPy and Pillow. It tries OpenMP first and can use single-threaded C if the compiler rejects OpenMP. A working C compiler is required for this package. The [source checkout](../../README.md#try-the-source-checkout-without-a-compiler) also supports development with NumPy alone.

```sh
python -m pip install .
cd ..
cpu3d-kit mug out/mug/gt --buffers
```

From the [reconstruction kit](https://github.com/steveonw/text-and-jpeg-reffence-to-3d-model), use `python -m pip install -r requirements-render.txt` and `python kit/render.py mug --buffers`. No separate engine clone, Node installation or carving models are needed. Install from GitHub or a source archive. There is no dependency on a PyPI release of cpu3d-phyon.

## Verify a clean install

Start at the renderer root with the model kit checked out in `../kit`. The examples use POSIX virtual environments. Keep the checkout off PYTHONPATH and test the installed import outside the source tree.

```sh
unset CPU3D_PYTHON PYTHONPATH
python -m venv ../clean
../clean/bin/python -m pip install .
../clean/bin/python tests/install/check_install.py ../kit
```

The [installation check](check_install.py) copies only the Python scripts and input files into a temporary directory and restricts PATH to the virtual environment. It tests all four commands, loads Phone and Neon textures and checks decoded color and depth hashes for 12 mug views and three calibrated Kai shots. Version 0.8.3 adds a three-frame export, replay and redraw through [cpu3d-dataset](../dataset/README.md). Version 0.8.4 adds [four calibrated Kai renders](../ortho/README.md#render-kai) with unlit color, uint16 PNGs and raw reciprocal depth. Both [eight-worker OpenMP](../ortho/results/openmp.json) and [serial C](../ortho/results/fallback.json) passed without Node. To exercise the fallback use a CC wrapper that rejects `-fopenmp` and passes all other arguments to GCC, then install in another fresh environment.

The [full comparison](../kit/README.md#reproduce) does require Node for the live reference. With `--installed`, the Python side runs with no Node on PATH. Both worker settings reproduced the [290-view report](../kit/results/views.json). The [current suite](../ortho/results/suite.json) passed 510 tests on each native build and 401 with 109 expected native skips on NumPy alone. [New tests](../../test_install.py) cover the package, data validation, normals and replay. The [additional Kai runs](../ortho/results/kai) compare both meshes with the previous camera sweep.

## Time to the first image

The detailed Kai R2-10 close-up has 668,896 triangles at 640 × 640. The [benchmark](benchmark.py) launches a new process per trial, times through PNG writing and then checks every decoded RGBA image against a fixed hash. Each path had one warmup and six timed trials in alternating order. Installation is excluded. File caches can stay warm.

| Input | Previous Python | Installed Python | Node reference |
|---|---:|---:|---:|
| Existing JSON job | 1.42 s | 0.76 s | 0.54 s |
| Colored OBJ archive, including JSON export | 5.09 s | 1.95 s | Unmeasured |

These [medians and trials](results/benchmark.json) describe one Linux host with eight Python workers. Node still completed the JSON job faster. These measurements do not predict sustained frame rates or the cost of a full reconstruction.

On new jobs, the kit passes the rounded mesh directly to the renderer and still saves the JSON for later use. For saved jobs the [loader](../../kit_render.py) can read the regular flat arrays in C, falling back to Python's JSON decoder for other layouts. The [native kernel](../../model_io.c) keeps the original triangle order and float32 accumulation.

### Reproduce the timing comparison

Use the clean environment above, the current kit and the pinned upstream checkout from the [comparison instructions](../kit/README.md#reproduce). Prepare the two previous revisions in separate folders.

```sh
git worktree add --detach ../old-engine e0dfc22deaf52a069ea9901c65e393702611873c
git -C ../kit worktree add --detach ../old-kit 6cb4340cdee0066985024abf324354d5d6fb7617
../clean/bin/python ../old-engine/build_native.py
../clean/bin/python tests/install/benchmark.py ../old-engine ../old-kit ../kit ../upstream --output timings.json
```

[Plan](../../docs/ROADMAP.md#after-step-08g) · [Specification](../../docs/SPECIFICATION.md#step-08b1-python-installation) · [Handoff](../../AI_HANDOFF.md)
