"""Time camera orbits. Optionally check all views against reference.mjs output."""
import argparse
import json
from math import prod
from pathlib import Path
from time import perf_counter
from statistics import median
import numpy as np

import cpu3d
from preview import Preview


def time_orbit(cameras, draw):
    """Time three laps after one warmup lap, using nearest-rank p95."""
    cameras = tuple(cameras)
    if not cameras:
        raise ValueError("An orbit needs at least one camera")
    times = []
    for lap in range(4):
        for cam in cameras:
            start = perf_counter()
            draw(cam)
            ms = (perf_counter()-start)*1000
            if lap:
                times.append(ms)
    p95 = sorted(times)[((95 * len(times) + 99) // 100) - 1]
    return f"{median(times):.2f} ms median, {p95:.2f} ms p95"


def _read_buffer(path, dtype, shape):
    """Reject truncated buffers and trailing bytes, including partial floats."""
    size = prod(shape) * np.dtype(dtype).itemsize
    with path.open("rb") as stream:
        data = stream.read(size + 1)
    if len(data) != size:
        raise ValueError(f"{path}: expected exactly {size} bytes")
    return np.frombuffer(data, dtype=dtype).reshape(shape)


def compare(directory, preview, cameras):
    """Report every mismatched view and return True only for an exact match."""
    cameras = tuple(cameras)
    if not cameras:
        raise ValueError("A comparison needs at least one camera")
    changed = depth_changes = worst = 0
    total = 0
    for i, cam in enumerate(cameras):
        rgb = preview.frame(cam)
        height, width = rgb.shape[:2]
        raw = _read_buffer(directory / f"{i}.rgba", "u1", (height, width, 4))
        depth = _read_buffer(directory / f"{i}.depth", "f4", (height, width))
        diffs = np.abs(rgb.astype("i2") - raw[:, :, :3])
        count = int(np.count_nonzero(diffs.any(axis=2)))
        zcount = int(np.count_nonzero(depth != preview.depth))
        changed += count
        depth_changes += zcount
        worst = max(worst, int(diffs.max()))
        total += depth.size
        if count or zcount:
            print(f"View {i}: {count} RGB differences, {zcount} depth differences")
    print(f"{total:,} pixels across {len(cameras)} views, {changed:,} RGB mismatches, "
          f"{depth_changes:,} depth mismatches, max channel difference {worst}.")
    return changed == 0 and depth_changes == 0


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--reference", type=Path, help="Directory of optional JS reference buffers")
    parser.add_argument("--preview-only", action="store_true")
    args = parser.parse_args()
    scene = json.loads(Path(__file__).with_name("chess.json").read_text(encoding="utf-8"))
    cameras = [dict(scene["camera"], yaw=scene["camera"]["yaw"]+i*10) for i in range(36)]
    try:
        preview = Preview(scene)
        print(f"768 × 512 chess orbit, worker limit {cpu3d.native.threads()}")
        print("Preview", time_orbit(cameras, preview.frame))
        if args.reference and not compare(args.reference, preview, cameras):
            return 1
    except (RuntimeError, OSError, ValueError) as exc:
        parser.error(str(exc))
    if not args.preview_only:
        mesh = cpu3d.build(scene)
        env = scene["environment"]
        uncached = lambda c: cpu3d.render(mesh, c, env, backend="native")
        print("Shaded, rebuilding shadows", time_orbit(cameras, uncached))
        cached = cpu3d.StaticView(scene, backend="native")
        print("Shaded, reusing shadows", time_orbit(cameras, cached.frame))
        for c in cameras:
            if not np.array_equal(cached.frame(c), uncached(c)):
                raise AssertionError(f"Shadow reuse changed the frame at yaw {c['yaw']}")
        print("Cached and rebuilt shadows give identical RGB across 36 views.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
