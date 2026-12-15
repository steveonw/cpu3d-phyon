"""Time camera orbits. Optionally check all views against reference.mjs output."""
import argparse
import json
from pathlib import Path
from time import perf_counter
from statistics import median
import numpy as np

import cpu3d
from preview import Preview


def time_orbit(cameras, draw):
    times = []
    for lap in range(4):
        for cam in cameras:
            start = perf_counter()
            draw(cam)
            ms = (perf_counter()-start)*1000
            if lap:
                times.append(ms)
    return f"{median(times):.2f} ms median, {sorted(times)[102]:.2f} ms p95"


def compare(directory, preview, cameras):
    changed = depth_changes = worst = 0
    total = 0
    for i, cam in enumerate(cameras):
        rgb = preview.frame(cam)
        raw = np.fromfile(directory / f"{i}.rgba", "u1").reshape(512, 768, 4)
        depth = np.fromfile(directory / f"{i}.depth", "f4").reshape(512, 768)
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


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--reference", type=Path, help="Directory of optional JS reference buffers")
    parser.add_argument("--preview-only", action="store_true")
    args = parser.parse_args()
    scene = json.loads(Path(__file__).with_name("chess.json").read_text(encoding="utf-8"))
    cameras = [dict(scene["camera"], yaw=scene["camera"]["yaw"]+i*10) for i in range(36)]
    preview = Preview(scene)
    print(f"768 × 512 chess orbit, worker limit {cpu3d.native.threads()}")
    print("Preview", time_orbit(cameras, preview.frame))
    if args.reference:
        compare(args.reference, preview, cameras)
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


if __name__ == "__main__":
    main()
