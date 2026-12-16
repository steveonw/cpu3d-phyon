# Kai · Colored character mesh benchmark

[Step 07E kit cameras](../camera/README.md) · [Comparison video](../../docs/kai-mesh-test.mp4) · [Raw trials](results/) · [Summary](../playback/results/summary.json) · [Shaded playback](../playback/README.md)

Kai tests dense indexed meshes with vertex colors. The camera circles a **fixed pose**. The benchmark adapter accepts two specific compressed files from the [model repository](https://github.com/steveonw/text-and-jpeg-reffence-to-3d-model/tree/f9df5f8c6984ce4cc0b0965e3bb4317f70a2948b/results/round2). It checks the Git blob hashes before decoding them. General OBJ import and skeletal animation are outside the scope of this test.

| Reconstruction | File | Vertices | Triangles |
|---|---|---:|---:|
| Image-only | `kai_r2_round1kit.obj.gz` | 55,550 | 111,084 |
| Calibrated | `kai_r2_final.obj.gz` | 334,644 | 668,896 |

The [Python adapter](run_kai.py) and [Node bridge](reference.mjs) use the same positions, triangle order, colors, camera, light and two-sided material. There is no floor or fog. The JavaScript reference uses the upstream fast Gouraud renderer. At both worker counts and on both models, **all 36 views matched exactly in RGB and float32 depth**. That covers 18,662,400 pixel positions per model and worker count. Any difference stops the run.

## Results at 960 × 540

Each preview column gives the median of three trial medians and the worst trial p95 in milliseconds. The last two columns show one-time Python file decoding and player setup in milliseconds.

| Reconstruction | Workers | Python + native | JavaScript fast | Load | Setup |
|---|---:|---:|---:|---:|---:|
| [Image-only](results/small-1.json) | 1 | 8.72 / 13.14 | 41.05 / 67.32 | 135.67 | 110.15 |
| [Calibrated](results/full-1.json) | 1 | 40.55 / 63.79 | 205.61 / 298.99 | 634.70 | 967.47 |
| [Image-only](results/small-8.json) | 8 | 2.51 / 22.34 | 8.71 / 21.97 | 103.32 | 169.54 |
| [Calibrated](results/full-8.json) | 8 | 11.44 / 33.93 | 20.48 / 34.38 | 511.68 | 654.90 |

One warm-up orbit checks the image and depth at 10° increments. The next three orbits time 36 frames each. The renderers run sequentially with the same CPU affinity. Worker startup, decoding, file I/O and comparisons are outside those frame timers. The host was a shared AMD EPYC 9V74 running Python 3.12.16, NumPy 2.3.5 and Node.js 24.24.0. The short runs are sensitive to scheduling. These results describe fast previews only. The comparison video plays at 30 fps independently of the measured speed.

## Reproduce on Linux

Run from the project root. Adjust the CPU lists to match the machine. The original model files stay in the source repository.

```sh
set -eu
work=$(mktemp -d)
git clone https://github.com/alparn/cpu3d.git "$work/js"
git -C "$work/js" checkout --detach 122de8a48c802065fd8a606f075f2939429d155e
git clone https://github.com/steveonw/text-and-jpeg-reffence-to-3d-model.git "$work/kai"
git -C "$work/kai" checkout --detach f9df5f8c6984ce4cc0b0965e3bb4317f70a2948b
python -m pip install -r requirements.txt
python build_native.py
export OPENBLAS_NUM_THREADS=1 OMP_DYNAMIC=FALSE
unset OMP_WAIT_POLICY
for n in 1 8; do
    OMP_NUM_THREADS="$n" taskset -c "1-$n" python tests/kai/run_kai.py \
        "$work/js" "$work/kai/results/round2" "$work/results" --workers "$n"
done
```

Use a new directory for each run. To combine new Kai trials with the [playback trials](../playback/README.md), use the same native build for both and run `python tests/playback/report_playback.py "$frames" "$work/results"` with `frames` pointing at a fresh directory of four shaded trial files. To verify the committed report offline, run `python tests/playback/report_playback.py tests/playback/results tests/kai/results --check`.
