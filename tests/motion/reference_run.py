"""Run the unmodified upstream evaluator at a fixed camera and explicit times."""
import json
from pathlib import Path
import subprocess
import sys

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(HERE.parent/"castle"))
from check_castle import PIN, SIZE, pinned


def times(doc):
    duration = doc["animation"]["duration"]
    return [duration*i/120 for i in range(120)] + [duration, duration/4]


def generate(upstream, example, directory):
    pinned(upstream)
    raw = (ROOT/(example+".json")).read_bytes()
    if raw != (upstream/"examples"/(example+".json")).read_bytes():
        raise ValueError("Use the original example")
    doc = json.loads(raw)
    camera = doc["camera"]
    views = [dict(name=str(i), yaw=camera["yaw"], distance=camera["distance"], time=t)
             for i, t in enumerate(times(doc))]
    subprocess.run(["node", HERE.parent/"castle/reference.mjs", upstream, directory],
                   input=json.dumps(dict(example=example, motion=True, views=views)),
                   text=True, check=True)
    return doc
