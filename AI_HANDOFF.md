# CPU3D Python handoff

**Current goal** · Make a Python script render the animated Castle example correctly. Keep the static Chess preview as the regression baseline and use animated Chess as the second motion test. The Python interface, NumPy fallback and native C/OpenMP backend already exist.

**Start with the comparison command.** It prints a mismatch but returns success. A second defect affects the shaded depth winner. Both are open in the reviewed code. This revision publishes the work plan and evidence. It leaves renderer behavior unchanged.

## Reading order

1. [Roadmap and first six tasks](docs/ROADMAP.md#first-work-queue) for scope and priority.
2. [Technical specification](docs/SPECIFICATION.md#identity-depth-and-visibility) for object ownership, depth, motion and release checks.
3. [Independent review and experiments](docs/REVIEW.md) for the five assessments and the evidence behind the decisions.
4. [Reproduction guide](tests/review/README.md) for commands and [recorded results](tests/review/results/) for tools that can only read files.

## First two changes

| Task | Evidence | Acceptance |
|---|---|---|
| 01 · Fail a bad comparison | [orbit.py](orbit.py) prints the count. [checks.json](tests/review/results/checks.json) records one changed RGB pixel with exit 0. | In separate temporary copies, change one RGB value and one depth value. Each run identifies the affected view and exits nonzero. Clean orbits pass with one and eight workers. |
| 02 · Resolve overlapping surfaces | [Reference](tests/review/results/reference-ties.json) and [Python](tests/review/results/ties.json) agree on depth 0.25 but disagree on the shaded winner. | Include both draw orders and near ties. Compare [C](render_cpu.c) and [NumPy](cpu3d.py) against the [upstream rasterizer](https://github.com/alparn/cpu3d/blob/122de8a48c802065fd8a606f075f2939429d155e/src/raster.js). Check storage precision, order and comparison together. |

The [review scripts](tests/review/) reproduce the baseline. The compiler experiment in [checks.py](tests/review/checks.py) is tied to the original C file. For new code, use fresh buffers from [reference.mjs](reference.mjs) and the direct tests in the [guide](tests/review/README.md#testing-changes-to-the-renderer). The default unit suite already includes 1,500 random triangles and a shared-edge test.

## Scope of the evidence

- [Python 5b76f47](https://github.com/steveonw/cpu3d-phyon/tree/5b76f47bd354f9335be9fa53a1feabf5a1d7fc37) supports static Chess. One of the 16 gallery scenes builds completely. The JavaScript survey ran all 16 with fixed cameras. These results do not establish animated Python performance.
- Only the matched Chess fast preview supports exact parity claims here. Shading features differ. The [original](tests/review/results/checks.json) and [repeat](tests/review/results/checks-rerun.json) measurements show why timings need hardware and workload context.
- The next design step is a stable object ID and geometry range per instance. Then add clipping and Castle support. Verify any partial redraw against a full frame, including newly exposed objects and shadows.

## Prompt to paste into another AI

> Read https://github.com/steveonw/cpu3d-phyon/blob/main/AI_HANDOFF.md and the linked roadmap, spec and tests. Check the current code against the recorded evidence. Start with the first unresolved task. Give a focused patch or review, name the affected functions, and separate results you measured from checks you could not run. Preserve the original fixtures.
