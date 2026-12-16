"""Reference camera samples and a supersampled Python Station movie."""
import argparse
import json
from pathlib import Path
import subprocess
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "castle"))
from check_castle import ROOT, SIZE, Preview, pinned


def original(root):
    pinned(root)
    raw = (ROOT / "station.json").read_bytes()
    if raw != (root / "examples/station.json").read_bytes():
        raise ValueError("The bundled Station scene differs from upstream")
    return json.loads(raw)


def cameras(root, times):
    """Only the camera spline is sampled by JS. Python evaluates object motion."""
    script = """
    import {cameraAt, SceneDocument} from './src/index.js';
    import {readFileSync} from 'node:fs';
    const doc = new SceneDocument(JSON.parse(readFileSync('examples/station.json')));
    const times = JSON.parse(readFileSync(0, 'utf8'));
    console.log(JSON.stringify(times.map(t => cameraAt(doc.data, t))));
    """
    result = subprocess.run(["node", "--input-type=module", "-e", script], cwd=root,
                            text=True, input=json.dumps(times), capture_output=True, check=True)
    return json.loads(result.stdout)


def movie(root, output):
    doc = original(root)
    fps = 30
    times = [i/fps for i in range(round(doc["animation"]["duration"] * fps))]
    path = cameras(root, times)
    player = Preview(doc, 2*SIZE[0], 2*SIZE[1])
    cmd = ["ffmpeg", "-loglevel", "error", "-n", "-f", "rawvideo", "-pix_fmt", "rgb24",
           "-s", "1920x1080", "-framerate", str(fps), "-i", "-", "-an",
           "-vf", "scale=960:540:flags=lanczos", "-c:v", "libx264", "-threads", "4",
           "-pix_fmt", "yuv420p", "-crf", "16", "-movflags", "+faststart", str(output)]
    with subprocess.Popen(cmd, stdin=subprocess.PIPE) as proc:
        for t, camera in zip(times, path, strict=True):
            proc.stdin.write(player.frame(camera, time=t).tobytes())
        proc.stdin.close()
        if proc.wait():
            raise RuntimeError("Video encoding failed")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("upstream", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    movie(args.upstream, args.output)
