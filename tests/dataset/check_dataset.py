"""Render, reload, reproject and replay the three 08D fixtures with the installed format."""
import argparse
from hashlib import sha256
import json
from pathlib import Path
import sys
from tempfile import TemporaryDirectory

import numpy as np

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(ROOT))
import cpu3d as c
from dataset import Dataset, export_dataset
from preview import Preview

CASES = {
    "pilot": (ROOT/"examples/painted.json", 416, 416, [0], 12),
    "occlusion": (HERE/"occlusion.json", 480, 320, [0, .5, 1, 1.5, 2, 0], 1),
    "clipped": (HERE/"clipped.json", 480, 320, [0], 1),
}


def files(folder):
    return {p.relative_to(folder).as_posix(): sha256(p.read_bytes()).hexdigest()
            for p in folder.rglob("*") if p.is_file()}


def project(frame):
    """Independently back-project all positive depths and reproject using the two matrices."""
    m = frame.metadata
    h, w = frame.depth.shape
    v = np.reshape(m["view"], (4, 4), order="F")
    p = np.reshape(m["projection"], (4, 4), order="F")
    y, x = np.nonzero(frame.coverage)
    d = frame.depth[y, x].astype(float)
    assert np.all((d >= m["near"]-1e-5) & (d <= m["far"]+1e-5))
    focal = h*.5/np.tan(np.deg2rad(m["fov"]*.5))
    eye, right, up, back = np.reshape(c.camera_vectors(m["camera"])[0], (4, 3))
    dx, dy = (x+.5-w/2)/focal, (h/2-y-.5)/focal
    world = eye + d[:, None]*(dx[:, None]*right+dy[:, None]*up-back)
    clip = (p @ v @ np.column_stack((world, np.ones(len(x)))).T).T
    np.testing.assert_allclose(clip[:, 3], d, rtol=1e-12, atol=1e-12)
    sx = w*.5*(1+clip[:, 0]/clip[:, 3])
    sy = h*.5*(1-clip[:, 1]/clip[:, 3])
    error = max(abs(sx-x-.5).max(), abs(sy-y-.5).max())
    assert error < 1e-8
    return float(error)


def run(root, name, source, w, h, times, views):
    doc = json.loads(source.read_bytes())
    config = dict(width=w, height=h, times=times, views=views, seed=8104,
                  backend="native", instance_masks=True, texture_root=source.parent)
    dest = root/name
    export_dataset(doc, dest, **config)
    batch = Dataset(dest)
    report = batch.verify(redraw=True)
    original = files(dest)
    with TemporaryDirectory() as tmp:
        again = batch.replay(Path(tmp)/"replay")
        assert files(again.path) == original
    report.update(identical_replay_files=len(original), width=w, height=h, views=[])
    fast = Preview(doc, w, h, texture_root=source.parent)
    numpy = c.AnimatedView(doc, w, h, True, "numpy", texture_root=source.parent)
    for i, frame in enumerate(batch):
        m = frame.metadata
        time, camera = m["time"], m["camera"]
        # Compare the original input directly. The reloaded copy has packaged PNG names.
        image, vis, inv = numpy.frame_with_buffers(time, camera)
        np.testing.assert_array_equal(np.array(image), frame.rgb)
        np.testing.assert_array_equal(vis.faces, frame.faces)
        np.testing.assert_array_equal(inv, frame.inverse_depth)
        _, fast_vis, fast_inv = fast.frame_with_buffers(camera, time=time)
        np.testing.assert_array_equal(fast_vis.faces, vis.faces)
        np.testing.assert_array_equal(fast_inv, inv)
        ids = np.asarray([None]+[r["id"] for r in batch.objects], dtype=object)
        np.testing.assert_array_equal(ids[frame.ids], vis.object_ids())
        if name == "occlusion":
            assert frame.object_at(w//2, h//2) == ("7" if time in (0, 1.5) else 7)
            assert not frame.mask_for("hidden").any()
            assert np.any(frame.coverage & ~frame.mask)
        if name == "clipped":
            cp = c.camera_pass(c.build(doc), camera, w, h)
            np.testing.assert_array_equal(cp.sources, [0, 0])
            np.testing.assert_array_equal(frame.faces[frame.mask], 0)
        report["views"].append(dict(index=i, time=time, object_pixels=m["object_pixels"],
            surface_pixels=m["surface_pixels"], instance_masks=len(m["visible"]),
            max_projection_error=project(frame), frame_sha256=batch.manifest["frames"][i]))
        print(name, i, m["object_pixels"], flush=True)
    return report


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("folder", type=Path, help="New sample directory")
    p.add_argument("--output", required=True, type=Path)
    p.add_argument("--workers", required=True, choices=(1, 8), type=int)
    args = p.parse_args()
    if c.native.threads() != args.workers:
        p.error("Set OMP_NUM_THREADS to the requested worker count")
    args.folder.mkdir()
    report = {name: run(args.folder, name, *case) for name, case in CASES.items()}
    args.output.write_text(json.dumps(report, indent=2)+"\n")


if __name__ == "__main__":
    main()
