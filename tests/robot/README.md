# Reproduce the robot shadow experiment

[Findings and images](../../docs/SHADOWS.md) · [Test cases](../../test_robot.py) · [Raw results](results/) · [Plan](../../docs/ROADMAP.md#first-work-queue)

Run from the repository root on Linux. The recorded runs used an AMD EPYC 9V74, Python 3.12.16, NumPy 2.3.5, Pillow 13.0.0, GCC 14.2 and the default OpenMP build. [Step 03A](https://github.com/steveonw/cpu3d-phyon/tree/6412974b026300c414cd91c6b69541237f6e2657) is the reference renderer. Use the [Step 03B checkout](https://github.com/steveonw/cpu3d-phyon/tree/d8790cbc09374f45faccbad03a0beeb889ca1116) to reproduce the recorded code hashes. Current live checks use the Step 04 camera and retain the original test poses.

## Check the numbers without a compiler

```sh
python tests/robot/report_robot.py tests/robot/results --check
```

This command needs only the Python standard library. It checks the two sets of measurements for consistent environment and source hashes, matching verification records and positive sample counts. It recalculates [summary.json](results/summary.json). Use a live run to check that your renderer still agrees.

## Check the current renderer

```sh
python -m pip install -r requirements.txt
python build_native.py
export OPENBLAS_NUM_THREADS=1 OMP_DYNAMIC=FALSE OMP_NUM_THREADS=8
python -m unittest -v test_robot
python tests/robot/verify.py
python tests/robot/render_walk.py /tmp/robot-shadow.png
```

[verify.py](verify.py) compares full, split and regional shadow maps over 12 poses, then seeks to poses 5, 1, 8 and 0. It checks exact equality of projection, signed shadow depth, frame RGB, inverse camera depth, face index and stable object ID. It also checks that deliberately stale shadows produce visible errors. A second trace tests 21 edits with smaller maps and viewports. [render_walk.py](render_walk.py) writes three views from the same camera and checks them against the public native renderer before saving.

## Measure a fresh run

```sh
export OPENBLAS_NUM_THREADS=1 OMP_DYNAMIC=FALSE
out=$(mktemp -d)
for n in 1 8
do
    OMP_NUM_THREADS=$n python tests/robot/benchmark.py "$out" --workers "$n" || exit 1
done
python tests/robot/report_robot.py "$out"
python tests/robot/report_robot.py "$out" --check
echo "$out"
```

Use a new output directory. The runner refuses to replace old results. Each process checks the native worker limit before starting. The limit does not establish how many threads worked on each rectangle.

1. For each scope run three trials. Give each trial new caches, one untimed lap and six measured laps of 12 poses. Rotate through all six method orders for each pose during the measured laps. Reverse the order in trial two.
2. Use `perf_counter_ns`. Measure `shadow` on prebuilt meshes, `prepared_frame` through the shaded Pillow image and `build_frame` starting at `cpu3d.build` on an in-memory snapshot. The two frame scopes include shadow generation. No file I/O, pose interpolation or PNG compression is timed.
3. After each group of three calls, compare each candidate to full redraw. Compare the shadow array in the first scope and RGB in the other two. Reject unexpected rebuilds and fallbacks. Totals across both worker settings are 3,888 measured calls and 648 warmup calls.
4. Save the nanoseconds per trial in pose order. Compute each trial median and nearest-rank p95 (69th of 72). Report the median of trial medians and the maximum trial p95. A positive reduction means less time than full redraw. Timings are observations, never unit-test thresholds.

## Fixture and cache contract

[walk.json](walk.json) records the robot from the supplied HTML walk, sampled every 30 ticks at 60 Hz from 0.5 through 6.0 seconds. No browser or original HTML is needed. `parts` contains templates for IDs 1000 through 1021, including seven boxes, nine 20-segment cylinders and six joints approximated by lathed profiles. Each entry in `poses` lists the ID, position, rotation in degrees and optional cylinder height for each part. [robot_scene.py](robot_scene.py) puts the robot at floor height in the Astra room and moves the pillar to X = 3.55. A pose contains 2,538 vertices and 3,720 triangles including the room.

[regional.py](regional.py) is a test helper for opaque native shadows. Use one caller per cache, keep mesh inputs immutable and consume or copy the borrowed shadow array before the next update. Pass the complete set of moving IDs at construction. Visible fixed objects must precede moving ones. The cache uses the fixed instance records, normalized light direction and map size as its key. Camera changes affect shading independently.

The regional path snaps coordinates to the global 1/16-pixel grid before translating to a local origin. It pads the single bounding rectangle by one texel, restores the previous area from a clean copy and merges by maximum signed depth. The split control draws movers over the entire grid. A full redraw remains available whenever the fit or ordering changes or the regional bounds are unsuitable. The 25% limit is experimental. See the recorded [one-worker](results/workers-1.json) and [eight-worker](results/workers-8.json) traces for each decision and area.
