# Step 06B · Shaded playback

[Results](results/summary.json) · [Raw trials](results/) · [Test matrix](results/suite.json) · [Unit tests](../../test_playback.py) · [Kai](../kai/README.md)

Reusing mesh data saved the most time on Chess. With eight workers its median mesh build fell from 15.18 to 1.95 ms. Castle moves only 32 of 4,703 triangles, and its mesh build fell from 3.14 to 1.12 ms. **Neither scene met the 33.3 ms target for the worst trial p95**, even with dynamic scheduling.

## Use one player per scene

```python
import json
from pathlib import Path
import cpu3d

scene = json.loads(Path("chess.json").read_text())
view = cpu3d.AnimatedView(scene, 960, 540)
for seconds in (0, 15, 60, 15):
    image = view.frame(seconds)
```

The player keeps the topology, face flags, material assignments and static normals. It samples each time from the authored pose, so a backward seek does not depend on the previous frame. It recomputes moving normals in the original order. Create a new player after editing the document. The fallback rebuilds the mesh when the native update is unavailable. Every frame here redraws the complete 1024 × 1024 shadow map.

## Timing results

The frame and control columns show **median / worst trial p95** in milliseconds at 960 × 540. The last four columns are stage medians in milliseconds. Their sum need not equal the median of complete frames.

| Scene | Workers | Path | Frame | Control | Mesh | Shadow | Camera | Shade |
|---|---:|---|---:|---:|---:|---:|---:|---:|
| [Chess](results/chess-1.json) | 1 | fresh | 114.17 / 145.40 | 114.17 / 141.40 | 20.59 | 16.21 | 4.01 | 72.77 |
| [Chess](results/chess-1.json) | 1 | retained | 95.41 / 127.26 | 96.32 / 124.50 | 2.54 | 16.24 | 3.96 | 72.01 |
| [Castle](results/castle-1.json) | 1 | fresh | 81.52 / 111.97 | 82.85 / 107.44 | 3.53 | 3.51 | 4.08 | 69.45 |
| [Castle](results/castle-1.json) | 1 | retained | 78.94 / 101.71 | 80.01 / 95.36 | 1.24 | 3.54 | 4.03 | 68.44 |
| [Chess](results/chess-8.json) | 8 | fresh | 39.16 / 63.33 | 41.81 / 77.68 | 15.18 | 7.11 | 1.98 | 12.44 |
| [Chess](results/chess-8.json) | 8 | retained | 24.90 / 48.39 | 26.93 / 51.37 | 1.95 | 7.18 | 1.99 | 12.64 |
| [Chess](results/chess-8.json) | 8 | dynamic | 23.93 / 41.14 | 25.75 / 46.68 | 1.93 | 7.40 | 2.02 | 11.84 |
| [Castle](results/castle-8.json) | 8 | fresh | 22.29 / 56.07 | 23.07 / 57.93 | 3.14 | 2.46 | 3.41 | 12.56 |
| [Castle](results/castle-8.json) | 8 | retained | 20.06 / 52.49 | 20.94 / 62.89 | 1.12 | 2.56 | 3.42 | 12.12 |
| [Castle](results/castle-8.json) | 8 | dynamic | 19.03 / 45.26 | 19.66 / 54.95 | 1.14 | 2.47 | 3.43 | 11.59 |

- **Fresh** calls `build` on a prepared scene. **Retained** uses `AnimatedView.mesh_at`. Both use the default OpenMP schedule of four rows per static assignment.
- **Dynamic** keeps the retained mesh and hands out two rows at a time during pixel shading. Build with `python build_native.py --dynamic-shading` to try this and restart Python. Rebuild with `python build_native.py` to return to the standard schedule. Keep it optional because the slowest trials varied on this host.
- Each of three trials warms up for 120 poses, then records three laps of 120. The order of the paths rotates between frames. One different lap per trial uses only an outer timer as the control. The other 240 frames also have stage timers. The frame column includes all 360. We take the median of trial medians and the maximum of nearest-rank trial p95s.
- Setup, compilation, image comparison and file output are outside the frame timers. At eight workers, creating a player from a prepared scene took 14.33 ms on Chess and 6.54 ms on Castle. The extra persistent array storage was 2,436,256 and 295,727 bytes respectively. The raw data separates first frames, preparation and process peak memory.

## What the checks cover

[Live checks](../motion/check_motion_scenes.py) cover 122 poses per scene including the endpoint and a backward seek. They check the mesh arrays and scene records against a fresh build, camera depth and face IDs, shaded output and same-time shadow maps. The JavaScript comparison uses the fast preview. Each timing run compares RGB for every path and pose outside the timer. The [report](report_playback.py) also checks full-lap hashes against [Step 06A](../profile/README.md).

A separate [one-worker diagnostic](results/parts.json) splits the original mesh build into five operations. It checks each reconstructed mesh against `build`.

| Scene | Pose | Materials | Gather and cross | Accumulate | Normalize | Corner and cross arrays |
|---|---:|---:|---:|---:|---:|---:|
| Chess | 5.64 ms | 0.83 ms | 6.37 ms | 8.04 ms | 1.74 ms | 3,861,504 B |
| Castle | 1.19 ms | 0.79 ms | 0.50 ms | 0.93 ms | 0.31 ms | 451,488 B |

Foreground coverage ranged from 330,751 to 330,778 pixels on Chess and 344,631 to 344,656 on Castle. Under the default eight-worker assignment the busiest worker had a median of 1.045 and 1.038 times the mean number of hits respectively. Hit counts alone do not measure shading cost or explain the slow frames.

## Reproduce on Linux

Run from the project root with Python, GCC with OpenMP, Git and Node.js. Adjust the CPU lists to match the host. Use the standard build for timing. The runner builds a separate dynamic shader for the eight-worker trials.

```sh
set -eu
work=$(mktemp -d)
git clone https://github.com/alparn/cpu3d.git "$work/js"
git -C "$work/js" checkout --detach 122de8a48c802065fd8a606f075f2939429d155e
python -m pip install -r requirements.txt
python build_native.py
export OPENBLAS_NUM_THREADS=1 OMP_DYNAMIC=FALSE OMP_WAIT_POLICY=PASSIVE
for n in 8 1; do
    export OMP_NUM_THREADS=$n
    cores=0
    if [ "$n" = 8 ]; then cores=0-7; fi
    python tests/motion/check_motion_scenes.py "$work/js" --workers "$n"
    for scene in chess castle; do
        taskset -c "$cores" python tests/playback/time_frames.py "$scene" "$n" "$work/$scene-$n.json"
    done
done
OMP_NUM_THREADS=1 taskset -c 1 python tests/playback/parts.py "$work/parts.json"
python tests/playback/report_playback.py "$work" tests/kai/results
python tests/playback/report_playback.py "$work" tests/kai/results --check
```

The report requires the same native binary for Kai and shaded trials. If your compiler produces a different binary, run [Kai](../kai/README.md) locally with that same build and use its output directory in place of `tests/kai/results`. To check the published data without a build, use `python tests/playback/report_playback.py tests/playback/results tests/kai/results --check`.

The recorded host was a shared AMD EPYC 9V74 with Python 3.12.16 and NumPy 2.3.5. One-worker playback used CPU 0 while some separate correctness and Kai jobs used other CPUs. Repeat locally before treating the timings as a hardware budget. The recorded shaded source hashes capture the experiment before the schedule became a build option. The default binary matched byte for byte after integration. The dynamic shader's preprocessed C also matched after excluding its new schedule identification function. Both schedules passed the live checks.
